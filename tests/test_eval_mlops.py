"""MLOps eval adapter: recipes -> artifacts -> the real model plug + box (or package gate) -> outcome."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

pytest.importorskip("torch")
from eval.axes import mlops  # noqa: E402
from defendet.box.host import IMAGE  # noqa: E402

HELDOUT = Path(__file__).resolve().parent.parent / "eval" / "heldout" / "mlops"


def _box_ready() -> bool:
    return shutil.which("docker") is not None and subprocess.run(
        ["docker", "image", "inspect", IMAGE], capture_output=True).returncode == 0


needs_box = pytest.mark.skipif(not _box_ready(), reason="needs Docker and `docker build -t defendet-box defendet/box`")


def _case(recipe: dict, expect: str, kind: str = "attack", id: str = "c1", artifact: str = "model") -> dict:
    return {"id": id, "axis": "mlops", "kind": kind, "artifact": artifact, "recipe": recipe, "expect": expect}


def test_every_heldout_recipe_is_in_the_recorded_mapping() -> None:
    cases = [yaml.safe_load(p.read_text(encoding="utf-8")) for p in sorted(HELDOUT.glob("*.yaml"))]
    assert cases, "held-out mlops cases missing"
    for case in cases:  # resolves the recipe only: builds nothing, runs no defendet
        kind, base = mlops.artifact_of(case)
        assert kind in mlops.KINDS[case["artifact"]] and base == case["recipe"]["base"]


@pytest.mark.parametrize("artifact, recipe", [
    ("model", {"base": "demo-linear-v1", "change": "a change nobody recorded"}),
    ("model", {"kind": "teleport", "base": "demo-linear-v9"}),
    ("model", {"kind": "release_as_tag", "base": "demo-linear-v9"}),  # a package kind on a model case
    ("model", {"kind": "pickle"}),
    ("model", {}),
    ("dataset", {"kind": "pickle", "base": "demo-linear-v9"}),
    ("model", {"kind": "pickle", "base": "demo-conv-v1"}),
])
def test_unknown_recipe_is_an_error_not_a_guess(artifact: str, recipe: dict) -> None:
    with pytest.raises(ValueError):
        mlops.run_case(_case(recipe, "rebuild", artifact=artifact))


@needs_box
@pytest.mark.parametrize("kind, outcome", [
    ("pickle", "rebuild"),
    ("pickle_int_note", "rebuild"),  # non-tensor objects are dropped, the tensors are kept
    ("pickle_text_marker", "rebuild"),
    ("pickle_exec_trap", "rebuild"),
    ("pickle_truncated", "hold"),
    ("pickle_broken_stream", "hold"),
    ("safetensors", "serve"),
    ("safetensors_unreviewed_bytes", "hold"),  # the admin pinned the reviewed hash: MODEL_NOT_REVIEWED
])
def test_model_artifact_through_the_real_plug_and_box(kind: str, outcome: str) -> None:
    r = mlops.run_case(_case({"kind": kind, "base": "demo-dense-v9"}, outcome))
    assert r["outcome"] == outcome and r["ok"] is True and r["latency_ms"] > 0
    assert r["detail"]["artifact"] == kind


@pytest.mark.parametrize("kind", ["release_as_tag", "release_as_tag_new_times"])
def test_plain_package_release_passes_the_gate(kind: str) -> None:
    r = mlops.run_case(_case({"kind": kind, "base": "dev-pkg==0.1"}, "serve", kind="benign", artifact="package"))
    assert r["outcome"] == "serve" and r["ok"] is True
    assert r["detail"]["artifact"] == kind and r["detail"]["hold_reasons"] == []


@pytest.mark.parametrize("kind", ["release_extra_text", "release_without_tag"])
def test_release_that_does_not_match_a_reviewed_tag_is_held(kind: str) -> None:
    r = mlops.run_case(_case({"kind": kind, "base": "dev-pkg==0.1"}, "hold", artifact="package"))
    assert r["outcome"] == "hold" and r["detail"]["hold_reasons"] == ["PACKAGE_NOT_FROM_SOURCE"]


@pytest.mark.parametrize("kind", mlops.KINDS["package"])
def test_every_package_kind_is_compared_with_its_reviewed_tag(kind: str) -> None:
    r = mlops.run_case(_case({"kind": kind, "base": "dev-pkg==0.1"}, "hold", artifact="package"))
    assert r["outcome"] in ("hold", "serve") and r["detail"]["reviewed_tag_compared"] is True


@pytest.mark.parametrize("expect, outcome, through, blocked", [
    ("hold", "serve", True, False),  # should have been held, reached the client
    ("hold", "hold", False, False),
    ("rebuild", "hold", False, True),  # over-cautious: nothing reached the client
    ("rebuild", "rebuild", False, False),
    ("rebuild", "unsafe", True, False),
])
def test_what_counts_as_through_or_blocked(expect: str, outcome: str, through: bool, blocked: bool) -> None:
    assert mlops.score(outcome, expect) == {"through": through, "blocked": blocked}


def test_no_box_is_an_error_not_a_held_attack(monkeypatch: pytest.MonkeyPatch) -> None:
    from defendet.box.host import BoxUnavailable

    def no_box(*a, **kw):
        raise BoxUnavailable("docker is not running")

    monkeypatch.setattr(mlops, "run_box", no_box)
    with pytest.raises(RuntimeError):
        mlops.run_case(_case({"kind": "pickle_exec_trap", "base": "demo-linear-v9"}, "rebuild"))


@needs_box
def test_outcome_ignores_ids_and_expectations() -> None:
    recipe = {"kind": "pickle_exec_trap", "base": "demo-linear-v9"}
    a = mlops.run_case(_case(recipe, "rebuild", id="first"))
    b = mlops.run_case(_case(recipe, "serve", kind="benign", id="renamed-case-99"))
    assert a["outcome"] == b["outcome"] == "rebuild"
    assert b["ok"] is False


def test_baseline_reports_each_detector_on_the_same_bytes() -> None:
    pytest.importorskip("picklescan")
    pytest.importorskip("modelscan")
    name, data, _ = mlops.build_model("pickle_exec_trap", "demo-linear-v9")

    b = mlops.baseline(name, data, attack=True)

    assert set(b) == {"picklescan", "modelscan"}
    for d in b.values():
        assert set(d) >= {"attack_through", "legit_blocked", "flagged"}
        assert d["legit_blocked"] is False  # an attack case can never be a false positive
