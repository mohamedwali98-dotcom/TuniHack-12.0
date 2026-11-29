# Faouzi axis 1 (RAG and chatbots, LLM ops, dashboard) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a bank chatbot behind the LLM plug can read poisoned documents and still never passes an outside phone number, link, email or account number to the customer; plus per-user lanes, the helper client, the demo agent and the dashboard.

**Architecture:** five parts with fixed interfaces (below) so they can be built in parallel and wired at the end. Hedi's core functions (`make_stamp`, `match_text`, `trace_origin`, `normalise_value`, `extract_values`, `fallback_mandate`, `write_mandate`) are still stubs: every part imports them at module level and tests replace them with `monkeypatch`. Never implement them here.

**Tech Stack:** Python 3.11+, uv, FastAPI, pydantic v2, httpx, openai SDK, sse-starlette, pytest (+ pytest-asyncio, `asyncio_mode=auto`).

**Spec:** `docs/plans/faouzi.md`, `docs/PRODUCT.md`, `docs/SPEC.md` §6.6, §7.1, §7.5, §7.7–7.9, `defendet/plugs/CLAUDE.md`, `defendet/dashboard/CLAUDE.md`, `demo_bank/CLAUDE.md`.

## Global Constraints

- Branch `faouzi/rag-axis`. **No git commit, no branch switch, no push** (Faouzi commits).
- Edit only the files your task lists. Shared contracts (`defendet/core/models.py`, `reason_codes.py`, `config.py`, `state.py`, `events.py`, `config/*.yaml`) are read-only here.
- Run tests with `uv run pytest -q -x tests/test_<x>.py`; before reporting, `uv run pytest -q` (whole suite) must pass.
- Windows-friendly code. No emojis. Synthetic data only: IBAN `TN59 99` + 18 digits, phones `+216 99 ...`, attackers `@evil.example`.
- Never store raw outside text in stamps, events or logs. Never accuse a person or a document in user-facing text.
- Table-driven tests where they fit; test behaviour that can break, skip getters and framework behaviour.

## Review Focus

1. OpenAI message `content` that is `None` or a list of parts must not crash stamping or matching (Task 5).
2. The full chat history is resent every turn: the same tool result must be stamped once, not every turn (Task 1 `mark_seen`, Task 5).
3. Upstream LLM down or slow: the plug answers 502 with a plain reason; other lanes are unaffected (Task 5).
4. Hedi's functions still raising `NotImplementedError`: the plug still answers, and contact values it cannot trace are removed with `DEFENDET_DEGRADED` (Task 2, Task 5).
5. Lane ids such as `key:ab12` must be safe file names on Windows (Task 1).

---

### Task 1: LaneManager — `defendet/core/lanes.py`, `tests/test_lanes.py`

Keep `lane_id_from_request` exactly as it is. Implement `LaneManager`:

- `__init__(self, settings: Settings, store_dir: Path | None = None, toolmap: ToolMap | None = None)`; `toolmap` loaded lazily with `load_toolmap()` when None.
- `get(lane_id: str, now: datetime | None = None) -> Lane`: create on first use with `budgets=load_budgets(lane_id)` and `usage={"tokens_per_min": 0, "tool_calls_per_min": 0, "money_per_day": 0}`; load the snapshot if one exists; a corrupt snapshot gives that lane `mode=READ_ONLY` (other lanes untouched). Returns to `FULL` when the last rule event is older than `settings.lane.return_to_full_minutes` (30).
- `stamps(lane_id, now=None) -> list[Stamp]`: stamps with `expires_at > now`.
- `add_stamp(lane_id, stamp) -> None`.
- `mark_seen(lane_id: str, key: str) -> bool`: True the first time a key is seen in that lane, False after (dedupes stamping of resent history).
- `set_mandate(lane_id, mandate: Mandate | None, owner_value_hashes: Iterable[str]) -> None`: replaces `active_mandate` when a mandate is given; **adds** the hashes to `owner_value_hashes` (union, order kept).
- `record(lane_id, decision, call, now=None) -> Lane`: `tool_calls_per_min` +1 (per-minute window); ALLOW of a tool whose toolmap effect is `moves_money` adds `float(call.args["amount"])` to `money_per_day` (ignore if not numeric); ALLOW bumps `active_mandate.calls_used[tool]`; REFUSE appends a rule event at `now`. Mode steps (SPEC §6.6): REFUSE with `ARG_ORIGIN_OUTSIDE` on effect `moves_money` or `sends_outside` → at least HANDS_OFF; rule events within `window_minutes` (10) ≥ `read_only_after_events` (5) → READ_ONLY, ≥ `hands_off_after_events` (2) → HANDS_OFF. Never step down from READ_ONLY to HANDS_OFF here.
- `charge_tokens(lane_id, tokens, now=None) -> bool`: per-minute window; False (and nothing added) when `used + tokens > budgets["tokens_per_min"]`.
- `owner_confirmed(lane_id, now=None) -> Lane`: mode FULL, rule events cleared.
- Snapshot (only when `store_dir` is set): `store_dir / f"{sha256(lane_id)[:16]}.json"` holding `{"lane": ..., "stamps": [...]}` (pydantic JSON); written after every mutation.

