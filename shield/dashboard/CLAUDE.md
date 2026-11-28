# shield/dashboard — live view

Owner: **Faouzi**. Spec: `docs/SPEC.md` §7.8, §9, `docs/PRODUCT.md`. Port 8400.

## Contract

- Producers (every plug, the model box, the package gate, eval scripts) send `ShieldEvent` JSON
  (`shield/core/models.py`) with `await emit(event)` from `shield/events.py`, which POSTs to `/events`.
- `POST /events` → accept, keep the last N in memory per lane, fan out to subscribers.
- `GET /stream` → SSE (`sse-starlette`), one message per event.
- `GET /` → `static/index.html`. Single file, no build step, no CDN needed at demo time.
- Events never contain raw outside text, so the page can be shown on camera.

## Panels (one product, three axes)

1. Lanes, two side by side (Amira, Youssef): mode (full / hands off / read only), budget bars,
   latency sparkline (p50/p95).
2. Agents: live decisions: verdict, the one-sentence reason, value origins coloured by origin
   (owner, trusted_tool, outside, derived, unknown). Receipts with the owner's quoted words.
3. RAG and chatbots: answers where values were removed, with the reason and the origin of each value.
4. MLOps: model box runs (payload contained? network blocked? signature ok?) and held package releases
   (which check, last trusted version still served).

## Event kinds and payload keys (agree before you build)

| kind | payload keys |
|---|---|
| `decision` | `axis`, `tool`, `verdict`, `reason_codes`, `value_origins`, `explanation`, `latency_ms`, `action_hash` |
| `lane` | `mode`, `usage`, `budgets` |
| `budget` | `kind`, `used`, `limit` |
| `model_box` | `file`, `payload_contained`, `network_blocked`, `signature_ok`, `output_equal` |
| `helper` | `helper`, `latency_ms`, `ok` |

RAG answer rule and package gate events: use `kind="decision"` with `axis` = `rag` or `mlops` until a
`contract:` PR adds new kinds (`ShieldEvent.kind` is a shared contract).
Labels describe protection (refused, held, rebuilt, removed, authority missing); never accuse anyone.
