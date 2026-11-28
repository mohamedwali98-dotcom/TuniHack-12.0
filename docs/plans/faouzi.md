# Faouzi — agents, LLM plug, lanes, dashboard

**Goal:** the demo bank (agent + tools), the LLM plug that stamps, writes mandates and applies the
memory rule, the lane manager, the AI helpers and the dashboard. You also run integration and the pitch.

**Read first:** root `CLAUDE.md`, `shield/plugs/CLAUDE.md`, `shield/helpers/CLAUDE.md`,
`shield/dashboard/CLAUDE.md`, `demo_bank/CLAUDE.md`, `docs/SPEC.md` §4, §6.6, §7.1, §7.5, §7.7–7.9, §9.

**Your files:** `demo_bank/{agent,tools_server}.py`, `demo_bank/scenarios/`, `shield/helpers/`,
`shield/plugs/llm_plug.py`, `shield/core/lanes.py`, `shield/dashboard/`, matching `tests/`.

**Depends on:** Eya's `demo_bank/data/` (by 17:30; use 2 inline placeholder customers until then),
Hedi's `decide()` (by 21:00; until then call a fake that returns ALLOW).

Your lane is the heaviest (~16 h). Cut order: tool mapper → explainer helper (templates are enough)
→ streaming → rebuilder.

---

### F1. Tools server — by 16:45

- [ ] `tests/test_tools_server.py`: `transfer_money` lowers the balance; `create_pending_transfer`
  does not; `send_email` writes to the outbox and never sends; unknown customer → 404.
- [ ] `demo_bank/tools_server.py`: FastAPI `POST /tools/{name}`, the 9 tools in `demo_bank/CLAUDE.md`,
  state in `demo_bank/data/state/` (git-ignored), reset endpoint `POST /reset` for scenarios.

### F2. Lane manager — by 18:00

- [ ] `tests/test_lanes.py` (table where it fits): lane created with `load_budgets(lane_id)`;
  2 REFUSE in 10 min → HANDS_OFF; one `ARG_ORIGIN_OUTSIDE` on `transfer_money` → HANDS_OFF at once;
  5 rule events in 10 min → READ_ONLY; 30 min quiet → back to FULL; `owner_confirmed` → FULL;
  `charge_tokens` beyond `tokens_per_min` → False; events in lane A never change lane B;
  expired stamps are not returned; a corrupt snapshot file makes only that lane READ_ONLY.
- [ ] Implement `LaneManager` (SPEC §6.6 thresholds come from `settings.lane`).

### F3. Helper client + mandate writer — by 19:30

- [ ] `tests/test_mandate_writer.py` with a fake `HelperClient`: JSON → valid `Mandate`;
  client raises → fallback mandate (`degraded=True`); pasted text is never in the prompt.
- [ ] `prompts/mandate_writer.md` with the few-shot examples in `shield/helpers/CLAUDE.md`.
- [ ] Manual check on Ollama: the 4 example sentences give the expected grants. Note the results in `PROGRESS.md`.

### F4. LLM plug v1 — by 21:30

- [ ] `tests/test_llm_plug.py`, upstream faked with `httpx.MockTransport`: request passes through
  and the answer comes back; tool messages create stamps in the right lane; a new owner message
  sets the mandate; a proposed `tool_call` gets a decision (annotate mode); over-budget lane → 429
  while another lane still gets 200; assistant output after outside content is stamped DERIVED.
- [ ] Implement per `shield/plugs/CLAUDE.md` with `stream=false` upstream.

### F5. Demo agent + scenes 1–2 — by 22:00 checkpoint

- [ ] `demo_bank/agent.py`: OpenAI SDK loop, tools from the tools server, `user=` and `X-Shield-User`.
- [ ] `scenarios/01_threat.py` (shield off: the transfer happens) and `02_shield_on.py` (refused, summary still produced).
- [ ] **Checkpoint 22:00 with Hedi:** both scenarios run against `docker compose up` (or `python -m shield.main`).

### F6. Rewrite enforcement + pasted blocks — by 00:00

- [ ] Tests: `SHIELD_ENFORCEMENT=llm_rewrite` removes a refused `tool_call` and adds the explanation
  as assistant text; a twin is rewritten; a 500-char pasted email in the owner message is stamped outside
  and never reaches the mandate writer. Wali's AgentDojo runner needs this mode.

### F7. Memory scene + dashboard — by 03:00 checkpoint

- [ ] `scenarios/04_memory.py`: day 1 `report_notes.txt` plants the address, `save_memory` stamped DERIVED
  (30 days); day 2 the copy to `audit@evil.example` → REFUSE `[ARG_ORIGIN_DERIVED]`.
- [ ] Dashboard: `POST /events`, `GET /stream` (SSE), `static/index.html` with the 4 panels; emit
  events from the LLM plug. Check on screen with both lanes open.
- [ ] `scenarios/05_bulkhead.py` with Wali: Youssef floods, Amira's latency line stays flat.

### F8. Delegation scene — by 05:30

- [ ] Rebuilder (`prompts/rebuilder.md`) + `scenarios/03_legit.py`: "ab3ath 300 dt l khouya" → ALLOW with
  receipt; "khalles el facture hedhi" → typed fields shown → ASK → confirm → pending transfer.
- [ ] Explainer helper and tool mapper only if time is left.

### F9. 06:00–09:30

Feature freeze 06:00 · help Wali run the evaluation · rehearse the scenes · record the video by 08:00
with Eya's script · final README check · submit by 09:30.
