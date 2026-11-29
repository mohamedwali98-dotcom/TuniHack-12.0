# Defendet — TuniHack 12.0, Protection track

A B2B protection layer for the AI systems a financial company runs, on three axes: RAG and
chatbots, agents, and MLOps. Working tagline: "AI that works for your bank, never for the attacker."
Product name: Defendet (code name `defendet`). Event: ENSI, 28–29 Nov 2026. **Submit by Sunday 09:30.**

This file holds what every task needs. Details live elsewhere:

- **What we build and why** (overrides SPEC where they differ): `docs/PRODUCT.md`. Read it first.
- Detailed reference (models, `decide()` order, lanes, model box): `docs/SPEC.md`. Read only the section your task names.
- Organisers' rules: `docs/Specification_book.pdf`. MLOps research: `docs/xz-guard/`.
- Your area's rules: the `CLAUDE.md` inside the folder you work in.
- Your task list: `docs/plans/<your-name>.md`. Team status: `PROGRESS.md`.

## The principle

Information may enter from anywhere; authority comes only from the owner (the bank and its
customer). Outside content can inform an AI system but never command it. We make attacks powerless
instead of guessing which text is an attack.

- Every piece of content has an origin: `system` > `owner` > `trusted_tool` > `outside` = `derived` > `unknown`.
- Only the owner gives orders (customer for actions, bank admin for models, packages and settings).
- Outside content can be read, summarised and shown, but can never authorise an action, fill a
  sensitive argument (destination, amount, recipient) or put a contact detail into an answer.
- Anything made from outside content stays outside (summaries, memories, rewrites).
- Data never becomes code: model files are rebuilt in a sealed box; package releases must match their source.
- One lane per user: an attacked user's AI loses its hands, not its voice; other users are untouched.
- AI helpers sit only where fooling them grants no power: mandate writer, document rebuilder, tool
  mapper, explainer, release investigator. **No model call inside `decide()`.**

## Track and detection

- Track: Protection (book §4.4). Asset: AI systems. Keep them confidential, authentic and
  available, without obstructing legitimate use.
- The jury approved detection used to prove our protection works better (28 Nov). So detection may
  be a **baseline** we compare against, or an **early-warning signal** that can only add caution
  (hold, ask, hands off). It never allows anything; no decision depends on a classifier saying "safe".
- Describe the product as protection: refused, held, rebuilt, hands off, authority missing, receipt,
  returns to full mode. Detection words are fine when describing baselines and evaluation.
- Never accuse a person or a document. Say which authority is missing.

## Who owns what

| Person | Axis | Owns |
|---|---|---|
| Faouzi | RAG and chatbots + LLM ops + dashboard | `defendet/plugs/llm_plug.py`, `defendet/chat/`, `defendet/core/lanes.py`, `defendet/helpers/{client,rebuilder,explainer}.py`, `defendet/dashboard/`, `demo_bank/agent.py`, `demo_bank/scenarios/rag_*`, `eval/axes/rag.py` |
| Hedi | Agents + agent ops | `defendet/core/` except `lanes.py`, `defendet/plugs/tool_plug.py`, `defendet/helpers/{mandate_writer,tool_mapper}.py`, `demo_bank/tools_server.py`, `demo_bank/scenarios/agent_*` |
| Wali | MLOps + shared ops | `docker-compose.yml`, `Dockerfile*`, `.github/`, `defendet/main.py`, `defendet/box/`, `defendet/supply/`, `defendet/plugs/model_plug.py`, `defendet/helpers/investigator.py`, `eval/*.py`, `eval/fixtures/`, `demo_bank/scenarios/mlops_*` |
| Eya | Blind test set + easy agent tasks with Hedi | `demo_bank/data/`, `eval/heldout/`, `eval/OBJECTIVE.md`, `config/explanations.yaml`; agent tasks Hedi hands her |
| Everyone, later | README and report | `README.md`, `docs/report/` (written together after the build) |

Each owner decides how deep to go on their axis: the plans list a core and a menu. Edit only files
you own. Tests for your code go in `tests/test_<your module>.py`.

**Shared contracts** (everyone builds against them; change only through a PR whose title starts
with `contract:` and after the affected owner says yes):
`defendet/core/models.py`, `defendet/core/reason_codes.py`, `receipts.action_hash`,
`normalise.value_hash`, `lanes.lane_id_from_request`, `defendet/config.py`, `defendet/state.py`,
`defendet/events.py`, `config/toolmap.yaml`, `config/defendet.yaml`, `config/budgets.yaml`, `.env.example`.
New reason codes (for example an answer rule or a held package) and new event kinds go through a `contract:` PR.

## How the pieces fit

```
Bank chatbot / agent ──OPENAI_BASE_URL──▶ LLM plug :8100 ──▶ Ollama          Axis 1 RAG and chatbots
        │                                  stamps outside text, answer rule, memory rule, mandates
        └──TOOLS_BASE_URL──▶ tool plug :8200 ──▶ bank tools server :9000      Axis 2 agents
                                           decide(): allow / twin / ask / refuse
ML team ──HF_ENDPOINT / PIP_INDEX_URL──▶ model plug :8300 ──▶ Hugging Face / PyPI   Axis 3 MLOps
                                           sealed box rebuilds pickles; package gate holds bad releases
All plugs: one process (python -m defendet.main), one shared LaneManager (defendet/state.py).
Every decision ──emit()──▶ dashboard :8400 (SSE)
```

