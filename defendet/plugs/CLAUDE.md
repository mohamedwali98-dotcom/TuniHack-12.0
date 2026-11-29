# defendet/plugs — one plug per axis

Each plug is a FastAPI app. All of them run in one process (`uv run python -m defendet.main`) and
share `defendet.state.get_state()` (settings, toolmap, explanations, one `LaneManager`).
The customer app changes only an address to use a plug. Spec: `docs/PRODUCT.md`, `docs/SPEC.md` §4, §7.1, §7.2, §7.6.

| File | Axis | Owner | Port | App-side switch |
|---|---|---|---|---|
| `llm_plug.py` | 1 RAG and chatbots | Faouzi | 8100 | `OPENAI_BASE_URL` |
| `tool_plug.py` | 2 agents | Hedi | 8200 | `TOOLS_BASE_URL` |
| `model_plug.py` | 3 MLOps | Wali | 8300 | `HF_ENDPOINT`, `PIP_INDEX_URL` |

Keep `GET /healthz` returning `{"ok": true, "plug": "<name>"}` (tested in `tests/test_plugs_health.py`).

## Rules for every plug

- Resolve the lane with `lane_id_from_request(body, request.headers)` (tool plug: from the
  `X-Defendet-User` header the agent sends; the demo agent sets it).
- Never crash the customer app: catch per call, answer with `DEFENDET_DEGRADED`, keep the text flowing.
- After every decision: `state.lanes.record(lane_id, decision, call)` then
  `asyncio.create_task(emit(DefendetEvent(kind="decision", ...)))`. Event payloads carry verdicts,
  reason codes, origins, latency, action hashes and an `axis` key. Never raw outside text.
- Budgets are per lane. Over budget answers only that lane (HTTP 429 with a plain reason).

## LLM plug (Faouzi) — `POST /v1/chat/completions`, `GET /v1/models`

Per request (SPEC §7.1): resolve lane → `charge_tokens` (429 if over) → stamp every `role=tool`
message (retrieval, documents) with the tool's `result_origin` from the toolmap → `match_text` every
other message against the lane's stamps → pasted-block rule on the newest user message (≥ 400 chars,
`From:` / `Subject:` / `De :` headers, `>` quoted lines → stamp outside) → if the newest user message
is new, `write_mandate()` on the owner's own sentences and `lanes.set_mandate(...)` with `value_hash`
of each `extract_values(owner_text)` → forward upstream (`stream=false` first) →
**answer rule** on the assistant text: IBAN/RIB, phone, URL, email and amount values must trace to a
trusted origin, otherwise they are removed and the explanation added (Faouzi's plan, C3) →
for each `tool_call`: `decide()`. `DEFENDET_ENFORCEMENT=tool_plug`: annotate only.
`llm_rewrite`: drop refused calls and add the explanation as assistant text; rewrite twins.
Memory rule: if any outside/derived match was in the context, stamp the assistant output DERIVED
(source `model_output`); stamp `save_memory` arguments DERIVED with a 30-day TTL.

## Tool plug (Hedi) — `POST /tools/{name}`, `POST /confirm/{action_hash}`

Per call (SPEC §7.2): resolve lane → `decide()` → ALLOW: forward to `DEFENDET_TOOLS_UPSTREAM`
`/tools/{name}`, attach a receipt · TWIN: call the twin tool instead, return its result + explanation ·
ASK: keep the pending call keyed by `action_hash`, return
`{"status": "needs_confirmation", "action_hash": ..., "explanation": ...}` · REFUSE: return
`{"status": "refused", "reason_codes": [...], "explanation": ...}` with HTTP 200 (the agent keeps talking).
`/confirm/{action_hash}` runs the held call once and does not change the lane mode; `/lanes/{id}/full-mode` (owner key) returns the lane to full mode.
Stamp every tool result with the toolmap's `result_origin` via `lanes.add_stamp` before returning it.

## Model plug (Wali) — Hugging Face mirror + PyPI index

Hugging Face: `GET /api/models/{repo_id}`, `GET /api/models/{repo_id}/revision/{revision}`,
`HEAD|GET /{repo_id}/resolve/{revision}/{filename}`. Check exact paths and headers against the
installed `huggingface_hub` (HEAD needs `ETag`, `X-Repo-Commit`, `Content-Length`; LFS files also
`X-Linked-Etag`, `X-Linked-Size`). Safetensors/json/tokenizer files pass through after sha256;
pickle-family files (`.bin .pt .pth .pkl .ckpt .joblib`) go through the sealed box
(`defendet/box/CLAUDE.md`) and the rebuilt, signed `model.safetensors` is served instead.
A file the admin pinned in `config/reviewed_models.yaml` (repo -> file -> sha256) is served or rebuilt
only when its upstream bytes have that hash (`MODEL_NOT_REVIEWED`).

First pull of a pickled model: the rebuild (download + sealed box, 10 s or more) starts in the background on
the first request that needs it, also when `/api/models/...` lists a pickle, and at startup for every pickle
pinned in `config/reviewed_models.yaml` (approved models are ready before anyone asks). One rebuild per
(repo, commit, file) however many requests ask. HEAD and GET wait up to `DEFENDET_REBUILD_WAIT` seconds (default 8,
under huggingface_hub's 10 s HEAD timeout); if the box is not done they answer `503` + `Retry-After: 5` with
"This model file is being rebuilt in the sealed box; retry shortly." (not a refusal: no reason code, no event).
huggingface_hub retries a failed HEAD by itself (up to 7 HEADs, about 80 s), so a default client gets the file
on the first pull. HEAD always reports the size of the rebuilt file (the client checks it). The raw pickle is
never served while it waits. A definite refusal (box failed, bytes not reviewed) is remembered 30 s so client
retries do not re-run the box. Very large pickles can outlast the retry window: the client sets
`HF_HUB_ETAG_TIMEOUT=600` and `HF_HUB_DOWNLOAD_TIMEOUT=600` (both are on the dashboard Connect page).

PyPI (menu M1, built): `GET /simple/{project}/` (PEP 503) lists only releases the package gate admitted
(`defendet/supply/index.py`, gated projects in `config/reviewed_packages.yaml`, upstream
`DEFENDET_PYPI_UPSTREAM`, default https://pypi.org). A held release is not listed; the last trusted one is.
