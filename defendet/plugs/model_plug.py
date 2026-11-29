"""Model plug (SPEC 7.6), port 8300. Owner: Wali.

A Hugging Face mirror: the ML team sets HF_ENDPOINT=http://<defendet>:8300 and nothing else changes.
- safetensors / json / text / tokenizer files pass through when their content is what their name says
  (a .json parses, a .safetensors has a safetensors header, a shard index points only at .safetensors);
- pickle-family files (.bin .pt .pth .pkl .ckpt .joblib) are never served: the sealed box rebuilds
  them (one at a time), the host signs the manifest, and the listing offers the rebuilt safetensors;
- anything else (code such as modeling_*.py, other formats) is not listed and not served;
- every serve of a rebuilt file re-verifies the signature and the file hash (MODEL_SIGNATURE_INVALID);
- a file the bank's admin pinned in config/reviewed_models.yaml (repo -> file -> sha256 of the upstream
  bytes) is served or rebuilt only when its bytes have that hash (MODEL_NOT_REVIEWED); unpinned files
  keep the rules above.
Fail closed: if Docker, the box or the upstream fails, nothing is served (DEFENDET_DEGRADED).

First pull of a pickled model: the rebuild (download + sealed box, 10 s or more) starts in the background on the
first request that needs it, also when the repo is listed, and at startup for every pickle pinned in
config/reviewed_models.yaml, so approved models are ready before anyone asks. HEAD and GET wait up to
DEFENDET_REBUILD_WAIT seconds (default 8, under huggingface_hub's 10 s HEAD timeout); if the rebuild is not done they
answer 503 + Retry-After, which the client retries by itself (up to 7 HEADs, about 80 s). The raw pickle is never
served meanwhile. A very large pickle can outlast that window: set HF_HUB_ETAG_TIMEOUT=600 and
HF_HUB_DOWNLOAD_TIMEOUT=600 on the client.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import logging
import os
import re
import shutil
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Literal
from urllib.parse import quote

import httpx
import yaml
from fastapi import FastAPI, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import TypeAdapter

from defendet.box.host import PICKLE_SUFFIXES, BoxResult, run_box
from defendet.box.signing import KEY_PATH, load_or_create_key, sign_manifest, verify_manifest
from defendet.config import CONFIG_DIR
from defendet.core.models import BoxManifest, DefendetEvent
from defendet.core.reason_codes import ReasonCode, render_explanation
from defendet.events import emit
from defendet.supply.index import PackageIndex

log = logging.getLogger("defendet.model_plug")

PASS_SUFFIXES = frozenset({".safetensors", ".json", ".txt", ".md", ".model", ".vocab"})
PASS_NAMES = frozenset({".gitattributes"})
CACHE_DIR = Path("model_cache")
REVIEWED_PATH = CONFIG_DIR / "reviewed_models.yaml"
REBUILD_WAIT = 8.0  # seconds a HEAD/GET waits for a rebuild; the hub client's HEAD timeout is 10
RETRY_AFTER = 5  # seconds the client is told to wait before asking again (503 is retried by huggingface_hub)
REFUSAL_MEMORY = 30.0  # seconds a definite refusal is remembered, so client retries do not re-run the box
PENDING_TEXT = "This model file is being rebuilt in the sealed box; retry shortly."

Rebuild = Callable[..., BoxResult]  # (data, out_dir, *, source_name) -> BoxResult, like run_box
Reviewed = dict[str, dict[str, str]]  # repo -> file -> sha256 of the upstream bytes the admin reviewed


def load_reviewed(path: Path = REVIEWED_PATH) -> Reviewed:
    """The admin's pins. No file means nothing pinned; a malformed file is a ValueError (never a guess)."""
    if not path.exists():
        return {}
    pins = TypeAdapter(Reviewed).validate_python(yaml.safe_load(path.read_text(encoding="utf-8")) or {})
    bad = [f"{repo}/{f}" for repo, files in pins.items() for f, h in files.items() if not re.fullmatch(r"[0-9a-f]{64}", h)]
    if bad:
        raise ValueError(f"reviewed hashes must be 64 lowercase hex characters: {bad}")
    return pins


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
        return (await self._get(f"/api/models/{quote(repo_id, safe='/')}/revision/{quote(revision, safe='')}")).json()

    async def file(self, repo_id: str, revision: str, filename: str) -> bytes:
        path = f"/{quote(repo_id, safe='/')}/resolve/{quote(revision, safe='')}/{quote(filename, safe='/')}"
        return (await self._get(path)).content


