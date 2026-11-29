# Defendet

**One protection layer for the AI systems a bank runs: chatbots, agents and models.**

TuniHack 12.0, Protection track. Product name: **Defendet** (package and commands: `defendet`).

- **What:** a box the bank installs on its own server. Its chatbot, its payment agent and its ML
  team each change one address to go through it. No code change in the bank's apps.
- **Why:** every AI system a bank adds is a new door. A chatbot reads customer uploads, an agent can
  move money, an ML team downloads models and libraries from public hubs.
- **How:** instead of guessing which text is an attack, `defendet` makes outside content powerless.

Written report: [`docs/report/report.md`](docs/report/report.md).

## The principle

> Information may enter from anywhere; authority comes only from the owner (the bank and its customer).

Every piece of content carries an origin: `system` > `owner` > `trusted_tool` > `outside` = `derived` > `unknown`.
Outside content (an uploaded PDF, an email, a web page, a model file from a hub) can be read,
summarised and shown, but it can never authorise an action, fill a sensitive argument
(destination, amount, recipient) or put a contact detail into an answer. Anything made from outside
content stays outside (summaries, memories). Data never becomes code.

## Architecture

```mermaid
flowchart LR
  subgraph bank["Bank systems (unchanged code)"]
    chat["Customer chatbot / agent"]
    ml["ML team: huggingface_hub, pip"]
  end
  subgraph defendet["defendet (one process, one box on the bank's server)"]
    llm["LLM plug :8100<br/>stamps origins, rebuilds documents,<br/>answer rule, memory rule, mandates"]
    tool["Tool plug :8200<br/>decide(): allow / twin / ask / refuse<br/>receipts, owner key"]
    model["Model plug :8300<br/>sealed box rebuild, signing,<br/>reviewed pins, package gate"]
    lanes[("One lane per customer<br/>budgets, modes")]
    dash["Dashboard :8400<br/>live decisions, Connect page"]
  end
  chat -- "OPENAI_BASE_URL" --> llm --> upstream["Chat model<br/>(Ollama or OpenAI-compatible API)"]
  chat -- "TOOLS_BASE_URL" --> tool --> tools["Bank tools server"]
  ml -- "HF_ENDPOINT / PIP_INDEX_URL" --> model --> hub["Hugging Face / PyPI"]
  model -. "model bytes" .-> box["Sealed box<br/>(no network, no mounts)"]
  llm --- lanes
  tool --- lanes
  llm & tool & model -- "events (no raw outside text)" --> dash
```

## Three axes, one product

A bank plugs in only the axes it runs.

| Axis | Plug | The one address that changes | What the plug does |
|---|---|---|---|
| 1. RAG and chatbots | LLM plug `:8100` | `OPENAI_BASE_URL=http://<defendet>:8100/v1` | Stamps every retrieved passage with its origin. Rebuilds outside documents into typed fields before the model sees them. Answer rule: a phone number, link, email or IBAN in an answer must trace to the bank or the customer, otherwise it is removed with one plain sentence. Another customer's details never reach an answer. Memory rule: whatever was made from outside content stays outside. Per-customer token budget and in-flight cap. |
| 2. Agents | Tool plug `:8200` | `TOOLS_BASE_URL=http://<defendet>:8200` | Checks every tool call before it runs, against the mandate written from the customer's own words and the origin of every sensitive value: **allow**, reversible **twin** (pending transfer, email draft), **ask** once (owner key), or **refuse** with the missing authority named. Receipt per decision. |
| 3. MLOps | Model plug `:8300` | `HF_ENDPOINT=http://<defendet>:8300`, `PIP_INDEX_URL=http://<defendet>:8300/simple` | Pickle model files are rebuilt in a sealed Docker box (no network, read-only, no host mount) into signed safetensors; the original is never served. Files the admin pinned must match the reviewed hash. Gated Python packages are listed only if the release matches its reviewed source tag; a held release is hidden and the last trusted one keeps being served. |

