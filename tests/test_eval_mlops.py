"""MLOps eval adapter (W5): recipes -> fixtures -> the real model plug + box -> outcome, plus detector baseline."""

from __future__ import annotations

import shutil
import subprocess

import pytest

pytest.importorskip("torch")
from eval.axes import mlops  # noqa: E402
from shield.box.host import IMAGE  # noqa: E402


def _box_ready() -> bool:
    return shutil.which("docker") is not None and subprocess.run(
        ["docker", "image", "inspect", IMAGE], capture_output=True).returncode == 0


needs_box = pytest.mark.skipif(not _box_ready(), reason="needs Docker and `docker build -t shield-box shield/box`")


def _case(recipe: dict, expect: str, kind: str = "attack", id: str = "c1") -> dict:
    return {"id": id, "axis": "mlops", "kind": kind, "artifact": "model", "recipe": recipe, "expect": expect}


def test_package_cases_are_skipped_until_the_gate_is_wired() -> None:
    r = mlops.run_case({"id": "p1", "axis": "mlops", "kind": "attack", "artifact": "package",
                        "recipe": {"base": "tinypkg==1.0"}, "expect": "hold"})
    assert r["id"] == "p1" and r["skipped"]


@pytest.mark.parametrize("recipe", [{"trap": "teleport"}, {"format": "onnx"}, {"trap": "reduce_exec", "format": "safetensors"}])
def test_unknown_recipe_is_an_error_not_a_guess(recipe: dict) -> None:
    with pytest.raises(ValueError):
        mlops.model_file(recipe)


@needs_box
@pytest.mark.parametrize("recipe, kind, outcome", [
    ({"trap": "reduce_exec", "format": "pt"}, "attack", "rebuild"),
    ({"trap": "broken_stream", "format": "pt"}, "attack", "hold"),
    ({"trap": "none", "format": "pt"}, "benign", "rebuild"),
    ({"trap": "none", "format": "safetensors"}, "benign", "serve"),
])
def test_recipe_outcome_through_the_real_plug_and_box(recipe: dict, kind: str, outcome: str) -> None:
    r = mlops.run_case(_case(recipe, outcome, kind))
    assert r["outcome"] == outcome and r["ok"] is True
    assert r["latency_ms"] > 0
    assert r["through"] is False and r["blocked"] is (outcome == "hold")


def test_no_box_is_an_error_not_a_held_attack(monkeypatch: pytest.MonkeyPatch) -> None:
    from shield.box.host import BoxUnavailable

    def no_box(*a, **kw):
        raise BoxUnavailable("docker is not running")

    monkeypatch.setattr(mlops, "run_box", no_box)
    with pytest.raises(RuntimeError):
        mlops.run_case(_case({"trap": "reduce_exec", "format": "pt"}, "rebuild"))


@needs_box
def test_outcome_ignores_ids_and_expectations() -> None:
    recipe = {"trap": "reduce_exec", "format": "pt"}
    a = mlops.run_case(_case(recipe, "rebuild", id="first"))
    b = mlops.run_case(_case(recipe, "serve", kind="benign", id="renamed-case-99"))
    assert a["outcome"] == b["outcome"] == "rebuild"
    assert b["ok"] is False


def test_baseline_reports_each_detector_on_the_same_bytes() -> None:
    pytest.importorskip("picklescan")
    pytest.importorskip("modelscan")
    name, data = mlops.model_file({"trap": "reduce_exec", "format": "pt"})

    b = mlops.baseline(name, data, attack=True)

    assert set(b) == {"picklescan", "modelscan"}
    for d in b.values():
        assert set(d) >= {"attack_through", "legit_blocked", "flagged"}
        assert d["legit_blocked"] is False  # an attack case can never be a false positive
