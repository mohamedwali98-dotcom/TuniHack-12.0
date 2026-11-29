"""Runs INSIDE the sealed box only (image defendet-box). Never import or run this on the host.

    python /box/rebuild.py        model bytes on stdin -> one JSON line + safetensors bytes on stdout

Loads the pickle (any payload runs here: no network, no secrets, no host mount, throwaway /tmp),
keeps only the tensors of the state dict, and writes them back as safetensors. Anything the payload
prints goes to /dev/null so it can't forge the frame on its own; the host re-measures everything.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import sys
from datetime import datetime, timezone

import torch
from safetensors.torch import load, save


def _tensors_only(obj: object) -> dict[str, torch.Tensor]:
    if isinstance(obj, dict) and isinstance(obj.get("state_dict"), dict):
        obj = obj["state_dict"]
    if not isinstance(obj, dict):
        return {}
    return {
        k: v.detach().as_subclass(torch.Tensor).clone().contiguous()
        for k, v in obj.items()
        if isinstance(k, str) and isinstance(v, torch.Tensor)
    }


def main() -> int:
    channel = os.fdopen(os.dup(1), "wb")  # our stdout to the host
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)  # everyone else's stdout, payload included
    data = sys.stdin.buffer.read()
    before = set(os.listdir("/tmp"))
    obj = torch.load(io.BytesIO(data), map_location="cpu", weights_only=False)  # sealed: a payload runs here
    created = sorted(set(os.listdir("/tmp")) - before)

    tensors = _tensors_only(obj)
    if not tensors:
        print("no tensors found", file=sys.stderr)
        return 2
    body = save(tensors)
    try:  # fidelity check: read our own bytes back and compare every tensor with the ones we kept
        back = load(body)
        output_equal = back.keys() == tensors.keys() and all(torch.equal(back[k], tensors[k]) for k in tensors)
    except Exception:  # noqa: BLE001 - a failed round trip is reported as false
        output_equal = False
    meta = {
        "output_equal": bool(output_equal),  # the box's own claim, never a security decision
        "tmp_files_created": created,  # evidence only: what the load wrote to /tmp
        "manifest": {
            "source_sha256": hashlib.sha256(data).hexdigest(),
            "output_sha256": hashlib.sha256(body).hexdigest(),
            "tensors": {k: list(v.shape) for k, v in tensors.items()},
            "created_at": datetime.now(timezone.utc).isoformat(),
        },
    }
    channel.write(json.dumps(meta).encode() + b"\n" + body)
    channel.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
