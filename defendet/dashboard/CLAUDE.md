# defendet/dashboard — live view

Owner: **Faouzi**. Spec: `docs/SPEC.md` §7.8, §9, `docs/PRODUCT.md`. Port 8400.

## Contract

- Producers (every plug, the model box, the package gate, eval scripts) send `DefendetEvent` JSON
  (`defendet/core/models.py`) with `await emit(event)` from `defendet/events.py`, which POSTs to `/events`.
- `POST /events` → accept, keep the last N in memory per lane, fan out to subscribers.
- `GET /stream` → SSE (`sse-starlette`), one message per event.
- `GET /` → `static/index.html`. Single file, no build step, no CDN needed at demo time.
- Events never contain raw outside text, so the page can be shown on camera.

## Design

`static/index.html` layout: collapsible sidebar, trace graph (one node per step, origin note left, decision
card right), inspector that detaches into a movable window. The look is a bank statement and a
teller's stamp: light "statement" theme by default (projector), dark "night" toggle; Bahnschrift
for headings and figures, Segoe UI for text, monospace only for code and raw JSON; the verdict
stamp is the one loud element. Keep it plain: sentence case, no all-caps labels, no "·" or "→"
in copy, no explanation under every number. Sidebar: Overview and Lane trace on top, then the
live list of customer lanes (outcomes as coloured words, no shapes) (mode, interventions, last decision, "N new" for live
decisions in a lane you are not viewing; click opens its trace), Connect a system, live status
and the theme switch at the bottom. The system switch (All, Chatbots, Agents, Models) sits in the page header of
Overview and Lane trace and filters both. Pages: Overview (one card per system with its own decision time, then Customers, then Live decisions (the last 500 events in memory, labelled "Not the audit log"; there is no durable audit log yet): what Defendet stopped, with routine allowed calls counted and hidden behind "Show them too", then Evaluation from `GET /results`, labelled offline: the blind-set table with a one-sided 95% upper bound under each zero, and "Where Defendet failed or was wrong" from `findings` (InjecAgent false holds, package-gate false holds, first blind MLOps run, red-team history)), Lane trace (tabs Reason, Where values came from, Before and after, Box checks, Raw
event), Connect a system. Verdicts show as a flat tinted badge (shape plus word, never rotated).
Shapes: circle allowed, square refused, triangle held, diamond twin / removed / rebuilt.
Below 960 px the sidebar starts collapsed and the cards stack. "Add sample events" posts events with `sample: true`, labelled sample
everywhere; never use them in the video.
Connect page, top to bottom: status sheet (per-plug status from `GET /plugs`, a server-side healthz probe of
`DEFENDET_PLUG_HOST` on 8100/8200/8300, plus the non-sample event count, refreshed every 10 s; start commands as
Docker / without Docker tabs), `defendet connect`, then one card per system with .env / docker-compose /
pip.conf tabs, then the sample panel. Host comes from `location.hostname`; on localhost the compose lines use
`host.docker.internal` plus `extra_hosts` (inside a container localhost is the container), and on any other host pip
gets `trusted-host`. EN/FR/AR toggle for that page only.
Preview: `uv run uvicorn defendet.dashboard.app:app --port 8499` (or `.claude/launch.json`).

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
`contract:` PR adds new kinds (`DefendetEvent.kind` is a shared contract).
Labels describe protection (refused, held, rebuilt, removed, authority missing); never accuse anyone.