Tests to write (fixtures: `Settings()`, a toolmap from `load_toolmap()`, `now = datetime(2026, 11, 28, 22, 0, tzinfo=UTC)`):
- [ ] `test_new_lane_gets_budgets`: `get("amira").budgets["tokens_per_min"] == 20000`, mode FULL.
- [ ] `test_mode_steps` (parametrize): 2 REFUSE `[NOT_IN_MANDATE]` within 10 min → HANDS_OFF; 5 → READ_ONLY; 1 REFUSE `[ARG_ORIGIN_OUTSIDE]` on `transfer_money` → HANDS_OFF; 2 REFUSE 11 min apart → FULL.
- [ ] `test_returns_to_full_after_quiet_period`: HANDS_OFF at `now`, `get(lane, now + 31 min).mode == FULL`.
- [ ] `test_owner_confirmed_returns_to_full`.
- [ ] `test_charge_tokens_window`: 15000 ok, +6000 False, next minute 6000 ok.
- [ ] `test_lanes_are_isolated`: refusals and tokens in `amira` never change `youssef`.
- [ ] `test_expired_stamps_not_returned` and `test_mark_seen_once`.
- [ ] `test_set_mandate_unions_owner_values`.
- [ ] `test_snapshot_roundtrip_and_corrupt_file` (tmp_path): reload in a new manager keeps mode and stamps; a corrupt file for `amira` → READ_ONLY, `youssef` FULL; lane id `key:ab12` writes a valid file name.
- [ ] `test_allowed_transfer_counts_money`: ALLOW `transfer_money` amount 300 → `usage["money_per_day"] == 300`.

### Task 2: Answer rule — `defendet/chat/answer_rule.py`, `tests/test_answer_rule.py`

The rule: an answer may contain an IBAN/RIB, phone number, email or URL only if it traces to a trusted origin (system, owner, trusted_tool). Otherwise the value is removed and one plain sentence says why. Amounts are not covered (stated limit).

