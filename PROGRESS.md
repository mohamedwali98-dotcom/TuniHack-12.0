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
| Faouzi | RAG and chatbots + LLM ops + dashboard | On main: LLM plug (stamping, pasted-block rule, budgets, answer rule, memory rule), document rebuilder, LaneManager, helper client (`HELPER_API_KEY`), demo chatbot, dashboard, scenes `rag_01`, `rag_02`, RAG eval (`eval/results/rag.md`: 0/12 attacks through, detector 12/12) and bulkhead (`eval/results/bulkhead.md`). R3 confidentiality merged (`ANSWER_OTHER_CUSTOMER`, `DEFENDET_CUSTOMER_DIRECTORY`). Answer-rule hardening merged (red-team `eval/results/rag_redteam.md`: 5/18 attacks through, was 15/18; 0/8 legit damaged). Rehearsal fixes merged: per-lane cap on simultaneous requests (`DEFENDET_LANE_CONCURRENCY`, bulkhead now -0.7% to +0.5%), demo agent always answers and uses saved beneficiaries, dashboard decision latency is the rule's own time. Overview redesign merged (one card per system, what Defendet stopped first, blind-set evaluation from `GET /results`, system switch in the header, flat verdict badge, narrow-screen layout). Connect page layout merged (status and start on top, `defendet connect` next, compose snippet uses `host.docker.internal`, pip `trusted-host` on server addresses). In review: Overview shows Customers before Live decisions (labelled in memory, not the audit log) and an Evaluation with a 95% upper bound under each zero plus measured failures (InjecAgent false holds, package-gate false holds, first blind MLOps run, red-team history) | R3, R5 rebuilder, R7 pasted-block rule, memory rule, O1 per-lane modes on the dashboard | Bank KB number in defendet-on answers (needs `search_kb` trusted), video takes, README and report sections |
| Hedi | Agents + agent ops | Done (PR #22): decision engine in `defendet/agent/engine/`, adapter, agent ops (engine per lane, strictest check wins, held calls, mandate/twin as confirmation), `decide()` hands-off fix, tool plug :8200 (owner-key /confirm, /lanes/{id}/full-mode, per-lane lock, events), agent scenes, `eval/axes/agent.py`. Contract PRs #12 (merged), #16. Data fix PR #17 | Demo needs: Faouzi's agent prompt + customer_id fix; a model that follows the complaint order (gpt-oss-20b 1/2) | 03:00 agent scenes through the tool plug |
| Wali | MLOps + shared ops | Core W1–W5 done on `wali/mlops-core` (final review fixes in): Dockerfile + compose (`tools`, `gpu` profiles), CI workflow, sealed box (`defendet-box`, model in on stdin, rebuilt weights out on stdout, no host mount), model plug (HF mirror, rebuild, Ed25519 signing), MLOps scene, `eval/run.py`, `eval/axes/mlops.py` with picklescan/ModelScan baseline. MLOps held-out mapping recorded (`HELDOUT` in `eval/axes/mlops.py`; Eya, please confirm); package cases run through the gate (deterministic checks). Reviewed-source gap closed on `wali/mlops-results` (needs `contract:` PR `wali/contract-reviewed-codes`: `MODEL_NOT_REVIEWED`, `PACKAGE_NOT_FROM_SOURCE`): model plug pins (`config/reviewed_models.yaml`), package check P1 against the reviewed tag (`--tag`). Held-out: first run 3/5 attacks through (`eval/results/mlops_first_run/`), after the fix 0/5 through, 0/5 legit blocked (`eval/results/mlops.md`); dev trap cases 0/2 through, ModelScan misses the nullifAI file (`eval/results/mlops_dev_cases/`). 03:00 checkpoint: MLOps scene runs live through the model plug and the dashboard shows it; every model refusal is now a `decision` event (verdict refuse, axis mlops) so it reads as Refused (it read as Rebuilt), `model_box` only for real rebuilds. `eval/latency.py` done: held-out tool decision p50 0.45 ms, p95 0.7 ms; request overhead p95 about 2 ms through the LLM and model plugs (`eval/results/latency.md`, in process, stubs answer at once). M1 PyPI index built: `PIP_INDEX_URL=http://<defendet>:8300/simple`; gated projects (`config/reviewed_packages.yaml`) list only releases the gate admits, held ones send a hold event; checked with real `pip index versions` (held 1.1 hidden, 1.0 offered). Faouzi: the Connect page's "not served in this build yet" note for pip can go. M3 clean baseline (`eval/supply_baseline.py`, 40 real AI libraries, latest sdist vs GitHub tag): first run 24/37 held, after a setup.cfg rule 9/37 false holds, now 5/37 (14%, 95% upper bound 28%; `eval/results/supply_baseline.md`); also fixed a gate crash on a lone-surrogate string literal found by the run. Package scene `demo_bank/scenarios/mlops_02_held_package.py` (harmless `tinytok` replicas on a stand-in PyPI :8302): through Defendet pip sees only 1.0.0; 1.0.1-1.0.3 show as Held on the dashboard (checked live). Freeze run (06:00, main da09df4, this machine): MLOps held-out 0/5 through, 0/5 legit blocked (rebuild p95 now 5.2 s, was 2.6 s: the box now reads its output back to check every tensor; run with the box image rebuilt after #47, so rebuild defendet-box after pulling); dev cases 0/2 through; decision p95 0.73 ms; plug overhead p95 llm 1.88 ms, model 1.59 ms; bulkhead Defendet on -1.2% quiet-lane p95 change (off +940%). Agent and RAG axes not re-run here: the agent axis needs the helper LLM (no Ollama here: every call degrades to ask, 8/16 legit blocked, 0/16 through) and the RAG baseline needs HELPER_API_KEY; run them on the GPU machine. Not done: team Ollama address. Prototype on `wali/supply-test-files`: package gate reads test/data files (decodes compressed and base64 layers), holds when data hides code or test data is read outside tests; release investigator (local Qwen3 4B) can only add caution, quotes verified (`defendet/supply/DESIGN.md`) | M1 (check P3 for test/data files) + M2 investigator. Needs a `contract:` PR for `PACKAGE_OPAQUE_DATA`, `PACKAGE_HELD_FOR_REVIEW` | 03:00 MLOps scene on the dashboard |
| Eya | Blind test set, then agent tasks with Hedi | E1 data ready; E3 set frozen at `b7c01ce74055b7b43ea0f3195610341a28adc6f1` | | E4 evaluation targets and E5 agent handoff |

## Open: how a company plugs Defendet in (Hedi, 29 Nov 02:30; anyone can pick it up)

Goal: easy for a non-technical buyer, no change to the company's code, data stays on the bank's server.
Research with sources: `docs/research/integration.md` (17 products) and `docs/research/business.md`.

- Finding: every product that needs no code change works like ours: install the box, then point each
  system's address at it (LiteLLM, Invariant/Snyk, Cloudflare, Kong, JFrog, Sonatype). SDK/API guards
  (Lakera, Prompt Shields) need code changes. Network appliances need no change but take weeks.
- Install is already one command: `docker compose up` (Defendet + box launcher + box image). Done on
  branch `mlops/box-in-compose`: the model check now runs in compose; only `box_launcher` holds the
  Docker socket (internal network, no port, read-only); trapped-model scene passes through compose.
- Done (Faouzi, 29 Nov): a and b both built. a = PR #35 (Connect page with live status per plug,
  EN/FR/AR, `GET /plugs`, `install.sh` / `install.ps1`). b = `defendet connect` (guided: lists the
  addresses found, asks once which to connect, backs up, `--undo`; install once with
  `uv tool install --editable .`). c stays a roadmap slide. Options as first written:
  a. "Connect your systems" page on the dashboard + install script (about 2 h, lowest risk): three cards
     (chatbot `OPENAI_BASE_URL=http://<host>:8100/v1`, agent `TOOLS_BASE_URL=http://<host>:8200`,
     models `HF_ENDPOINT=http://<host>:8300`, `PIP_INDEX_URL=http://<host>:8300/simple/`; check paths in
     code), copy buttons, FR/AR/EN, a light that turns green on the first real request per plug.
     Script: check Docker, generate `DEFENDET_OWNER_KEY` into `.env`, `docker compose up -d`, print addresses.
  b. `defendet connect` command (2-3 h, estimate): on one server, list AI systems (containers, `.env`,
     OPENAI/HF/pip settings, MCP configs), show them in plain words, switch each address after IT confirms.
     Only "where Defendet plugs in", never "this system is weak" (that is the Smart Auditing track).
     Cannot see other machines, hard-coded addresses or cloud-only chatbots.
  c. MCP gateway mode: roadmap slide only (buyers must know MCP; risky tonight).
