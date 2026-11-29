"""Clean baseline for the package gate (menu M3): how often does it hold a release that is fine? Owner: Wali.

For each library below: the latest sdist on PyPI (sha256 checked against PyPI's listing) and the GitHub
tag archive of the same version, compared by the gate's deterministic checks (P1 against the tag, P3; the
investigator is off). These are popular, current releases with no known compromise, so every hold is
counted as a false hold. Static only: archives are read in memory from a temporary folder, never
installed, built, imported or run, and never committed. Releases with no sdist, no matching tag or over
the size cap are skipped and listed. Monorepos (sdist built from a subfolder) are left out on purpose.

Run: uv run python -m eval.supply_baseline  ->  eval/results/supply_baseline.json + supply_baseline.md
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import ssl
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import httpx

from defendet.supply.gate import GateReport, inspect_release
from defendet.supply.release import ReleaseTooLarge, read_release

RESULTS = Path(__file__).parent / "results"
# PyPI name -> GitHub repository. Pure-Python AI and ML libraries whose sdist is built from the repo root.
PACKAGES = {
    "huggingface-hub": "huggingface/huggingface_hub", "transformers": "huggingface/transformers",
    "datasets": "huggingface/datasets", "accelerate": "huggingface/accelerate", "peft": "huggingface/peft",
    "trl": "huggingface/trl", "evaluate": "huggingface/evaluate", "diffusers": "huggingface/diffusers",
    "optimum": "huggingface/optimum", "timm": "huggingface/pytorch-image-models",
    "smolagents": "huggingface/smolagents", "sentence-transformers": "UKPLab/sentence-transformers",
    "einops": "arogozhnikov/einops", "torchmetrics": "Lightning-AI/torchmetrics",
    "pytorch-lightning": "Lightning-AI/pytorch-lightning", "openai": "openai/openai-python",
    "anthropic": "anthropics/anthropic-sdk-python", "cohere": "cohere-ai/cohere-python",
    "mistralai": "mistralai/client-python", "groq": "groq/groq-python", "ollama": "ollama/ollama-python",
    "google-genai": "googleapis/python-genai", "openai-agents": "openai/openai-agents-python",
    "mcp": "modelcontextprotocol/python-sdk", "instructor": "567-labs/instructor", "dspy": "stanfordnlp/dspy",
    "outlines": "dottxt-ai/outlines", "haystack-ai": "deepset-ai/haystack", "qdrant-client": "qdrant/qdrant-client",
    "weaviate-client": "weaviate/weaviate-python-client", "keras": "keras-team/keras", "flax": "google/flax",
    "optax": "google-deepmind/optax", "chex": "google-deepmind/chex", "nltk": "nltk/nltk",
    "optuna": "optuna/optuna", "gymnasium": "Farama-Foundation/Gymnasium", "networkx": "networkx/networkx",
    "onnxscript": "microsoft/onnxscript", "pydantic": "pydantic/pydantic",
}


def latest_sdist(pypi_json: dict) -> tuple[str, str, str, str] | None:
    """(version, filename, url, sha256) of the latest release's sdist, or None when it has none."""
    version = pypi_json["info"]["version"]
    for f in pypi_json.get("urls", []):
        if f.get("packagetype") == "sdist":
            return version, f["filename"], f["url"], f["digests"]["sha256"]
    return None


def tag_candidates(version: str) -> list[str]:
    return [f"v{version}", version]


def inspect_pair(sdist: bytes, filename: str, tag_archive: bytes) -> GateReport:
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / filename).write_bytes(sdist)
        (Path(tmp) / "tag.tar.gz").write_bytes(tag_archive)
        files, tag = read_release(Path(tmp) / filename), read_release(Path(tmp) / "tag.tar.gz")
    return inspect_release(files, filename, tag=tag)


def _wilson_upper(k: int, n: int, z: float = 1.96) -> float:
    p = k / n
    centre = p + z * z / (2 * n)
    margin = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (centre + margin) / (1 + z * z / n)


def summary(rows: list[dict]) -> dict:
    """False-hold rate over checked releases with a 95% upper bound (rule of three when none is held)."""
    checked = [r for r in rows if "skipped" not in r]
    n, held = len(checked), sum(1 for r in checked if r["held"])
    upper = (3 / n if held == 0 else _wilson_upper(held, n)) if n else None
    return {"n": n, "held": held, "rate": held / n if n else None, "upper_95": upper,
            "skipped": len(rows) - n}