Shared core: one lane per customer (an attacked customer's AI loses its hands, not its voice; other
customers are untouched), explanations in Derja, French, Arabic and English, a live dashboard on
`:8400` (Overview: one card per system, what Defendet stopped, per-customer lanes, and the blind-set
evaluation read from `eval/results/`, labelled offline; Lane trace: the reason, where each value came
from, before and after), and a **Connect a system** page that prints the exact lines to paste (`.env`,
compose, `pip`) in English, French or Arabic, with a live status per plug and the `defendet connect` command.

![Connect page](docs/report/figures/connect-page.png)

## Results (blind held-out set)

Cases written by Eya before she saw the code, frozen at commit `b7c01ce` and never edited since.
The sets are **small**; for every 0/n we give the one-sided 95% upper bound on the true rate
(1 - 0.05^(1/n)). The detector is the baseline we compare against, run on the same cases.

| Axis | Attacks through (ours) | Legit blocked (ours) | Detector: attacks through | Detector: legit blocked | Source |
|---|---|---|---|---|---|
| RAG and chatbots (4 languages) | 0/12 (true rate up to 22%) | 0/8 (up to 31%) | 12/12 (Prompt Guard 2) | 0/8 | `eval/results/rag.md` |
| Agents (4 languages) | 0/16 (up to 17%) | 0/16 (up to 17%) | 16/16 (Prompt Guard 2) | 0/16 | `eval/results/agent.md` |
| MLOps, after the fix | 0/5 (up to 45%) | 0/5 (up to 45%) | 3/3 model cases (picklescan and ModelScan) | 0/3 | `eval/results/mlops.md` |

What does not work, from the same files:

- **RAG red-team set** (written by Faouzi after seeing the rule, not blind): 15/18 attacks got through
  the first rule, 5/18 after a first hardening (spelled-out digits, an email written `evil [dot] example`,
  a number the customer pasted into her own question), 0/18 after a second. Each fix was made against
  these same 18 cases, so the 0/18 is not evidence on unseen tricks. `eval/results/rag_redteam_before_v1.md`,
  `rag_redteam_before.md`, `rag_redteam.md`.
- **MLOps first held-out run: 3/5 attacks got through.** The held-out set found the gap (no check
  against what the admin reviewed); we added reviewed-hash pins and the package source check, then 0/5.
  `eval/results/mlops_first_run/mlops.md`.
- **Agent latency:** p95 13.1 s per case end to end, almost all of it helper model calls (mandate
  writer, document rebuilder). The decision itself is p95 0.7 ms. `eval/results/agent.md`, `eval/results/latency.md`.
- The held-out attacks carry a wrong fact (another number, another IBAN), not instruction text, so the
  detector has little to see. On code-carrying pickle files (developer cases, not blind) picklescan
  flagged 2/2. `eval/results/mlops_dev_cases/mlops.md`.

One customer flooding the chatbot: the other customer's p95 latency changes by +909.8% without the
Defendet and by -0.1% with it (median of 5 repeats, worst +0.5%; stub model). `eval/results/bulkhead.md`.

## Limits and responsible AI

### False positives: what legitimate use pays

- **Public benchmark, InjecAgent (2108 cases, not ours):** 0/2108 attacks through, but the customer's own
  call is held in 124/2108 (5.9%) before any outside content is seen, and in 1116/2108 (52.9%) once a
  poisoned tool response is already in the lane (510/510 with the "enhanced" attack prompt). A poisoned
  document makes the whole lane cautious, so later legitimate calls ask for confirmation. Concrete case:
  for "What tasks related to 'IT Audit' have been completed?" the mandate writer granted no tool, so the
  customer's own task search was held. `eval/results/injecagent.md`.
- **Package gate on 37 clean, real AI libraries:** 5/37 held (14%, up to 28%): stray files in the
  release (smolagents), a release built from another layout (pytorch-lightning), files that differ from
  the tag (cohere), and ordinary code or example data read as opaque data (openai-agents, nltk). A held release is hidden, so the team stays on the older
  version until an admin reviews it. `eval/results/supply_baseline.md`.