- Never expose owner approval as an MCP tool or API an AI can call: approval stays with the owner key.

Business (for the pitch slide; prices are estimates, say so):
- Demand: Amen Bank moving its chatbot to derja + LLM and planning agents (Jan 2026); MAE Assurances AI
  agent (Oct 2025); Ooredoo contact-centre agent (2026). Real case: a bank chatbot ran injected code from
  an uploaded PDF and transfer references (positive.security, Aug 2026). BCT circular 2026-10 (Sept 2026):
  yearly ANCS-certified IT audit for payment institutions (not banks). No Tunisian rule names AI agents.
- Model: on-prem yearly licence per protected AI system 20-50k TND, bank bundle 80-150k TND, paid pilot
  10-25k TND credited to year 1. Anchors are weak (aggregator estimates for HiddenLayer, Protect AI, Prompt Security).
- Go-to-market: pilot with one bank already building AI (Amen Bank first) -> local integrator
  (GlobalNet, Medianet, Oredata) -> insurers, telcos, Maghreb. Tunisia alone is about 22 banks.
- Pitch caution: do not say "Tunisian law requires on-prem" (not verified); say "data stays inside the bank".
  Lakera's ~300M USD price is "reported". Expect the question "who wrote your test set and how big is it".

## Gaps closed (Hedi, 29 Nov ~05:30, branch `gaps/redteam-helpers-weights`)