def _check(client: httpx.Client, name: str, repo: str) -> dict:
    row: dict = {"package": name, "repo": repo}
    picked = latest_sdist(client.get(f"https://pypi.org/pypi/{name}/json").raise_for_status().json())
    if picked is None:
        return {**row, "skipped": "no sdist on PyPI"}
    version, filename, url, sha = picked
    row["version"] = version
    sdist = client.get(url).raise_for_status().content
    if hashlib.sha256(sdist).hexdigest() != sha:
        return {**row, "skipped": "sdist bytes differ from PyPI's listed sha256"}
    for tag in tag_candidates(version):
        r = client.get(f"https://codeload.github.com/{repo}/tar.gz/refs/tags/{tag}")
        if r.status_code == 200:
            break
    else:
        return {**row, "skipped": f"no tag {' or '.join(tag_candidates(version))} on GitHub"}
    try:
        report = inspect_pair(sdist, filename, r.content)
    except ReleaseTooLarge:
        return {**row, "skipped": "over the gate's size cap"}
    except Exception as exc:  # noqa: BLE001 - a gate crash is a finding to report, not a reason to stop
        return {**row, "skipped": f"gate error ({type(exc).__name__})"}
    return {**row, "tag": tag, "files": report.files, "held": report.held, "hold_reasons": report.hold_reasons,
            "held_files": sorted({f.file for f in report.findings if f.hold})[:10]}


def run(packages: dict[str, str] = PACKAGES) -> list[dict]:
    rows = []
    # Verify TLS with the OS trust store (a local antivirus that scans downloads re-signs them with a root
    # that only the OS store has); every sdist is also checked against the sha256 PyPI lists.
    with httpx.Client(timeout=120.0, follow_redirects=True, headers={"User-Agent": "defendet-eval"},
                      verify=ssl.create_default_context()) as client:
        for name, repo in packages.items():
            try:
                rows.append(_check(client, name, repo))
            except httpx.HTTPError as exc:
                rows.append({"package": name, "repo": repo, "skipped": f"download failed ({type(exc).__name__})"})
            print(name, "->", rows[-1].get("skipped") or ("HELD " + ",".join(rows[-1]["hold_reasons"])
                                                         if rows[-1]["held"] else "admitted"), flush=True)
    return rows


def _markdown(result: dict) -> str:
    s = result["summary"]
    lines = [
        "# Package gate: clean baseline (menu M3)", "",
        f"Run {result['run_at']}. Generated by `eval/supply_baseline.py`; do not edit by hand.", "",
        result["note"], "",
        f"- Releases checked: **{s['n']}** (skipped: {s['skipped']})",
        f"- Held (false holds): **{s['held']} / {s['n']}**"
        + (f", rate {s['rate']:.2f}, 95% upper bound {s['upper_95']:.2f}" if s["n"] else ""), "",
        "| package | version | tag | files | result | files that differ from the tag (first 10) |",
        "|---|---|---|---|---|---|",
    ]
    for r in result["rows"]:
        if "skipped" in r:
            lines.append(f"| {r['package']} | {r.get('version', '')} | | | skipped: {r['skipped']} | |")
        else:
            verdict = "held: " + ", ".join(r["hold_reasons"]) if r["held"] else "admitted"
            lines.append(f"| {r['package']} | {r['version']} | {r['tag']} | {r['files']} | {verdict} | "
                         f"{', '.join(f'`{f}`' for f in r['held_files'])} |")
    return "\n".join(lines) + "\n"


NOTE = ("Latest sdist per library vs the GitHub tag of the same version; deterministic checks only "
        "(investigator off). Every hold here is a false hold: these releases have no known compromise.")


def main(results: Path = RESULTS) -> dict:
    rows = run()
    result = {"run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "note": NOTE,
              "summary": summary(rows), "rows": rows}
    results.mkdir(parents=True, exist_ok=True)
    (results / "supply_baseline.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    (results / "supply_baseline.md").write_text(_markdown(result), encoding="utf-8")
    return result


if __name__ == "__main__":
    argparse.ArgumentParser(description="Package gate clean baseline: false holds on real releases.").parse_args()
    print(_markdown(main()))