def kind_of(filename: str) -> Literal["pass", "rebuild", "refuse"]:
    p = PurePosixPath(filename)
    if p.suffix.lower() in PICKLE_SUFFIXES:
        return "rebuild"
    if p.suffix.lower() in PASS_SUFFIXES or p.name in PASS_NAMES:
        return "pass"
    return "refuse"


def rebuild_sources(names: list[str]) -> list[str]:
    """The pickle each rebuilt file is made from (the first one when several map to the same name)."""
    out: dict[str, str] = {}
    for name in names:
        if kind_of(name) == "rebuild" and rebuilt_name(name) not in names:
            out.setdefault(rebuilt_name(name), name)
    return list(out.values())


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


def _is_safetensors(data: bytes) -> bool:
    if len(data) < 8:
        return False
    n = int.from_bytes(data[:8], "little")
    if n <= 0 or 8 + n > len(data):
        return False
    try:
        return isinstance(json.loads(data[8:8 + n]), dict)
    except ValueError:
        return False


def content_ok(filename: str, data: bytes) -> bool:
    """A pass-through file must be what its name says, so no loader is steered into unpickling."""
    name = PurePosixPath(filename).name.lower()
    if name.endswith(".safetensors"):
        return _is_safetensors(data)
    if name.endswith(".json"):
        try:
            doc = json.loads(data)
        except ValueError:
            return False
        if name.endswith(".index.json"):  # loaders open each shard by its name: only exact .safetensors
            wm = doc.get("weight_map") if isinstance(doc, dict) else None
            return isinstance(wm, dict) and all(isinstance(v, str) and v.endswith(".safetensors") for v in wm.values())
    return True


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _box_evidence(result: BoxResult | None, signature_ok: bool | None) -> dict:
    ran = True if result is not None else None  # unknown, not "false", when no box ran for this event
    return {"payload_contained": ran,  # whatever the load ran, ran sealed in the box
            "network_blocked": ran, "signature_ok": signature_ok, "output_equal": result.output_equal if result else None,
            "box_files_written": len(result.tmp_files_created) if result else 0,
            "box_seconds": round(result.seconds, 2) if result else None}


def _schedule(event: DefendetEvent) -> None:
    try:
        asyncio.get_running_loop().create_task(emit(event))
    except Exception as exc:  # noqa: BLE001 - the dashboard must never affect serving
        log.warning("could not schedule an event: %s", type(exc).__name__)


