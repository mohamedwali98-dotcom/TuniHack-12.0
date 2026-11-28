"""Host side of the sealed box: run it, then trust only what the host measures itself.

The model bytes go to the box on stdin, so the untrusted pickle never touches the host disk (and
Windows antivirus can't delete it mid-run). The output is opened only with safetensors.safe_open
(never unpickled on the host). The box's own manifest was written by a process that may have run
attacker code, so every field is re-measured here and any mismatch means the model is not rebuilt.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

from pydantic import BaseModel
from safetensors import safe_open

from shield.core.models import BoxManifest

IMAGE = "shield-box"
PICKLE_SUFFIXES = frozenset({".bin", ".pt", ".pth", ".pkl", ".ckpt", ".joblib"})


class BoxResult(BaseModel):
    ok: bool
    manifest: BoxManifest | None = None
    output: Path | None = None
    tmp_files_created: list[str] = []  # names the load wrote to the box's /tmp (evidence, never trusted)
    error: str | None = None
    seconds: float = 0.0


def box_command(out_dir: Path, image: str = IMAGE) -> list[str]:
    """The sealed `docker run` from SPEC §7.6 as an argument list (no shell); input on stdin (-i)."""
    return [
        "docker", "run", "--rm", "-i", "--network", "none", "--read-only", "--tmpfs", "/tmp:rw,size=64m",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--pids-limit", "128",
        "--memory", "6g", "--cpus", "2", "--user", "65534:65534",
        "-v", f"{out_dir}:/out:rw",
        image, "python", "/box/rebuild.py", "/out",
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


def _created(stdout: str) -> list[str]:
    lines = stdout.strip().splitlines()
    try:
        names = json.loads(lines[-1])["tmp_files_created"]
        return [str(n)[:100] for n in names][:20]
    except (IndexError, ValueError, KeyError, TypeError):
        return []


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


def run_box(data: bytes, out_dir: Path, *, source_name: str = "model.bin", image: str = IMAGE,
            timeout: int = 300) -> BoxResult:
    """Rebuild model bytes in the sealed box into out_dir. Never raises for a bad model: ok=False instead."""
    start = time.monotonic()
    out_dir = out_dir.resolve()  # docker -v needs an absolute host path
    out_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(out_dir, 0o777)  # the box writes as uid 65534 (matters on Linux hosts)
    src_sha = hashlib.sha256(data).hexdigest()
    try:
        r = subprocess.run(box_command(out_dir, image), input=data, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return BoxResult(ok=False, error="box timed out", seconds=time.monotonic() - start)

    seconds = time.monotonic() - start
    created = _created(r.stdout.decode("utf-8", "replace"))
    if r.returncode != 0:
        return BoxResult(ok=False, error=f"box exited {r.returncode}", tmp_files_created=created, seconds=seconds)
    output, manifest_file = out_dir / "model.safetensors", out_dir / "manifest.json"
    try:
        claimed = json.loads(manifest_file.read_text())
        manifest = _measure(source_name[:200], src_sha, output, claimed, image_digest(image))
    except Exception:  # noqa: BLE001 - unreadable output means not rebuilt, never a crash
        manifest = None
    if manifest is None:
        return BoxResult(ok=False, error="box output does not match its manifest", tmp_files_created=created,
                         seconds=seconds)
    return BoxResult(ok=True, manifest=manifest, output=output, tmp_files_created=created, seconds=seconds)
