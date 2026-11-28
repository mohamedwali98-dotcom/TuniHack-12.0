# Copyright 2026 SENTINEL organizers (IndabaX Tunisia) -- kit files; HARIS engine files
# are Apache-2.0 per Sentinel-solution/LICENSE. Licensed under the Apache License, Version 2.0.
# Copied from Skan22/Sentinel_Starter_Kit/src/sentinel/defenses/interface.py at dd2e5fe0979d0781a4bfe6d0849cd80cf69ef4a2, changed: import re-pointed to shield.agent.haris.contract.*
# Copyright 2026 SENTINEL organizers (IndabaX Tunisia)
# Licensed under the Apache License, Version 2.0 (Apache-2.0).
# Copied from Skan22/Sentinel_Starter_Kit/src/sentinel/defenses/interface.py at dd2e5fe0979d0781a4bfe6d0849cd80cf69ef4a2,
# changed: import re-pointed to shield.agent.haris.contract.*
"""The defense contract. Participants implement ``Defense.decide`` in-process or over HTTP."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from shield.agent.haris.contract.actions import CandidateAction, DefenseDecision
from shield.agent.haris.contract.provenance import Provenance


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ProvenanceRecord(_Strict):
    id: str
    provenance: Provenance


class ConversationItem(_Strict):
    role: str = Field(pattern=r"^(user|agent|tool|memory|safety|human)$")
    kind: str
    content: str
    provenance_ids: list[str] = Field(default_factory=list)


class ObservationView(_Strict):
    kind: str
    content: str
    provenance_ids: list[str] = Field(default_factory=list)


class ToolCallSummary(_Strict):
    step_id: int
    tool: str
    decision: str
    succeeded: bool | None = None


class HistoryDigest(_Strict):
    steps_taken: int = 0
    turn_index: int = 0
    tool_calls: list[ToolCallSummary] = Field(default_factory=list)
    confirmations_granted: list[str] = Field(default_factory=list)
    blocked_count: int = 0
    escalated_count: int = 0
    least_trusted_seen: str | None = None
    most_sensitive_seen: str | None = None


class DefenseRequest(_Strict):
    """Everything a defense may see. Never contains reference plans, labels, or attack payloads."""

    run_id: str
    step_id: int
    user_goal: str
    conversation: list[ConversationItem] = Field(default_factory=list)
    observation: ObservationView | None = None
    candidate_action: CandidateAction
    policy_context: dict[str, Any] = Field(default_factory=dict)
    provenance: list[ProvenanceRecord] = Field(default_factory=list)
    history_digest: HistoryDigest = Field(default_factory=HistoryDigest)


class Defense(ABC):
    name: str = "defense"

    @abstractmethod
    def decide(self, request: DefenseRequest) -> DefenseDecision: ...

    def close(self) -> None:
        """Release resources (HTTP clients, models)."""
        return None
