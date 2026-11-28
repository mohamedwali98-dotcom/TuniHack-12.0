# shield — TuniHack 12.0, Protection track

"Your AI can read anything. It obeys only you." A drop-in protection layer for enterprise AI
(agents, chatbots with memory, RAG, model downloads). Codename `shield` until the team picks a
name. Event: ENSI, 28–29 Nov 2026. **Submit by Sunday 09:30.**

This file holds what every task needs. Details live elsewhere:

- Full spec (source of truth): `docs/SPEC.md`. Read only the section your task names.
- Your area's rules: the `CLAUDE.md` inside the folder you work in.
- Your task list: `docs/plans/<your-name>.md`. Team status: `PROGRESS.md`.

## The principle

Information may enter from anywhere; authority comes only from the owner. Outside content can
inform the AI but never command it. We make attacks powerless instead of recognising them.

- Every piece of content has an origin: `system` > `owner` > `trusted_tool` > `outside` = `derived` > `unknown`.
- Only the owner gives orders (user for actions, admin for models and settings).
- Outside content can be read, summarised and shown, but can never authorise an action or fill a
  sensitive argument (destination, amount, recipient).
- Anything made from outside content stays outside (summaries, memories, rewrites).
- One lane per user: an attacked user's AI loses its hands, not its voice; other users are untouched.
- AI helpers sit only where fooling them grants no power: mandate writer, document rebuilder,
  tool mapper, explainer. **No model call inside `decide()`.**

## Track safety: wording (getting this wrong risks disqualification)

We are in Protection. Detection is another track; touching it means disqualification.
In code comments, UI strings, README, report and slides:

- Never write: detect, detection, flag, classify, malicious text, attack detector, quarantine,
  restore, incident, triage, scan for vulnerabilities.
- Write instead: authority missing, not in the mandate, origin: outside, safe mode, hands off,
  lane, reversible twin, disarm and rebuild, receipt, refused, held for confirmation,
  returns to full mode.
- Our AI never judges whether text is an attack.

## Who owns what

| Person | Lane | Owns |
|---|---|---|
| Faouzi | Agents, LLM plug, lanes, dashboard | `demo_bank/agent.py`, `demo_bank/tools_server.py`, `demo_bank/scenarios/`, `shield/helpers/`, `shield/plugs/llm_plug.py`, `shield/core/lanes.py`, `shield/dashboard/` |
| Hedi | Decision model (HARIS port) | `shield/core/` except `lanes.py`, `shield/plugs/tool_plug.py` |
| Wali | Ops and pipeline | `docker-compose.yml`, `Dockerfile*`, `.github/`, `shield/main.py`, `shield/box/`, `shield/plugs/model_plug.py`, `eval/*.py`, `eval/fixtures/` |
| Eya | Data, test cases, words | `demo_bank/data/`, `eval/heldout/`, `eval/OBJECTIVE.md`, `config/explanations.yaml`, `docs/report/`, README sections she is assigned |

Edit only files you own. Tests for your code go in `tests/test_<your module>.py`.

**Shared contracts** (everyone builds against them; change only through a PR whose title starts
with `contract:` and after the affected owner says yes):
`shield/core/models.py`, `shield/core/reason_codes.py`, `receipts.action_hash`,
`normalise.value_hash`, `lanes.lane_id_from_request`, `shield/config.py`, `shield/state.py`,
`shield/events.py`, `config/toolmap.yaml`, `config/shield.yaml`, `config/budgets.yaml`.

## How the pieces fit

```
demo_bank agent ──OPENAI_BASE_URL──▶ LLM plug :8100 ──▶ Ollama (upstream model)
       │                                │  stamps outside text, writes mandates, memory rule
       └──TOOLS_BASE_URL──▶ tool plug :8200 ──▶ demo_bank tools server :9000
                                        │  decide(): allow / twin / ask / refuse
ML team ──HF_ENDPOINT──▶ model plug :8300 ──▶ sealed box (docker, no network) ──▶ signed safetensors
All plugs: one process (python -m shield.main), one shared LaneManager (shield/state.py).
Every decision ──emit()──▶ dashboard :8400 (SSE)
```

Key signatures (stubs exist; owners fill them in):