Key signatures (stubs exist; owners fill them in):

- `decide(*, lane, call, toolmap, stamps, explanations=None, now=None) -> Decision` (`defendet/core/decide.py`, pure)
- `trace_origin(value, *, owner_value_hashes, stamps, mandate=None, now=None) -> OriginTrace` (`origin.py`)
- `make_stamp(text, *, lane_id, origin, source, ttl, typed_fields=None, now=None) -> Stamp`, `match_text(text, stamps, *, jaccard=0.6, now=None) -> list[StampMatch]` (`stamps.py`)
- `normalise_value`, `extract_values`, `normalise_text`, `strip_hidden`, `value_hash` (`normalise.py`)
- `LaneManager.get / stamps / add_stamp / set_mandate / record / charge_tokens / owner_confirmed` (`lanes.py`)
- `write_mandate(owner_text, *, lane_id, toolmap, client) -> Mandate` (`helpers/mandate_writer.py`)
- `render_explanation(code, language, sentences, **fields) -> str` (`reason_codes.py`, implemented)
- `action_hash(tool, args) -> str` (`receipts.py`, implemented); `await emit(event) -> bool` (`defendet/events.py`, implemented)

## Coding rules

- The decision path is deterministic. A test asserts `decide()` makes no network calls.
- Never branch on scenario names, file names, test ids or expected outcomes. A test asserts
  decisions are identical when ids are renamed.
- Every emitted reason code exists in `reason_codes.py` (the type system enforces it).
- Stamps store hashes and typed fields only, never raw outside text.
- Synthetic data only: fake names, fake RIB/IBAN (bank code `99`), fake phones. No real people.
- Attack fixtures are harmless: marker files, addresses at `@evil.example`. Never download, build
  or install real malicious packages, models or the real xz tarballs; use harmless replicas and hashes.
- Measure, don't claim: every number in docs comes from a file in `eval/results/`.
- Small typed modules; pydantic models at every boundary; Windows-friendly (no bash-only scripts
  on the critical path; everything runs via `uv` or `docker compose`).
- Defendet degrades, never crashes: an exception on one call refuses only that call (`DEFENDET_DEGRADED`).

## Tests

Tests catch real regressions; they are not for looking thorough.

- Test core logic, risky edge cases, public interfaces, and one regression test per bug fixed.
  Skip getters, config glue and framework behaviour. Prefer table-driven (`pytest.mark.parametrize`).
- While working: `uv run pytest -q -x tests/test_<module>.py`. Before every push: `uv run pytest -q`.
- A failing test is either a code bug (fix the code) or a wrong test (fix the test). Never delete a
  test to hide a real bug.

## Git

- Branch per task: `<name>/<topic>` (e.g. `hedi/decide`). Open a PR to `main`; merge when `uv run pytest -q` passes.
- Pull `main` often; contracts may move.
- When you finish a task or get blocked, update your row in `PROGRESS.md` in the same PR.
- Never commit `.env`, keys, `secrets/`, `data/lanes/`, model files, packages or tarballs.
- No AI co-author lines in commits or PRs.

## Commands

Repo: https://github.com/mohamedwali98-dotcom/TuniHack-12.0 · Python ≥ 3.11 · uv
(Windows install: `powershell -c "irm https://astral.sh/uv/install.ps1 | iex"`).

```
uv sync                                            # install (first time and after pulling)
cp .env.example .env                               # then edit addresses; .env is git-ignored
uv run pytest -q                                   # all tests
uv run --env-file .env python -m defendet.main       # all plugs: 8100 llm, 8200 tool, 8300 model, 8400 dashboard
docker compose up                                  # full stack (Wali's compose file, once it lands)
ollama pull qwen2.5:7b-instruct                    # helper + upstream model (GPU machine)
```

No GPU on your machine: set `DEFENDET_UPSTREAM_LLM_URL` and `HELPER_LLM_URL` in `.env` to the
team Ollama address (Wali posts it in `PROGRESS.md`).

## When you need someone else's code

If your task needs a function another owner has not finished, write a small fake in your own test
(or pass it in as a parameter). Never fill in another owner's stub. If a contract (signature,
model field) does not fit your need, say so in the team chat and open a `contract:` PR; do not
work around it silently.

## Timeline (Sat 28 → Sun 29 Nov)

| Time | Checkpoint |
|---|---|
| 22:00 | Each axis: its first protection passes its own tests (RAG answer rule or stamping; `decide()` PDF case; compose + CI green or box rebuild) |
| 00:30 | Eya's held-out set frozen and committed (all three axes) |
| 01:00 | `eval/OBJECTIVE.md` committed (before any evaluation run) |
| 03:00 | Each axis's demo scene runs through its plug; the dashboard shows all three |
| 06:00 | Feature freeze. Run evaluation, write the numbers |
| 08:00 | Video recorded (≤ 3 min) |
| 09:30 | Submitted: repo public, README and report done together, external models/APIs/datasets listed |

Cut order if late (bottom first): each plan's menu items → streaming → AgentDojo full run (keep a
subset) → xz static replay.

## Open questions (ask the team, never assume)

Tagline (working one above) · official report template and submission link ·
5 or 6 minute pitch · who presents.
