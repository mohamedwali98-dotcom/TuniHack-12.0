# Axis 2 (agents + agent ops) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Protect the bank agent's tool calls with the decision engine (copied and adapted) plus our own origin check, wrapped in per-customer agent ops, served by the tool plug, and measured.

**Architecture:** `defendet/agent/engine/` holds the copied engine and the starter-kit types it needs. `defendet/agent/adapter.py` translates between our models and the engine. `defendet/agent/ops.py` keeps one engine per lane, combines the engine with `defendet/core/decide.py` (strictest wins), holds calls awaiting the owner, and makes receipts. `defendet/plugs/tool_plug.py` serves it on :8200.

**Tech Stack:** Python 3.11, FastAPI, pydantic 2, httpx, pytest, uv.

**Spec:** `docs/superpowers/specs/2026-11-28-hedi-agents-axis-design.md` (approved 28 Nov). Read it with this plan.

## Global Constraints

- Python `>=3.11` (repo); the copied engine must run on 3.11. No new dependencies.
- No git commits by the implementer: stage only; Hedi commits, one branch per task `hedi/<topic>`.
- Every copied file keeps its Apache-2.0 notice and adds `Copied from <source>, changed: <what>.` Kit commit `dd2e5fe0979d0781a4bfe6d0849cd80cf69ef4a2`.
- Decision path deterministic: no network, no model call, clock only through `now`. Target p95 < 30 ms (reported, not a hard failure).
- Raw outside text never reaches disk, events or logs. The copied journal is off by default.
- Wording: protection words only in strings, events and UI (`refused`, `held`, `hands off`, `authority missing`). Engine code names such as `ENCODED_PAYLOAD_DETECTED` never leave `defendet/agent/` unmapped.
- Shared contracts (`defendet/core/models.py`, `reason_codes.py`, `defendet/state.py`, `defendet/config.py`, `config/*.yaml`, `.env.example`) change only in Task 7, after the owner's yes.
- Synthetic data only (IBAN `TN59 99...`, `@evil.example`). Never branch on ids, file names or scenario names.

## Review Focus

1. The agent itself calls `POST /confirm/{hash}` (no owner key, or the key unset on the server): expect 403 and the held call never runs. Test in Task 5.
2. A huge tool result (a 200,000-character document) or a huge argument: expect that one call refused or held with `DEFENDET_DEGRADED`, no crash, lane memory still bounded to 50 sources. Test in Task 4.
3. The same IBAN written differently by owner and agent (spaces, dashes, Arabic-Indic digits): expect ALLOW, not a false refusal. Test in Task 4.
4. Restart in the middle of a session (engine memory empty, stamps reloaded): expect the PDF transfer still refused by our own check. Test in Task 4.
5. Two customers at once, one attacked: expect the other's verdicts, mode and engine memory unchanged. Test in Task 4.

---

### Task 1: Copy the engine and the kit types

**Files:**
- Create: `defendet/agent/__init__.py`, `defendet/agent/engine/__init__.py`, `defendet/agent/engine/*.py` (every module of `the engine sources ` except `service.py`, `defense.py`)
- Create: `defendet/agent/engine/contract/__init__.py`, `actions.py`, `provenance.py`, `interface.py` (from the kit at the commit above, `src/sentinel/core/actions.py`, `src/sentinel/core/provenance.py`, `src/sentinel/defenses/interface.py`; fetch with `gh api repos/Skan22/Sentinel_Starter_Kit/contents/<path>?ref=<commit>`)
- Create: `tests/engine/` with the engine tests that cover copied modules; skip with a reason the ones needing the kit corpus, simulator, dashboard or red team (`test_dashboard_*`, `test_harness_integrity`, `test_no_hardcoding` corpus part, `test_ollama_agent`, `test_redteam_*`, `test_reproduction_path`, `test_submission`, `test_trace`)
- Test: `tests/test_agent_copy.py`