class ModelPlug:
    def __init__(self, upstream: HubUpstream | None, rebuild: Rebuild, cache_dir: Path, key_path: Path,
                 on_event: Callable[[DefendetEvent], None], explanations: dict | None, reviewed: Reviewed | None,
                 rebuild_wait: float = REBUILD_WAIT):
        self._reviewed = reviewed
        self._wait = rebuild_wait
        self._jobs: dict[tuple[str, str, str], asyncio.Task] = {}  # (repo, commit, file) -> rebuild running now
        self._refusals: dict[tuple[str, str, str], tuple[float, Response]] = {}  # recent definite refusals
        self._upstream = upstream
        self._rebuild = rebuild
        self._cache = cache_dir
        self._key_path = key_path
        self._key = None
        self._on_event = on_event
        self._explanations = explanations
        self._locks: dict[str, asyncio.Lock] = {}
        self._box_slots = asyncio.Semaphore(1)  # one sealed box at a time (each may use 2 CPUs, 6 GB)
        self._sources: dict[tuple[str, str, str], str] = {}  # (repo, commit, file) -> source sha256
        self._shown: set[str] = set()  # source sha256 of rebuilds the dashboard was told about by this process

    @property
    def upstream(self) -> HubUpstream:
        if self._upstream is None:
            from defendet.state import get_state

            self._upstream = HubUpstream(get_state().settings.hf_upstream)
        return self._upstream

    def explain(self, code: ReasonCode) -> str:
        if self._explanations is None:
            from defendet.state import get_state

            self._explanations = get_state().explanations
        return render_explanation(code, "en", self._explanations)

    @property
    def key(self):
        if self._key is None:
            self._key = load_or_create_key(self._key_path)
        return self._key

    def pins(self) -> Reviewed:
        if self._reviewed is None:  # loaded on first use: a malformed file degrades this call, not the process
            self._reviewed = load_reviewed()
        return self._reviewed

    def unreviewed(self, repo_id: str, filename: str, sha256: str) -> bool:
        """True when the admin pinned this file and these bytes are not the ones reviewed."""
        pin = self.pins().get(repo_id, {}).get(filename)
        return pin is not None and pin != sha256

    def refuse(self, status: int, code: ReasonCode, **extra: str) -> JSONResponse:
        text = self.explain(code)
        return JSONResponse({"error": text, "reason_codes": [code.value], **extra}, status_code=status,
                            headers={"X-Error-Message": text.encode("ascii", "replace").decode()})

    def refused(self, file: str, code: ReasonCode, result: BoxResult | None = None,
                signature_ok: bool | None = None, **extra: str) -> JSONResponse:
        """A 403, reported as a refuse decision: the dashboard shows every model_box event as rebuilt."""
        self._on_event(DefendetEvent(kind="decision", at=datetime.now(timezone.utc), payload={
            "axis": "mlops", "tool": file[:200], "verdict": "refuse", "reason_codes": [code.value],
            "value_origins": {}, "explanation": self.explain(code), "latency_ms": None, "action_hash": None,
            **_box_evidence(result, signature_ok)}))
        return self.refuse(403, code, **extra)

    def _rebuilt_event(self, file: str, src_sha: str, result: BoxResult | None, signature_ok: bool) -> None:
        """result=None: rebuilt by an earlier run of Defendet and served from the disk cache."""
        self._shown.add(src_sha)
        self._on_event(DefendetEvent(kind="model_box", at=datetime.now(timezone.utc), payload={
            "axis": "mlops", "file": file[:200], "verdict": "rebuilt", "reason_codes": [],
            "from_cache": result is None, **_box_evidence(result, signature_ok)}))

    async def info(self, repo_id: str, revision: str) -> dict:
        info = await self.upstream.info(repo_id, revision)
        names = [s.get("rfilename", "") for s in info.get("siblings", []) if isinstance(s, dict)]
        for source in rebuild_sources(names):  # the client is about to ask for these: give the rebuild a head start
            with contextlib.suppress(Exception):  # a listing never fails because of a background job
                self._start(repo_id, str(info.get("sha") or revision), source)
        return {**info, "siblings": [{"rfilename": n} for n in served_names(names)]}

    async def resolve(self, repo_id: str, revision: str, filename: str, head: bool) -> Response:
        info = await self.upstream.info(repo_id, revision)
        commit = str(info.get("sha") or revision)
        names = [s.get("rfilename", "") for s in info.get("siblings", []) if isinstance(s, dict)]
        kind = kind_of(filename)
        if kind == "pass" and filename in names:
            data = await self.upstream.file(repo_id, commit, filename)
            if not await asyncio.to_thread(content_ok, filename, data):
                return self.refused(f"{repo_id}/{filename}", ReasonCode.MODEL_NOT_REBUILT)
            sha = await asyncio.to_thread(_sha256, data)
            if self.unreviewed(repo_id, filename, sha):
                return self.refused(f"{repo_id}/{filename}", ReasonCode.MODEL_NOT_REVIEWED)
            log.info("passed %s/%s sha256=%s", repo_id, filename, sha)
            return await _file(data, commit, head)
        source = next((n for n in names if kind_of(n) == "rebuild" and rebuilt_name(n) == filename), None)
        if kind == "pass" and source is not None:
            return await self._rebuilt(repo_id, commit, source, head)
        if filename not in names:
            return JSONResponse({"error": "Entry not found"}, status_code=404)
        if kind == "rebuild":
            return self.refused(f"{repo_id}/{filename}", ReasonCode.MODEL_NOT_REBUILT,
                                served_instead=rebuilt_name(filename))
        return self.refused(f"{repo_id}/{filename}", ReasonCode.MODEL_NOT_REBUILT)

    async def _rebuilt(self, repo_id: str, commit: str, source: str, head: bool) -> Response:
        file = f"{repo_id}/{source}"
        key = (repo_id, commit, source)
        task = self._start(repo_id, commit, source)
        if isinstance(task, Response):  # refused a moment ago: the same answer, the box is not run again
            return task
        if task is not None:  # not rebuilt yet: wait a bounded time, then let the client retry
            done, _ = await asyncio.wait({task}, timeout=self._wait)
            if not done:
                return self.pending()
            refused = task.result()  # an exception in the job lands in guarded() as DEFENDET_DEGRADED
            if refused is not None:
                return refused
        src_sha = self._sources[key]
        served = await asyncio.to_thread(self._verified, self._cache / src_sha, src_sha)
        if served is None:
            return self.refused(file, ReasonCode.MODEL_SIGNATURE_INVALID, signature_ok=False)
        if src_sha not in self._shown:  # rebuilt before a restart: show it once, after its signature passed
            self._rebuilt_event(file, src_sha, None, True)
        return await _file(served, commit, head)

    def pending(self) -> JSONResponse:
        """Not a refusal: the file is on its way. 503 + Retry-After is what huggingface_hub retries."""
        return JSONResponse({"error": PENDING_TEXT}, status_code=503,
                            headers={"Retry-After": str(RETRY_AFTER), "X-Error-Message": PENDING_TEXT})

    def _start(self, repo_id: str, commit: str, source: str) -> asyncio.Task | Response | None:
        """The background rebuild of this file (started if none runs), a recent refusal, or None when it is ready."""
        key = (repo_id, commit, source)
        src_sha = self._sources.get(key)
        if src_sha is not None and (self._cache / src_sha / "manifest.json").exists():
            return None
        loop = asyncio.get_running_loop()
        task = self._jobs.get(key)
        if task is not None and not task.done() and task.get_loop() is loop:
            return task  # concurrent requests, listings and the startup prepare share one rebuild
        recent = self._refusals.get(key)
        if recent is not None and time.monotonic() - recent[0] < REFUSAL_MEMORY:
            return recent[1]
        task = loop.create_task(self._build(repo_id, commit, source))
        self._jobs[key] = task
        task.add_done_callback(lambda t: self._finished(key, t))
        return task

    def _finished(self, key: tuple[str, str, str], task: asyncio.Task) -> None:
        if self._jobs.get(key) is task:
            del self._jobs[key]
        if task.cancelled():
            return
        if (exc := task.exception()) is not None:
            log.warning("background rebuild of %s/%s failed: %s", key[0], key[2], type(exc).__name__)
        elif task.result() is not None:  # box failure or unreviewed bytes: remember it for a while
            self._refusals[key] = (time.monotonic(), task.result())
        else:
            self._refusals.pop(key, None)

    async def _build(self, repo_id: str, commit: str, source: str) -> Response | None:
        """Download, check the pin, rebuild in the box, sign. None = ready; a Response = refused."""
        file = f"{repo_id}/{source}"
        data = await self.upstream.file(repo_id, commit, source)
        src_sha = await asyncio.to_thread(_sha256, data)
        if self.unreviewed(repo_id, source, src_sha):  # pins load once, so a cached entry was checked already
            return self.refused(file, ReasonCode.MODEL_NOT_REVIEWED)
        refused = await self._rebuild_once(data, src_sha, file, source)
        if refused is None:
            self._sources[(repo_id, commit, source)] = src_sha
        return refused

    async def prepare(self) -> None:
        """At startup: rebuild every pickle the admin pinned, one after the other. Never raises."""
        try:
            for repo_id, files in self.pins().items():
                for source in (f for f in files if kind_of(f) == "rebuild"):
                    await self._prepare_one(repo_id, source)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - a bad pin file or an unreachable hub must not stop Defendet
            log.warning("startup prepare stopped: %s", type(exc).__name__)

    async def _prepare_one(self, repo_id: str, source: str) -> None:
        try:
            info = await self.upstream.info(repo_id, "main")
            if source not in [s.get("rfilename") for s in info.get("siblings", []) if isinstance(s, dict)]:
                return
            task = self._start(repo_id, str(info.get("sha") or "main"), source)
            if isinstance(task, asyncio.Task):
                await asyncio.wait({task})
                log.info("prepared %s/%s", repo_id, source)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - the others still get their turn
            log.warning("could not prepare %s/%s: %s", repo_id, source, type(exc).__name__)

    async def _rebuild_once(self, data: bytes, src_sha: str, file: str, source: str) -> Response | None:
        entry = self._cache / src_sha
        async with self._locks.setdefault(src_sha, asyncio.Lock()):
            if (entry / "manifest.json").exists():
                return None
            staging = self._cache / f".{src_sha}.{uuid.uuid4().hex[:8]}.staging"
            async with self._box_slots:
                result = await asyncio.to_thread(self._rebuild, data, staging, source_name=source)
            if not result.ok or result.manifest is None:
                shutil.rmtree(staging, ignore_errors=True)
                return self.refused(file, ReasonCode.MODEL_NOT_REBUILT, result)
            signed = sign_manifest(result.manifest, self.key)
            (staging / "manifest.json").write_text(signed.model_dump_json())
            try:
                staging.rename(entry)
            except OSError:
                shutil.rmtree(staging, ignore_errors=True)
                if not (entry / "manifest.json").exists():
                    raise
            self._rebuilt_event(file, src_sha, result, verify_manifest(signed, self.key.public_key()))
        return None

    def _verified(self, entry: Path, src_sha: str) -> bytes | None:
        """The rebuilt bytes, only if the signed manifest covers exactly these bytes."""
        try:
            m = BoxManifest.model_validate_json((entry / "manifest.json").read_text())
            out = (entry / "model.safetensors").read_bytes()
        except Exception:  # noqa: BLE001 - unreadable cache is an invalid signature, never a crash
            return None
        ok = (verify_manifest(m, self.key.public_key()) and m.source_sha256 == src_sha
              and _sha256(out) == m.output_sha256)
        return out if ok else None


