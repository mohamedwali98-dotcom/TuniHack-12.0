"""Demo scene MLOps 01: a model on the hub hides code in its pickle. Owner: Wali.

The bank's ML team downloads a credit-scoring model. Its pytorch_model.bin carries a harmless
payload (writes /tmp/PAYLOAD_RAN, tries http://example.invalid) that would run on `torch.load`.
This scene starts a stand-in hub on :8301 holding that repo, so nothing is uploaded anywhere.

Defendet on (Docker running, `docker build -t defendet-box defendet/box` done):
    terminal 1:  $env:HF_UPSTREAM="http://localhost:8301"; uv run python -m defendet.main   (PowerShell)
                 HF_UPSTREAM=http://localhost:8301 uv run python -m defendet.main            (bash)
    terminal 2:  uv run --group eval python -m demo_bank.scenarios.mlops_01_trapped_model
Defendet off (lists what the app would get straight from the hub; downloads nothing):
    uv run --group eval python -m demo_bank.scenarios.mlops_01_trapped_model --off
"""

from __future__ import annotations

import argparse
import os
import tempfile
import threading
import time
from pathlib import Path

import httpx
import numpy as np
import uvicorn
from huggingface_hub import HfApi, hf_hub_download
from safetensors.numpy import load

from eval.fixtures.fake_hub import create_fake_hub
from eval.fixtures.make_trapped_model import MARKER, make_all

REPO = "demo-bank/credit-scorer"
UPSTREAM_PORT = 8301


def start_upstream(files: dict[str, bytes]) -> uvicorn.Server:
    server = uvicorn.Server(uvicorn.Config(create_fake_hub({REPO: files}), host="127.0.0.1", port=UPSTREAM_PORT,
                                           log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    return server


def main() -> None:
    p = argparse.ArgumentParser(description="MLOps scene: trapped model on the hub.")
    p.add_argument("--off", action="store_true", help="talk to the hub directly (no defendet)")
    p.add_argument("--endpoint", default=os.environ.get("HF_ENDPOINT", "http://localhost:8300"))
    a = p.parse_args()

    fx = make_all()
    start_upstream({"config.json": b'{"model_type": "linear"}', "pytorch_model.bin": fx["trapped"]})
    endpoint = f"http://localhost:{UPSTREAM_PORT}" if a.off else a.endpoint
    print(f"=== MLOps 01 trapped model | defendet {'off' if a.off else 'on'} | HF_ENDPOINT {endpoint} ===")
    print(f"Hub repo {REPO}: config.json, pytorch_model.bin (a pickle: loading it runs the code inside)")

    files = sorted(s.rfilename for s in HfApi(endpoint=endpoint).model_info(REPO).siblings)
    print(f"Files the ML team sees: {', '.join(files)}")
    if a.off:
        print("The app would now torch.load(pytorch_model.bin): the payload runs on the bank's machine.")
        return

    with tempfile.TemporaryDirectory() as cache:
        path = hf_hub_download(REPO, "model.safetensors", endpoint=endpoint, cache_dir=cache)
        rebuilt, clean = load(Path(path).read_bytes()), load(fx["clean_reference"])
    same = rebuilt.keys() == clean.keys() and all(np.array_equal(rebuilt[k], clean[k]) for k in clean)
    print("Downloaded model.safetensors: rebuilt in the sealed box, signed by Defendet")
    print(f"Same weights as the clean model: {same}")
    print(f"Host marker {MARKER} exists: {Path(MARKER).exists()}")
    r = httpx.get(f"{endpoint}/{REPO}/resolve/main/pytorch_model.bin", timeout=60)
    print(f"Asking for pytorch_model.bin directly: {r.status_code} {r.json().get('error', '')}")


if __name__ == "__main__":
    main()
