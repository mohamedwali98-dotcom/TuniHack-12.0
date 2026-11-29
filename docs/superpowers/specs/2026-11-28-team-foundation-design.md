# Team foundation and work split (design)

Date: 2026-11-28. Status: approved in conversation by Faouzi.

## Intent

The product design is already fixed in `docs/SPEC.md` (the team's full context file). This
design covers only how four people build it in parallel before Sunday 09:30: who owns what,
which shared contracts exist from hour one, and how the context files are split so each
teammate's Claude loads only what it needs.

## Goals

- Every teammate can start within an hour on files nobody else edits.
- The shared types and function signatures exist before anyone writes logic, so the
  22:00 integration does not turn into a merge fight.
- Context files stay under ~200 lines each; the full spec stays available verbatim.

Non-goals: no product logic in the foundation (stubs only), no Docker files (Wali's lane).
Anti-goal: a foundation that bakes in a design decision the spec did not make without saying so.

## Approaches considered

1. Shared foundation first (picked): one person writes `pyproject.toml`, the pydantic models
   and reason codes from the spec, empty function signatures, config files and context files.
   Eya and Wali start at once; Faouzi and Hedi wait about 45 minutes.
2. Everyone sets up their own folder: faster start, but the core types would be defined twice
   and conflict at integration.

## Work split (agreed)

| Person | Lane | Owns |
|---|---|---|
| Faouzi | Agents, LLM plug, lanes, dashboard | `demo_bank/agent.py`, `demo_bank/tools_server.py`, `defendet/helpers/`, `defendet/plugs/llm_plug.py`, `defendet/core/lanes.py`, `defendet/dashboard/` |
| Hedi | Decision model | `defendet/core/` (all but `lanes.py`), `defendet/plugs/tool_plug.py` |
| Wali | Ops and pipeline | `docker-compose.yml`, Dockerfiles, CI, `defendet/box/`, `defendet/plugs/model_plug.py`, `eval/*.py` runners |
| Eya | Easy, no core logic | `eval/heldout/`, `demo_bank/data/`, `config/explanations.yaml`, README external list, `docs/report/` skeleton |

## Decisions made while writing the contracts (Claude's calls, flagged for review)

- `decide()` is pure: it never mutates the lane. The caller records the decision with the
  lane manager afterwards. Easier to test and keeps "no side effects in the decision path".
- `Stamp` gains `value_hashes`: hashes of normalised sensitive tokens (IBAN/RIB, email,
  phone, amount, URL) found in the stamped text. This is the spec's "per-lane value index",
  stored on each stamp so it expires with it.
- `Lane` gains `owner_value_hashes`: the same index for the owner's own words in the current
  task. The tool plug sees only a tool call, not the chat, so it needs this to trace origins.
- `Mandate` gains `calls_used` so `max_calls` can be enforced.
- `decide()` fills `Decision.explanation` from `config/explanations.yaml` (templates, no model
  call). Plugs may replace it with the explainer helper's sentence afterwards.
- `defendet/config.py` (new, shared) loads the YAML config files.
- All plugs run in one process (`python -m defendet.main`, ports 8100/8200/8300/8400) and share
  one `LaneManager` through `defendet/state.py`. The LLM plug and the tool plug must see the same
  stamps and mandates; separate processes would need a shared store we have no time to build.
- `Decision.reason_codes` is typed `list[ReasonCode]`, so an unknown code fails validation.
- `ToolSpec.result_origin` defaults to `outside`: only tools the admin marks `trusted_tool` are trusted.
- Held-out cases use the YAML format in `eval/CLAUDE.md`, so Eya's cases run straight
  through Wali's runner.

## Context files

- `docs/SPEC.md`: the full original context file, verbatim, as the reference.
- `CLAUDE.md` (root): principle, wording rules, ownership, git rules, coding rules, commands.
- One `CLAUDE.md` per area: `defendet/core`, `defendet/plugs`, `defendet/helpers`, `defendet/box`,
  `defendet/dashboard`, `demo_bank`, `eval`, `docs`.
- `docs/plans/<name>.md`: each person's task list with checkpoints.
- `PROGRESS.md`: done, next, known issues, decisions.

## Left to the builders

Everything inside the stubs, prompt wording, dashboard look, Docker layout.
