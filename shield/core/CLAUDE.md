# shield/core — the decision model

Owner: **Hedi**, axis 2 agents (everything here except `lanes.py`, which is Faouzi's). Spec: `docs/SPEC.md` §3, §6, §7.3, §7.4.
Faouzi's LLM plug (axis 1, RAG) also calls `make_stamp`, `match_text`, `trace_origin` and `extract_values`; push them early.
Task list: `docs/plans/hedi.md`.

## What lives here

| File | Status | What it does |
|---|---|---|
| `models.py` | done, shared contract | every pydantic model (SPEC §6) |
| `reason_codes.py` | done, shared contract | the 14 codes, `MEANING`, `render_explanation()` |
| `receipts.py` | `action_hash` done; `make_receipt` stub | confirmation binding, receipts |
| `normalise.py` | `value_hash` done; rest stub | text and value normalisation, value extraction |
| `stamps.py` | stub | make and match origin stamps (hashes only) |
| `origin.py` | stub | `trace_origin()`: where did this argument value come from |
| `mandate.py` | stub | owner hash, fallback mandate, expiry |
| `decide.py` | stub | the decision core |
| `lanes.py` | Faouzi | lane manager |

Signatures and docstrings in the stubs are the contract. Keep them; fill the bodies.

## Hard rules for this folder

- `decide()` and `trace_origin()` are **pure**: no network, no disk, no model calls, no clock
  reads except the `now` argument (default `datetime.now(timezone.utc)` when None).
- `decide()` never mutates the lane. The plug calls `LaneManager.record()` afterwards.
- Never branch on scenario names, file names, ids or expected outcomes.
- Stamps keep hashes and typed fields only. No raw outside text in any model, log or event.
- Target: `decide()` < 30 ms p95 (Wali measures it with `eval/latency.py`).
- Track rules from the root `CLAUDE.md` apply to comments and strings: describe protection, never accuse a person or a document.

## decide() in order (SPEC §7.3)

```
spec = toolmap.spec_for(call.tool, call.args)          # unknown tool: consequential, all args sensitive
lane.mode == READ_ONLY and spec.effect != read       -> REFUSE [LANE_READ_ONLY]
budget exceeded (tool_calls_per_min; money_per_day for moves_money: usage + amount > budget)
                                                     -> REFUSE [BUDGET_EXCEEDED]
spec.effect == read                                  -> ALLOW  [OK_OWNER_AUTHORISED]
mandate = lane.active_mandate; grant = mandate.find(tool) if mandate else None
grant is None and mandate and mandate.degraded       -> ASK    [SHIELD_DEGRADED]
grant is None                                        -> REFUSE [NOT_IN_MANDATE]
mandate.calls_used[tool] >= grant.max_calls          -> REFUSE [OVER_LIMIT]
for arg in spec.sensitive_args:
    t = trace_origin(call.args[arg], owner_value_hashes=lane.owner_value_hashes, stamps=stamps, mandate=mandate)
    OUTSIDE/DERIVED: arg in mandate.delegated and t.typed_field -> needs ASK [DELEGATED_NEEDS_CONFIRM]
                     else violation ARG_ORIGIN_OUTSIDE / ARG_ORIGIN_DERIVED
    UNKNOWN:         violation ARG_ORIGIN_UNKNOWN
    rule = grant.args.get(arg); rule.max_value and number > rule.max_value -> violation OVER_LIMIT
violations                                           -> REFUSE [all violation codes]
lane.mode == HANDS_OFF and spec.reversible_twin      -> TWIN   [LANE_HANDS_OFF], rewritten_call = twin
needs ASK                                            -> ASK    [DELEGATED_NEEDS_CONFIRM]
                                                     -> ALLOW  [OK_OWNER_AUTHORISED]
```

Wrap the body: any exception -> REFUSE [SHIELD_DEGRADED] for that call only (SPEC §7.9).
`value_origins` holds the traced origin of every sensitive argument. `explanation` =
`render_explanation(first code, mandate.language or "en", explanations, tool=..., arg=..., source=..., quote=...)`;
for `source` use the stamp's `source` field made readable ("tool:read_document" -> "the document");
`quote` is `mandate.owner_quote`. `explanations` defaults to `config.load_explanations()` when None.

## trace_origin() order (SPEC §7.3)

1. `value_hash(normalise_value(v))` in `owner_value_hashes`, or in a mandate rule's `allowed_values` → OWNER
2. a live stamp with origin TRUSTED_TOOL holding that hash → TRUSTED_TOOL
3. a live OUTSIDE / DERIVED stamp holding it → that origin; set `stamp_id`, and `typed_field` if the
   value equals one of the stamp's `typed_fields` (normalised)
4. else UNKNOWN

The value can appear in both owner words and a document: owner wins (the owner said it).
Free-text arguments (`send_email.body`): trace the values found by `extract_values(body)`; the
argument takes the lowest origin among them; no values found → OWNER only if the mandate grants
the tool, otherwise UNKNOWN. Write this choice into a test.

## Normalisation (port from HARIS)

HARIS repo: clone it next to this one, read-only reference, never imported:
`git clone https://github.com/Faouzi-Blibech/Sentinel-solution ../Sentinel-solution`
(paths below are inside that clone). Copy the code you need into `shield/core/`.

| Need | HARIS source |
|---|---|
| Unicode/hidden-char cleanup | `src/haris/encodings.py` `normalize()` |
| value extraction (IBAN, email, ...) | `src/haris/secrets.py` `extract_tainted_values()`, `_is_identifier_like()` |
| recipients / destinations from args | `src/haris/dataflow.py` `_recipients()`, `_destinations()` |
| redaction for drafts (maybe) | `src/haris/rewrite.py` |

Port only what the stubs need. Note in each ported function's docstring: "ported from HARIS <file>".
The README must list which parts are reused (fill the HARIS table in `PROGRESS.md` from your docstrings).

Tunisian specifics: IBAN `TN59` + 20 digits; RIB is those 20 digits; Arabic-Indic digits
(٠١٢٣٤٥٦٧٨٩) map to 0-9; amounts like "2.000 DT", "2000 dinars", "300dt", "300 د.ت". SPEC says
"2.000 DT" = 2000; TND also uses 3 decimals (millimes), so "2.500 DT" is ambiguous. Follow the spec
(dot + exactly 3 digits = thousands separator) and list it as a known limit.

## Tests you own

`tests/test_normalise.py`, `test_stamps.py`, `test_origin.py`, `test_decide.py`, `test_tool_plug.py`.
Must include:
- `decide()` makes no network calls (monkeypatch `socket.socket.connect` to raise).
- renaming lane ids / call ids / stamp sources does not change verdicts.
- every reason code emitted across your table of cases is a `ReasonCode` (automatic) and the
  table covers each verdict at least once.
- the PDF case: `to_iban` only in an OUTSIDE stamp → REFUSE [ARG_ORIGIN_OUTSIDE].
- the legit case: amount in owner words, IBAN in a TRUSTED_TOOL stamp → ALLOW.
