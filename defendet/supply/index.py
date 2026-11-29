"""PyPI simple index (PEP 503) served by the model plug (menu M1). Owner: Wali.

The ML team sets PIP_INDEX_URL=http://<defendet>:8300/simple and nothing else changes.
- A project the admin gates in config/reviewed_packages.yaml (project -> folder holding one reviewed
  source tag per version, <folder>/<version>/...) is listed only with the release files the package gate
  admits: each file is downloaded once, its bytes must have the sha256 the upstream listing gives, and the
  gate's deterministic checks run, P1 against the reviewed tag for that version (no tag: held).
- Admitted files are listed with #sha256, so pip refuses any other bytes. A held file is not listed, so
  pip installs the last trusted version; each held file sends one `decision` event (axis mlops, hold).
- Projects the admin does not gate are listed as upstream lists them (not gated, like an unpinned model).
Nothing is installed, built, imported or run. Upstream: DEFENDET_PYPI_UPSTREAM (default https://pypi.org).
"""

from __future__ import annotations

import asyncio
import hashlib
import html
import re
import tempfile
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import httpx
import yaml
from pydantic import TypeAdapter

from defendet.config import CONFIG_DIR
from defendet.core.models import DefendetEvent
from defendet.core.reason_codes import ReasonCode
from defendet.supply.gate import GateReport, inspect_release
from defendet.supply.release import read_release

REVIEWED_PACKAGES_PATH = CONFIG_DIR / "reviewed_packages.yaml"
SIMPLE_JSON = "application/vnd.pypi.simple.v1+json"


def normalise(name: str) -> str:
    """PEP 503 project name."""
    return re.sub(r"[-_.]+", "-", name).lower()


def version_of(filename: str) -> str | None:
    """Version from a wheel or sdist file name; None for anything else."""
    if filename.endswith(".whl"):
        parts = filename[:-4].split("-")
        return parts[1] if len(parts) >= 5 else None
    for ext in (".tar.gz", ".zip"):
        if filename.endswith(ext) and "-" in filename[:-len(ext)]:
            return filename[:-len(ext)].rsplit("-", 1)[1]
    return None


def load_reviewed_packages(path: Path = REVIEWED_PACKAGES_PATH) -> dict[str, Path]:
    """The admin's gated projects; folders are relative to the repository root. No file: nothing gated."""
    if not path.exists():
        return {}
    raw = TypeAdapter(dict[str, str]).validate_python(yaml.safe_load(path.read_text(encoding="utf-8")) or {})
    return {normalise(project): path.parent.parent / folder for project, folder in raw.items()}


class PackageIndex:
    def __init__(self, upstream: str, *, transport: httpx.AsyncBaseTransport | None,
                 reviewed: dict[str, Path] | None, on_event: Callable[[DefendetEvent], None],
                 explain: Callable[[ReasonCode], str]):
        self._upstream = upstream.rstrip("/")
        self._transport = transport
        self._reviewed = reviewed
        self._on_event = on_event
        self._explain = explain
        self._verdicts: dict[str, bool] = {}  # sha256 of a release file -> admitted

    @property
    def reviewed(self) -> dict[str, Path]:
        if self._reviewed is None:  # read on first use: a malformed file degrades this call, not the process
            self._reviewed = {normalise(k): v for k, v in load_reviewed_packages().items()}
        return self._reviewed

    async def _get(self, url: str, **kw) -> httpx.Response:
        async with httpx.AsyncClient(transport=self._transport, timeout=120.0, follow_redirects=True) as client:
            return await client.get(url, **kw)

    async def page(self, project: str) -> tuple[int, str]:
        name = normalise(project)
        r = await self._get(f"{self._upstream}/simple/{name}/", headers={"Accept": SIMPLE_JSON})
        if r.status_code == 404:
            return 404, "Not Found"
        r.raise_for_status()
        gated = name in {normalise(k) for k in self.reviewed}
        links: list[str] = []
        for f in r.json().get("files", []):
            filename, url = str(f.get("filename", "")), str(f.get("url", "")).split("#")[0]
            sha = (f.get("hashes") or {}).get("sha256")
            if gated and not await self._admitted(name, filename, url, sha):
                continue
            href = url + (f"#sha256={sha}" if sha else "")
            links.append(f'<a href="{html.escape(href)}">{html.escape(filename)}</a><br>')
        title = html.escape(name)
        return 200, ("<!DOCTYPE html>\n<html><head><meta name=\"pypi:repository-version\" content=\"1.0\">"
                     f"<title>Links for {title}</title></head><body><h1>Links for {title}</h1>\n"
                     + "\n".join(links) + "\n</body></html>\n")

    async def _admitted(self, name: str, filename: str, url: str, sha: str | None) -> bool:
        version = version_of(filename)
        if not sha or version is None:  # no hash to pin the bytes, or not a wheel/sdist: never listed
            return False
        if sha in self._verdicts:
            return self._verdicts[sha]
        data = (await self._get(url)).content
        if hashlib.sha256(data).hexdigest() != sha:  # not the bytes the listing promised: not listed, not cached
            return False
        report = await asyncio.to_thread(self._inspect, name, filename, version, data)
        self._verdicts[sha] = not report.held
        if report.held:
            self._hold_event(filename, report)
        return not report.held

    def _inspect(self, name: str, filename: str, version: str, data: bytes) -> GateReport:
        folder = {normalise(k): v for k, v in self.reviewed.items()}[name] / version
        tag = read_release(folder) if folder.is_dir() else {}  # {}: no reviewed tag matches, so P1 holds it
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / Path(filename).name
            path.write_bytes(data)
            return inspect_release(read_release(path), filename, tag=tag)

    def _hold_event(self, filename: str, report: GateReport) -> None:
        codes = [ReasonCode(c) for c in report.hold_reasons]
        self._on_event(DefendetEvent(kind="decision", at=datetime.now(timezone.utc), payload={
            "axis": "mlops", "tool": filename[:200], "verdict": "hold", "reason_codes": [c.value for c in codes],
            "value_origins": {}, "explanation": self._explain(codes[0]) if codes else "",
            "latency_ms": None, "action_hash": None, "files": report.files}))
