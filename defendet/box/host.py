"""Host side of the sealed box: run it, then trust only what the host measures itself.

The model bytes go to the box on stdin and the rebuilt safetensors come back on stdout, so the box
has no host mount at all and the untrusted pickle never touches the host disk (Windows antivirus
deletes trapped pickles from disk). The output is read with a size cap, written by the host, and
opened only with safetensors.safe_open (never unpickled on the host). The container is named and
killed at the timeout. Every manifest field is re-measured here; any mismatch means not rebuilt.

With DEFENDET_BOX_LAUNCHER_URL set (docker compose), Defendet never touches Docker: it sends the
bytes to the box launcher (defendet/box/launcher.py), the only service holding the Docker socket, and
gets the box's raw output back. Parsing, measuring and signing still happen here, in Defendet.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import threading
import time
import uuid
from pathlib import Path

import httpx
from pydantic import BaseModel
from safetensors import safe_open

from defendet.core.models import BoxManifest

IMAGE = "defendet-box"
PICKLE_SUFFIXES = frozenset({".bin", ".pt", ".pth", ".pkl", ".ckpt", ".joblib"})
DOCKER_FAILURES = {125, 126, 127}  # docker itself failed (daemon, image, entrypoint): no box ran
LAUNCHER_ENV = "DEFENDET_BOX_LAUNCHER_URL"
BOX_TIMEOUT = 300  # seconds; the launcher always uses this, callers cannot change it there


class BoxUnavailable(RuntimeError):
    """Docker or the box image is missing, so no box ran. Callers degrade; this is not a model verdict."""


class BoxRun(BaseModel):
    """What one container run produced, before anything is trusted."""

    status: str  # done | timeout | too_big
    rc: int
    raw: bytes = b""
    digest: str = ""  # box image id, measured only after a clean exit


class BoxResult(BaseModel):
    ok: bool
    manifest: BoxManifest | None = None
    output: Path | None = None
    tmp_files_created: list[str] = []  # names the load wrote to the box's /tmp (evidence, never trusted)
    output_equal: bool | None = None  # the box's claim that the rebuilt tensors equal the kept ones; never trusted
    error: str | None = None
    seconds: float = 0.0


def box_command(name: str, image: str = IMAGE) -> list[str]:
    """The sealed `docker run` from SPEC §7.6 as an argument list (no shell); stdin in, stdout out."""
    return [
        "docker", "run", "--rm", "-i", "--name", name, "--pull", "never",
        "--network", "none", "--read-only", "--tmpfs", "/tmp:rw,size=64m",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--pids-limit", "128",
        "--memory", "6g", "--cpus", "2", "--user", "65534:65534",
        image, "python", "/box/rebuild.py",
    ]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def image_digest(image: str = IMAGE) -> str:
    r = subprocess.run(["docker", "image", "inspect", "--format", "{{.Id}}", image],
                       capture_output=True, text=True, check=True, timeout=30)
    return r.stdout.strip()


def _kill(name: str) -> None:
    subprocess.run(["docker", "kill", name], capture_output=True, timeout=30)


def _feed(pipe, data: bytes) -> None:
    try:
        pipe.write(data)
        pipe.close()
    except OSError:  # the box died or stopped reading: its exit code tells the story
        pass


def _measure(source_name: str, src_sha: str, output: Path, claimed: dict, digest: str) -> BoxManifest | None:
    with safe_open(str(output), framework="numpy") as f:
        shapes = {k: list(f.get_slice(k).get_shape()) for k in f.keys()}
    measured = BoxManifest(
        source_file=source_name,
        source_sha256=src_sha,
        output_sha256=sha256_file(output),
        tensors=shapes,
        box_image_digest=digest,
        created_at=claimed.get("created_at"),
    )
    same = (claimed.get("source_sha256") == measured.source_sha256
            and claimed.get("output_sha256") == measured.output_sha256
            and claimed.get("tensors") == measured.tensors)
    return measured if same else None


def output_cap(size: int) -> int:
    return 2 * size + (1 << 20)


def run_container(data: bytes, *, cap: int, image: str = IMAGE, timeout: int = BOX_TIMEOUT) -> BoxRun:
    """Run one sealed box on this machine's Docker. Raises BoxUnavailable when Docker is missing."""
    name = f"defendet-box-{uuid.uuid4().hex[:12]}"
    try:
        proc = subprocess.Popen(box_command(name, image), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL)
    except FileNotFoundError as exc:
        raise BoxUnavailable("docker is not installed") from exc
    timed_out = threading.Event()

    def on_timeout() -> None:
        timed_out.set()
        _kill(name)

    timer = threading.Timer(timeout, on_timeout)
    timer.start()
    threading.Thread(target=_feed, args=(proc.stdin, data), daemon=True).start()
    try:
        raw = proc.stdout.read(cap + 1)
        too_big = len(raw) > cap
        if too_big:
            _kill(name)
        rc = proc.wait()
    finally:
        timer.cancel()
        proc.stdout.close()
    if timed_out.is_set():
        return BoxRun(status="timeout", rc=rc)
    if too_big:
        return BoxRun(status="too_big", rc=rc)
    digest = ""
    if rc == 0:
        try:
            digest = image_digest(image)
        except Exception:  # noqa: BLE001 - no digest means the output is not accepted
            digest = ""
    return BoxRun(status="done", rc=rc, raw=raw, digest=digest)