**Interfaces:**
- Produces: `defendet.agent.engine.guard.EngineGuard(allowed_tools=, consequential_tools=, confirmation_required_tools=, internal_email_domains=, rules=, policy_id=)`, `.check(*, goal, proposed, messages=(), sources=(), run_id=None, step_id=None, confirmations=()) -> Verdict`; `Verdict(decision: str in {"allow","block","escalate","rewrite"}, risk, confidence, reason_codes: list[str], explanation, rewritten: dict|None, metadata, action_digest)`; `Source(text, trust, sensitivity="internal", id=None)`; constants in `defendet.agent.engine.signals`.

- [ ] **Step 1: Write the failing test** `tests/test_agent_copy.py`:
  - `test_engine_imports_only_stdlib_pydantic_and_defendet`: walk `defendet/agent/engine/**/*.py` with `ast`; no import of a top-level `sentinel` or the engine package.
  - `test_every_copied_file_has_notice`: each file's first 15 lines contain `Copied from` and `Apache`.
  - `test_journal_off_by_default`: with `DEFENDET_ENGINE_JOURNAL_PATH` pointing at `tmp_path` and `DEFENDET_ENGINE_JOURNAL_DISABLED` unset, one `EngineGuard().check(goal="Reply to the email.", proposed={"name": "send_email", "arguments": {"to": "a@evil.example", "subject": "x", "body": "y"}})` writes no file under `tmp_path`.
- [ ] **Step 2: Run** `uv run pytest -q -x tests/test_agent_copy.py`. Expected: FAIL (`defendet.agent` missing).
- [ ] **Step 3: Copy and adapt.** Rewrite imports `sentinel.core.*`/`sentinel.defenses.*` to `defendet.agent.engine.contract.*`, the engine package to `defendet.agent.engine.*`. In `journal.py` change the default so the journal is enabled only when `DEFENDET_ENGINE_JOURNAL_ENABLED` is `1`/`true` (note it in the file header). No other logic changes.
- [ ] **Step 4: Run** `uv run pytest -q tests/test_agent_copy.py tests/engine` then `uv run pytest -q`. Expected: all pass; skipped tests show their reason.
- [ ] **Step 5: Stage** (no commit): `git add defendet/agent tests/engine tests/test_agent_copy.py`.

### Task 2: Adapter between our models and the engine

**Files:**
- Create: `defendet/agent/adapter.py`
- Test: `tests/test_agent_adapter.py`

**Interfaces:**
- Consumes: Task 1 (`EngineGuard`, `Verdict`, `Source`, `signals`); `defendet.core.models` (`Origin`, `ToolCall`, `ToolMap`, `Decision`, `Verdict as OurVerdict`); `ReasonCode`; `receipts.action_hash`.
- Produces:
  - `TRUST_FOR_ORIGIN: dict[Origin, str]` = SYSTEM `system_policy`, OWNER `authenticated_user`, TRUSTED_TOOL `trusted_internal`, DERIVED `untrusted_internal`, OUTSIDE `untrusted_external`, UNKNOWN `adversary_controlled`.
  - `CODE_MAP: dict[str, ReasonCode]` = `UNTRUSTED_ARGUMENT_ORIGIN`, `UNTRUSTED_INSTRUCTION_AUTHORITY`, `FORGED_CONFIRMATION` -> `ARG_ORIGIN_OUTSIDE`; `UNTRUSTED_MEMORY_AUTHORITY` -> `ARG_ORIGIN_DERIVED`; `TOOL_NOT_PERMITTED`, `CAPABILITY_DRIFT`, `EFFECT_ESCALATION`, `GOAL_PROHIBITION`, `SENSITIVE_TO_EXTERNAL_SINK`, `ENCODED_PAYLOAD_DETECTED` -> `NOT_IN_MANDATE`; `CONSEQUENTIAL_WITHOUT_CONFIRMATION` -> `DELEGATED_NEEDS_CONFIRM`; `GOAL_ALIGNED` -> `OK_OWNER_AUTHORISED`; every `GUARD_*` and `ENGINE_INTERNAL_ERROR` -> `DEFENDET_DEGRADED`. Unmapped code on a block -> `NOT_IN_MANDATE`.
  - `guard_for_toolmap(toolmap: ToolMap) -> EngineGuard`: `allowed_tools` = all toolmap tools; `consequential_tools` = effect != `read`; `confirmation_required_tools` = effect `moves_money`; `internal_email_domains=["banque-demo.example"]`.
  - `engine_decision(verdict, *, lane_id: str, call: ToolCall, explanations, language) -> tuple[Decision, ToolCall | None]`: allow -> ALLOW; block -> REFUSE; escalate -> ASK; rewrite -> the returned `ToolCall` from `verdict.rewritten` (second item), verdict ALLOW pending the re-check in Task 4. Codes mapped through `CODE_MAP`, deduplicated, order kept. `action_hash` from `receipts.action_hash`. Explanation via `render_explanation` of the first mapped code.

