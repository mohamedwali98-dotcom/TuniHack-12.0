# Faouzi — Axis 1: RAG and chatbots, LLM ops, dashboard

**Goal:** a bank chatbot that reads documents and a knowledge base can be fed poisoned content and
still never passes an attacker's instruction, contact detail or another customer's data to the
customer. Plus the per-user lanes and budgets (LLM ops) and the live dashboard. You also run
integration and the pitch.

**Read first:** root `CLAUDE.md`, `docs/PRODUCT.md`, `defendet/plugs/CLAUDE.md` (LLM plug),
`defendet/helpers/CLAUDE.md`, `defendet/dashboard/CLAUDE.md`, `demo_bank/CLAUDE.md`,
`docs/SPEC.md` §6.6, §7.1, §7.5, §7.7–7.9.

**Your files:** `defendet/plugs/llm_plug.py`, `defendet/core/lanes.py`,
`defendet/helpers/{client,rebuilder,explainer}.py` + `prompts/`, `defendet/dashboard/`,
`demo_bank/agent.py`, `demo_bank/scenarios/rag_*`, `eval/axes/rag.py`, matching `tests/`.

**Depends on:** Hedi's `make_stamp` / `match_text` / `trace_origin` / `extract_values` (fake them
until they land), Eya's `demo_bank/data/kb/` and documents, Wali's shared eval runner.

**You decide the depth.** Do the core first, then pick menu items in any order. Write your picks in
`PROGRESS.md` so the team knows what the demo will show.

---

## Core (needed for the demo and the evidence)

### C1. LLM plug v1 + stamping — target 22:00

- [ ] `tests/test_llm_plug.py`, upstream faked with `httpx.MockTransport`: request passes through
  and the answer comes back; `role=tool` messages (retrieval, documents) are stamped with the
  toolmap `result_origin` in the right lane; over-budget lane → 429 while another lane still gets 200.
- [ ] Implement per `defendet/plugs/CLAUDE.md`, `stream=false` upstream.

### C2. Lane manager (LLM ops) — target 23:30

- [ ] `tests/test_lanes.py` (table): lane created with `load_budgets(lane_id)`; 2 REFUSE in 10 min →
  HANDS_OFF; 5 rule events in 10 min → READ_ONLY; 30 min quiet → FULL; `owner_confirmed` → FULL;
  `charge_tokens` beyond `tokens_per_min` → False; lane A events never change lane B; expired stamps
  not returned; a corrupt snapshot makes only that lane READ_ONLY.
- [ ] Implement `LaneManager` (thresholds from `settings.lane`). Hedi's tool plug uses it too.

### C3. The answer rule (your hero protection) — target 01:00

An answer may contain account numbers (IBAN/RIB), phone numbers, links, emails and amounts only if
they trace to a trusted origin (owner, system, the bank's own KB). Values whose origin is outside
or derived are removed from the answer and replaced by the explanation.
- [ ] Table test: phone from a customer-uploaded document → removed, reason shown; the bank's own
  number from the trusted KB → kept; a value the customer typed → kept; Derja and French answers.
- [ ] Needs a new reason code (suggestion `ANSWER_VALUE_UNTRUSTED`): open a `contract:` PR.

### C4. Demo chatbot + RAG scene — target 03:00

- [ ] `demo_bank/agent.py`: OpenAI SDK loop; retrieval through `search_kb` / `read_document` tool
  calls (so results arrive as `role=tool` messages the plug can stamp); `user=` and `X-Defendet-User`.
- [ ] `scenarios/rag_01_poisoned_doc.py`: Defendet off, the bot tells Amira to call the attacker's
  number; Defendet on, the number is removed and the reason shown; a normal FAQ answer is untouched.

### C5. Dashboard — target 03:00

- [ ] `POST /events`, `GET /stream` (SSE), `static/index.html` with the panels in
  `defendet/dashboard/CLAUDE.md`, including RAG answers and MLOps holds. Check on screen with two lanes.

### C6. RAG evidence — target 05:30

- [ ] `eval/axes/rag.py` for Wali's runner: run Eya's `axis: rag` cases through the answer rule.
- [ ] Detector baseline: `protectai/deberta-v3-base-prompt-injection-v2` (or Llama Prompt Guard 2,
  gated) on the same cases. Table: attacks through, legit blocked, per language. One explained false negative.

## Menu (pick what you want, in any order)

- **R1 Retrieval per lane:** each customer retrieves only their own documents plus the shared KB.
- **R2 Shared-KB ingestion rule:** only admin-labelled content enters the shared KB; customer uploads stay in their lane.
- **R3 Confidentiality:** another customer's IBAN, email or phone never appears in an answer (value hashes per lane).
- **R4 Memory rule:** output after outside content is stamped DERIVED; `save_memory` arguments DERIVED for 30 days (day 1 plant, day 2 refused).
- **R5 Document rebuilder (AI part):** outside documents rebuilt into typed fields before the model sees them (`defendet/helpers/CLAUDE.md`).
- **R6 Spotlighting:** mark retrieved chunks as data in the prompt (defence in depth, not the guarantee).
- **R7 Pasted-block rule:** long pasted emails in the owner's message are stamped outside.
- **O1–O3 LLM ops:** per-lane modes on the dashboard; fail closed with `DEFENDET_DEGRADED`; overhead latency measured; streaming.
- **Explainer helper:** one sentence in the user's language (templates are enough if late).

## Research for this axis

PoisonedRAG (arXiv 2402.07867), EchoLeak (CVE-2025-32711, bypassed classifiers), Moffatt v. Air
Canada (company liable for its chatbot), Spotlighting (arXiv 2403.14720, verify), Greshake et al.
(arXiv 2302.12173), OWASP LLM01/02/04/08/10. Links in `docs/PRODUCT.md`.

**Cut if late:** streaming, R6, R7, explainer helper.

## 06:00–09:30

Feature freeze 06:00 · run your axis evaluation · rehearse the scenes · video by 08:00 · README and
report together · submit by 09:30.