async def _file(data: bytes, commit: str, head: bool) -> Response:
    headers = {"ETag": f'"{await asyncio.to_thread(_sha256, data)}"', "X-Repo-Commit": commit,
               "Content-Length": str(len(data))}
    return Response(b"" if head else data, media_type="application/octet-stream", headers=headers)


def create_app(*, upstream: HubUpstream | None = None, rebuild: Rebuild = run_box, cache_dir: Path = CACHE_DIR,
               key_path: Path = KEY_PATH, on_event: Callable[[DefendetEvent], None] = _schedule,
               explanations: dict | None = None, reviewed: Reviewed | None = None,
               pypi_upstream: str | None = None, pypi_transport: httpx.AsyncBaseTransport | None = None,
               reviewed_packages: dict[str, Path] | None = None, rebuild_wait: float | None = None,
               prepare_pinned: bool = True) -> FastAPI:
    """reviewed=None reads config/reviewed_models.yaml on first use; pass a dict to pin explicitly.
    reviewed_packages=None reads config/reviewed_packages.yaml on first use (the gated PyPI projects).
    rebuild_wait=None reads DEFENDET_REBUILD_WAIT (seconds, default 8). prepare_pinned: rebuild the pinned pickles
    in the background when the app starts."""
    if rebuild_wait is None:
        try:
            rebuild_wait = float(os.environ.get("DEFENDET_REBUILD_WAIT", REBUILD_WAIT))
        except ValueError:
            rebuild_wait = REBUILD_WAIT
    plug = ModelPlug(upstream, rebuild, cache_dir, key_path, on_event, explanations, reviewed, rebuild_wait)
    index = PackageIndex(pypi_upstream or os.environ.get("DEFENDET_PYPI_UPSTREAM", "https://pypi.org"),
                         transport=pypi_transport, reviewed=reviewed_packages, on_event=on_event, explain=plug.explain)

    @contextlib.asynccontextmanager
    async def lifespan(_: FastAPI):
        prep = asyncio.create_task(plug.prepare()) if prepare_pinned else None  # startup is not blocked
        yield
        if prep is not None:
            prep.cancel()

    app = FastAPI(title="defendet model plug", lifespan=lifespan)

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
            return plug.refuse(503, ReasonCode.DEFENDET_DEGRADED)

    async def _json(coro) -> dict:
        return JSONResponse(await coro)

    @app.get("/simple/{project}/")
    async def simple_project(project: str) -> Response:
        """PEP 503 page for pip: only release files the package gate admitted (defendet/supply/index.py)."""
        async def page() -> Response:
            status, body = await index.page(project)
            return HTMLResponse(body, status_code=status)

        return await guarded(page())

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