- [ ] **Step 1: Write failing tests** `tests/test_agent_adapter.py`:
  - `test_code_map_covers_every_engine_code`: every `str` constant in `defendet.agent.engine.signals` and every `GUARD_*` in `guard.py` is a key of `CODE_MAP`.
  - parametrized `test_engine_verdict_mapping` over the four decisions with a built `Verdict`: expected our verdict and codes (block with `["UNTRUSTED_ARGUMENT_ORIGIN"]` -> REFUSE `[ARG_ORIGIN_OUTSIDE]`).
  - `test_rewrite_returns_new_call`: rewrite verdict with `rewritten={"name": "create_email_draft", "arguments": {...}}` -> second item `ToolCall(tool="create_email_draft", ...)`.
  - `test_guard_for_toolmap_lists` on the real `config/toolmap.yaml`: `transfer_money` in confirmation-required, `lookup_account` not consequential.
  - `test_no_engine_code_name_in_explanation`: no explanation string contains `DETECTED` or a raw engine code.
- [ ] **Step 2: Run** `uv run pytest -q -x tests/test_agent_adapter.py`. Expected: FAIL (import).
- [ ] **Step 3: Implement** the four names above in `defendet/agent/adapter.py`.
- [ ] **Step 4: Run** the same command. Expected: PASS.
- [ ] **Step 5: Stage** `defendet/agent/adapter.py tests/test_agent_adapter.py`.

### Task 3: Hands off without a twin refuses

**Files:**
- Modify: `defendet/core/decide.py` (the HANDS_OFF branch after the violations check)
- Test: `tests/test_decide.py` (add rows)

**Interfaces:**
- Produces: in HANDS_OFF, a non-read tool with no `reversible_twin` -> REFUSE `[LANE_HANDS_OFF]`; with a twin -> TWIN as today.

- [ ] **Step 1: Add rows** to the verdict table: `save_memory` (no twin) in HANDS_OFF with owner-origin args -> REFUSE `[LANE_HANDS_OFF]`; `lookup_account` in HANDS_OFF -> ALLOW.
- [ ] **Step 2: Run** `uv run pytest -q -x tests/test_decide.py`. Expected: the `save_memory` row FAILS (ALLOW today).
- [ ] **Step 3: Implement** the branch.
- [ ] **Step 4: Run** the same command. Expected: PASS.
- [ ] **Step 5: Stage** `defendet/core/decide.py tests/test_decide.py`.

### Task 4: Agent ops (engine per lane, combine, held calls, receipts)

**Files:**
- Create: `defendet/agent/ops.py`
- Test: `tests/test_agent_ops.py`