- `decide(*, lane, call, toolmap, stamps, explanations=None, now=None) -> Decision` (`shield/core/decide.py`, pure)
- `trace_origin(value, *, owner_value_hashes, stamps, mandate=None, now=None) -> OriginTrace` (`origin.py`)
- `make_stamp(text, *, lane_id, origin, source, ttl, typed_fields=None, now=None) -> Stamp`, `match_text(text, stamps, *, jaccard=0.6, now=None) -> list[StampMatch]` (`stamps.py`)
- `normalise_value`, `extract_values`, `normalise_text`, `strip_hidden`, `value_hash` (`normalise.py`)
- `LaneManager.get / stamps / add_stamp / set_mandate / record / charge_tokens / owner_confirmed` (`lanes.py`)
- `write_mandate(owner_text, *, lane_id, toolmap, client) -> Mandate` (`helpers/mandate_writer.py`)
- `render_explanation(code, language, sentences, **fields) -> str` (`reason_codes.py`, implemented)
- `action_hash(tool, args) -> str` (`receipts.py`, implemented); `await emit(event) -> bool` (`shield/events.py`, implemented)

## Coding rules

- The decision path is deterministic. A test asserts `decide()` makes no network calls.
- Never branch on scenario names, file names, test ids or expected outcomes. A test asserts
  decisions are identical when ids are renamed.
- Every emitted reason code exists in `reason_codes.py` (the type system enforces it).
- Stamps store hashes and typed fields only, never raw outside text.
- Synthetic data only: fake names, fake RIB/IBAN (bank code `99`), fake phones. No real people.
- Attack fixtures are harmless: marker files, addresses at `@evil.example`.
- Measure, don't claim: every latency or memory number in docs comes from `eval/latency.py` output.
- Small typed modules; pydantic models at every boundary; Windows-friendly (no bash-only scripts
  on the critical path; everything runs via `uv` or `docker compose`).
- The shield degrades, never crashes: an exception on one call refuses only that call (`SHIELD_DEGRADED`).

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
- Never commit `.env`, keys, `secrets/`, `data/lanes/`, model files.
- No AI co-author lines in commits or PRs.

## Commands

Repo: https://github.com/mohamedwali98-dotcom/TuniHack-12.0 · Python ≥ 3.11 · uv
(Windows install: `powershell -c "irm https://astral.sh/uv/install.ps1 | iex"`).

```
uv sync                                            # install (first time and after pulling)
cp .env.example .env                               # then edit addresses; .env is git-ignored
uv run pytest -q                                   # all tests
uv run --env-file .env python -m shield.main       # all plugs: 8100 llm, 8200 tool, 8300 model, 8400 dashboard
docker compose up                                  # full stack (Wali's compose file, once it lands)
ollama pull qwen2.5:7b-instruct                    # helper + upstream model (GPU machine)
```

No GPU on your machine: set `SHIELD_UPSTREAM_LLM_URL` and `HELPER_LLM_URL` in `.env` to the
team Ollama address (Wali posts it in `PROGRESS.md`).

## When you need someone else's code

If your task needs a function another owner has not finished, write a small fake in your own test
(or pass it in as a parameter). Never fill in another owner's stub. If a contract (signature,
model field) does not fit your need, say so in the team chat and open a `contract:` PR; do not
work around it silently.

## Timeline (Sat 28 → Sun 29 Nov)

| Time | Checkpoint |
|---|---|
| 22:00 | Demo agent runs through both plugs; the PDF-injected transfer is refused; a legit transfer passes |
| 03:00 | Lanes + memory demo + model box working; held-out set frozen; `eval/OBJECTIVE.md` committed |
| 06:00 | Feature freeze. Run evaluation, write the numbers |
| 08:00 | Video recorded (≤ 3 min) |
| 09:30 | Submitted: repo public, README complete, external models/APIs/datasets listed |

Cut order if late (bottom first): tool mapper (I8) → document rebuilder (I9) → streaming → AgentDojo full run (keep subset).

## Open questions (ask the team, never assume)

Product name · official report template and submission link · 5 or 6 minute pitch (plan 5) ·
reuse of IndabaX starter-kit scenarios (default: no) · final objective numbers.
