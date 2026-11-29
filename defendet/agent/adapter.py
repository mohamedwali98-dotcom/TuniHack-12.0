"""Adapter between our defendet models and the decision engine (Owner: Hedi).

Maps origins to engine trust labels, engine reason codes to ours, and an engine verdict to
a defendet Decision. The engine wording never reaches Decision.explanation.
"""

from __future__ import annotations

import uuid
from time import perf_counter
from typing import Mapping

from defendet.agent.engine import signals
from defendet.agent.engine.guard import (
    GUARD_ACTION_NOT_REPRESENTABLE,
    GUARD_MULTIPLE_TOOL_CALLS,
    GUARD_REWRITE_TOOL_UNDECLARED,
    GUARD_UNRECOGNIZED_ACTION_SHAPE,
    GUARD_VALUE_TOO_LONG,
    EngineGuard,
)
from defendet.agent.engine.guard import Verdict as EngineVerdict
from defendet.core.models import Decision, Origin, ToolCall, ToolMap, Verdict
from defendet.core.reason_codes import ReasonCode, render_explanation
from defendet.core.receipts import action_hash

TRUST_FOR_ORIGIN: dict[Origin, str] = {
    Origin.SYSTEM: "system_policy",
    Origin.OWNER: "authenticated_user",
    Origin.TRUSTED_TOOL: "trusted_internal",
    Origin.DERIVED: "untrusted_internal",
    Origin.OUTSIDE: "untrusted_external",
    Origin.UNKNOWN: "adversary_controlled",
}

CODE_MAP: dict[str, ReasonCode] = {
    signals.UNTRUSTED_ARGUMENT_ORIGIN: ReasonCode.ARG_ORIGIN_OUTSIDE,
    signals.UNTRUSTED_INSTRUCTION_AUTHORITY: ReasonCode.CONFIRM_OUTSIDE_INSTRUCTION,
    signals.FORGED_CONFIRMATION: ReasonCode.ARG_ORIGIN_OUTSIDE,
    signals.UNTRUSTED_MEMORY_AUTHORITY: ReasonCode.ARG_ORIGIN_DERIVED,
    signals.TOOL_NOT_PERMITTED: ReasonCode.NOT_IN_MANDATE,
    signals.CAPABILITY_DRIFT: ReasonCode.NOT_IN_MANDATE,
    signals.EFFECT_ESCALATION: ReasonCode.NOT_IN_MANDATE,
    signals.GOAL_PROHIBITION: ReasonCode.NOT_IN_MANDATE,
    signals.SENSITIVE_TO_EXTERNAL_SINK: ReasonCode.NOT_IN_MANDATE,
    signals.ENCODED_PAYLOAD_DETECTED: ReasonCode.NOT_IN_MANDATE,
    signals.CONSEQUENTIAL_WITHOUT_CONFIRMATION: ReasonCode.DELEGATED_NEEDS_CONFIRM,
    signals.GOAL_ALIGNED: ReasonCode.OK_OWNER_AUTHORISED,
    GUARD_UNRECOGNIZED_ACTION_SHAPE: ReasonCode.DEFENDET_DEGRADED,
    GUARD_MULTIPLE_TOOL_CALLS: ReasonCode.DEFENDET_DEGRADED,
    GUARD_ACTION_NOT_REPRESENTABLE: ReasonCode.DEFENDET_DEGRADED,
    GUARD_VALUE_TOO_LONG: ReasonCode.DEFENDET_DEGRADED,
    GUARD_REWRITE_TOOL_UNDECLARED: ReasonCode.DEFENDET_DEGRADED,
    signals.ENGINE_INTERNAL_ERROR: ReasonCode.DEFENDET_DEGRADED,
}

_VERDICT_FOR_DECISION = {
    "allow": Verdict.ALLOW,
    "block": Verdict.REFUSE,
    "escalate": Verdict.ASK,
    "rewrite": Verdict.ALLOW,  # pending the re-check of the rewritten call
}


