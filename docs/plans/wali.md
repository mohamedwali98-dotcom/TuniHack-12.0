# Wali — Axis 3: MLOps, plus shared ops

**Goal:** a bank's ML team can pull models and Python AI libraries through one address, and nothing
that turns data into code, or that differs from its reviewed source, reaches their systems. Plus the
shared ops: one-command stack, CI, and one evaluation runner every axis plugs into.

This axis is big. The plan keeps it bounded: a core you can finish, and a menu you choose from.
Nobody expects the whole menu.

**Read first:** root `CLAUDE.md`, `docs/PRODUCT.md`, `defendet/box/CLAUDE.md`, `defendet/supply/CLAUDE.md`,
`defendet/plugs/CLAUDE.md` (model plug), `eval/CLAUDE.md`, `docs/SPEC.md` §7.6, §8, §10,
`docs/xz-guard/README.md` (the XZ-Guard research, round 1).

**Your files:** `docker-compose.yml`, `Dockerfile*`, `.github/workflows/`, `defendet/main.py`,
`defendet/box/`, `defendet/supply/`, `defendet/plugs/model_plug.py`, `defendet/helpers/investigator.py`,
`eval/*.py`, `eval/axes/mlops.py`, `eval/fixtures/`, `eval/results/`, `demo_bank/scenarios/mlops_*`.

**Setup:** `uv sync`, `uv run pytest -q`. Branch `wali/<topic>`. Extra packages (`huggingface_hub`,
`torch` for local fixture tests, `picklescan`, `modelscan`, `agentdojo`) go in `[dependency-groups] eval`
via `uv add --group eval <pkg>`, never in the main dependencies. On Windows, Docker Desktop must be
running; pass absolute host paths to `-v`.

---

## Core

### W1. One-command stack + CI — target 22:00

- [ ] `Dockerfile`: `python:3.11-slim`, install `uv`, `uv sync --frozen --no-dev`, command `uv run python -m defendet.main`.
- [ ] `docker-compose.yml`: `defendet` (8100, 8200, 8300, 8400; env from `.env`), `demo_bank_tools`
  (same image, `uvicorn demo_bank.tools_server:app --port 9000` once Hedi's file exists), `ollama`
  under a `gpu` profile. Docker socket on `defendet` only (see `defendet/box/CLAUDE.md`).
- [ ] `.github/workflows/test.yml`: `uv sync` + `uv run pytest -q` on push and PR.
- [ ] Team Ollama on the GPU machine (`OLLAMA_HOST=0.0.0.0`); post the address in `PROGRESS.md`.

### W2. Sealed box — target 01:00

- [ ] `eval/fixtures/make_trapped_model.py`: `clean.pt`, `trapped.pt` (marker `/tmp/PAYLOAD_RAN` +
  a call to `http://example.invalid`), and a nullifAI-style **broken** pickle (payload first, stream
  corrupted after it). Harmless only.
- [ ] `defendet/box/Dockerfile` + `rebuild.py` per `defendet/box/CLAUDE.md`.
- [ ] `tests/test_box.py` (skip without Docker): box exits 0 on the trapped file, host has no marker,
  output opens with `safe_open`, tensors equal the clean ones, manifest valid.

### W3. Model plug + signing — target 03:00

- [ ] Run box → `safe_open` check → Ed25519-sign the manifest (key in `secrets/`) → cache → serve.
- [ ] HF mirror routes (`defendet/plugs/CLAUDE.md`); check real paths with `huggingface_hub` and
  `HF_ENDPOINT=http://localhost:8300`. `.bin` never served as-is; tampered manifest → `MODEL_SIGNATURE_INVALID`.
- [ ] `scenarios/mlops_01_trapped_model.py` + `model_box` events for the dashboard.

### W4. Shared evaluation runner — target 03:00

- [ ] `eval/run.py --axis rag|agent|mlops`: loads `eval/heldout/**/*.yaml` with that `axis`, calls
  `eval/axes/<axis>.py:run_case(case) -> dict` (each owner writes their own), writes
  `eval/results/<axis>.json` and `.md` (per kind and language: attacks through, legit blocked,
  false positives list, false negatives list).
- [ ] `eval/latency.py` (`decide()` p50/p95, plug overhead) and `eval/bulkhead.py` (one lane floods,
  p95 change for the quiet lane) if time allows; Faouzi and Hedi can take them over.

### W5. MLOps evidence — target 05:30

- [ ] `eval/axes/mlops.py`: Eya's `axis: mlops` recipes → fixtures → expected outcome.
- [ ] Detector baseline: picklescan and ModelScan on the same fixtures vs the box (the broken pickle
  is the nullifAI case). Table + one explained false negative.

## Menu (pick 1–2; tell the team in `PROGRESS.md`)

- **M1 Package gate** (`defendet/supply/CLAUDE.md`): PyPI simple index on the model plug
  (`PIP_INDEX_URL=http://localhost:8300/simple`); a new release of a Python AI library is held when
  its files differ from the git tag or it adds install/load hooks; the last trusted version keeps
  being served. Static only. Demo with a harmless Ultralytics-style replica.
- **M2 Release investigator (AI part):** an LLM explains a held release from the evidence; every
  file:line it cites is checked by code; it can add caution, never release a hold.
- **M3 Clean baseline:** run the package gate on 30–50 real releases of AI libraries, report the
  false-hold rate with its bound (0 holds in n → ≤ 3/n at 95%).
- **M4 xz origin story:** static check of the xz 5.6.0 tarball against its git tag (files only in the
  tarball). Hashes and a fetch script only; never build it, never commit it.
- **M5 Bulkhead and latency** runners if Faouzi or Hedi have not taken them.

## Research for this axis

xz CVE-2024-3094 (research.swtch.com/xz-script), Ultralytics PyPI compromise (blog.pypi.org,
Dec 2024), nullifAI (verified, `docs/PRODUCT.md`), JFrog 2024 malicious models, CVE-2025-32434,
Foreman (arXiv 2601.08995). Tools: picklescan, ModelScan, Magika, malcontent, safetensors.
Debate resource tables: `docs/xz-guard/01-round1-openings.md` (debater-checked only).

**Cut if late:** the whole menu; Docker socket inside compose (run the box from the host); latency and
bulkhead runners (hand them over).

## 06:00–09:30

Run every axis evaluation after the freeze · record a backup clip of the MLOps scene · README and
report together · submit by 09:30.