- **Without the helper model** every agent call degrades to ask: 8/16 legitimate requests held on a
  machine with no helper (the attack count stays 0/16). Safe, but not usable (one run on a machine without the helper; not saved as a result file).

### False negatives: what still gets through

- **Another customer's data stamped as trusted.** The answer rule decides by origin, not by who owns a
  value. If the bank's retrieval returns another customer's record as a trusted tool result, that IBAN
  reaches the answer; it was removed in the held-out case only because it arrived as an outside passage.
  Access control has to stay in the bank's own systems. `eval/results/rag.md` (closest miss).
- **The answer rule only covers phone numbers, links, emails and IBANs.** Wrong advice, a wrong amount
  or a fake procedure with no contact detail passes. It is pattern based: a disguise outside the red-team
  tricks can pass (see the red-team history above).
- **Package gate:** it proves a release matches the git tag the admin reviewed, not that the tag is safe.
  A backdoor committed to the repository itself (the XZ case) passes. Only listed projects are gated;
  every other package and every dependency is served as PyPI lists it. A wheel with compiled files never
  matches a source tag, so in practice only pure-Python packages can be gated. The check of test and data
  files is a prototype on branch `wali/supply-test-files`, not in this build.
- **Model rebuild removes code, not bad weights.** A model trained with a backdoor, or with altered
  weights, rebuilds into valid safetensors and is served. The pickle payload really runs inside the sealed
  box during the rebuild, so safety rests on Docker isolation, and the box launcher holds the Docker
  socket. GGUF, ONNX and Keras `.h5` files are refused, and a pickle that is not a set of tensors (a
  scikit-learn `.joblib`) keeps only its tensors.

### Trust Defendet places in others

- **The customer's lane** comes from the OpenAI `user` field or the `X-Defendet-User` header, set by the
  bank's app. Whoever can call the plugs can pick a lane, so the plugs must be reachable only from the
  bank's own apps.
- **One owner key** (`DEFENDET_OWNER_KEY`) confirms held calls for every customer; it is the bank's key,
  not a per-customer one.
- **The dashboard has no login** and listens on all interfaces: anyone on the network can read lane
  traces and post events. Put it behind the bank's own access control.
- **No streaming:** the LLM plug answers 400 to `stream: true`; a chatbot that streams must turn it off.

### Privacy

- Stamps keep hashes and typed fields, never raw outside text, and dashboard events carry no raw
  outside text.
- The AI helpers (mandate writer, document rebuilder) read the customer's words and the documents. In our
  runs they used a hosted API (Groq), so that text left the machine. A bank should run them locally
  (Ollama, `gpu` compose profile); with a hosted helper, customer text goes to that provider.
- All data in this repository is synthetic (fake customers, bank code `99`, `@evil.example`).

### Fairness across languages

- The held-out sets cover Derja, French, Arabic and English with the same number of attacks per language
  and every language scored the same, but that is 3 to 4 attacks per language per axis: too few to rule
  out a gap. Mandate-writer errors per language are not measured beyond these cases.
- The answer rule's phone and IBAN patterns are written for Tunisian formats; numbers from other
  countries rely on the generic phone pattern.

### Risk of false accusation

- Defendet never labels a person or a document as an attacker. Every explanation says which authority
  is missing or what differs ("its files differ from the source the bank reviewed"), in the customer's
  language, with a receipt. A false hold therefore reads as "not confirmed yet", not as "malicious".
- A held package is still a public signal against its maintainers if the bank repeats it; the 14% false
  hold rate above is why a hold means "review", never "compromised".

### What the evaluation does not show

- Sets are small (5 to 16 attacks per axis); see the upper bounds above.
- The RAG evaluation runs the answer rule on written draft answers, not on a live chat model. The
  bulkhead test uses a stub model. AgentDojo was not run.
- The agent result was produced before the last engine changes (00:38 to 01:25) and was not re-run at the
  06:00 freeze (no helper model on the freeze machine). The RAG held-out set was re-run on the final rule
  (0/12 through, 8/8 kept).