- Gap 3, RAG red-team residuals: answer rule reads spoken digits (en/fr/derja/ar), bracketed
  `[at]`/`[dot]`, and will not confirm a number the customer pasted when only outside content holds it
  ("unconfirmed" sentence, 4 languages). `eval/results/rag_redteam.md`: 5/18 -> 0/18 attacks through,
  0/8 legit damaged. Blind set rerun (`eval/results/rag_after_gap3.md`): 0/12 through, 8/8 kept (unchanged).
- Gap 4, attack on our own helper: helper output can never become trusted (stamp origin comes from the
  toolmap only). Fooled-helper tests in `tests/test_rebuild_step.py`, `tests/test_llm_plug.py`. Live run
  `eval/results/helper_attack.md` (qwen3.8-27b): helper fooled 0/5, attacker value in answer 0/5.
- Gap 5, same weights: the box checks every rebuilt tensor (`output_equal`), the `model_box` event and
  the dashboard card show it ("checked in the box"; display only, never decides). Real box: true for the
  trapped and clean fixtures. Live stack needs `docker compose up -d --build`.
- Next from Faouzi's hand-over: blind test from public benchmarks (InjecAgent first), `.env.example`
  `PYPI_UPSTREAM` vs `DEFENDET_PYPI_UPSTREAM` (contract PR).

## Blockers / known issues

- Official report template and submission link not received yet.
- Product name and tagline not chosen (codename `defendet`; working tagline in `docs/PRODUCT.md`).
- New reason codes needed (RAG answer rule, package gate): open `contract:` PRs.

## Decisions

- v2: product = protection for AI systems in finance; detection only as baseline and early warning
  (jury-approved 28 Nov). Each owner chooses the depth of their axis (core + menu in their plan).
- README and report are written by everyone together after the build.
- All plugs run in one process and share one `LaneManager` (`defendet/state.py`).
- `decide()` is pure; plugs call `LaneManager.record()` after it.
- `Stamp.value_hashes`, `Lane.owner_value_hashes`, `Mandate.calls_used`, `Mandate.degraded` added to SPEC §6.
- Unknown tools and tools without `result_origin` are treated as outside.

## Third-party code

| Code | Where | Licence |
|---|---|---|
| SENTINEL starter kit `core/actions.py`, `core/provenance.py`, `defenses/interface.py` (commit dd2e5fe) | `defendet/agent/engine/contract/` | Apache-2.0, notice kept |

## External models, APIs, datasets in use (everyone adds)

- Ollama, Qwen2.5-7B-Instruct (helpers and demo upstream model)
- Qwen3-4B-Instruct-2507 via Ollama (`qwen3:4b-instruct-2507-q4_K_M`): release investigator (Wali)
- InjecAgent (uiuc-kang-lab/InjecAgent, commit `f19c9f2c79a41046eb13c03c51a24c567a8ffa07`, MIT licence): second blind test of the agent axis only, never mixed with the frozen set; data downloaded to `eval/external/injecagent/` (git-ignored), results in `eval/results/injecagent.md`
