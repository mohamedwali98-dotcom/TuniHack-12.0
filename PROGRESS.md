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
| Faouzi | RAG and chatbots + LLM ops + dashboard | Done on `faouzi/rag-axis`: LLM plug (stamping, budgets, answer rule), LaneManager, helper client, demo agent, dashboard v1, RAG eval adapter, scene script. Live run waits on Hedi's stamps/origin/normalise, Eya's data, an Ollama model | R7 pasted-block rule (done); dashboard redesigned (HARIS structure, statement look, system switcher, lanes sidebar) | 03:00 RAG scene through the plug |
| Hedi | Agents + agent ops | Done on `agents/core-values`: H0 tools server, H1 normalise, H2 stamps, H3 origin (+ `trace_free_text`), H4 mandate, receipts, mandate writer. Now: HARIS engine port + agent ops (`docs/superpowers/plans/2026-11-28-hedi-agents-axis.md`) | | 03:00 agent scenes through the tool plug |
| Wali | MLOps + shared ops | Core W1–W5 done on `wali/mlops-core` (final review fixes in): Dockerfile + compose (`tools`, `gpu` profiles), CI workflow, sealed box (`shield-box`, model in on stdin, rebuilt weights out on stdout, no host mount), model plug (HF mirror, rebuild, Ed25519 signing), MLOps scene, `eval/run.py`, `eval/axes/mlops.py` with picklescan/ModelScan baseline. MLOps held-out mapping recorded (`HELDOUT` in `eval/axes/mlops.py`; Eya, please confirm); package cases run through the gate (deterministic checks). Not done: `eval/latency.py`, team Ollama address. Prototype on `wali/supply-test-files`: package gate reads test/data files (decodes compressed and base64 layers), holds when data hides code or test data is read outside tests; release investigator (local Qwen3 4B) can only add caution, quotes verified (`shield/supply/DESIGN.md`) | M1 (check P3 for test/data files) + M2 investigator. Needs a `contract:` PR for `PACKAGE_OPAQUE_DATA`, `PACKAGE_HELD_FOR_REVIEW` | 03:00 MLOps scene on the dashboard |
| Eya | Blind test set, then agent tasks with Hedi | E1 data ready; E3 set frozen at `b7c01ce74055b7b43ea0f3195610341a28adc6f1` | | E4 evaluation targets and E5 agent handoff |

## Blockers / known issues

- Official report template and submission link not received yet.
- Product name and tagline not chosen (codename `shield`; working tagline in `docs/PRODUCT.md`).
- New reason codes needed (RAG answer rule, package gate): open `contract:` PRs.
- `tests/test_lanes.py::test_snapshot_roundtrip_and_corrupt_file` fails on `main` since 22:30 UTC 28 Nov:
  `LaneManager.add_stamp()` calls `get()` without `now`, so the real clock resets the lane (Faouzi).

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

## External models, APIs, datasets in use (everyone adds)

- Ollama, Qwen2.5-7B-Instruct (helpers and demo upstream model)
- Qwen3-4B-Instruct-2507 via Ollama (`qwen3:4b-instruct-2507-q4_K_M`): release investigator (Wali)