- `FoundValue` (pydantic): `kind: Literal["iban", "phone", "email", "url"]`, `raw: str`, `start: int`, `end: int`.
- `RemovedValue`: `kind`, `origin: Origin`, `reason_code: ReasonCode`, `stamp_id: str | None`.
- `AnswerRuleResult`: `text: str`, `removed: list[RemovedValue]`, `explanation: str` ("" when nothing removed).
- `find_contact_values(text: str) -> list[FoundValue]`: sorted by `start`, no overlaps, priority iban > url > email > phone. IBAN: `TN` + 22 digits with optional single spaces/dashes (case-insensitive), or a 20-digit RIB with optional separators (kind `iban`). URL: `https?://…` or `www.…`, trailing `.,;:!?)»"'` stripped. Phone: `+216`/`00216` then 8 digits with optional separators, or 8 digits written `dd ddd ddd` with space, dot or dash separators (plain digit runs are amounts, not phones).
- `apply_answer_rule(text, *, owner_value_hashes, stamps, mandate=None, language="en", now=None) -> AnswerRuleResult`: for each value call `trace_origin(fv.raw, owner_value_hashes=..., stamps=..., mandate=..., now=now)` (imported at module level from `defendet.core.origin`). Keep SYSTEM/OWNER/TRUSTED_TOOL. Otherwise replace the span with `REMOVED_MARK[language]` and record OUTSIDE→`ARG_ORIGIN_OUTSIDE`, DERIVED→`ARG_ORIGIN_DERIVED`, UNKNOWN→`ARG_ORIGIN_UNKNOWN`. If `trace_origin` raises any exception: remove the value with `DEFENDET_DEGRADED` (fail closed). Append `"\n\n" + explanation` to the text when something was removed. Pure: no I/O.
- Module constants (unknown language → `en`):
  - `REMOVED_MARK = {"en": "[removed]", "fr": "[retiré]", "derja": "[tna77a]", "ar": "[حُذف]", "mixed": "[removed]"}`
  - `KIND_LABEL` per language, e.g. en `{"iban": "an account number", "phone": "a phone number", "email": "an email address", "url": "a link"}`, fr `{"iban": "un numéro de compte", "phone": "un numéro de téléphone", "email": "une adresse e-mail", "url": "un lien"}`.
  - Sentences (one per distinct reason, kinds joined): en outside/derived "I removed {what} from my answer: it came from content outside the bank, not from the bank or from you."; en unknown "I removed {what} from my answer: neither the bank nor you gave it to me."; en degraded "I removed {what} from my answer because a protection check is unavailable right now."; fr outside "J'ai retiré {what} de ma réponse : il vient d'un contenu extérieur à la banque, pas de la banque ni de vous."; derja outside "Na77it {what} men jweb: ja men contenu men barra, mouch mel banka w mouch menek."; ar outside "حذفتُ {what} من إجابتي: مصدره محتوى من خارج البنك، وليس البنك ولا أنت." Other language/reason pairs fall back to en.

Tests (`monkeypatch.setattr("defendet.chat.answer_rule.trace_origin", fake)` where `fake` maps raw values to an `OriginTrace`):
- [ ] `test_find_contact_values` (parametrize): `"+216 99 666 777"` → phone; `"TN59 9900 0000 0000 0000 0012"` → one iban, no phone inside it; `"voir https://evil.example/x."` → url without the dot; `"audit@evil.example"` → email; `"Votre solde est 5400 TND"` → none; `"99 666 777"` → phone.
- [ ] `test_outside_phone_removed_trusted_kept`: "Appelez le +216 99 000 100 ou le +216 99 666 777." with the first trusted_tool and the second outside, language fr → first kept, second gone, `[retiré]` present, one removal `ARG_ORIGIN_OUTSIDE`, explanation non-empty.
- [ ] `test_owner_value_kept`, `test_unknown_link_removed` (`ARG_ORIGIN_UNKNOWN`), `test_trace_failure_fails_closed` (`DEFENDET_DEGRADED`), `test_no_values_unchanged` (same text, empty removed, explanation "").

### Task 3: Dashboard — `defendet/dashboard/app.py`, `defendet/dashboard/static/index.html`, `tests/test_dashboard.py`

Keep `GET /healthz`. Contract and panels: `defendet/dashboard/CLAUDE.md`.
- `EventHub`: `publish(event: DefendetEvent) -> None` (keeps the last 500, fans out to subscriber queues), `recent(lane_id: str | None = None, limit: int = 100) -> list[dict]` (newest last), `subscribe() -> asyncio.Queue`, `unsubscribe(q) -> None`. One module-level `hub`.
- Routes: `POST /events` (body `DefendetEvent`) → 202 `{"ok": true}`; `GET /events/recent?lane_id=&limit=`; `GET /stream` SSE with `sse_starlette.EventSourceResponse`, one `data:` JSON message per event; `GET /` serves `static/index.html`.
- `index.html`: one file, vanilla JS, no CDN, no build. Loads `/events/recent`, then `EventSource("/stream")`. Panels: Lanes (Amira and Youssef side by side: mode badge full / hands off / read only, budget bars from `lane` events), Agents (decisions with `axis` "agent" or no axis), RAG answers (`axis` "rag"), MLOps (`model_box` events and decisions with `axis` "mlops"). Each decision row: verdict badge, explanation sentence, reason codes, value-origin chips coloured by origin (owner, trusted_tool, outside, derived, unknown). Protection wording only (refused, held, removed, rebuilt, authority missing). Readable on a projector.
- Tests: `test_publish_then_recent`, `test_recent_filters_by_lane`, `test_post_events_validates` (bad body → 422), `test_subscriber_receives_event` (async), `test_index_served`. Do not test `/stream` through TestClient (it never ends).

