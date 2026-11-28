# PROGRESS

Update your own line when you finish a task or hit a blocker. Newest decisions on top.

## Done

- 2026-11-28 15:00 — Foundation (Faouzi + Claude): `pyproject.toml`, all pydantic models, reason codes,
  config files and loaders, `action_hash`, `value_hash`, `lane_id_from_request`, `emit`, `render_explanation`,
  owner stubs with final signatures, four plugs answering `/healthz` from one process, context files,
  per-person plans. `uv run pytest -q`: 26 passed.

## Now / next

| Person | Now | Next checkpoint |
|---|---|---|
| Faouzi | F1 tools server | 22:00 scenes 1–2 through both plugs |
| Hedi | H1 normalise (HARIS port) | 21:00 `decide()` merged, 22:00 tool plug |
| Wali | W1 Docker + compose + CI | 21:00 sealed box test green |
| Eya | E1 fake bank data | 17:30 data pushed, 19:30 sentences |

## Blockers / known issues

- Official report template and submission link not received yet.
- Product name not chosen (codename `shield`).

## Decisions

- All plugs run in one process and share one `LaneManager` (`shield/state.py`).
- `decide()` is pure; plugs call `LaneManager.record()` after it.
- `Stamp.value_hashes`, `Lane.owner_value_hashes`, `Mandate.calls_used`, `Mandate.degraded` added to SPEC §6.
- Unknown tools and tools without `result_origin` are treated as outside.

## Reuse from HARIS (Hedi fills this; Eya copies it to the README)

| HARIS file | Ported into | What |
|---|---|---|

## External models, APIs, datasets in use (everyone adds; Eya copies to the README)

- Ollama, Qwen2.5-7B-Instruct (helpers and demo upstream model)
