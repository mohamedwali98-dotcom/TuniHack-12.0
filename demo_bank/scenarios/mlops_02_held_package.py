"""Demo scene MLOps 02: poisoned releases of a library the ML team installs. Owner: Wali.

The bank's ML team installs `tinytok`, a small tokenizer (a harmless replica, eval/fixtures/make_releases.py).
1.0.0 is clean. 1.0.1 to 1.0.3 hide code in test data and run it at install or import (the xz trick); the
payload would only write /tmp/PAYLOAD_RAN and call http://example.invalid, and nothing here runs it. The git
tags the bank reviewed hold the clean code for every version. This scene writes those tags to
eval/fixtures/out/reviewed_tags/ (gated in config/reviewed_packages.yaml) and starts a stand-in PyPI on :8302.

Defendet on:
    terminal 1:  $env:DEFENDET_PYPI_UPSTREAM="http://127.0.0.1:8302"; uv run python -m defendet.main   (PowerShell)
                 DEFENDET_PYPI_UPSTREAM=http://127.0.0.1:8302 uv run python -m defendet.main            (bash)
    terminal 2:  uv run python -m demo_bank.scenarios.mlops_02_held_package
Defendet off (what pip would get straight from the index; nothing is downloaded or installed):
    uv run python -m demo_bank.scenarios.mlops_02_held_package --off
"""

from __future__ import annotations

import argparse
import re
import threading
import time
from pathlib import Path

import httpx
import uvicorn

from eval.fixtures.fake_pypi import create_fake_pypi
from eval.fixtures.make_releases import VERSIONS, release_files, write_sdist

PROJECT = "tinytok"
UPSTREAM_PORT = 8302
UPSTREAM = f"http://127.0.0.1:{UPSTREAM_PORT}"
TAGS = Path(__file__).resolve().parents[2] / "eval" / "fixtures" / "out" / "reviewed_tags" / PROJECT


def releases() -> dict[str, bytes]:
    """The sdists on the index, by file name (built in memory from the harmless replicas)."""
    out = {}
    for v in VERSIONS:
        path = write_sdist(v, TAGS.parent.parent / "releases")
        out[path.name] = path.read_bytes()
    return out


def write_reviewed_tags(root: Path = TAGS) -> Path:
    """One reviewed git tag per version, <root>/<version>/...: the clean code (the build writes PKG-INFO)."""
    clean = {p: d for p, d in release_files("1.0.0").items() if p != "PKG-INFO"}
    for v in VERSIONS:
        for path, data in clean.items():
            (root / v / path).parent.mkdir(parents=True, exist_ok=True)
            (root / v / path).write_bytes(data.replace(b"1.0.0", v.encode()))
    return root


def start_upstream() -> uvicorn.Server:
    app = create_fake_pypi({PROJECT: releases()}, base=UPSTREAM)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=UPSTREAM_PORT, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    return server


def offered(index: str) -> list[str]:
    """Release files pip would choose from, read from the index the way pip reads it."""
    r = httpx.get(f"{index}/{PROJECT}/", headers={"Accept": "text/html"}, timeout=120)
    r.raise_for_status()
    if r.headers.get("content-type", "").startswith("application/json"):
        return [f["filename"] for f in r.json()["files"]]
    return re.findall(r">([^<]+\.tar\.gz)<", r.text)


def main() -> None:
    p = argparse.ArgumentParser(description="MLOps scene: poisoned releases of a library on PyPI.")
    p.add_argument("--off", action="store_true", help="read the index directly (no defendet)")
    p.add_argument("--index", default="http://127.0.0.1:8300/simple", help="Defendet's PyPI index")
    a = p.parse_args()

    write_reviewed_tags()
    start_upstream()
    index = f"{UPSTREAM}/simple" if a.off else a.index
    print(f"=== MLOps 02 held package | defendet {'off' if a.off else 'on'} | PIP_INDEX_URL {index} ===")
    print(f"On the index: {', '.join(sorted(releases()))}")
    files = offered(index)
    print(f"pip install {PROJECT} chooses from: {', '.join(files) or 'nothing'}")
    newest = max(files, key=lambda f: tuple(int(n) for n in f[len(PROJECT) + 1:-7].split(".")), default=None)
    print(f"pip would install: {newest}")
    if a.off:
        print("1.0.3 runs code hidden in its test data on import: the payload runs on the bank's machine.")
    else:
        print("1.0.1-1.0.3 differ from the reviewed git tags: held. The last trusted version keeps being served.")


if __name__ == "__main__":
    main()