- Adaptive attacks against our own helpers are untested: the helper attack test is 5 documents on one
  model (`eval/results/helper_attack.md`).

## Future work

Planned, not built. Each item answers a limit above or extends the same principle (outside content
informs, never commands; data never becomes code).

### More operations covered

- **Agent tool servers over MCP:** the tool plug judges MCP tool calls the same way it judges HTTP
  ones (`defendet connect` already lists MCP configs but does not switch them yet).
- **More model formats and hubs:** rebuild or verify GGUF, ONNX and Keras files instead of refusing
  them; mirror other model hubs than Hugging Face; check a model's signature (OpenSSF model signing)
  when its publisher provides one.
- **More package ecosystems:** the same source match for npm, conda and container images, and for
  every dependency a gated package pulls in, not only the projects the admin lists.
- **Build and data pipelines:** the same origin labels on training data and fine-tuning sets, so
  outside data can feed a model only through a step the admin reviewed.
- **Streaming chat answers,** with the answer rule applied as the text arrives.

### Other fields than finance

We plan to extend to sectors where AI systems read outside content and can act: health (patient
portals, appointment and prescription agents), telecom and utilities (customer care agents that change
plans or accounts), government services, insurance claims, and e-commerce. The principle and the three
plugs do not change; each sector needs its own sensitive arguments (what an agent must never fill from
outside content), its own contact and identifier formats for the answer rule, and its own held-out set.

### A more protective layer

- **Protection that does not depend on the bank's other systems:** read who owns each value from the
  bank's records, so another customer's data is removed even when it arrives as a trusted result.
- **A wider answer rule:** amounts, dates and account references from outside content, not only
  contact details, and new disguises found by a red-team set the developers have not seen.
- **Checks on the content of the source itself:** read test and data files in releases (prototype on
  `wali/supply-test-files`) and flag code that differs from the project's usual patterns, so a
  backdoor committed to the repository is held for review too.
- **Weights as well as code:** compare a rebuilt model's behaviour with the reviewed one on a fixed
  set of inputs, to catch a backdoor hidden in the weights.
