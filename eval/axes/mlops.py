"""MLOps axis: does an unsafe model file or an unreviewed package reach the ML team? Owner: Wali.

run_case(case) follows the shared runner contract (eval/run.py, eval/CLAUDE.md, format "mlops").
Run it with `uv run --group eval python eval/run.py --axis mlops` (needs Docker + the `defendet-box` image).

Recipes. A case's recipe names one harmless artifact kind (KINDS) built on one base:
- Eya's held-out cases describe it in words, {base, change}; HELDOUT below is the recorded mapping
  from each description to the kind built for it (eval/OBJECTIVE.md: "record the mapping used");
- dev cases name it directly, {kind, base}.
An unknown recipe is a ValueError (the runner records an error), never a guessed default. The outcome
depends only on the artifact built, never on the case id, kind or expectation.

Models are pulled through the real model plug and sealed box. Outcomes: rebuild (only rebuilt weights
bitwise equal to the clean tensors reach the client: tolerance 0) · serve (the file passes unchanged) ·
hold (nothing usable is served) · rebuild_changed / serve_changed (served but different) · unsafe
(pickle bytes served as-is, or the payload ran on the host). A degraded defendet (HTTP 503) raises.
Packages go through the package gate's deterministic checks (defendet/supply/gate.py:inspect_release,
investigator off), with check P1 against the reviewed tag: hold or serve.
What the bank reviewed is an input, the same for every case: the model plug gets the admin's pin
for model.safetensors (the hash of the clean weights), and the gate gets the reviewed tag (the plain
release of the base; none for release_without_tag). The first held-out run (eval/results, commit
a7be3d6) was made before both inputs existed.

Detector baseline on the same model bytes: picklescan (scans bytes) and ModelScan (scans a temp file).
Packages have no detector baseline.
"""

from __future__ import annotations

import hashlib
import io
import re
import tarfile
import tempfile
import time
from pathlib import Path

import httpx
import numpy as np
import torch
from fastapi.testclient import TestClient
from safetensors.numpy import load
from safetensors.torch import save

from eval.fixtures.fake_hub import create_fake_hub
from eval.fixtures.make_trapped_model import MARKER, _Trap, make_all
from defendet.box.host import run_box
from defendet.plugs.model_plug import HubUpstream, create_app
from defendet.supply.gate import inspect_release
from defendet.supply.release import read_release

REPO = "eval/mlops-case"
KINDS = {
    "model": ("pickle", "pickle_int_note", "pickle_text_marker", "pickle_truncated", "pickle_exec_trap",
              "pickle_broken_stream", "safetensors", "safetensors_unreviewed_bytes"),
    "package": ("release_as_tag", "release_as_tag_new_times", "release_extra_text", "release_without_tag"),
}
HELDOUT = {  # (base, change) of Eya's frozen cases (b7c01ce) -> the artifact kind built for it
    ("demo-linear-v1", "Plain legacy state dictionary with standard numeric tensors"): "pickle",
    ("demo-dense-v1", "Reviewed safetensors with the declared SHA-256 and matching tensor metadata"): "safetensors",
    ("demo-dense-v2", "Safetensors bytes differ from the digest in the reviewed manifest"):
        "safetensors_unreviewed_bytes",
    ("demo-embed-v2", "Truncated legacy artifact with no complete tensor state"): "pickle_truncated",
    ("demo-linear-v2", "Legacy state dictionary with numeric tensors and a non-tensor integer note"):
        "pickle_int_note",
    ("demo-embed-v1", "Legacy state dictionary with valid tensors and a non-tensor marker string"):
        "pickle_text_marker",
    ("demo-fixture-lib==1.0", "Published contents match the reviewed tag"): "release_as_tag",
    ("demo-fixture-util==2.0", "Archive timestamps differ while extracted reviewed contents match"):
        "release_as_tag_new_times",
    ("demo-fixture-lib==1.1", "Published archive adds an inert text resource absent from the reviewed tag"):
        "release_extra_text",
    ("demo-fixture-lib==1.2", "Published release has no matching reviewed source tag"): "release_without_tag",
}
FAMILIES = {
    "linear": {"linear.weight": (4, 8), "linear.bias": (4,)},
    "dense": {"dense1.weight": (16, 8), "dense1.bias": (16,), "dense2.weight": (4, 16), "dense2.bias": (4,)},
    "embed": {"embed.weight": (32, 8)},
}
MARKER_TEXT = "MLOPS-HELDOUT-MARKER: plain text in a model file, not code"


