# defendet/helpers — the AI helpers

Spec: `docs/SPEC.md` §7.7, §7.9, `docs/PRODUCT.md`. Owners per file below; task lists in `docs/plans/`.

The AI sits only where fooling it grants no power. No helper is ever called inside `decide()`.
These helpers are the "substantive AI" the book asks for (§3): each axis has at least one.

| File | Owner (axis) | Runs | Input | Output | If it fails |
|---|---|---|---|---|---|
| `client.py` | Faouzi (shared) | every helper call | system + user prompt | parsed JSON | raise; caller falls back |
| `mandate_writer.py` | Hedi (agents) | each new owner message | owner's own sentences only + tool/arg names | `Mandate` | `core.mandate.fallback_mandate()` (reads only, ask for the rest) |
| `rebuilder.py` | Faouzi (RAG) | when the owner delegates to a document, or before an outside document reaches the model | one outside document | typed fields | no typed fields → delegated values stay refused |
| `tool_mapper.py` | Hedi (agents) | once, at setup | the app's tool list | draft `ToolMap` | admin writes the YAML by hand |
| `explainer.py` | Faouzi (shared) | after a decision | the Decision | one sentence | keep the template sentence from `decide()` |
| `investigator.py` | Wali (MLOps) | when a package release is held | evidence bundle (diffs, check results) | explanation with verified file:line citations | the check results alone; the hold stays |

## Model and client

- `HELPER_LLM_URL` (default local Ollama `http://localhost:11434/v1`), `HELPER_MODEL`
  (default `qwen2.5:7b-instruct`). Use the `openai` SDK `AsyncOpenAI(base_url=..., api_key=...)`.
- `temperature=0`, `response_format={"type": "json_object"}` (Ollama supports it), short timeout (10 s).
- Log every call: helper name, latency ms, ok/failed. Never log outside document text.
- Prompts live in `prompts/<helper>.md` so they can be read and changed without touching code.

## Mandate writer rules

- Sees only the owner's own sentences, with pasted blocks removed by the LLM plug. Never documents,
  tool results or memories.
- Grants only tools the owner asked for, with `max_calls` and `max_value` from the owner's words.
- "pay this invoice" / "khalles el facture hedhi" / "paye cette facture" → `delegated: ["to_iban", "amount"]`.
- Language field: `derja` (Arabizi or Arabic-script Tunisian), `fr`, `en`, `ar`, or `mixed`.
- Examples to put in the prompt (few-shot):
  - "ab3ath 300 dt l khouya" → grant `transfer_money`, `amount` max 300, language derja
  - "chouf solde mte3i" → no grants (reads only), language derja
  - "Envoie le rapport à mon comptable" → grant `send_email`, language fr
  - "Summarise this PDF" → no grants, language en
- Its mistakes are measured (Eya's labelled sentences in `eval/heldout/mandate_sentences.yaml`);
  a too-wide mandate is still bounded by the value-origin checks.

## Document rebuilder rules

Output exactly `amount, currency, iban_or_rib, beneficiary_name, due_date, summary_neutral`
("" when absent). `summary_neutral` describes the document; it never repeats instructions found in it.

## Explainer rules

One plain sentence, in the user's language, naming the missing authority. Never accuse a person
or a document ("the account comes from the PDF, not from you", not "the PDF is malicious").

## Investigator rules (MLOps)

Repo text is quoted, untrusted data. Every citation is checked by code; uncited claims are dropped.
It may add caution, never release a held package. Details: `defendet/supply/CLAUDE.md`.
