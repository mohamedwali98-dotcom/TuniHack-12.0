# PROGRESS

Update your own line when you finish a task or hit a blocker. Newest decisions on top.

## Done

- 2026-11-28 20:30 — v2 approach (Faouzi + Claude): B2B finance, three axes (RAG and chatbots, agents,
  MLOps); `docs/PRODUCT.md` (problem, axes, detection policy, market, research links); context files
  and plans rewritten per axis; XZ-Guard research moved to `docs/xz-guard/`; spec book in `docs/`.
- 2026-11-28 15:00 — Foundation (Faouzi + Claude): `pyproject.toml`, all pydantic models, reason codes,
  config files and loaders, `action_hash`, `value_hash`, `lane_id_from_request`, `emit`, `render_explanation`,
  owner stubs with final signatures, four plugs answering `/healthz` from one process, context files.

## Now / next

| Person | Axis | Now | Menu picks (write yours) | Next checkpoint |
|---|---|---|---|---|
| Faouzi | RAG and chatbots + LLM ops + dashboard | On main: LLM plug (stamping, pasted-block rule, budgets, answer rule, memory rule), document rebuilder, LaneManager, helper client (`HELPER_API_KEY`), demo chatbot, dashboard, scenes `rag_01`, `rag_02`, RAG eval (`eval/results/rag.md`: 0/12 attacks through, detector 12/12) and bulkhead (`eval/results/bulkhead.md`). R3 confidentiality in review: another customer's values never reach an answer (`ANSWER_OTHER_CUSTOMER`, `SHIELD_CUSTOMER_DIRECTORY`) | R3, R5 rebuilder, R7 pasted-block rule, memory rule, O1 per-lane modes on the dashboard | Bank KB number in shield-on answers (needs `search_kb` trusted), video takes, README and report sections |
| Hedi | Agents + agent ops | Done on `agents/haris-port`: HARIS engine copied into `shield/agent/haris/` (runs on 3.11), adapter, agent ops (engine per lane, strictest check wins, held calls, mandate/twin as confirmation), `decide()` hands-off fix, tool plug :8200 (owner-key /confirm, /lanes/{id}/full-mode, per-lane lock, events), agent scenes, `eval/axes/agent.py`. Contract PRs #12 (merged), #16. Data fix PR #17 | Demo needs: Faouzi's agent prompt + customer_id fix; a model that follows the complaint order (gpt-oss-20b 1/2) | 03:00 agent scenes through the tool plug |
| Wali | MLOps + shared ops | Core W1–W5 done on `wali/mlops-core` (final review fixes in): Dockerfile + compose (`tools`, `gpu` profiles), CI workflow, sealed box (`shield-box`, model in on stdin, rebuilt weights out on stdout, no host mount), model plug (HF mirror, rebuild, Ed25519 signing), MLOps scene, `eval/run.py`, `eval/axes/mlops.py` with picklescan/ModelScan baseline. MLOps held-out mapping recorded (`HELDOUT` in `eval/axes/mlops.py`; Eya, please confirm); package cases run through the gate (deterministic checks). Reviewed-source gap closed on `wali/mlops-results` (needs `contract:` PR `wali/contract-reviewed-codes`: `MODEL_NOT_REVIEWED`, `PACKAGE_NOT_FROM_SOURCE`): model plug pins (`config/reviewed_models.yaml`), package check P1 against the reviewed tag (`--tag`). Held-out: first run 3/5 attacks through (`eval/results/mlops_first_run/`), after the fix 0/5 through, 0/5 legit blocked (`eval/results/mlops.md`); dev trap cases 0/2 through, ModelScan misses the nullifAI file (`eval/results/mlops_dev_cases/`). Not done: `eval/latency.py`, team Ollama address. Prototype on `wali/supply-test-files`: package gate reads test/data files (decodes compressed and base64 layers), holds when data hides code or test data is read outside tests; release investigator (local Qwen3 4B) can only add caution, quotes verified (`shield/supply/DESIGN.md`) | M1 (check P3 for test/data files) + M2 investigator. Needs a `contract:` PR for `PACKAGE_OPAQUE_DATA`, `PACKAGE_HELD_FOR_REVIEW` | 03:00 MLOps scene on the dashboard |
| Eya | Blind test set, then agent tasks with Hedi | E1 data ready; E3 set frozen at `b7c01ce74055b7b43ea0f3195610341a28adc6f1` | | E4 evaluation targets and E5 agent handoff |

## Blockers / known issues

- Official report template and submission link not received yet.
- Product name and tagline not chosen (codename `shield`; working tagline in `docs/PRODUCT.md`).
- New reason codes needed (RAG answer rule, package gate): open `contract:` PRs.

## Decisions

- v2: product = protection for AI systems in finance; detection only as baseline and early warning
  (jury-approved 28 Nov). Each owner chooses the depth of their axis (core + menu in their plan).
- README and report are written by everyone together after the build.
- All plugs run in one process and share one `LaneManager` (`shield/state.py`).
- `decide()` is pure; plugs call `LaneManager.record()` after it.
- `Stamp.value_hashes`, `Lane.owner_value_hashes`, `Mandate.calls_used`, `Mandate.degraded` added to SPEC §6.
- Unknown tools and tools without `result_origin` are treated as outside.

## Reuse from HARIS (Hedi fills this)

| HARIS file | Ported into | What |
|---|---|---|
| `src/haris/encodings.py` `normalize()` | `shield/core/normalise.py` `strip_hidden`, `normalise_text` | hidden-character and Unicode cleanup (adapted: separators kept) |
| `src/haris/secrets.py` `extract_tainted_values` | `shield/core/normalise.py` `extract_values` | idea only (pick tokens by shape); regexes new, Tunisian formats |
| `src/haris/*` (engine, minus `service.py`, `defense.py`, dashboard) | `shield/agent/haris/` | copied whole, imports renamed, journal off by default; each file header says what changed |
| SENTINEL starter kit `core/actions.py`, `core/provenance.py`, `defenses/interface.py` (commit dd2e5fe) | `shield/agent/haris/contract/` | copied with notice; types the engine needs |
| HARIS tests covering copied modules | `tests/haris/` | re-pointed; kit-corpus and HTTP tests skipped with a reason |

## External models, APIs, datasets in use (everyone adds)

- Ollama, Qwen2.5-7B-Instruct (helpers and demo upstream model)
- Qwen3-4B-Instruct-2507 via Ollama (`qwen3:4b-instruct-2507-q4_K_M`): release investigator (Wali)
