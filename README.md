# shield (working name)

**Your AI can read anything. It obeys only you.**

TuniHack 12.0, Protection track. A drop-in protection layer for enterprise AI systems: agents,
chatbots with memory, knowledge bases, and the model supply chain. Information may enter from
anywhere; authority comes only from the owner. Outside content can inform the AI but never command it.

The customer's app does not change. Only three addresses do:

| Plug | Address change | What it does |
|---|---|---|
| LLM plug | `OPENAI_BASE_URL` | stamps outside content, writes a mandate from the owner's own words, applies the memory rule |
| Tool plug | `TOOLS_BASE_URL` | checks every tool call against the mandate and the origin of every value: allow, reversible twin, ask once, or refuse with a reason |
| Model plug | `HF_ENDPOINT` | disarms and rebuilds downloaded model files in a sealed box, then signs them |

One lane per user: when one user's AI is under attack, it loses its hands, not its voice, and
other users are untouched.

> Status: under construction during the event (28–29 Nov 2026). See `PROGRESS.md`.

## Run

```bash
uv sync
uv run pytest -q
uv run python -m shield.main        # LLM plug 8100, tool plug 8200, model plug 8300, dashboard 8400
```

Docker (one command for the whole stack) and the demo scenarios: coming with the build.

## Repository

| Path | What |
|---|---|
| `shield/core/` | decision core, origin stamps, mandates, lanes (deterministic, no model calls) |
| `shield/plugs/` | the three plugs |
| `shield/helpers/` | AI helpers: mandate writer, document rebuilder, tool mapper, explainer |
| `shield/box/` | sealed disarm-and-rebuild box for model files |
| `shield/dashboard/` | live view of lanes, decisions and receipts |
| `demo_bank/` | the fictional bank assistant we protect (synthetic data only) |
| `eval/` | held-out set, AgentDojo runner, latency and bulkhead measurements |
| `docs/` | spec, plans, report |

## External models, APIs and datasets

To be completed before submission (every item used must be listed).

## Prior work

This project reuses parts of HARIS (IndabaX Tunisia 2026, github.com/Faouzi-Blibech/Sentinel-solution),
built by team members before this event. The reused parts and the parts new at TuniHack will be
listed here.

## Team

Faouzi · Hedi · Wali · Eya (full names to be added)
