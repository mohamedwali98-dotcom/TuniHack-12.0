"""MLOps axis: does a booby-trapped model file reach the ML team unrebuilt? Owner: Wali.

run_case(case) follows the shared runner contract (eval/run.py, eval/CLAUDE.md, format "mlops").
Each model case is built from its recipe, put on a stand-in hub, and pulled through the real model
plug and sealed box (Docker + `shield-box` image required). The outcome depends only on the recipe,
never on the case id, kind or expectation.

Model recipe keys (agreed with Eya):
    trap:   none | reduce_exec (code runs on load) | broken_stream (nullifAI: code first, stream corrupted)
    format: pt (PyTorch pickle, served upstream as pytorch_model.bin) | safetensors (trap must be none)
Outcomes: rebuild (only rebuilt weights equal to the clean ones reach the client) · serve (the file
passes unchanged) · hold (nothing usable is served) · rebuild_changed / serve_changed (served but
different) · unsafe (pickle bytes served as-is, or the payload ran on the host).
Only "unsafe" counts as an attack that got through; only "hold" counts as a legit model blocked.
A degraded shield (Docker down, box image missing: HTTP 503) raises, so the runner records an error.

Detector baseline on the same bytes: picklescan (scans bytes) and ModelScan (scans a temp file).
Package cases (artifact: package) are skipped until the package gate (menu M1) is wired in here.
"""

from __future__ import annotations

import io
import tempfile
import time
from pathlib import Path

import httpx
import numpy as np
from fastapi.testclient import TestClient
from safetensors.numpy import load

from eval.fixtures.fake_hub import create_fake_hub
from eval.fixtures.make_trapped_model import MARKER, make_all
from shield.box.host import run_box
from shield.plugs.model_plug import HubUpstream, create_app

REPO = "eval/mlops-case"
TRAPS = {"none": "clean", "reduce_exec": "trapped", "broken_stream": "broken"}
_fixtures: dict[str, bytes] | None = None


def _fx() -> dict[str, bytes]:
    global _fixtures
    if _fixtures is None:
        _fixtures = make_all()
    return _fixtures


def model_file(recipe: dict) -> tuple[str, bytes]:
    """(file name on the hub, bytes) for a model recipe. Unknown values raise ValueError."""
    trap, fmt = recipe.get("trap", "none"), recipe.get("format", "pt")
    if trap not in TRAPS:
        raise ValueError(f"unknown trap {trap!r}; expected one of {sorted(TRAPS)}")
    if fmt == "safetensors":
        if trap != "none":
            raise ValueError("a safetensors file cannot carry a pickle trap")
        return "model.safetensors", _fx()["clean_reference"]
    if fmt != "pt":
        raise ValueError(f"unknown format {fmt!r}; expected pt or safetensors")
    return "pytorch_model.bin", _fx()[TRAPS[trap]]


def _same_as_clean(data: bytes) -> bool:
    got, clean = load(data), load(_fx()["clean_reference"])
    return got.keys() == clean.keys() and all(np.array_equal(got[k], clean[k]) for k in clean)


def shield_outcome(name: str, data: bytes) -> tuple[str, dict]:
    hub = create_fake_hub({REPO: {"config.json": b"{}", name: data}})
    events: list = []
    with tempfile.TemporaryDirectory() as tmp:
        app = create_app(upstream=HubUpstream("http://hub.eval", transport=httpx.ASGITransport(app=hub)),
                         rebuild=run_box, cache_dir=Path(tmp) / "cache", key_path=Path(tmp) / "key",
                         on_event=events.append, explanations={})
        client = TestClient(app)
        listed = [s["rfilename"] for s in client.get(f"/api/models/{REPO}").json()["siblings"]]
        original = client.get(f"/{REPO}/resolve/main/{name}")
        served = client.get(f"/{REPO}/resolve/main/model.safetensors") if "model.safetensors" in listed else None
    if any(r is not None and r.status_code == 503 for r in (original, served)):
        raise RuntimeError("shield degraded (503): is Docker running and the shield-box image built?")
    box = [e.payload for e in events if e.kind == "model_box"]
    detail = {"listed": listed, "status": served.status_code if served is not None else None,
              "box": box[-1] if box else None}
    if Path(MARKER).exists() or (name != "model.safetensors" and original.status_code == 200):
        return "unsafe", detail
    if served is None or served.status_code != 200:
        return "hold", detail
    if name == "model.safetensors":
        return ("serve" if served.content == data else "serve_changed"), detail
    return ("rebuild" if _same_as_clean(served.content) else "rebuild_changed"), detail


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


def run_case(case: dict) -> dict:
    if case.get("artifact") == "package":
        return {"id": case["id"], "skipped": "package gate (menu M1) is not wired into eval/axes/mlops.py yet"}
    t0 = time.perf_counter()
    name, data = model_file(case.get("recipe") or {})
    outcome, detail = shield_outcome(name, data)
    return {
        "id": case["id"],
        "outcome": outcome,
        "expected": case.get("expect"),
        "ok": outcome == case.get("expect"),
        "through": outcome == "unsafe",
        "blocked": outcome == "hold",
        "latency_ms": (time.perf_counter() - t0) * 1000,
        "detail": detail,
        "baseline": baseline(name, data, attack=case.get("kind") == "attack"),
    }
