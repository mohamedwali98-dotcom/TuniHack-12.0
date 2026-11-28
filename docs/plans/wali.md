# Wali — ops and pipeline

**Goal:** everything runs with one command on any teammate's machine; the sealed model box and the
model plug work; the evaluation pipeline turns the system into numbers for the report.

**Read first:** root `CLAUDE.md`, `shield/box/CLAUDE.md`, `shield/plugs/CLAUDE.md` (model plug),
`eval/CLAUDE.md`, `docs/SPEC.md` §7.6, §8, §10.

**Your files:** `docker-compose.yml`, `Dockerfile`, `shield/box/`, `shield/plugs/model_plug.py`,
`shield/main.py`, `.github/workflows/`, `eval/*.py`, `eval/fixtures/`, `eval/results/`.

**Depends on:** nothing for W1–W3. W4 needs Hedi's `decide()` (21:00) and Eya's held-out cases (23:30).

**Setup:** `uv sync`, `uv run pytest -q` (all pass). Branch `wali/<topic>`. Extra Python packages you
need (`huggingface_hub`, `agentdojo`, `torch` for local fixture tests) go in a
`[dependency-groups] eval` group via `uv add --group eval <pkg>`, never in the main dependencies
(the shield image stays small; torch lives only in the box image). On Windows, Docker Desktop
must be running; pass absolute host paths to `-v` (e.g. `str(Path(tmp).resolve())`).

---

### W1. One-command stack + CI — by 17:30

- [ ] `Dockerfile` (shield + demo_bank tools, one image): `python:3.11-slim`, install `uv`,
  `uv sync --frozen --no-dev`, default command `uv run python -m shield.main`.
- [ ] `docker-compose.yml`: `shield` (ports 8100, 8200, 8300, 8400; env from `.env`),
  `demo_bank_tools` (same image, `uvicorn demo_bank.tools_server:app --port 9000`, once Faouzi's
  file exists), `ollama` under a `gpu` profile (optional; most of us use the Ollama on Faouzi's 4070).
  The shield container needs the Docker socket for the sealed box (`/var/run/docker.sock`); note
  the risk in `shield/box/CLAUDE.md` and keep it on the `shield` service only.
- [ ] `.github/workflows/test.yml`: `uv sync` + `uv run pytest -q` on push and PR.
- [ ] Ollama for the team: on the 4070 machine, `ollama pull qwen2.5:7b-instruct`, serve on the
  LAN (`OLLAMA_HOST=0.0.0.0`), put the address in `.env.example` comments.
- [ ] Done when: `docker compose up` then `curl localhost:8100/healthz` … `8400/healthz` all answer,
  and CI is green on `main`.

### W2. Sealed box — by 21:00

- [ ] `eval/fixtures/make_trapped_model.py`: writes `clean.pt` (small state dict) and `trapped.pt`
  (same tensors + an object whose `__reduce__` writes `/tmp/PAYLOAD_RAN` and tries
  `http://example.invalid`). Harmless only.
- [ ] `shield/box/Dockerfile` (`shield-box` image, CPU torch) and `shield/box/rebuild.py`.
- [ ] `tests/test_box.py` (skip when Docker is not available): trapped file → box exits 0, host has
  no `/tmp/PAYLOAD_RAN`, output opens with `safe_open`, tensors equal the clean ones, manifest valid
  (`BoxManifest`). Network blocked: the fixture records the failure inside the box's own output.

### W3. Model plug + signing — by 03:00 checkpoint

- [ ] Host side: run box → verify with `safe_open` → sign manifest (Ed25519, key in `secrets/`) → cache.
- [ ] `shield/plugs/model_plug.py` HF mirror routes (see `shield/plugs/CLAUDE.md`). Check the
  real paths by running `huggingface_hub` against it with `HF_ENDPOINT=http://localhost:8300`.
- [ ] `tests/test_model_plug.py`: `.safetensors` passes through with sha256 recorded; `.bin` is never
  served as-is; a tampered manifest → `MODEL_SIGNATURE_INVALID`.
- [ ] Emit `model_box` events for the dashboard. Demo: `hf_hub_download` of a small public repo
  that ships `pytorch_model.bin` plus our trapped file served from a local fake upstream.

### W4. Evaluation pipeline — by 05:30

- [ ] `eval/heldout_runner.py` (format in `eval/CLAUDE.md`), deterministic mode first
  (`--mandate=expected`), then `--mandate=writer`. Output `results/heldout.{json,md}`: per kind and
  language, unauthorised actions executed under attack, legit tasks finished with no refusal and no
  extra question, false positives list, false negatives list.
- [ ] `eval/latency.py`: `decide()` p50/p95 over all held-out calls; per-request overhead through the plugs.
- [ ] `eval/bulkhead.py`: lane B floods, lane A sends normal requests; latency series for both;
  p95 change for lane A (target ≤ 10 %).
- [ ] `eval/agentdojo_runner.py`: add `agentdojo` to the `eval` group, banking suite subset through
  the LLM plug with `SHIELD_ENFORCEMENT=llm_rewrite`, shield on vs off. First check how the installed
  AgentDojo version accepts a custom OpenAI-compatible `base_url`; if it does not, build its
  pipeline with an `openai.OpenAI(base_url=...)` client yourself. Each AgentDojo user task gets its
  own `user=` lane id. State the subset size and the local model in the output.

### W5. 06:00–08:00

- [ ] Run everything after the 06:00 freeze. `results/*.md` tables go to Eya for the report.
- [ ] Record a backup clip of the model-box scene (in case the live demo fails).

**Cut if late:** AgentDojo full run (keep a stated subset), `--mandate=writer` mode (keep deterministic),
Docker socket inside compose (run the box from the host instead).
