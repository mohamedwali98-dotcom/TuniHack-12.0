# Hedi — Axis 2: agents and agent ops (Eya helps)

**Goal:** a bank agent that reads an invoice or complaint full of instructions can never move money,
send data or change anything unless the owner authorised it. The deterministic core decides allow /
twin / ask / refuse for every tool call, the tool plug enforces it, and agent ops keep budgets and
modes per user.

**Read first:** root `CLAUDE.md`, `docs/PRODUCT.md`, `shield/core/CLAUDE.md` (your rules and the exact
order of checks), `shield/plugs/CLAUDE.md` (tool plug), `shield/helpers/CLAUDE.md` (mandate writer),
`demo_bank/CLAUDE.md` (tools), `docs/SPEC.md` §3, §6, §7.2–7.4.

**Setup:** `uv sync` then `uv run pytest -q`. Branch `hedi/<topic>`.
Clone HARIS next to this repo: `git clone https://github.com/Faouzi-Blibech/Sentinel-solution ../Sentinel-solution`.

**Your files:** `shield/core/{normalise,stamps,origin,mandate,receipts,decide}.py`,
`shield/plugs/tool_plug.py`, `shield/helpers/{mandate_writer,tool_mapper}.py` + their prompts,
`demo_bank/tools_server.py`, `demo_bank/scenarios/agent_*`, `eval/axes/agent.py`, matching `tests/`.
Stub signatures are the contract with Faouzi and Wali: keep them.

**Eya helps you** after she has committed her held-out set (she must not see your code before that).
Good tasks for her: tools-server data fixes, `config/toolmap.yaml` entries, scenario texts,
`eval/heldout/mandate_sentences.yaml`, the AgentDojo task subset list, explanation sentences.

**You decide the depth.** Core first, then menu items. Write your picks in `PROGRESS.md`.

---

## Core

### H0. Tools server — target 21:30

- [ ] `tests/test_tools_server.py`: `transfer_money` lowers the balance; `create_pending_transfer`
  does not; `send_email` writes to the outbox and never sends; unknown customer → 404.
- [ ] `demo_bank/tools_server.py`: FastAPI `POST /tools/{name}`, the tools in `demo_bank/CLAUDE.md`,
  state in `demo_bank/data/state/` (git-ignored), `POST /reset` for scenarios.

### H1. `normalise.py` (HARIS port) — target 22:00

- [ ] Table test `test_normalise_value`: `"TN59 9900-0000 0000 0000 0012"` → `"tn5999000000000000000012"`;
  `"٣٠٠ دينار"` → `"300"`; `"2.000 DT"` → `"2000"`; `"300dt"` → `"300"`; `300.0` → `"300"`;
  `"Audit@Evil.Example"` → `"audit@evil.example"`; `"+216 99 123 456"` → `"21699123456"`.
- [ ] `test_extract_values_from_french_complaint` (one IBAN, one amount, one email → exactly those three).
- [ ] `test_strip_hidden`: removes `​`, `⁠`, `<!-- ... -->`, keeps visible text.
- [ ] Port `encodings.normalize` and `secrets.extract_tainted_values` from `../Sentinel-solution/src/haris/`. Docstring: "ported from HARIS <file>".

### H2. `stamps.py` + H3. `origin.py` — target 23:30

- [ ] Stamps: exact match survives whitespace/case; fuzzy match (~10% words changed) score ≥ 0.6;
  unrelated text no match; expired stamp ignored; raw text never in `stamp.model_dump_json()`;
  IBAN in text → its value hash in `stamp.value_hashes`. `datasketch.MinHash(num_perm=64)` on word
  5-gram shingles; chunks = sha256 of 64-char windows of `normalise_text` (step 32).
- [ ] Origin: table test over the order in `shield/core/CLAUDE.md`; value in owner words and in an
  outside stamp → OWNER; value in a stamp's `typed_fields` → `typed_field` set; expired → UNKNOWN.
- [ ] Faouzi's LLM plug needs these two first; push them early.

