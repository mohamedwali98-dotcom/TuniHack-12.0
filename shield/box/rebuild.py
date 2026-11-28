"""Runs INSIDE the sealed box only (image shield-box). Never import or run this on the host.

    python /box/rebuild.py /out          (the model file's bytes arrive on stdin)

Loads the pickle (any payload runs here: no network, no secrets, throwaway /tmp), keeps only the
tensors of the state dict, writes /out/model.safetensors and /out/manifest.json (BoxManifest
fields minus signature). The host re-measures everything and trusts none of it.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import sys
from datetime import datetime, timezone

import torch
from safetensors.torch import save_file


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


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


def main(out_dir: str) -> int:
    data = sys.stdin.buffer.read()
    before = set(os.listdir("/tmp"))
    obj = torch.load(io.BytesIO(data), map_location="cpu", weights_only=False)  # sealed: a payload runs here
    created = sorted(set(os.listdir("/tmp")) - before)

    tensors = _tensors_only(obj)
    if not tensors:
        print("no tensors found", file=sys.stderr)
        return 2
    out = os.path.join(out_dir, "model.safetensors")
    save_file(tensors, out)
    manifest = {
        "source_file": "stdin",
        "source_sha256": _sha256(data),
        "output_sha256": _sha256(open(out, "rb").read()),
        "tensors": {k: list(v.shape) for k, v in tensors.items()},
        "box_image_digest": os.environ.get("SHIELD_BOX_IMAGE_DIGEST", "unknown"),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    with open(os.path.join(out_dir, "manifest.json"), "w") as f:
        json.dump(manifest, f)
    print(json.dumps({"tmp_files_created": created}))  # evidence only: what the load wrote to /tmp
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