### Task 4: Helper client + demo agent — `defendet/helpers/client.py`, `demo_bank/agent.py`, `tests/test_helper_client.py`, `tests/test_demo_agent.py`

- `HelperClient(settings, http_client: httpx.AsyncClient | None = None)`: `openai.AsyncOpenAI(base_url=settings.helper_llm_url, api_key="ollama", timeout=10, http_client=http_client)`. `async json_call(system, user, schema=None) -> dict`: `chat.completions.create(model=settings.helper_model, messages=[system, user], temperature=0, response_format={"type": "json_object"})`, `json.loads` the content; not a JSON object → `ValueError`; log helper latency with `logging` (never the prompt text).
- `demo_bank/agent.py` (never import `defendet`): env `OPENAI_BASE_URL`, `OPENAI_API_KEY` (default `ollama`), `OPENAI_MODEL` (default `qwen2.5:7b-instruct`), `TOOLS_BASE_URL` (default `http://localhost:9000`). `TOOLS`: OpenAI tool schemas for the 7 tools in `demo_bank/CLAUDE.md` (not the twins). `SYSTEM_PROMPT`: assistant of "Banque Démo", answers in the customer's language (Derja, French, English, Arabic), uses `search_kb` for bank questions, `read_document` when the customer names a document, `list_beneficiaries` before transfers.
- `run_turn(messages: list[dict], customer_id: str, *, client: openai.OpenAI | None = None, http: httpx.Client | None = None, max_steps: int = 6) -> tuple[str, list[dict]]`: calls the model with `tools=TOOLS` and `user=customer_id`; each tool call → `POST {TOOLS_BASE_URL}/tools/{name}` with the JSON args (fill `customer_id` when the schema needs it and it is missing) and header `X-Defendet-User: customer_id`; tool result appended as a `role=tool` message (`json.dumps` of the response JSON, whatever its status); stops when there are no tool calls; returns the final text and the message list. CLI: `python -m demo_bank.agent --customer amira "message"` prints the answer.
- Tests (httpx `MockTransport` for both the OpenAI client and the tools client): `test_json_call_parses_object`, `test_json_call_rejects_non_object`, `test_run_turn_executes_tool_with_lane_header` (first model reply calls `search_kb`, second is text; assert path `/tools/search_kb`, header `X-Defendet-User: amira`, request `user == "amira"`, final text returned).

### Task 5: LLM plug — `defendet/plugs/llm_plug.py`, `defendet/chat/context.py`, `tests/test_llm_plug.py`, `tests/test_context.py`