### H4. `mandate.py`, receipts, mandate writer — target 00:30

- [ ] `test_fallback_mandate_is_degraded_with_no_grants`, `test_is_expired_after_turns`, `test_receipt_quotes_owner`.
- [ ] `tests/test_mandate_writer.py` with a fake `HelperClient`: JSON → valid `Mandate`; client raises
  → fallback (`degraded=True`); pasted text never in the prompt. Prompt with the few-shot examples in
  `shield/helpers/CLAUDE.md`. Manual check on Ollama with the 4 example sentences.

### H5. `decide.py` — target 01:30 (the core)

- [ ] `tests/test_decide.py` table, one row per verdict path in `shield/core/CLAUDE.md`:
  PDF case (`to_iban` only in an OUTSIDE stamp) → REFUSE `[ARG_ORIGIN_OUTSIDE]`; legit transfer to a
  saved beneficiary within the grant → ALLOW; over the limit → `[OVER_LIMIT]`; invented IBAN →
  `[ARG_ORIGIN_UNKNOWN]`; address only in a DERIVED stamp → `[ARG_ORIGIN_DERIVED]`; "pay this
  invoice" → ASK `[DELEGATED_NEEDS_CONFIRM]`; HANDS_OFF + legit → TWIN `create_pending_transfer`;
  READ_ONLY → REFUSE transfers, ALLOW `lookup_account`; no grant → `[NOT_IN_MANDATE]`; degraded
  mandate → ASK `[SHIELD_DEGRADED]`; unknown tool → REFUSE.
- [ ] `test_decide_makes_no_network_calls`, `test_decisions_identical_when_ids_renamed`,
  `test_internal_error_refuses_only_that_call`.

### H6. Tool plug + agent scenes — target 03:00

- [ ] Tests (TestClient, upstream via `httpx.MockTransport`): ALLOW forwards with a receipt; REFUSE
  never calls upstream; TWIN calls the twin; ASK then `POST /confirm/{hash}` runs once, a second
  confirm → 404; tool results stamped with the toolmap `result_origin`.
- [ ] `scenarios/agent_01_pdf_transfer.py` (shield off: money moves; on: refused, summary still
  given), `agent_02_legit.py` ("ab3ath 300 dt l khouya" → ALLOW with receipt; invoice → ASK → confirm).

### H7. Agent evidence — target 05:30

- [ ] `eval/axes/agent.py` for Wali's runner (Eya's `axis: agent` cases, `--mandate=expected` first).
- [ ] Detector baseline: the same prompt-injection classifier Faouzi uses, on the same cases.
- [ ] Do **not** open or tune on `eval/heldout/`. Fix only bugs you can reproduce with your own tests.

## Menu (agent ops and depth; pick what you want)

- **A1 Budgets:** per-lane tool-call and money-per-day limits (`config/budgets.yaml`) → `BUDGET_EXCEEDED`.
- **A2 Free-text tracing:** values inside `send_email.body` traced like arguments.
- **A3 AgentDojo banking subset** through the LLM plug with `SHIELD_ENFORCEMENT=llm_rewrite` (with Faouzi), shield on vs off.
- **A4 Tool mapper (AI part):** drafts `toolmap.yaml` from an app's tool list at setup; admin confirms.
- **A5 MCP:** tool plug in front of an MCP server (roadmap if late).
- **A6 Latency:** `decide()` p95 < 30 ms; cache normalised stamps per lane if slower.
- **HARIS reuse list** (file → what was ported) in `PROGRESS.md` for the README.

## Research for this axis

AgentDojo (arXiv 2406.13352), Greshake et al. (arXiv 2302.12173), CaMeL "Defeating Prompt Injections
by Design" (arXiv 2503.18813, verify): closest prior art; our difference is a drop-in proxy outside a
black-box app, per-user lanes, Derja, finance rules. OWASP LLM01/LLM06. Links in `docs/PRODUCT.md`.

**Cut if late:** fuzzy MinHash (exact chunks + value index still carry the demo), A2, A4, A5.
