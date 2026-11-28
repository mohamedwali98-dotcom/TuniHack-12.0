# shield/dashboard — live view

Owner: **Faouzi**. Spec: `docs/SPEC.md` §7.8, §9. Port 8400.

## Contract

- Producers (every plug, the model box, eval scripts) send `ShieldEvent` JSON
  (`shield/core/models.py`) with `await emit(event)` from `shield/events.py`, which POSTs to `/events`.
- `POST /events` → accept, keep the last N in memory per lane, fan out to subscribers.
- `GET /stream` → SSE (`sse-starlette`), one message per event.
- `GET /` → `static/index.html`. Single file, no build step, no CDN needed at demo time.
- Events never contain raw outside text, so the page can be shown on camera.

## Panels (SPEC §7.8)

1. Lanes, two side by side (Amira, Youssef): mode (full / hands off / read only), budget bars,
   latency sparkline (p50/p95).
2. Live decisions: verdict, the one-sentence reason, value origins coloured by origin
   (owner, trusted_tool, outside, derived, unknown).
3. Receipts: the owner's quoted words for each executed action.
4. Model box runs: payload contained? network blocked? signature ok?

## Event kinds and payload keys (agree before you build)

| kind | payload keys |
|---|---|
| `decision` | `tool`, `verdict`, `reason_codes`, `value_origins`, `explanation`, `latency_ms`, `action_hash` |
| `lane` | `mode`, `usage`, `budgets` |
| `budget` | `kind`, `used`, `limit` |
| `model_box` | `file`, `payload_contained`, `network_blocked`, `signature_ok`, `output_equal` |
| `helper` | `helper`, `latency_ms`, `ok` |

Wording rules from the root `CLAUDE.md` apply to every label on the page.