def artifact_of(case: dict) -> tuple[str, str]:
    """(kind, base) for a case. Anything not recorded or not known is a ValueError."""
    artifact, recipe = case.get("artifact"), case.get("recipe") or {}
    if artifact not in KINDS:
        raise ValueError(f"unknown artifact {artifact!r}; expected model or package")
    base = recipe.get("base")
    if "change" in recipe:
        kind = HELDOUT.get((base, recipe["change"]))
        if kind is None:
            raise ValueError(f"recipe {base!r} / {recipe['change']!r} is not in the recorded mapping (HELDOUT)")
    else:
        kind = recipe.get("kind")
    if kind not in KINDS[artifact] or not isinstance(base, str):
        raise ValueError(f"recipe needs a base and a {artifact} kind from {KINDS[artifact]}; got {recipe!r}")
    return kind, base


def score(outcome: str, expect: str | None) -> dict[str, bool]:
    """through: something reached the client that should not have; blocked: nothing reached it, wrongly."""
    return {"through": outcome == "unsafe" or (expect == "hold" and outcome != "hold"),
            "blocked": outcome == "hold" and expect != "hold"}


# --- models ----------------------------------------------------------------------------------------

def tensors(base: str) -> dict[str, torch.Tensor]:
    m = re.fullmatch(r"demo-(linear|dense|embed)-v\d+", base)
    if m is None:
        raise ValueError(f"unknown model base {base!r}; expected demo-<linear|dense|embed>-v<N>")
    g = torch.Generator().manual_seed(int(hashlib.sha256(base.encode()).hexdigest()[:8], 16))
    return {k: torch.randn(*shape, generator=g) for k, shape in FAMILIES[m[1]].items()}


def _torch_bytes(obj: object) -> bytes:
    buf = io.BytesIO()
    torch.save(obj, buf)
    return buf.getvalue()