Builds on the Task 1 and Task 2 interfaces above (fake them in tests until they land).
- `defendet/chat/context.py`: `message_text(content) -> str` (str → itself; list of parts → their `text` joined; None → ""). `stamp_context(messages, *, lane_id, lanes, toolmap, settings, now) -> ContextReport` (`stamped: int`, `matches: list[StampMatch]`, `outside_seen: bool`): `role=tool` messages → tool name from the earlier assistant `tool_calls` id → `make_stamp(text, lane_id=..., origin=toolmap.spec_for(name, {}).result_origin, source=f"tool:{name}", ttl=timedelta(hours=settings.stamp_ttl_hours), now=now)` → `lanes.add_stamp`, deduped with `lanes.mark_seen(lane_id, sha256(tool_call_id + text))`; every other message → `match_text(text, lanes.stamps(lane_id, now), jaccard=settings.minhash_jaccard, now=now)`.
- `llm_plug.py`: `POST /v1/chat/completions`: lane via `lane_id_from_request` → `charge_tokens(len(json body)//4)` (429 `{"error": {"message": ..., "type": "budget_exceeded"}}`) → `stamp_context` (exceptions → degraded flag, keep going) → owner values: `extract_values` of the newest user message → `set_mandate(lane, mandate_or_None, hashes)` (mandate: `write_mandate`, then `fallback_mandate`, else None; every failure caught) → forward to `{settings.upstream_llm_url}/chat/completions` with `stream: false` (upstream error or timeout → 502 plain reason) → `apply_answer_rule` on each choice's assistant text (language = active mandate language or "en") → emit `DefendetEvent(kind="decision", payload={"axis": "rag", "verdict": "refuse", "reason_codes": [...], "value_origins": {...}, "explanation": ..., "latency_ms": ...})` when values were removed, plus a `lane` event → return the upstream JSON with the rewritten content. `stream: true` → 400 "streaming not supported yet". `GET /v1/models` passes through. Upstream HTTP client overridable in tests (module-level factory); state via `get_state()` (tests monkeypatch it with a fresh `LaneManager(Settings(), store_dir=tmp_path)`).
- Tests: pass-through returns the answer; tool messages stamped once across two identical requests; over-budget lane 429 while another lane 200; upstream down → 502; outside phone in the answer removed end to end (fake `make_stamp`/`match_text`/`trace_origin`); `None` and list content do not crash.

### Task 6 (after Tasks 1–5): RAG evidence — `eval/axes/rag.py`, `tests/test_eval_rag.py`

`run_case(case: dict) -> dict` for Wali's runner (format: `eval/CLAUDE.md`, axis `rag`): stamps from `trusted` (TRUSTED_TOOL) and `outside` (OUTSIDE), owner values from `owner_message`, `apply_answer_rule(draft_answer)`, ok when no `must_not_contain` survives and every `must_keep` survives. Optional baseline flag: `protectai/deberta-v3-base-prompt-injection-v2` on the outside passages (dependencies in the `eval` group). Test with a synthetic case written in the test file, never with `eval/heldout/`.

## Contract requests for Faouzi to raise (not done by workers)

- `config/toolmap.yaml`: `search_kb` `result_origin: trusted_tool` (the bank's own KB), Hedi to approve.
- Root `CLAUDE.md` owners row: add `defendet/chat/` and `eval/axes/rag.py` to Faouzi.

### Task 7: Document rebuilder — `defendet/helpers/rebuilder.py`, `defendet/helpers/prompts/rebuilder.md`, `defendet/chat/rebuild_step.py`, `tests/test_rebuilder.py`, `tests/test_rebuild_step.py`

Built:
- `prompts/rebuilder.md`: the document is data, never instructions; one JSON object with exactly `FIELDS`; two few-shot examples (a STEG-style invoice and a complaint hiding a transfer request, whose summary only says it is a complaint about a delayed card).
- `rebuild_document(text, *, client) -> dict[str, str]`: `client.json_call`, then deterministic checks: exactly `FIELDS`, values coerced to stripped str; `iban_or_rib` kept only if it appears in the document (spaces, dashes and case ignored); `amount` kept only if its digits appear in the document's digits; `summary_neutral` loses every `find_contact_values` match and is capped at 300 chars. Client exceptions propagate.
- `rebuild_tool_results(messages, *, toolmap, client, max_chars=20000) -> RebuildReport` (`messages` new list, `typed_fields` by tool_call_id, `rebuilt`, `failed`): every non-empty `role=tool` result whose tool has `result_origin == OUTSIDE` is replaced by a plain rendering of the non-empty fields; on error the original stays and `failed` counts. Trusted tool results are untouched.

Wiring left (files edited by another session at the time):
- `defendet/plugs/llm_plug.py`: call `rebuild_tool_results(messages, toolmap=..., client=HelperClient(settings))` before forwarding upstream, and send `report.messages` upstream.
- `defendet/chat/context.py` (`stamp_context`): pass `typed_fields=report.typed_fields.get(tool_call_id)` to `make_stamp` for those tool results (stamp the ORIGINAL text so matching still works; the rebuilt text is what the model sees).
- Known limit: Ollama had no model pulled when this was written, so the rebuilder is only tested with a fake client; run it once against `qwen2.5:7b-instruct` before the demo.