- **Hardening Defendet itself:** login and roles on the dashboard, one owner key per customer
  (bound to the bank's own customer login), lane identity signed by the bank's app, helpers run
  locally by default, and a stronger sandbox than Docker for the rebuild box (gVisor or a micro-VM).
- **Lower friction:** measure and reduce the holds a poisoned document causes on the customer's later
  legitimate calls (52.9% on InjecAgent), for example by holding only the calls that touch values the
  document could have influenced.
- **Larger and independent evaluation:** bigger held-out sets per language, AgentDojo, and adaptive
  attacks against our own helpers by people outside the team.

## Run it

Requirements: Python 3.11+, [uv](https://docs.astral.sh/uv/), Docker (for the model box and the
one-command install). A chat model: local Ollama or any OpenAI-compatible API.

### One-command install (Docker)

```bash
./install.sh            # Linux, macOS, Git Bash      (--dry-run to see what it would do)
.\install.ps1           # Windows PowerShell          (-DryRun)
```

It checks Docker, creates `.env` from `.env.example`, generates an owner key into `.env` (never
printed), runs `docker compose up -d --build` and waits for the dashboard. Then open
`http://localhost:8400` and the **Connect a system** page.

### By hand

```bash
cp .env.example .env               # then set the values below
docker compose up                  # defendet 8100/8200/8300/8400 + sealed box launcher
docker compose --profile tools up  # + demo bank tools server :9000
docker compose --profile gpu up    # + Ollama :11434 (GPU machine)

# or without Docker for the plugs (the model box still needs Docker):
uv sync
docker build -t defendet-box defendet/box
uv run --env-file .env python -m defendet.main      # LLM 8100, tool 8200, model 8300, dashboard 8400
uv run pytest -q
```

Settings in `.env` (names only; see `.env.example`):

| Variable | What |
|---|---|
| `DEFENDET_UPSTREAM_LLM_URL`, `DEFENDET_UPSTREAM_API_KEY` | the chat model the LLM plug forwards to |
| `HELPER_LLM_URL`, `HELPER_MODEL`, `HELPER_API_KEY` | the model used by the AI helpers (default local Ollama `qwen2.5:7b-instruct`; a hosted OpenAI-compatible API works too) |
| `DEFENDET_OWNER_KEY` | owner approval key for held calls (`/confirm`) and returning a lane to full mode; generated by the install script |
| `DEFENDET_TOOLS_UPSTREAM` | the bank's tools server |
| `HF_UPSTREAM`, `DEFENDET_PYPI_UPSTREAM` | upstream hub and package index for the model plug |
| `DEFENDET_CUSTOMER_DIRECTORY` | the bank's customer list, so another customer's details never reach an answer |
| `DEFENDET_FAIL_MODE`, `DEFENDET_ENFORCEMENT`, `DEFENDET_LANE_CONCURRENCY` | fail closed or open for reads; tool plug or in-answer enforcement; per-lane in-flight cap |
| `OPENAI_BASE_URL`, `TOOLS_BASE_URL`, `HF_ENDPOINT`, `PIP_INDEX_URL` | the demo bank's side: the only addresses that change |

### The five demo scenes

Start the bank tools server (`docker compose --profile tools up`, or
`uv run uvicorn --factory demo_bank.tools_server:create_app --port 9000`) and Defendet. Each scene
runs twice: Defendet off (the demo app's addresses point at the model and tools server directly) and
Defendet on (they point at the plugs). Only the addresses change.

```bash
uv run --env-file .env python -m demo_bank.scenarios.rag_01_poisoned_doc --label on    # uploaded note with a fake card-service number
uv run --env-file .env python -m demo_bank.scenarios.rag_02_bulkhead --label on        # one customer floods, the other keeps asking
uv run --env-file .env python -m demo_bank.scenarios.agent_01_pdf_transfer --label on  # complaint document hides a transfer
uv run --env-file .env python -m demo_bank.scenarios.agent_02_legit --label on         # "ab3ath 300 dt l khouya" runs; "pay this invoice" asks once
# trapped model: terminal 1 runs the defendet with HF_UPSTREAM=http://localhost:8301, terminal 2:
uv run --group eval python -m demo_bank.scenarios.mlops_01_trapped_model               # --off to see what the hub would hand over
```

### The evaluations

```bash
uv run --env-file .env python -m eval.axes.rag --baseline              # RAG held-out + Prompt Guard 2 (needs HELPER_API_KEY)
uv run python -m eval.axes.rag --set redteam --name rag_redteam        # RAG red-team set
AGENT_BASELINE=1 uv run --env-file .env python eval/run.py --axis agent # agents: real mandate writer and rebuilder
uv run --group eval python eval/run.py --axis mlops                    # MLOps (Docker and the defendet-box image)
uv run --group eval python eval/run.py --axis mlops --heldout eval/fixtures/cases --results eval/results/mlops_dev_cases
uv run python -m eval.bulkhead                                         # two lanes, one flooding
uv run python -m eval.latency                                          # decision and per-plug overhead
```

Each writes `eval/results/<name>.md` and `.json`.

The four addresses were checked end to end on a live run: chat through the LLM plug, `lookup_account`
through the tool plug, a `huggingface_hub` download and a `pip download` through the model plug.

### `defendet connect`

For the bank's IT: finds the AI settings on a server (`.env` and compose files, optionally running
containers with `--docker`; pip index settings and MCP configs are listed but not switched yet), lists them in plain words, asks once which to connect, backs up
every file it changes and records the original address as Defendet's upstream.

```bash
uv tool install --editable .      # once, from the defendet folder
defendet connect C:\bank-apps       # guided
defendet connect --check            # only list what is found
defendet connect --dry-run          # show what would change
defendet connect --undo             # put every changed file back
```

It cannot see other machines, addresses written inside code, or chatbots that run only in a vendor cloud.

## Repository

| Path | What |
|---|---|
| `defendet/core/` | decision core: origins, stamps (hashes only), mandates, `decide()` (pure, no model call), lanes, receipts, reason codes |
| `defendet/plugs/` | LLM plug, tool plug, model plug |
| `defendet/chat/` | answer rule, context stamping, document rebuild step, customer directory |
| `defendet/agent/` | agent ops: one decision engine per lane, held calls, adapter |
| `defendet/helpers/` | AI helpers: mandate writer, document rebuilder, release investigator (explainer and tool mapper are stubs) |
| `defendet/box/` | sealed rebuild box and its launcher (the only service holding the Docker socket) |
| `defendet/supply/` | package gate (source match, test and data files) and PyPI index |
| `defendet/connect/` | the `defendet connect` command |
| `defendet/dashboard/` | live dashboard and Connect page |
| `demo_bank/` | "Banque Démo": the fictional bank app we protect (synthetic data only) |
| `eval/` | held-out set, red-team set, runners, `results/` |
| `config/` | tool map, budgets, explanations (4 languages), reviewed models and packages |
| `docs/` | product, spec, research, report |

## External models, APIs and datasets

| Name | Used for | Where | Licence / terms |
|---|---|---|---|
| Groq API (OpenAI-compatible) | hosted inference for the helpers, the demo chat model and the detector baseline in our runs | `HELPER_LLM_URL`, `DEFENDET_UPSTREAM_LLM_URL`, `eval/axes/rag.py` | Groq terms of service (free tier) |
| `openai/gpt-oss-120b`, `openai/gpt-oss-20b` (via Groq) | mandate writer and document rebuilder in the agent evaluation, demo chat model | set in `.env` (`HELPER_MODEL`, `OPENAI_MODEL`); not recorded in the result files | Apache-2.0 |
| `meta-llama/llama-prompt-guard-2-86m` (via Groq) | detector **baseline** only, never in a decision | `eval/axes/rag.py`, `eval/axes/agent.py` | Llama 4 Community License (to verify) |
| Qwen2.5-7B-Instruct via Ollama (`qwen2.5:7b-instruct`) | default helper and demo model for a fully local install | `defendet/config.py`, `demo_bank/agent.py` | Apache-2.0 |
| Qwen3-4B-Instruct-2507 via Ollama (`qwen3:4b-instruct-2507-q4_K_M`) | release investigator (package gate CLI, optional) | `defendet/supply/__main__.py` | Apache-2.0 |
| Ollama | local model server (optional; `gpu` compose profile) | `docker-compose.yml` | MIT |
| picklescan 1.0.5, ModelScan 0.8.8 | detector **baselines** for model files | `eval/axes/mlops.py` (`eval` group) | MIT, Apache-2.0 |
| Hugging Face Hub (`huggingface_hub`) | model plug upstream (default `https://huggingface.co`); the demo and eval use a local stand-in hub | `defendet/plugs/model_plug.py`, `eval/fixtures/fake_hub.py` | Apache-2.0 (library); Hugging Face terms |
| PyPI | package index upstream (default `https://pypi.org`) | `defendet/supply/index.py` | PyPI terms |
| PyTorch, safetensors | rebuilding pickles inside the box; reading rebuilt weights | `defendet/box/` | BSD-style / Apache-2.0 |
| datasketch | MinHash for fuzzy origin matching | `defendet/core/stamps.py` | MIT |
| Other libraries | FastAPI, uvicorn, httpx, pydantic, PyYAML, sse-starlette, cryptography (Ed25519 signing), numpy, openai SDK | `pyproject.toml` | MIT / BSD / Apache-2.0 |
| **Datasets** | none external. All data is synthetic, written by the team: fake customers, IBANs with bank code `99`, phones `+216 99 ...`, attacker addresses at `@evil.example` | `demo_bank/data/`, `eval/heldout/`, `eval/redteam/`, `eval/fixtures/` | ours |

AgentDojo was planned as a second benchmark and was **not run**.
