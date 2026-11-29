"""uv run python -m defendet.supply RELEASE [--tag TAG] [--no-llm] [--model M] [--max-files N] [--json OUT]

RELEASE is an sdist (.tar.gz), a wheel (.whl) or a folder; TAG the reviewed source tag (a folder or an
archive of it, e.g. `git archive`), which turns on check P1. Exit code 0 = admitted, 1 = held.
Static only: the release is read in memory, never installed, imported or run.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from defendet.config import load_settings
from defendet.helpers.client import HelperClient
from defendet.supply.gate import MAX_INVESTIGATED, GateReport, add_investigator, inspect_release
from defendet.supply.release import read_release

DEFAULT_MODEL = "qwen3:4b-instruct-2507-q4_K_M"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m defendet.supply", description="Package gate: test and data files.")
    ap.add_argument("release", type=Path)
    ap.add_argument("--tag", type=Path, help="reviewed source tag (folder or archive): check P1, source match")
    ap.add_argument("--no-llm", action="store_true", help="checks only, no release investigator")
    ap.add_argument("--model", default=DEFAULT_MODEL, help=f"investigator model on HELPER_LLM_URL (default {DEFAULT_MODEL})")
    ap.add_argument("--max-files", type=int, default=MAX_INVESTIGATED)
    ap.add_argument("--json", type=Path, help="write the full report (findings, cards, notes) as JSON")
    args = ap.parse_args(argv)

    files = read_release(args.release)
    report = inspect_release(files, args.release.name, tag=read_release(args.tag) if args.tag else None)
    if not args.no_llm:
        settings = load_settings().model_copy(update={"helper_model": args.model})
        report = asyncio.run(add_investigator(report, files, client=HelperClient(settings),
                                              max_files=args.max_files, model=args.model))
    print(format_report(report))
    if args.json:
        args.json.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    return 1 if report.held else 0


def format_report(r: GateReport) -> str:
    verdict = f"HELD ({', '.join(r.hold_reasons)})" if r.held else "ADMITTED"
    lines = [f"{r.release}: {verdict}  [{r.files} files, {len(r.cards)} test/data files read]"]
    for f in sorted(r.findings, key=lambda f: (not f.hold, f.file, f.line or 0)):
        where = f"{f.file}:{f.line}" if f.line else f.file
        lines.append(f"  {'hold' if f.hold else 'note'}  {f.id:<20} {where}\n        {f.message}")
    if r.investigator != "off":
        lines.append(f"  release investigator ({r.model}): {r.investigator}, {len(r.notes)} files read")
        for n in r.notes:
            if n.caution == "review":
                lines.append(f"    {n.file}: adds caution ({n.latency_ms} ms)\n        {n.explanation[:400]}")
                lines += [f"        cites {c.file}:{c.line}  \"{c.quote[:100]}\"" for c in n.citations]
            elif n.unverified_caution:
                lines.append(f"    {n.file}: caution dropped, no quote from this file could be checked ({n.latency_ms} ms)")
    if r.held:
        lines.append("  The last trusted version keeps being served; only the bank's admin can release this hold.")
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())
