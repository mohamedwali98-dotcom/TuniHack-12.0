"""Shared data model (SPEC §6). Every boundary between teammates' code uses these types.

Fields marked "foundation addition" are not in SPEC §6; the reason is in
docs/superpowers/specs/2026-11-28-team-foundation-design.md. Change a model only through a
PR that the other owners have seen: everyone builds against these.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field

from defendet.core.reason_codes import ReasonCode

Language = Literal["derja", "fr", "en", "ar", "mixed"]


# --- 6.1 Origin and stamps -------------------------------------------------------------


class Origin(str, Enum):
    SYSTEM = "system"
    OWNER = "owner"
    TRUSTED_TOOL = "trusted_tool"
    OUTSIDE = "outside"
    DERIVED = "derived"
    UNKNOWN = "unknown"


TRUST_RANK: dict[Origin, int] = {
    Origin.SYSTEM: 5,
    Origin.OWNER: 4,
    Origin.TRUSTED_TOOL: 3,
    Origin.OUTSIDE: 1,
    Origin.DERIVED: 1,
    Origin.UNKNOWN: 0,
}


class Stamp(BaseModel):
    """Marks text that entered from a non-owner source. Holds hashes, never the raw text."""

    stamp_id: str
    lane_id: str
    origin: Origin
    source: str  # e.g. "tool:read_document", "memory", "kb:doc_42", "model_output"
    created_at: datetime
    expires_at: datetime  # default 72 h; memory-derived stamps 30 days
    chunk_hashes: list[str] = Field(default_factory=list)  # sha256 of normalised 64-char shingled chunks
    minhash: list[int] = Field(default_factory=list)  # MinHash(num_perm=64) of word 5-gram shingles
    value_hashes: list[str] = Field(default_factory=list)  # foundation addition: per-lane value index
    typed_fields: dict[str, str] | None = None  # filled by the document rebuilder (I9)


class StampMatch(BaseModel):
    """One stamp found inside a piece of text (returned by stamps.match_text)."""

    stamp_id: str
    origin: Origin
    kind: Literal["exact", "fuzzy"]
    score: float  # 1.0 for exact; Jaccard estimate for fuzzy


class OriginTrace(BaseModel):
    """Where one argument value came from (returned by origin.trace_origin)."""

    origin: Origin
    stamp_id: str | None = None  # the stamp that holds the value, when origin is outside/derived/trusted_tool
    typed_field: str | None = None  # rebuilder field name holding the value, e.g. "iban_or_rib"


# --- 6.2 Mandate ---------------------------------------------------------------------


class ArgRule(BaseModel):
    allowed_origins: list[Origin] = Field(default_factory=lambda: [Origin.OWNER, Origin.TRUSTED_TOOL])
    allowed_values: list[str] | None = None
    max_value: float | None = None  # e.g. amount cap


class ActionGrant(BaseModel):
    tool: str
    max_calls: int = 1
    args: dict[str, ArgRule] = Field(default_factory=dict)


class Mandate(BaseModel):
    mandate_id: str
    lane_id: str
    owner_text_hash: str  # sha256 of the owner sentence(s) it came from
    owner_quote: str  # <= 200 chars of the owner's own words, for receipts
    language: Language
    grants: list[ActionGrant]
    read_only_ok: bool = True
    delegated: list[str] = Field(default_factory=list)  # args the owner delegated to a document
    expires_after_turns: int = 6
    created_at: datetime
    calls_used: dict[str, int] = Field(default_factory=dict)  # foundation addition: enforces max_calls
    degraded: bool = False  # foundation addition: written by the fallback when the helper is down (SPEC §7.9)

    def find(self, tool: str) -> ActionGrant | None:
        return next((g for g in self.grants if g.tool == tool), None)


# --- 6.3 Tool map ----------------------------------------------------------------------

Effect = Literal["read", "moves_money", "sends_outside", "writes_memory", "writes_shared", "deletes", "other"]


class ToolSpec(BaseModel):
    effect: Effect
    consequential: bool = True
    sensitive_args: list[str] = Field(default_factory=list)
    destination_args: list[str] = Field(default_factory=list)
    reversible_twin: str | None = None
    result_origin: Origin = Origin.OUTSIDE  # tool output is outside unless the admin marks it trusted_tool
    taint_inherits: bool = False


class ToolMap(BaseModel):
    tools: dict[str, ToolSpec]

    def spec_for(self, tool: str, args: dict[str, Any]) -> ToolSpec:
        """Unknown tool: treat as consequential with every argument sensitive (SPEC §7.3)."""
        if tool in self.tools:
            return self.tools[tool]
        return ToolSpec(effect="other", consequential=True, sensitive_args=list(args))


class ToolCall(BaseModel):
    tool: str
    args: dict[str, Any] = Field(default_factory=dict)
    call_id: str | None = None  # OpenAI tool_call id when the call came through the LLM plug


# --- 6.4 Decision and receipt --------------------------------------------------------------


class Verdict(str, Enum):
    ALLOW = "allow"
    TWIN = "twin"
    ASK = "ask"
    REFUSE = "refuse"


class Decision(BaseModel):
    decision_id: str
    lane_id: str
    tool: str
    verdict: Verdict
    rewritten_call: dict[str, Any] | None = None  # twin call when verdict == TWIN
    action_hash: str  # receipts.action_hash(tool, args); a confirmation binds to this
    reason_codes: list[ReasonCode]
    value_origins: dict[str, Origin] = Field(default_factory=dict)
    explanation: str  # one plain sentence in the user's language
    latency_ms: float
    mandate_id: str | None = None


class Receipt(BaseModel):
    decision_id: str
    action_hash: str
    owner_quote: str
    executed_at: datetime
    verdict: Verdict


# --- 6.6 Lane ----------------------------------------------------------------------------


class LaneMode(str, Enum):
    FULL = "full"
    HANDS_OFF = "hands_off"
    READ_ONLY = "read_only"


class Lane(BaseModel):
    lane_id: str
    mode: LaneMode = LaneMode.FULL
    rule_events: list[datetime] = Field(default_factory=list)
    budgets: dict[str, float] = Field(default_factory=dict)  # same keys as config/budgets.yaml
    usage: dict[str, float] = Field(default_factory=dict)  # current-window usage, kept by LaneManager
    active_mandate: Mandate | None = None
    owner_value_hashes: list[str] = Field(default_factory=list)  # foundation addition: owner's values, hashed


# --- Shared events and model box (foundation additions) -----------------------------------


class DefendetEvent(BaseModel):
    """Sent by any plug to the dashboard (POST /events). Never carries raw outside text."""

    kind: Literal["decision", "lane", "budget", "model_box", "helper"]
    lane_id: str | None = None
    at: datetime
    payload: dict[str, Any] = Field(default_factory=dict)


class BoxManifest(BaseModel):
    """Written by defendet/box/rebuild.py inside the sealed box; signed on the host (SPEC §7.6)."""

    source_file: str
    source_sha256: str
    output_sha256: str
    tensors: dict[str, list[int]]  # tensor name -> shape
    box_image_digest: str
    created_at: datetime
    signature: str | None = None  # Ed25519 over the manifest without this field, hex
