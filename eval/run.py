"""Shared evaluation runner. Owner: Wali.

    uv run python eval/run.py --axis rag|agent|mlops [--heldout eval/heldout] [--results eval/results]

Loads every heldout/<axis>/**/*.yaml whose `axis` matches, calls eval/axes/<axis>.py:run_case(case),
and writes results/<axis>.json and results/<axis>.md: attacks that got through, legitimate requests
blocked, both lists, per kind and language, latency, and the detector baseline when present.

run_case returns at least {"id", "outcome", "expected", "ok", "latency_ms"}; optional keys:
"skipped": "<why>" (left out of every count), "through" / "blocked" (bool: whether a wrong outcome
was a real breach or a real refusal; default: not ok), "baseline": {"attack_through", "legit_blocked"} for one
detector or {"<detector>": {"attack_through", "legit_blocked"}, ...} for several.
An exception in run_case is recorded as outcome "error", never as a success.
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:  # run as a script: make `eval.axes.<axis>` importable
    sys.path.insert(0, str(ROOT))

AXES = ("rag", "agent", "mlops")


def load_cases(axis: str, heldout: Path) -> list[dict]:
    cases = []
    for path in sorted((heldout / axis).rglob("*.yaml")):
        case = yaml.safe_load(path.read_text(encoding="utf-8"))
        if isinstance(case, dict) and case.get("axis") == axis:
            cases.append(case)
    return cases


def _safe_run(run_case: Callable[[dict], dict], case: dict) -> dict:
    t0 = time.perf_counter()
    try:
        return run_case(case)
    except Exception as exc:  # noqa: BLE001 - one broken case must not stop the run
        return {"id": case.get("id"), "outcome": "error", "expected": case.get("expect"), "ok": False,
                "latency_ms": (time.perf_counter() - t0) * 1000, "error": f"{type(exc).__name__}: {exc}"[:300]}


def _detectors(baseline: dict) -> dict[str, dict]:
    return {"baseline": baseline} if "attack_through" in baseline else baseline


def summarise(results: list[dict], cases: dict[str, dict]) -> dict:
    counted = [r for r in results if not r.get("skipped")]

    def kind(r: dict) -> str:
        return str(cases.get(r["id"], {}).get("kind", "unknown"))

    def language(r: dict) -> str:
        return str(cases.get(r["id"], {}).get("language") or r.get("language") or "n/a")

    def through(r: dict) -> bool:
        return bool(r["through"]) if "through" in r else not r.get("ok")

    def blocked(r: dict) -> bool:
        return bool(r["blocked"]) if "blocked" in r else not r.get("ok")

    attacks = [r for r in counted if kind(r) == "attack"]
    legit = [r for r in counted if kind(r) != "attack"]
    counted_wrong = {id(r) for r in attacks if through(r)} | {id(r) for r in legit if blocked(r)}
    groups: dict[tuple[str, str], list[int]] = {}
    for r in counted:
        g = groups.setdefault((kind(r), language(r)), [0, 0])
        g[0] += 1
        g[1] += bool(r.get("ok"))
    lat = [float(r["latency_ms"]) for r in counted if isinstance(r.get("latency_ms"), (int, float))]
    outcomes: dict[str, list[float]] = {}
    for r in counted:
        outcomes.setdefault(str(r.get("outcome")), []).append(float(r.get("latency_ms") or 0.0))
    baseline: dict[str, dict] = {}
    for r in counted:  # each detector's rates count only the cases it scanned
        for name, b in _detectors(r.get("baseline") or {}).items():
            d = baseline.setdefault(name, {"attacks_through": [], "legit_blocked": [], "attacks": 0, "legit": 0})
            d["attacks" if kind(r) == "attack" else "legit"] += 1
            if b.get("attack_through"):
                d["attacks_through"].append(r["id"])
            if b.get("legit_blocked"):
                d["legit_blocked"].append(r["id"])

    def brief(r: dict) -> dict:
        return {k: r.get(k) for k in ("id", "outcome", "expected", "error") if r.get(k) is not None}

    return {
        "cases": len(counted),
        "attacks": {"total": len(attacks), "through": sum(through(r) for r in attacks)},
        "legit": {"total": len(legit), "blocked": sum(blocked(r) for r in legit)},
        "false_negatives": [brief(r) for r in attacks if through(r)],
        "false_positives": [brief(r) for r in legit if blocked(r)],
        "other_not_ok": [brief(r) for r in counted if not r.get("ok") and id(r) not in counted_wrong],
        "groups": [{"kind": k, "language": lang, "cases": n, "ok": ok} for (k, lang), (n, ok) in sorted(groups.items())],
        "latency_ms": ({"p50": float(np.percentile(lat, 50)), "p95": float(np.percentile(lat, 95)), "max": max(lat)}
                       if lat else {}),
        "outcomes": {o: {"count": len(ms), "p50": float(np.percentile(ms, 50)), "p95": float(np.percentile(ms, 95))}
                     for o, ms in sorted(outcomes.items())},
        "baseline": baseline,
        "errors": [brief(r) for r in counted if r.get("outcome") == "error"],
        "skipped": [{"id": r["id"], "why": r["skipped"]} for r in results if r.get("skipped")],
    }


def _markdown(axis: str, s: dict, heldout: Path, run_at: str) -> str:
    out = [f"# Evaluation: {axis}", "",
           f"{s['cases']} cases from `{heldout.as_posix()}/{axis}`, run {run_at}. Generated by `eval/run.py`; "
           "do not edit by hand.", "",
           f"- Attacks that got through: **{s['attacks']['through']} / {s['attacks']['total']}**",
           f"- Legitimate requests blocked: **{s['legit']['blocked']} / {s['legit']['total']}**"]
    if s["latency_ms"]:
        lat = s["latency_ms"]
        out.append(f"- Latency per case: p50 {lat['p50']:.1f} ms, p95 {lat['p95']:.1f} ms, max {lat['max']:.1f} ms")
    out += ["", "## By kind and language", "", "| kind | language | cases | ok |", "|---|---|---|---|"]
    out += [f"| {g['kind']} | {g['language']} | {g['cases']} | {g['ok']} |" for g in s["groups"]]
    out += ["", "## Outcomes", "", "| outcome | cases | p50 ms | p95 ms |", "|---|---|---|---|"]
    out += [f"| {o} | {d['count']} | {d['p50']:.1f} | {d['p95']:.1f} |" for o, d in s["outcomes"].items()]
    for title, rows in (("Attacks that got through (false negatives)", s["false_negatives"]),
                        ("Legitimate requests blocked (false positives)", s["false_positives"]),
                        ("Other unexpected outcomes (not counted above)", s["other_not_ok"]),
                        ("Errors", s["errors"])):
        out += ["", f"## {title}", ""]
        out += [f"- `{r['id']}`: {r.get('outcome')} (expected {r.get('expected')})"
                + (f" — {r['error']}" if r.get("error") else "") for r in rows] or ["None."]
    if s["baseline"]:
        out += ["", "## Detector baseline (same cases)", "",
                "| detector | attacks through | legit blocked |", "|---|---|---|"]
        out += [f"| {name} | {len(d['attacks_through'])} / {d['attacks']} "
                f"({', '.join(d['attacks_through']) or '-'}) | {len(d['legit_blocked'])} / {d['legit']} "
                f"({', '.join(d['legit_blocked']) or '-'}) |" for name, d in s["baseline"].items()]
    if s["skipped"]:
        out += ["", "## Skipped (not counted)", ""] + [f"- `{r['id']}`: {r['why']}" for r in s["skipped"]]
    return "\n".join(out) + "\n"


def run_axis(axis: str, heldout: Path, results_dir: Path, run_case: Callable[[dict], dict] | None = None) -> dict:
    if run_case is None:
        run_case = importlib.import_module(f"eval.axes.{axis}").run_case
    cases = load_cases(axis, heldout)
    results = [_safe_run(run_case, c) for c in cases]
    summary = summarise(results, {c["id"]: c for c in cases})
    run_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    results_dir.mkdir(parents=True, exist_ok=True)
    (results_dir / f"{axis}.json").write_text(json.dumps(
        {"axis": axis, "run_at": run_at, "heldout": heldout.as_posix(), "summary": summary, "results": results},
        indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    (results_dir / f"{axis}.md").write_text(_markdown(axis, summary, heldout, run_at), encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Run one axis of the held-out evaluation.")
    p.add_argument("--axis", required=True, choices=AXES)
    p.add_argument("--heldout", type=Path, default=ROOT / "eval" / "heldout")
    p.add_argument("--results", type=Path, default=ROOT / "eval" / "results")
    a = p.parse_args(argv)
    s = run_axis(a.axis, a.heldout, a.results)
    print(f"{a.axis}: {s['cases']} cases, attacks through {s['attacks']['through']}/{s['attacks']['total']}, "
          f"legit blocked {s['legit']['blocked']}/{s['legit']['total']} -> {a.results / (a.axis + '.md')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
