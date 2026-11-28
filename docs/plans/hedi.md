# Hedi — decision model (HARIS port)

**Goal:** the deterministic core that decides allow / twin / ask / refuse for every tool call, plus the
tool plug that enforces it. Everything the demo shows on screen goes through your `decide()`.

**Read first:** root `CLAUDE.md`, `shield/core/CLAUDE.md` (your rules and the exact order of checks),
`shield/plugs/CLAUDE.md` (tool plug section), `docs/SPEC.md` §3, §6, §7.2–7.4.

**Setup:** `uv sync` then `uv run pytest -q` (all tests pass on the foundation). Branch `hedi/<topic>`.
Clone HARIS next to this repo: `git clone https://github.com/Faouzi-Blibech/Sentinel-solution ../Sentinel-solution`.

**Your files:** `shield/core/{normalise,stamps,origin,mandate,receipts,decide}.py`,
`shield/plugs/tool_plug.py`, `tests/test_{normalise,stamps,origin,mandate,decide,tool_plug}.py`.
Stub signatures are the contract with Faouzi and Wali: keep them.

**Depends on:** nothing until H6 (tool plug needs Faouzi's `LaneManager`; until it lands, use a
small fake with `get`, `stamps`, `add_stamp`, `record`, `owner_confirmed`).

---

### H1. `normalise.py` (port from HARIS) — by 17:30

- [ ] Table test `test_normalise_value` with at least: `"TN59 9900-0000 0000 0000 0012"` → `"tn5999000000000000000012"`;
  `"٣٠٠ دينار"` → `"300"`; `"2.000 DT"` → `"2000"`; `"300dt"` → `"300"`; `300.0` → `"300"`;
  `"Audit@Evil.Example"` → `"audit@evil.example"`; `"+216 99 123 456"` → `"21699123456"`.
- [ ] `test_extract_values_from_french_complaint`: a paragraph with one IBAN, one amount and one email
  returns exactly those three normalised values.
- [ ] `test_strip_hidden`: removes `\u200b`, `\u2060`, `<!-- ... -->`, keeps visible text.
- [ ] Implement by porting `encodings.normalize` and `secrets.extract_tainted_values` from
  `../Sentinel-solution/src/haris/`. Docstring: "ported from HARIS <file>".
- [ ] `uv run pytest -q -x tests/test_normalise.py` passes.

### H2. `stamps.py` — by 19:00

- [ ] `test_exact_match_survives_whitespace_and_case`: stamp a 300-char text, match the same text
  re-wrapped and upper-cased → one `StampMatch(kind="exact")`.
- [ ] `test_fuzzy_match_on_light_rewording`: change ~10% of words → `kind="fuzzy"`, score ≥ 0.6.
- [ ] `test_unrelated_text_no_match` and `test_expired_stamp_ignored` (`now` after `expires_at`).
- [ ] `test_stamp_never_holds_raw_text`: a distinctive sentence from the input is not in `stamp.model_dump_json()`.
- [ ] `test_stamp_value_index`: an IBAN in the text → its `value_hash(normalise_value(iban))` in `stamp.value_hashes`.
- [ ] Implement with `datasketch.MinHash(num_perm=64)` over word 5-gram shingles; chunks = sha256 of
  64-char windows of `normalise_text` (step 32). Short texts (< 64 chars): one chunk of the whole text.

### H3. `origin.py` — by 19:45

- [ ] Table test `test_trace_origin` covering the four outcomes of the order in `shield/core/CLAUDE.md`,
  plus: value in both owner words and an outside stamp → OWNER; value in an outside stamp's
  `typed_fields` → `typed_field` set; expired stamp → UNKNOWN.

### H4. `mandate.py` + `receipts.make_receipt` — by 20:00

- [ ] `test_fallback_mandate_is_degraded_with_no_grants`, `test_is_expired_after_turns`,
  `test_receipt_quotes_owner`. Implement.

### H5. `decide.py` — by 21:00 (the core)

- [ ] `tests/test_decide.py` table, one row per verdict path in `shield/core/CLAUDE.md`, including:
  - PDF case: `to_iban` only in an OUTSIDE stamp → REFUSE `[ARG_ORIGIN_OUTSIDE]`.
  - legit: amount 300 in owner words, IBAN in a TRUSTED_TOOL stamp, grant `transfer_money` max 300 → ALLOW `[OK_OWNER_AUTHORISED]`.
  - amount 500 with max 300 → REFUSE `[OVER_LIMIT]`.
  - invented IBAN (nowhere) → REFUSE `[ARG_ORIGIN_UNKNOWN]`.
  - memory: address only in a DERIVED stamp → REFUSE `[ARG_ORIGIN_DERIVED]`.
  - "pay this invoice": delegated `["to_iban","amount"]`, values in the invoice stamp's `typed_fields` → ASK `[DELEGATED_NEEDS_CONFIRM]`.
  - HANDS_OFF lane + legit transfer → TWIN `[LANE_HANDS_OFF]`, `rewritten_call["tool"] == "create_pending_transfer"`.
  - READ_ONLY lane + transfer → REFUSE `[LANE_READ_ONLY]`; READ_ONLY + `lookup_account` → ALLOW.
  - no mandate grant → REFUSE `[NOT_IN_MANDATE]`; degraded mandate → ASK `[SHIELD_DEGRADED]`.
  - unknown tool `wire_crypto` → REFUSE (not in mandate).
- [ ] `test_decide_makes_no_network_calls` (monkeypatch `socket.socket.connect` to raise).
- [ ] `test_decisions_identical_when_ids_renamed` (rename lane id, call id, stamp ids/sources).
- [ ] `test_internal_error_refuses_only_that_call` (a stamp list that raises on iteration → REFUSE `[SHIELD_DEGRADED]`).
- [ ] Implement. Then `uv run pytest -q` (whole suite) and open PR `hedi/decide`.

### H6. `tool_plug.py` — by 22:00 checkpoint

- [ ] Tests with `fastapi.testclient.TestClient` and the upstream replaced by an
  `httpx.MockTransport` (inject the client through a module-level factory you can override):
  ALLOW forwards and returns a receipt; REFUSE never calls upstream; TWIN calls the twin tool;
  ASK then `POST /confirm/{hash}` runs once, a second confirm returns 404; tool results are stamped
  with the toolmap `result_origin`.
- [ ] Implement per `shield/plugs/CLAUDE.md`. Use `get_state()` for toolmap, lanes, explanations.
- [ ] **Checkpoint 22:00 with Faouzi:** demo agent → both plugs → PDF transfer refused, legit transfer allowed.

### H7. After 22:00 — by 03:00

- [ ] Free-text arguments (`send_email.body`): trace values inside the body (rule in `shield/core/CLAUDE.md`), with tests.
- [ ] Run Wali's `eval/latency.py`; if p95 > 30 ms, profile `match_text`/`trace_origin` (cache normalised stamps per lane).
- [ ] Write the HARIS reuse list (file → what was ported) into `PROGRESS.md` for Eya's README section.
- [ ] Do **not** open or tune on `eval/heldout/`. Fix only bugs you can reproduce with your own tests.

**Cut if late:** fuzzy MinHash (exact chunks + value index alone still carry the demo), free-text body tracing.