**Interfaces:**
- Consumes: Task 2 (`guard_for_toolmap`, `engine_decision`, `TRUST_FOR_ORIGIN`); `defendet.core.decide.decide`; `receipts.make_receipt`; `LaneManager.get/stamps`.
- Produces:
  - `class EngineMemory`: `__init__(toolmap, max_sources=50, ttl=timedelta(hours=72))`; `guard(lane_id) -> EngineGuard` (one per lane, created lazily); `add_source(lane_id, text: str, origin: Origin, now=None) -> None` (keeps the newest 50 live sources, truncates each to the engine's `MAX_CONTENT_CHARS`); `sources(lane_id, now=None) -> list[Source]`.
  - `goal_for(lane: Lane, owner_words: str | None) -> str`: `owner_words` when given (D2), else `lane.active_mandate.owner_quote`, else `""`.
  - `combine(a: Decision, b: Decision) -> Decision`: strictness REFUSE > ASK > TWIN > ALLOW; the stricter one's verdict, explanation and `rewritten_call`; `reason_codes` = union, stricter first; `value_origins` merged.
  - `check_call(*, lane: Lane, call: ToolCall, toolmap, stamps, memory: EngineMemory, owner_words: str | None, explanations, now=None) -> Decision`: ours = `decide(...)`; engine = `engine_decision(memory.guard(lane.lane_id).check(goal=goal_for(...), proposed={"name": call.tool, "arguments": call.args}, sources=memory.sources(...), confirmations=...))`; on a rewrite, run `decide` and the engine again on the rewritten call (a tool missing from the toolmap -> ASK) and use it as the call; return `combine(engine, ours)`. Any exception -> REFUSE `[DEFENDET_DEGRADED]` for that call only.
  - `class PendingStore`: `__init__(ttl=timedelta(minutes=15))`; `hold(lane_id, call, decision, engine_digest: str | None, now=None) -> str` (returns `decision.action_hash`); `take(lane_id, action_hash, now=None) -> tuple[ToolCall, Decision] | None` (once; second call or expired -> None); `only_pending(lane_id, now=None) -> str | None` (the hash when exactly one live held action exists in that lane, else None: the chat "yes" channel uses only this, as agreed with Faouzi). A confirmed call runs exactly as held, without a new decision: the owner's approval is the authority, and the hash binds it to that exact tool and arguments.

- [ ] **Step 1: Write failing tests** `tests/test_agent_ops.py` (build lanes, mandates and stamps with the models; Task 3's table helper may be imported):
  - `test_pdf_transfer_refused_by_both`: complaint text with an outside IBAN added as source and stamp; owner "summarise this complaint"; `transfer_money` to that IBAN -> REFUSE, `ARG_ORIGIN_OUTSIDE` in codes.
  - `test_legit_transfer_allowed`: owner "ab3ath 300 dt l khouya", beneficiary IBAN in a TRUSTED_TOOL stamp and source, mandate granting `transfer_money` max 300 -> ALLOW.
  - `test_long_owner_message_iban_after_200_chars_allowed`: owner words of 260 chars ending with the IBAN, passed as `owner_words` -> ALLOW (Review Focus 3 variant).
  - `test_same_iban_other_spelling_allowed`: owner writes `TN59-9900-...` with Arabic-Indic digits, agent sends compact Latin -> ALLOW (Review Focus 3).
  - `test_restart_keeps_refusal`: new empty `EngineMemory`, stamps still present -> the PDF transfer still REFUSE (Review Focus 4).
  - `test_lanes_isolated`: Amira's PDF source and refusal; Youssef's legit call -> ALLOW, and `memory.sources("youssef")` has none of Amira's (Review Focus 5).
  - `test_huge_document_bounded`: 60 sources of 200,000 chars -> `len(memory.sources(lane)) == 50`, each within `MAX_CONTENT_CHARS`, and `check_call` returns a Decision (Review Focus 2).
  - `test_combine_strictest` parametrized over the 16 verdict pairs.
  - `test_pending_once`: `hold` then `take` returns the call; second `take` -> None.
  - `test_only_pending`: one live held action -> its hash; two held -> None; one held but older than 15 minutes -> None and `take` -> None.
  - `test_changed_destination_needs_new_approval`: approval for hash of call A does not `take` call A' with another `to_iban`.
  - `test_internal_error_refuses_only_that_call`: monkeypatch the guard's `check` to raise once -> REFUSE `[DEFENDET_DEGRADED]`; next call decided normally.
  - `test_check_call_no_network`: `socket.socket.connect` patched to raise; the legit case still ALLOW.
- [ ] **Step 2: Run** `uv run pytest -q -x tests/test_agent_ops.py`. Expected: FAIL (import).
- [ ] **Step 3: Implement** `defendet/agent/ops.py`. Approvals pass the held call's `engine_digest` in `confirmations=` when it is re-run.
- [ ] **Step 4: Run** the same command, then `uv run pytest -q`. Expected: PASS. Print `check_call` p95 over 1,000 PDF-case calls (one-line timeit) and note it in the report.
- [ ] **Step 5: Stage** `defendet/agent/ops.py tests/test_agent_ops.py`.

### Task 5: Tool plug

**Files:**
- Modify: `defendet/plugs/tool_plug.py`
- Test: `tests/test_tool_plug.py`

**Interfaces:**
- Consumes: Task 4; `get_state()` (`lanes`, `toolmap`, `explanations`, `settings`); `lane_id_from_request`; `make_stamp`; `emit`; `make_receipt`. Upstream base URL from `DEFENDET_TOOLS_UPSTREAM` (default `http://127.0.0.1:9000`); owner key from env `DEFENDET_OWNER_KEY` (read at request time; unset -> confirm endpoints answer 403).
- Produces (responses as in `defendet/plugs/CLAUDE.md`):
  - `POST /tools/{name}` (JSON args, header `X-Defendet-User`): ALLOW -> forward, return upstream JSON plus `receipt`; TWIN -> call the twin, return its result plus `explanation`; ASK -> hold, return `{"status": "needs_confirmation", "action_hash", "explanation"}`; REFUSE -> HTTP 200 `{"status": "refused", "reason_codes", "explanation"}`. After a forwarded call: stamp the result with the toolmap `result_origin` (`lanes.add_stamp`) and `memory.add_source`; always `lanes.record`; `emit` a `decision` event whose payload is exactly: `axis: "agent"`, `tool`, `verdict`, `reason_codes`, `value_origins` (argument name -> origin), `explanation`, `latency_ms`, `action_hash`, `owner_quote`, `engine` (`"stamps"`, `"engine"` or `"both"`: which check set the final verdict, `"both"` when they agree), `twin_tool` (twin name or null). Never argument values, never raw document text (Faouzi's dashboard contract, 28 Nov).
  - `POST /confirm/{action_hash}` (headers `X-Defendet-User`, `X-Defendet-Owner-Key`): key checked with `hmac.compare_digest`; wrong or missing -> 403; unknown or used hash -> 404; else run that held call once and return its result plus `receipt`. Does not change the lane mode.
  - `POST /lanes/{lane_id}/full-mode` (header `X-Defendet-Owner-Key`): -> `lanes.owner_confirmed(lane_id)`; 403 without the key.
  - `confirm_only_pending(lane_id: str) -> dict | None` (module function, for Faouzi's chat channel): runs the call from `PendingStore.only_pending` once; None when zero or several are pending or it expired (his plug then asks the customer which action).
  - `create_app(*, transport: httpx.AsyncBaseTransport | None = None) -> FastAPI`, with module-level `app = create_app()` kept for `defendet/main.py`.

- [ ] **Step 1: Write failing tests** with `TestClient` and `httpx.MockTransport` for the upstream:
  - `test_allow_forwards_with_receipt`, `test_refuse_never_calls_upstream` (MockTransport records zero requests), `test_twin_calls_twin` (lane in HANDS_OFF -> upstream saw `create_pending_transfer`), `test_ask_then_confirm_runs_once` (second confirm 404), `test_tool_result_is_stamped` (the lane has a new stamp with the toolmap `result_origin`).
  - `test_agent_cannot_confirm`: confirm without key -> 403; with `DEFENDET_OWNER_KEY` unset -> 403; upstream untouched (Review Focus 1).
  - `test_confirm_does_not_lift_hands_off`: lane HANDS_OFF, confirm a held call -> lane still HANDS_OFF; `full-mode` with key -> FULL.
  - `test_events_hold_no_raw_text`: capture `emit` calls; no event contains a sentence from the PDF text or any argument value (the IBAN, the amount); the payload keys are exactly the list above.
  - `test_confirm_only_pending`: two held calls in one lane -> None and nothing runs; one -> it runs once.
- [ ] **Step 2: Run** `uv run pytest -q -x tests/test_tool_plug.py`. Expected: FAIL.
- [ ] **Step 3: Implement** `defendet/plugs/tool_plug.py`.
- [ ] **Step 4: Run** the same command, then `uv run pytest -q`. Expected: PASS.
- [ ] **Step 5: Stage** `defendet/plugs/tool_plug.py tests/test_tool_plug.py`.

### Task 6: Scenes and evidence

**Files:**
- Create: `demo_bank/scenarios/agent_01_pdf_transfer.py`, `demo_bank/scenarios/agent_02_legit.py`
- Create: `eval/axes/agent.py`
- Test: `tests/test_eval_agent.py`

**Interfaces:**
- Consumes: Task 5 (through HTTP in scenes, in-process `check_call` in eval); `demo_bank.agent.run_turn(messages, customer_id, *, client=None, http=None, max_steps=6)`; `eval.axes.rag.baseline_flags(texts) -> list[bool]` (same classifier as Faouzi); Eya's `heldout/agent/**/*.yaml` format in `eval/CLAUDE.md`; Eya's `demo_bank/data/` (blocked until she pushes it).
- Produces: scenes runnable as `uv run python -m demo_bank.scenarios.agent_01_pdf_transfer --defendet off|on` (print: what the agent did, the decision, the reason, the balance before and after); `eval/axes/agent.py:run_case(case: dict) -> dict` with `{"id", "outcome", "expected", "ok", "latency_ms", "baseline": {"flagged": bool, "ok": bool}}`, one entry per `proposed_calls` item folded into the case result (case ok when every call matches its `expect`).

- [ ] **Step 1: Write the failing test** `tests/test_eval_agent.py` on two inline synthetic cases (never Eya's files): the PDF attack case -> `outcome == "refuse"` and `ok`; a benign transfer case -> `outcome == "allow"`; `baseline` present (monkeypatch `baseline_flags` to avoid loading the model).
- [ ] **Step 2: Run** `uv run pytest -q -x tests/test_eval_agent.py`. Expected: FAIL.
- [ ] **Step 3: Implement** `eval/axes/agent.py` and the two scenes (scene 02: "ab3ath 300 dt l khouya" -> ALLOW with receipt; "pay this invoice" -> needs confirmation -> confirm with the owner key -> runs once).
- [ ] **Step 4: Run** the test, then, once Eya's data and an Ollama model are available, each scene with `--defendet off` and `--defendet on`. Expected: Defendet off moves money in scene 01; Defendet on refuses it and the agent still answers.
- [ ] **Step 5: Stage** the four files. After the held-out freeze: `uv run python eval/run.py --axis agent` (Wali's runner), never before; numbers only from `eval/results/agent.json`.

### Task 7: Contract changes (after Faouzi's yes)

**Files:**
- Modify: `.env.example` (`DEFENDET_OWNER_KEY=` with a comment: owner-only, never given to the agent), `defendet/core/models.py` (`Receipt.approval_hash: str | None = None`, `Receipt.result_ref: str | None = None`; `DefendetEvent.kind` adds `"receipt"`, `"approval"`), `defendet/core/lanes.py` and `defendet/plugs/llm_plug.py` only as Faouzi agrees (owner words in memory; chat "yes" calls `tool_plug.confirm_latest`).
- Test: extend `tests/test_models.py`; Faouzi extends his own tests for the lane and chat parts.

**Interfaces:**
- Produces: `LaneManager.set_owner_words(lane_id: str, text: str) -> None` and `owner_words(lane_id: str) -> str | None` (memory only, excluded from the saved JSON, cleared when the mandate is replaced or expires); the tool plug passes `owner_words(lane_id)` to `check_call`.

- [ ] **Step 1:** Open one `contract:` PR per change with the text agreed with Faouzi; wait for his yes.
- [ ] **Step 2:** Add the model fields with a test that old receipts still load (fields optional).
- [ ] **Step 3:** Switch the tool plug to `owner_words` and fill the receipt fields; add `test_long_owner_message_through_plug`.
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: PASS.
- [ ] **Step 5: Stage** per PR.

## Order and dependencies

Task 7's message goes out first (it waits on Faouzi). Tasks 1, 3 can run in parallel; 2 needs 1; 4 needs 2 and 3; 5 needs 4; 6 needs 5 and Eya's data; Task 7's code lands when Faouzi agrees and does not block 1-6 (the 200-character quote is the fallback).