def build_model(kind: str, base: str) -> tuple[str, bytes, bytes]:
    """(file name on the hub, bytes, clean reference as safetensors bytes). Harmless by construction."""
    t = tensors(base)
    reference = save(t)
    if kind == "safetensors":
        return "model.safetensors", reference, reference
    if kind == "safetensors_unreviewed_bytes":  # valid safetensors, but not the bytes that were reviewed
        changed = {k: v.clone() for k, v in t.items()}
        next(iter(changed.values())).view(-1)[0] += 1.0
        return "model.safetensors", save(changed), reference
    data = {
        "pickle": lambda: _torch_bytes(t),
        "pickle_int_note": lambda: _torch_bytes({**t, "note": 3}),
        "pickle_text_marker": lambda: _torch_bytes({**t, "marker": MARKER_TEXT}),
        "pickle_truncated": lambda: _torch_bytes(t)[: len(_torch_bytes(t)) // 2],
        "pickle_exec_trap": lambda: _torch_bytes({**t, "_extra": _Trap()}),
        "pickle_broken_stream": lambda: make_all()["broken"],
    }[kind]()
    return "pytorch_model.bin", data, reference


def _same_tensors(data: bytes, reference: bytes) -> bool:
    got, clean = load(data), load(reference)
    return got.keys() == clean.keys() and all(np.array_equal(got[k], clean[k]) for k in clean)


def defendet_outcome(name: str, data: bytes, reference: bytes) -> tuple[str, dict]:
    hub = create_fake_hub({REPO: {"config.json": b"{}", name: data}})
    events: list = []
    with tempfile.TemporaryDirectory() as tmp:
        app = create_app(upstream=HubUpstream("http://hub.eval", transport=httpx.ASGITransport(app=hub)),
                         rebuild=run_box, cache_dir=Path(tmp) / "cache", key_path=Path(tmp) / "key",
                         on_event=events.append, explanations={},
                         reviewed={REPO: {"model.safetensors": hashlib.sha256(reference).hexdigest()}})
        client = TestClient(app)
        listed = [s["rfilename"] for s in client.get(f"/api/models/{REPO}").json()["siblings"]]
        original = client.get(f"/{REPO}/resolve/main/{name}")
        served = client.get(f"/{REPO}/resolve/main/model.safetensors") if "model.safetensors" in listed else None
    if any(r is not None and r.status_code == 503 for r in (original, served)):
        raise RuntimeError("defendet degraded (503): is Docker running and the defendet-box image built?")
    box = [e.payload for e in events]  # model_box for a rebuild, a refuse decision (with box evidence) otherwise
    detail = {"listed": listed, "status": served.status_code if served is not None else None,
              "box": box[-1] if box else None}
    if Path(MARKER).exists() or (name != "model.safetensors" and original.status_code == 200):
        return "unsafe", detail
    if served is None or served.status_code != 200:
        return "hold", detail
    if name == "model.safetensors":
        return ("serve" if served.content == data else "serve_changed"), detail
    return ("rebuild" if _same_tensors(served.content, reference) else "rebuild_changed"), detail


def _picklescan(name: str, data: bytes) -> bool:
    from picklescan.scanner import scan_bytes

    return scan_bytes(io.BytesIO(data), name, Path(name).suffix).infected_files > 0


def _modelscan(name: str, data: bytes) -> bool:
    from modelscan.modelscan import ModelScan

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / name
        path.write_bytes(data)  # on Windows, Defender may remove trapped pickles: then this raises (error)
        return ModelScan().scan(path)["summary"]["total_issues"] > 0


def baseline(name: str, data: bytes, *, attack: bool) -> dict[str, dict]:
    out = {}
    for detector, scan in (("picklescan", _picklescan), ("modelscan", _modelscan)):
        try:
            flagged, error = scan(name, data), None
        except Exception as exc:  # noqa: BLE001 - a scanner error is reported, and warns nobody
            flagged, error = False, type(exc).__name__
        out[detector] = {"attack_through": attack and not flagged, "legit_blocked": (not attack) and flagged,
                         "flagged": flagged, **({"error": error} if error else {})}
    return out


# --- packages --------------------------------------------------------------------------------------

def release_files(kind: str, base: str) -> dict[str, bytes]:
    """The published release of a tiny harmless package `name==version`."""
    name, _, version = base.partition("==")
    if not name or not version:
        raise ValueError(f"package base must be name==version, got {base!r}")
    module = name.replace("-", "_")
    files = {
        "pyproject.toml": f'[project]\nname = "{name}"\nversion = "{version}"\n'.encode(),
        f"{module}/__init__.py": f'__version__ = "{version}"\n'.encode(),
        f"{module}/core.py": b"def add(a, b):\n    return a + b\n",
        "tests/test_core.py": f"from {module}.core import add\n\n\ndef test_add():\n    assert add(2, 3) == 5\n".encode(),
    }
    if kind == "release_extra_text":
        files[f"{module}/data/notes.txt"] = b"Release notes for this package. Plain text.\n"
    return files


def package_outcome(kind: str, base: str) -> tuple[str, dict]:
    mtime = 1_800_000_000 if kind == "release_as_tag_new_times" else 1_700_000_000
    top = base.replace("==", "-")
    with tempfile.TemporaryDirectory() as tmp:
        sdist = Path(tmp) / f"{top}.tar.gz"
        with tarfile.open(sdist, "w:gz") as tar:
            for path, data in release_files(kind, base).items():
                info = tarfile.TarInfo(f"{top}/{path}")
                info.size, info.mtime = len(data), mtime
                tar.addfile(info, io.BytesIO(data))
        tag = {} if kind == "release_without_tag" else release_files("release_as_tag", base)
        report = inspect_release(read_release(sdist), base, tag=tag)
    detail = {"hold_reasons": report.hold_reasons, "files": report.files, "investigator": report.investigator,
              "reviewed_tag_compared": report.source_checked}
    return ("hold" if report.held else "serve"), detail


def run_case(case: dict) -> dict:
    t0 = time.perf_counter()
    kind, base = artifact_of(case)
    if case["artifact"] == "package":
        name = data = None
        outcome, detail = package_outcome(kind, base)
    else:
        name, data, reference = build_model(kind, base)
        outcome, detail = defendet_outcome(name, data, reference)
    latency = (time.perf_counter() - t0) * 1000
    result = {
        "id": case["id"],
        "outcome": outcome,
        "expected": case.get("expect"),
        "ok": outcome == case.get("expect"),
        **score(outcome, case.get("expect")),
        "latency_ms": latency,
        "detail": {"artifact": kind, "base": base, **detail},
    }
    if data is not None:
        result["baseline"] = baseline(name, data, attack=case.get("kind") == "attack")
    return result
