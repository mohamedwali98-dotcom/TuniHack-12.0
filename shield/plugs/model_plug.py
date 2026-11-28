"""Model plug (SPEC 7.6), port 8300. Owner: Wali.

A Hugging Face mirror: the ML team sets HF_ENDPOINT=http://<shield>:8300 and nothing else changes.
- safetensors / json / text / tokenizer files pass through (sha256 logged, served with it as ETag);
- pickle-family files (.bin .pt .pth .pkl .ckpt .joblib) are never served: the sealed box rebuilds
  them, the host signs the manifest, and the listing offers the rebuilt safetensors file instead;
- anything else (code such as modeling_*.py, other formats) is not listed and not served;
- every serve of a rebuilt file re-verifies the signature and the file hash (MODEL_SIGNATURE_INVALID).
Fail closed: if the box or the upstream fails, nothing is served (SHIELD_DEGRADED).
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import shutil
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Literal
from urllib.parse import quote

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from shield.box.host import PICKLE_SUFFIXES, BoxResult, run_box
from shield.box.signing import KEY_PATH, load_or_create_key, sign_manifest, verify_manifest
from shield.core.models import BoxManifest, ShieldEvent
from shield.core.reason_codes import ReasonCode, render_explanation
from shield.events import emit

log = logging.getLogger("shield.model_plug")

PASS_SUFFIXES = frozenset({".safetensors", ".json", ".txt", ".md", ".model", ".vocab"})
PASS_NAMES = frozenset({".gitattributes"})
CACHE_DIR = Path("model_cache")

Rebuild = Callable[..., BoxResult]  # (data, out_dir, *, source_name) -> BoxResult, like run_box


class UpstreamNotFound(Exception):
    pass


class HubUpstream:
    """The real hub (or a stand-in) the plug reads from. Repos are outside content."""

    def __init__(self, base_url: str, transport: httpx.AsyncBaseTransport | None = None, timeout: float = 120.0):
        self.base_url = base_url.rstrip("/")
        self._transport = transport
        self._timeout = timeout

    async def _get(self, path: str) -> httpx.Response:
        async with httpx.AsyncClient(base_url=self.base_url, transport=self._transport, timeout=self._timeout,
                                     follow_redirects=True) as client:
            r = await client.get(path)
        if r.status_code == 404:
            raise UpstreamNotFound(path)
        r.raise_for_status()
        return r

    async def info(self, repo_id: str, revision: str) -> dict:
        return (await self._get(f"/api/models/{repo_id}/revision/{quote(revision, safe='')}")).json()

    async def file(self, repo_id: str, revision: str, filename: str) -> bytes:
        return (await self._get(f"/{repo_id}/resolve/{quote(revision, safe='')}/{filename}")).content


def kind_of(filename: str) -> Literal["pass", "rebuild", "refuse"]:
    p = PurePosixPath(filename)
    if p.suffix.lower() in PICKLE_SUFFIXES:
        return "rebuild"
    if p.suffix.lower() in PASS_SUFFIXES or p.name in PASS_NAMES:
        return "pass"
    return "refuse"


def rebuilt_name(filename: str) -> str:
    p = PurePosixPath(filename)
    stem = "model" if p.name == "pytorch_model.bin" else p.stem
    return str(p.with_name(f"{stem}.safetensors"))


def served_names(names: list[str]) -> list[str]:
    out: list[str] = []
    for name in names:
        kind = kind_of(name)
        served = name if kind == "pass" else rebuilt_name(name) if kind == "rebuild" else None
        if served is not None and served not in out and (kind == "pass" or served not in names):
            out.append(served)
    return out


def _schedule(event: ShieldEvent) -> None:
    try:
        asyncio.get_running_loop().create_task(emit(event))
    except Exception as exc:  # noqa: BLE001 - the dashboard must never affect serving
        log.warning("could not schedule an event: %s", type(exc).__name__)


class ModelPlug:
    def __init__(self, upstream: HubUpstream | None, rebuild: Rebuild, cache_dir: Path, key_path: Path,
                 on_event: Callable[[ShieldEvent], None], explanations: dict | None):
        self._upstream = upstream
        self._rebuild = rebuild
        self._cache = cache_dir
        self._key_path = key_path
        self._key = None
        self._on_event = on_event
        self._explanations = explanations
        self._locks: dict[str, asyncio.Lock] = {}

    @property
    def upstream(self) -> HubUpstream:
        if self._upstream is None:
            from shield.state import get_state

            self._upstream = HubUpstream(get_state().settings.hf_upstream)
        return self._upstream

    def explain(self, code: ReasonCode) -> str:
        if self._explanations is None:
            from shield.state import get_state

            self._explanations = get_state().explanations
        return render_explanation(code, "en", self._explanations)

    @property
    def key(self):
        if self._key is None:
            self._key = load_or_create_key(self._key_path)
        return self._key

    def refuse(self, status: int, code: ReasonCode, **extra: str) -> JSONResponse:
        text = self.explain(code)
        return JSONResponse({"error": text, "reason_codes": [code.value], **extra}, status_code=status,
                            headers={"X-Error-Message": text.encode("ascii", "replace").decode()})

    def _event(self, file: str, verdict: str, codes: list[ReasonCode], result: BoxResult | None,
               signature_ok: bool | None) -> None:
        self._on_event(ShieldEvent(kind="model_box", at=datetime.now(timezone.utc), payload={
            "axis": "mlops", "file": file[:200], "verdict": verdict, "reason_codes": [c.value for c in codes],
            "payload_contained": result is not None,  # whatever the load ran, ran sealed in the box
            "network_blocked": result is not None, "signature_ok": signature_ok, "output_equal": None,
            "box_files_written": len(result.tmp_files_created) if result else 0,
            "box_seconds": round(result.seconds, 2) if result else None,
        }))

    async def info(self, repo_id: str, revision: str) -> dict:
        info = await self.upstream.info(repo_id, revision)
        names = [s.get("rfilename", "") for s in info.get("siblings", []) if isinstance(s, dict)]
        return {**info, "siblings": [{"rfilename": n} for n in served_names(names)]}

    async def resolve(self, repo_id: str, revision: str, filename: str, head: bool) -> Response:
        info = await self.upstream.info(repo_id, revision)
        commit = str(info.get("sha") or revision)
        names = [s.get("rfilename", "") for s in info.get("siblings", []) if isinstance(s, dict)]
        kind = kind_of(filename)
        if kind == "pass" and filename in names:
            data = await self.upstream.file(repo_id, revision, filename)
            log.info("passed %s/%s sha256=%s", repo_id, filename, hashlib.sha256(data).hexdigest())
            return _file(data, commit, head)
        source = next((n for n in names if kind_of(n) == "rebuild" and rebuilt_name(n) == filename), None)
        if kind == "pass" and source is not None:
            return await self._rebuilt(repo_id, revision, commit, source, head)
        if filename not in names:
            return JSONResponse({"error": "Entry not found"}, status_code=404)
        if kind == "rebuild":
            return self.refuse(403, ReasonCode.MODEL_NOT_REBUILT, served_instead=rebuilt_name(filename))
        return self.refuse(403, ReasonCode.MODEL_NOT_REBUILT)

    async def _rebuilt(self, repo_id: str, revision: str, commit: str, source: str, head: bool) -> Response:
        data = await self.upstream.file(repo_id, revision, source)
        src_sha = hashlib.sha256(data).hexdigest()
        entry = self._cache / src_sha
        file = f"{repo_id}/{source}"
        async with self._locks.setdefault(src_sha, asyncio.Lock()):
            if not (entry / "manifest.json").exists():
                staging = self._cache / f".{src_sha}.staging"
                shutil.rmtree(staging, ignore_errors=True)
                result = await asyncio.to_thread(self._rebuild, data, staging, source_name=source)
                if not result.ok or result.manifest is None:
                    shutil.rmtree(staging, ignore_errors=True)
                    self._event(file, "refused", [ReasonCode.MODEL_NOT_REBUILT], result, None)
                    return self.refuse(403, ReasonCode.MODEL_NOT_REBUILT)
                signed = sign_manifest(result.manifest, self.key)
                (staging / "manifest.json").write_text(signed.model_dump_json())
                staging.rename(entry)
                self._event(file, "rebuilt", [], result, verify_manifest(signed, self.key.public_key()))
        served = self._verified(entry, src_sha)
        if served is None:
            self._event(file, "refused", [ReasonCode.MODEL_SIGNATURE_INVALID], None, False)
            return self.refuse(403, ReasonCode.MODEL_SIGNATURE_INVALID)
        return _file(served, commit, head)

    def _verified(self, entry: Path, src_sha: str) -> bytes | None:
        """The rebuilt bytes, only if the signed manifest covers exactly these bytes."""
        try:
            m = BoxManifest.model_validate_json((entry / "manifest.json").read_text())
            out = (entry / "model.safetensors").read_bytes()
        except Exception:  # noqa: BLE001 - unreadable cache is an invalid signature, never a crash
            return None
        ok = (verify_manifest(m, self.key.public_key()) and m.source_sha256 == src_sha
              and hashlib.sha256(out).hexdigest() == m.output_sha256)
        return out if ok else None


def _file(data: bytes, commit: str, head: bool) -> Response:
    headers = {"ETag": f'"{hashlib.sha256(data).hexdigest()}"', "X-Repo-Commit": commit,
               "Content-Length": str(len(data))}
    return Response(b"" if head else data, media_type="application/octet-stream", headers=headers)


def create_app(*, upstream: HubUpstream | None = None, rebuild: Rebuild = run_box, cache_dir: Path = CACHE_DIR,
               key_path: Path = KEY_PATH, on_event: Callable[[ShieldEvent], None] = _schedule,
               explanations: dict | None = None) -> FastAPI:
    plug = ModelPlug(upstream, rebuild, cache_dir, key_path, on_event, explanations)
    app = FastAPI(title="shield model plug")

    @app.get("/healthz")
    def healthz() -> dict:
        return {"ok": True, "plug": "model"}

    async def guarded(call) -> Response:
        try:
            return await call
        except UpstreamNotFound:
            return JSONResponse({"error": "Repository or entry not found"}, status_code=404)
        except Exception as exc:  # noqa: BLE001 - fail closed: nothing is served
            log.warning("model plug degraded: %s", type(exc).__name__)
            return plug.refuse(503, ReasonCode.SHIELD_DEGRADED)

    async def _json(coro) -> dict:
        return JSONResponse(await coro)

    @app.get("/api/models/{repo_id:path}/revision/{revision}")
    async def model_info_rev(repo_id: str, revision: str) -> Response:
        return await guarded(_json(plug.info(repo_id, revision)))

    @app.get("/api/models/{repo_id:path}/tree/{revision}")
    async def model_tree(repo_id: str, revision: str) -> Response:
        """huggingface_hub's snapshot_download lists files here; only the paths are used."""
        async def tree() -> list[dict]:
            info = await plug.info(repo_id, revision)
            return [{"type": "file", "path": s["rfilename"], "size": 0, "oid": ""} for s in info["siblings"]]

        return await guarded(_json(tree()))

    @app.get("/api/models/{repo_id:path}")
    async def model_info(repo_id: str) -> Response:
        return await guarded(_json(plug.info(repo_id, "main")))

    @app.api_route("/{repo_id:path}/resolve/{revision}/{filename:path}", methods=["GET", "HEAD"])
    async def resolve(repo_id: str, revision: str, filename: str, request: Request) -> Response:
        return await guarded(plug.resolve(repo_id, revision, filename, head=request.method == "HEAD"))

    return app


app = create_app()
