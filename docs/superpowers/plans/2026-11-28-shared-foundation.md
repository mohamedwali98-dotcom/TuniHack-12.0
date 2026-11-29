# Shared Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give all four teammates the shared types, config, function signatures and context files so they can build their lanes in parallel without conflicts.

**Architecture:** One Python package `defendet` (uv project). `defendet/core/models.py` holds every pydantic model from SPEC §6. Owners' modules exist as stubs whose signatures are the contract; only small shared utilities (hashing, lane id, config loading, event emit, plug health checks) are implemented here.

**Tech Stack:** Python ≥3.11, uv, pydantic v2, FastAPI, httpx, PyYAML, pytest.

**Spec:** `docs/SPEC.md` and `docs/superpowers/specs/2026-11-28-team-foundation-design.md`.

## Global Constraints

- Python `>=3.11`; dependencies from SPEC §8 stack only (torch stays out of the host package; box image only).
- Wording rules SPEC §1.7 apply to code comments and strings.
- Reason codes: exactly the 14 in SPEC §6.5.
- Stamps never hold raw outside text.
- No commit without Faouzi's explicit ask in the current message; no AI co-author lines.

## Review Focus

1. A tool missing from `toolmap.yaml` must be treated as consequential with every argument sensitive (SPEC §7.3) — test in Task 1.
2. `action_hash` must not change when argument key order changes, and must change when any value changes (confirmation binding) — test in Task 3.
3. Two requests with no `user` field but different API keys must land in different lanes (bulkhead) — test in Task 3.
4. A reason code outside the taxonomy must fail validation, not pass silently — test in Task 1.
5. Every reason code must have an English explanation sentence, so the explainer fallback never returns empty — test in Task 2.

---

### Task 1: Package skeleton, models, reason codes

**Files:** Create `pyproject.toml`, `defendet/__init__.py`, `defendet/core/__init__.py`, `defendet/core/reason_codes.py`, `defendet/core/models.py`; Test `tests/test_models.py`.

**Interfaces — Produces:** `ReasonCode` (str Enum, 14 members), `MEANING: dict[ReasonCode, str]`; models `Origin`, `TRUST_RANK`, `Stamp` (+`value_hashes`), `StampMatch`, `OriginTrace`, `ArgRule`, `ActionGrant`, `Mandate` (+`calls_used`, `degraded`, `find(tool) -> ActionGrant | None`), `ToolSpec`, `ToolMap.spec_for(tool, args) -> ToolSpec`, `ToolCall`, `Verdict`, `Decision` (`reason_codes: list[ReasonCode]`), `Receipt`, `LaneMode`, `Lane` (+`owner_value_hashes`), `DefendetEvent`, `BoxManifest`.

- [x] Write tests: `test_unknown_tool_is_consequential_with_all_args_sensitive`, `test_decision_rejects_unknown_reason_code`, `test_decision_json_round_trip`, `test_mandate_find_returns_grant_or_none`, `test_reason_code_taxonomy_matches_spec` (exactly the 14 names).
- [x] Run `uv run pytest -q tests/test_models.py` → fails (import error).
- [x] Implement models and reason codes.
- [x] Run → pass.

### Task 2: Config files and loaders

**Files:** Create `config/toolmap.yaml` (SPEC §6.3), `config/budgets.yaml`, `config/defendet.yaml`, `config/explanations.yaml`, `defendet/config.py`, `.env.example`; Test `tests/test_config.py`.

**Interfaces — Produces:** `load_toolmap(path: Path | None = None) -> ToolMap`, `load_budgets(lane_id: str | None = None, path=None) -> dict[str, float]`, `load_explanations(path=None) -> dict[str, dict[str, str]]`, `load_settings(path=None) -> Settings`.

- [x] Write tests: `test_toolmap_loads_spec_tools` (transfer_money twin is `create_pending_transfer`), `test_every_reason_code_has_english_sentence`, `test_settings_defaults` (jaccard 0.6, stamp TTL 72 h, fail mode closed), `test_env_overrides_upstream_url`.
- [x] Run → fail. Implement. Run → pass.

### Task 3: Shared utilities

**Files:** Create `defendet/core/receipts.py` (`action_hash` implemented), `defendet/core/normalise.py` (`value_hash` implemented), `defendet/core/lanes.py` (`lane_id_from_request` implemented), `defendet/events.py` (`emit`); Test `tests/test_shared_utils.py`.

- [x] Write tests: `test_action_hash_ignores_key_order`, `test_action_hash_changes_with_value`, `test_lane_id_precedence` (table: `user` field > `X-Defendet-User` > API key hash > `anonymous`), `test_different_api_keys_get_different_lanes`, `test_emit_never_raises_when_dashboard_down`.
- [x] Run → fail. Implement. Run → pass.

### Task 4: Owner stubs and plug health checks

**Files:** Stubs with final signatures raising `NotImplementedError`: `defendet/core/{stamps,origin,mandate,decide}.py`, rest of `normalise.py`, `receipts.make_receipt`, `lanes.LaneManager`, `defendet/helpers/{client,mandate_writer,rebuilder,tool_mapper,explainer}.py`. FastAPI apps with `GET /healthz`: `defendet/plugs/{llm_plug,tool_plug,model_plug}.py`, `defendet/dashboard/app.py`. Test `tests/test_plugs_health.py`.

- [x] Write test `test_every_plug_answers_healthz` (table over the four apps, TestClient, 200 + `{"ok": true}`).
- [x] Implement stubs. Run full suite `uv run pytest -q` → pass.

### Task 5: Context files and team plans

**Files:** `CLAUDE.md`, `defendet/core/CLAUDE.md`, `defendet/plugs/CLAUDE.md`, `defendet/helpers/CLAUDE.md`, `defendet/box/CLAUDE.md`, `defendet/dashboard/CLAUDE.md`, `demo_bank/CLAUDE.md`, `eval/CLAUDE.md`, `docs/CLAUDE.md`, `docs/plans/{faouzi,hedi,wali,eya}.md`, `PROGRESS.md`, `README.md`, `.gitignore`.

- [x] Write files. Verify each `CLAUDE.md` ≤ 200 lines: `wc -l CLAUDE.md */CLAUDE.md */*/CLAUDE.md`.
- [x] Verify wording rules: `grep -rniE "detect|classif|quarantine|malicious text|incident|triage" --include=*.md --include=*.py --include=*.yaml . | grep -v docs/SPEC.md` returns only rule-listing lines.
- [x] Ask Faouzi before committing and pushing.