def _launcher_client(url: str) -> httpx.Client:
    return httpx.Client(base_url=url, timeout=BOX_TIMEOUT + 60)


def run_via_launcher(url: str, data: bytes, *, cap: int) -> BoxRun:
    """Ask the box launcher to run the box. It sets its own timeout and cap; Defendet re-checks the cap."""
    try:
        with _launcher_client(url) as client:
            r = client.post("/rebuild", content=data, headers={"Content-Type": "application/octet-stream"})
    except httpx.HTTPError as exc:
        raise BoxUnavailable(f"box launcher unreachable at {url}") from exc
    if r.status_code != 200:
        raise BoxUnavailable(f"box launcher answered {r.status_code}")
    try:
        status, rc = r.headers["X-Box-Status"], int(r.headers["X-Box-Exit"])
    except (KeyError, ValueError) as exc:
        raise BoxUnavailable("box launcher answer has no status") from exc
    raw = r.content
    if len(raw) > cap:
        status = "too_big"
    return BoxRun(status=status, rc=rc, raw=raw, digest=r.headers.get("X-Box-Digest", ""))


def run_box(data: bytes, out_dir: Path, *, source_name: str = "model.bin", image: str = IMAGE,
            timeout: int = BOX_TIMEOUT, max_output: int | None = None) -> BoxResult:
    """Rebuild model bytes in the sealed box; the host writes out_dir/model.safetensors.

    Never raises for a bad model (ok=False instead); raises BoxUnavailable when no box could run.
    """
    start = time.monotonic()
    cap = max_output if max_output is not None else output_cap(len(data))
    launcher = os.environ.get(LAUNCHER_ENV, "").strip()
    if launcher:
        run = run_via_launcher(launcher, data, cap=cap)
    else:
        run = run_container(data, cap=cap, image=image, timeout=timeout)
    seconds = time.monotonic() - start

    if run.status == "timeout":
        return BoxResult(ok=False, error="box timed out", seconds=seconds)
    if run.status != "done":
        return BoxResult(ok=False, error="box output too large", seconds=seconds)
    if run.rc in DOCKER_FAILURES:
        raise BoxUnavailable(f"docker run failed ({run.rc}): is Docker running and `defendet-box` built?")
    if run.rc != 0:
        return BoxResult(ok=False, error=f"box exited {run.rc}", seconds=seconds)
    try:
        if not run.digest:
            raise ValueError("no box image digest")
        head, _, body = run.raw.partition(b"\n")
        meta = json.loads(head)
        created = [str(n)[:100] for n in meta.get("tmp_files_created", [])][:20]
        claimed_equal = meta.get("output_equal")
        equal = claimed_equal if isinstance(claimed_equal, bool) else None
        out_dir = out_dir.resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        output = out_dir / "model.safetensors"
        output.write_bytes(body)
        manifest = _measure(source_name[:200], hashlib.sha256(data).hexdigest(), output, meta["manifest"],
                            run.digest)
    except Exception:  # noqa: BLE001 - unreadable output means not rebuilt, never a crash
        return BoxResult(ok=False, error="box output unreadable", seconds=seconds)
    if manifest is None:
        return BoxResult(ok=False, error="box output does not match its manifest", tmp_files_created=created,
                         seconds=seconds)
    return BoxResult(ok=True, manifest=manifest, output=output, tmp_files_created=created,
                     output_equal=equal, seconds=seconds)
