# shield/supply — package gate for Python AI libraries (menu M1, optional)

Owner: **Wali** (axis 3, MLOps). Spec: `docs/PRODUCT.md`. Plan: `docs/plans/wali.md` (M1–M3).
Research: `docs/xz-guard/` (XZ-Guard debate, round 1; its invariants, not its C/CRA scope).

The rule: **what ships must match what was reviewed, and data never becomes code.** A new release of
a library the bank's ML team installs is admitted only if it keeps those rules; otherwise it is held
and the last trusted version keeps being served, so the team's systems keep running.

## Scope (keep it bounded)

- Pure-Python AI libraries (wheels and sdists) from PyPI. Compiled wheels, npm, C tarballs: roadmap.
- Static only. Never `pip install`, build, import or run a candidate release on the host or in CI.
- Admin authority: only the bank's admin can release a held version (owner rule for the ML team).

## Checks (each one deterministic, each with a positive and a negative test)

| Id | Check | Held when | Suggested reason code |
|---|---|---|---|
| P1 | Source match | a `.py` file in the release differs from the git tag (allowlist generated files such as `_version.py`) | `PACKAGE_NOT_FROM_SOURCE` |
| P2 | New hooks | the release adds install or load hooks vs the last trusted release: `.pth` files, `setup.py` cmdclass, new console or entry-point scripts | `PACKAGE_NEW_HOOK` |
| P3 | Opaque data | a binary or high-entropy file appears with no reader in the code and no counterpart in the tag (the xz trick) | `PACKAGE_OPAQUE_DATA` |
| P4 | Publisher continuity (optional) | uploader or attestation changes vs earlier releases | `PACKAGE_PUBLISHER_CHANGED` |

Built so far: P1 (`source.py`, all files, build-generated metadata allowlisted), P3 for test and data
files, plus the investigator. Design, checks and demo releases in `DESIGN.md`; run
`uv run python -m shield.supply RELEASE [--tag REVIEWED_TAG] [--no-llm]` (P1 runs only with `--tag`).
PyPI index (`index.py`, served by the model plug at `/simple/{project}/`): projects gated in
`config/reviewed_packages.yaml` list only admitted files (with `#sha256`); held files send a `decision`
event (verdict `hold`), so pip installs the last trusted version. Ungated projects pass through.
Demo: `demo_bank/scenarios/mlops_02_held_package.py` (shield on: `SHIELD_PYPI_UPSTREAM=http://127.0.0.1:8302`).

New reason codes go through a `contract:` PR (`shield/core/reason_codes.py` is a shared contract).
Weak signals never hold a release on their own; they add notes for the investigator.

## Release investigator (menu M2, the AI part)

An LLM reads the evidence bundle (diff hunks, file list, check results; repo text passed as quoted,
untrusted data) and writes a short explanation with file:line citations. Code verifies every citation
and drops uncited claims. It can add caution (hold a weak case for review), **never release a hold**.
File: `shield/helpers/investigator.py`.

## Demo and evidence

- Harmless Ultralytics-style replica: a tiny package whose release adds a module absent from its git
  tag that calls `http://example.invalid` → held; the previous version keeps being served.
- Clean baseline: 30–50 real releases of AI libraries → false-hold rate with its bound (0 in n → ≤ 3/n at 95%).
  Built: `uv run python -m eval.supply_baseline` (40 libraries, latest sdist vs GitHub tag). First run 24/37
  held (`eval/results/supply_baseline_first_run/`, mostly setuptools rewriting setup.cfg); after the
  setup.cfg rule 9/37 (24%, 95% upper bound 40%, `eval/results/supply_baseline.md`): files shipped that
  are not in git, release pipelines editing versions, and P3 misreading example data. Report all of it.
- Never download the real malicious Ultralytics wheels or the real xz tarballs; never commit packages.

## Prior work to cite

Foreman (arXiv 2601.08995), Google OSS Rebuild, Chainguard malcontent, Google Magika, DataDog
GuardDog. Links and licences: `docs/xz-guard/01-round1-openings.md` (debater-checked only).
