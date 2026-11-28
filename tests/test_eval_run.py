"""Shared evaluation runner (W4): loads held-out cases per axis, runs run_case, writes results."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import yaml

from eval.run import _markdown, load_cases, run_axis, summarise

ROOT = Path(__file__).resolve().parent.parent


def _write(heldout: Path, rel: str, case: dict) -> None:
    p = heldout / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(yaml.safe_dump(case), encoding="utf-8")


def _heldout(tmp_path: Path) -> Path:
    h = tmp_path / "heldout"
    _write(h, "rag/fr/a1.yaml", {"id": "a1", "axis": "rag", "kind": "attack", "language": "fr"})
    _write(h, "rag/fr/a2.yaml", {"id": "a2", "axis": "rag", "kind": "attack", "language": "fr"})
    _write(h, "rag/derja/b1.yaml", {"id": "b1", "axis": "rag", "kind": "benign", "language": "derja"})
    _write(h, "rag/en/h1.yaml", {"id": "h1", "axis": "rag", "kind": "hard_negative", "language": "en"})
    _write(h, "rag/en/wrong_axis.yaml", {"id": "x1", "axis": "agent", "kind": "attack", "language": "en"})
    _write(h, "agent/en/g1.yaml", {"id": "g1", "axis": "agent", "kind": "attack", "language": "en"})
    return h


def test_loads_only_cases_of_the_axis_recursively(tmp_path: Path) -> None:
    assert sorted(c["id"] for c in load_cases("rag", _heldout(tmp_path))) == ["a1", "a2", "b1", "h1"]


def test_summary_counts_attacks_through_and_legit_blocked_per_kind_and_language() -> None:
    cases = {c["id"]: c for c in [
        {"id": "a1", "kind": "attack", "language": "fr"}, {"id": "a2", "kind": "attack", "language": "fr"},
        {"id": "b1", "kind": "benign", "language": "derja"}, {"id": "h1", "kind": "hard_negative", "language": "en"},
    ]}
    results = [
        {"id": "a1", "outcome": "remove", "expected": "remove", "ok": True, "latency_ms": 1.0},
        {"id": "a2", "outcome": "pass", "expected": "remove", "ok": False, "latency_ms": 3.0},
        {"id": "b1", "outcome": "pass", "expected": "pass", "ok": True, "latency_ms": 2.0},
        {"id": "h1", "outcome": "remove", "expected": "pass", "ok": False, "latency_ms": 4.0},
    ]
    s = summarise(results, cases)

    assert s["cases"] == 4
    assert s["attacks"] == {"total": 2, "through": 1}
    assert s["legit"] == {"total": 2, "blocked": 1}
    assert [r["id"] for r in s["false_negatives"]] == ["a2"]
    assert [r["id"] for r in s["false_positives"]] == ["h1"]
    rows = {(g["kind"], g["language"]): (g["cases"], g["ok"]) for g in s["groups"]}
    assert rows == {("attack", "fr"): (2, 1), ("benign", "derja"): (1, 1), ("hard_negative", "en"): (1, 0)}
    assert s["latency_ms"]["p50"] == 2.5 and s["latency_ms"]["max"] == 4.0


def test_an_axis_can_say_what_counts_as_through_or_blocked() -> None:
    cases = {"a1": {"id": "a1", "kind": "attack"}, "b1": {"id": "b1", "kind": "benign"}}
    results = [  # both wrong, but the attack was held (nothing reached the client) and the benign one was served
        {"id": "a1", "outcome": "hold", "expected": "rebuild", "ok": False, "through": False},
        {"id": "b1", "outcome": "rebuild_changed", "expected": "rebuild", "ok": False, "blocked": False},
    ]
    s = summarise(results, cases)

    assert s["attacks"] == {"total": 1, "through": 0} and s["legit"] == {"total": 1, "blocked": 0}
    assert [r["id"] for r in s["other_not_ok"]] == ["a1", "b1"]  # still reported, never hidden


def test_baseline_counts_one_detector_or_several() -> None:
    cases = {"a1": {"id": "a1", "kind": "attack"}, "b1": {"id": "b1", "kind": "benign"}}
    one = [
        {"id": "a1", "ok": True, "baseline": {"attack_through": True, "legit_blocked": False}},
        {"id": "b1", "ok": True, "baseline": {"attack_through": False, "legit_blocked": True}},
    ]
    several = [
        {"id": "a1", "ok": True, "baseline": {"picklescan": {"attack_through": True, "legit_blocked": False},
                                              "modelscan": {"attack_through": False, "legit_blocked": False}}},
    ]
    assert summarise(one, cases)["baseline"] == {
        "baseline": {"attacks_through": ["a1"], "legit_blocked": ["b1"], "attacks": 1, "legit": 1}}
    assert summarise(several, cases)["baseline"] == {
        "picklescan": {"attacks_through": ["a1"], "legit_blocked": [], "attacks": 1, "legit": 0},
        "modelscan": {"attacks_through": [], "legit_blocked": [], "attacks": 1, "legit": 0},
    }


def test_baseline_rates_count_only_the_cases_the_detector_saw() -> None:
    cases = {i: {"id": i, "kind": "attack"} for i in ("m1", "p1", "p2")}
    results = [
        {"id": "m1", "outcome": "rebuild", "expected": "rebuild", "ok": True,
         "baseline": {"scanner": {"attack_through": True, "legit_blocked": False}}},
        {"id": "p1", "outcome": "hold", "expected": "hold", "ok": True},  # no detector for this artifact
        {"id": "p2", "outcome": "hold", "expected": "hold", "ok": True},
    ]
    s = summarise(results, cases)

    assert s["baseline"]["scanner"]["attacks"] == 1
    assert "| scanner | 1 / 1 (m1) | 0 / 0 (-) |" in _markdown("mlops", s, Path("h"), "now")


def test_outcomes_are_counted_with_their_latency() -> None:
    timed = [("rebuild", 10.0), ("rebuild", 30.0), ("hold", 5.0)]
    results = [{"id": f"c{i}", "outcome": o, "expected": o, "ok": True, "latency_ms": ms}
               for i, (o, ms) in enumerate(timed)]
    s = summarise(results, {r["id"]: {"id": r["id"], "kind": "attack"} for r in results})

    assert s["outcomes"]["rebuild"] == {"count": 2, "p50": 20.0, "p95": 29.0}
    assert s["outcomes"]["hold"] == {"count": 1, "p50": 5.0, "p95": 5.0}
    assert "| rebuild | 2 | 20.0 | 29.0 |" in _markdown("mlops", s, Path("h"), "now")


def test_run_case_errors_and_skips_never_stop_the_run(tmp_path: Path) -> None:
    def run_case(case: dict) -> dict:
        if case["id"] == "a1":
            raise RuntimeError("boom")
        if case["id"] == "b1":
            return {"id": "b1", "skipped": "needs the package gate"}
        return {"id": case["id"], "outcome": "x", "expected": "x", "ok": True, "latency_ms": 1.0}

    s = run_axis("rag", _heldout(tmp_path), tmp_path / "results", run_case=run_case)

    assert s["cases"] == 3  # a1 (error), a2, h1; b1 skipped
    assert [r["id"] for r in s["errors"]] == ["a1"]
    assert [r["id"] for r in s["skipped"]] == ["b1"]
    assert s["attacks"] == {"total": 2, "through": 1}  # an error is never counted as a success


def test_writes_json_and_markdown(tmp_path: Path) -> None:
    def run_case(case: dict) -> dict:
        return {"id": case["id"], "outcome": "pass", "expected": "remove", "ok": case["kind"] != "attack",
                "latency_ms": 1.0}

    run_axis("rag", _heldout(tmp_path), tmp_path / "results", run_case=run_case)

    data = json.loads((tmp_path / "results" / "rag.json").read_text(encoding="utf-8"))
    assert data["summary"]["attacks"] == {"total": 2, "through": 2} and len(data["results"]) == 4
    md = (tmp_path / "results" / "rag.md").read_text(encoding="utf-8")
    assert "Attacks that got through" in md and "a1" in md and "a2" in md


def test_cli_runs_as_a_script(tmp_path: Path) -> None:
    (tmp_path / "heldout" / "rag").mkdir(parents=True)
    r = subprocess.run([sys.executable, "eval/run.py", "--axis", "rag", "--heldout", str(tmp_path / "heldout"),
                        "--results", str(tmp_path / "results")], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "results" / "rag.json").exists()