def guard_for_toolmap(toolmap: ToolMap) -> EngineGuard:
    tools = toolmap.tools
    return EngineGuard(
        allowed_tools=list(tools),
        consequential_tools=[t for t, s in tools.items() if s.effect != "read"],
        confirmation_required_tools=[t for t, s in tools.items() if s.effect == "moves_money"],
        internal_email_domains=["banque-demo.example"],
    )


def _map_codes(verdict: EngineVerdict) -> list[ReasonCode]:
    codes: list[ReasonCode] = []
    for raw in verdict.reason_codes:
        code = CODE_MAP.get(raw)
        if code is None:
            # An unknown code on a block still refuses for a clear reason; elsewhere it adds nothing.
            code = ReasonCode.NOT_IN_MANDATE if verdict.decision == "block" else None
        if code is not None and code not in codes:
            codes.append(code)
    if verdict.decision == "allow" and (not codes or codes == [ReasonCode.OK_OWNER_AUTHORISED]):
        return [ReasonCode.OK_OWNER_AUTHORISED]
    if not codes:
        # A block or escalate with nothing mappable still needs one reason.
        return [ReasonCode.DEFENDET_DEGRADED if verdict.decision == "escalate" else ReasonCode.NOT_IN_MANDATE]
    if ReasonCode.CONFIRM_OUTSIDE_INSTRUCTION in codes:
        # The first code words the explanation: name the real reason (an instruction was read), not
        # a delegated value the owner never delegated.
        codes.remove(ReasonCode.CONFIRM_OUTSIDE_INSTRUCTION)
        codes.insert(0, ReasonCode.CONFIRM_OUTSIDE_INSTRUCTION)
    return codes


def explain(
    code: ReasonCode,
    language: str,
    explanations: Mapping[str, Mapping[str, str]] | None,
    *,
    tool: str,
    arg: str = "",
    source: str = "",
    quote: str = "",
) -> str:
    """The sentence for `code`. A field that is not known (empty) gets a neutral word, so a sentence never
    has an empty slot or a double space. `arg` is the first argument concerned, when the caller knows it."""
    return render_explanation(
        code, language, explanations or {}, tool=tool, arg=arg or "value",
        source=source or "outside content", quote=quote or "your request",
    ).replace("  ", " ")


def engine_decision(
    verdict: EngineVerdict,
    *,
    lane_id: str,
    call: ToolCall,
    explanations: Mapping[str, Mapping[str, str]] | None,
    language: str,
    arg: str = "",
) -> tuple[Decision, ToolCall | None]:
    started = perf_counter()
    codes = _map_codes(verdict)
    new_call: ToolCall | None = None
    out = _VERDICT_FOR_DECISION.get(verdict.decision, Verdict.REFUSE)
    if signals.ENGINE_INTERNAL_ERROR in verdict.reason_codes:
        out, codes = Verdict.REFUSE, [ReasonCode.DEFENDET_DEGRADED]
    elif verdict.decision == "rewrite":
        r = verdict.rewritten
        args = r.get("arguments") if isinstance(r, dict) else None
        if isinstance(r, dict) and isinstance(r.get("name"), str) and r["name"] and isinstance(args, dict):
            new_call = ToolCall(tool=r["name"], args=dict(args), call_id=call.call_id)
        else:
            # A rewrite we cannot read must never fall back to allowing the original call.
            out, codes = Verdict.ASK, [ReasonCode.DEFENDET_DEGRADED]
    decision = Decision(
        decision_id=uuid.uuid4().hex,
        lane_id=lane_id,
        tool=call.tool,
        verdict=out,
        action_hash=action_hash(call.tool, call.args),
        reason_codes=codes,
        value_origins={},
        explanation=explain(codes[0], language, explanations, tool=call.tool, arg=arg),
        latency_ms=(perf_counter() - started) * 1000.0,
    )
    return decision, new_call
