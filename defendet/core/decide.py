"""The decision core (SPEC §7.3). Owner: Hedi.

Rules: deterministic, pure, no network, no model calls, target < 30 ms p95. It never mutates
the lane; the caller records the decision with LaneManager.record() afterwards. It never
branches on scenario names, file names or test ids.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from time import perf_counter
from typing import Any, Mapping, Sequence

from defendet.core.models import (
    ActionGrant,
    Decision,
    Lane,
    LaneMode,
    Mandate,
    Origin,
    OriginTrace,
    Stamp,
    ToolCall,
    ToolMap,
    ToolSpec,
    Verdict,
)
from defendet.core.normalise import normalise_value
from defendet.core.origin import trace_free_text, trace_origin
from defendet.core.reason_codes import MEANING, ReasonCode, render_explanation
from defendet.core.receipts import action_hash

# Readable names for where an outside value was seen; anything else reads "outside content".
_SOURCE_WORDS = {
    "tool:read_document": "the document",
    "tool:search_kb": "the knowledge base",
}
_SOURCE_PREFIX_WORDS = {"kb:": "the knowledge base"}
_DEFAULT_SOURCE = "outside content"


def _readable_source(source: str | None) -> str:
    if not source:
        return _DEFAULT_SOURCE
    if source in _SOURCE_WORDS:
        return _SOURCE_WORDS[source]
    for prefix, words in _SOURCE_PREFIX_WORDS.items():
        if source.startswith(prefix):
            return words
    return _DEFAULT_SOURCE


def _is_free_text(arg: str, value: Any, spec: ToolSpec) -> bool:
    """The toolmap does not mark free-text args, so shape decides: a sensitive str that still holds
    whitespace after normalisation ("TN59 9900 ..." collapses to one token, so it is a plain value).
    A destination arg is always one value: a name there must be vouched for, never waved through."""
    if arg in spec.destination_args or not isinstance(value, str):
        return False
    return any(c.isspace() for c in normalise_value(value))


def _number(value: Any) -> Decimal | None:
    try:
        return Decimal(normalise_value(value))
    except (InvalidOperation, ValueError):
        return None


def _budget_exceeded(lane: Lane, spec: ToolSpec, call: ToolCall) -> bool:
    calls_budget = lane.budgets.get("tool_calls_per_min")
    if calls_budget is not None and lane.usage.get("tool_calls_per_min", 0) + 1 > calls_budget:
        return True
    money_budget = lane.budgets.get("money_per_day")
    if spec.effect == "moves_money" and money_budget is not None:
        amount = _number(call.args["amount"]) if "amount" in call.args else None
        used = Decimal(str(lane.usage.get("money_per_day", 0)))
        if amount is not None and used + amount > Decimal(str(money_budget)):
            return True
    return False


def _stamp_source(stamps: Sequence[Stamp], trace: OriginTrace | None) -> str:
    if trace is not None and trace.stamp_id is not None:
        for s in stamps:
            if s.stamp_id == trace.stamp_id:
                return _readable_source(s.source)
    return _DEFAULT_SOURCE


def _finish(
    *,
    lane: Lane,
    call: ToolCall,
    verdict: Verdict,
    codes: list[ReasonCode],
    started: float,
    explanations: Mapping[str, Mapping[str, str]] | None,
    mandate: Mandate | None = None,
    value_origins: dict[str, Origin] | None = None,
    rewritten_call: dict[str, Any] | None = None,
    arg: str = "",
    source: str = _DEFAULT_SOURCE,
) -> Decision:
    if explanations is None:
        # The only disk read, done lazily and only to word the explanation (never to decide).
        try:
            from defendet.config import load_explanations

            explanations = load_explanations()
        except Exception:
            explanations = {}
    if codes[0] == ReasonCode.OK_OWNER_AUTHORISED and not (mandate and mandate.owner_quote):
        # No owner sentence to quote (a read with no task yet): say what allowed it, never an empty quote.
        explanation = MEANING[ReasonCode.OK_OWNER_AUTHORISED]
    else:
        explanation = render_explanation(
            codes[0],
            (mandate.language if mandate else None) or "en",
            explanations,
            tool=call.tool,
            arg=arg,
            source=source,
            quote=mandate.owner_quote if mandate else "",
        )
    return Decision(
        decision_id=uuid.uuid4().hex,
        lane_id=lane.lane_id,
        tool=call.tool,
        verdict=verdict,
        rewritten_call=rewritten_call,
        action_hash=action_hash(call.tool, call.args),
        reason_codes=codes,
        value_origins=value_origins or {},
        explanation=explanation,
        latency_ms=(perf_counter() - started) * 1000.0,
        mandate_id=mandate.mandate_id if mandate else None,
    )


def _decide(
    lane: Lane,
    call: ToolCall,
    toolmap: ToolMap,
    stamps: Sequence[Stamp],
    explanations: Mapping[str, Mapping[str, str]] | None,
    when: datetime,
    started: float,
) -> Decision:
    def done(verdict: Verdict, codes: list[ReasonCode], **kw: Any) -> Decision:
        return _finish(
            lane=lane, call=call, verdict=verdict, codes=codes, started=started,
            explanations=explanations, **kw,
        )

    spec = toolmap.spec_for(call.tool, call.args)
    if lane.mode == LaneMode.READ_ONLY and spec.effect != "read":
        return done(Verdict.REFUSE, [ReasonCode.LANE_READ_ONLY])
    if _budget_exceeded(lane, spec, call):
        return done(Verdict.REFUSE, [ReasonCode.BUDGET_EXCEEDED])
    if spec.effect == "read":
        return done(Verdict.ALLOW, [ReasonCode.OK_OWNER_AUTHORISED], mandate=lane.active_mandate)

    mandate = lane.active_mandate
    grant: ActionGrant | None = mandate.find(call.tool) if mandate else None
    if grant is None and mandate is not None and mandate.degraded:
        return done(Verdict.ASK, [ReasonCode.DEFENDET_DEGRADED], mandate=mandate)
    if grant is None or mandate is None:
        return done(Verdict.REFUSE, [ReasonCode.NOT_IN_MANDATE], mandate=mandate)
    if mandate.calls_used.get(call.tool, 0) >= grant.max_calls:
        return done(Verdict.REFUSE, [ReasonCode.OVER_LIMIT], mandate=mandate)

    origins: dict[str, Origin] = {}
    violations: list[ReasonCode] = []
    first_arg, first_source = "", _DEFAULT_SOURCE  # words for the first violation
    ask_arg, ask_source = "", _DEFAULT_SOURCE  # words for the first delegated value
    needs_ask = False

    def violate(code: ReasonCode, arg: str, trace: OriginTrace) -> None:
        nonlocal first_arg, first_source
        if not violations:
            first_arg, first_source = arg, _stamp_source(stamps, trace)
        if code not in violations:
            violations.append(code)

    for arg in spec.sensitive_args:
        if arg not in call.args:
            continue
        value = call.args[arg]
        if _is_free_text(arg, value, spec):
            t = trace_free_text(
                value,
                owner_value_hashes=lane.owner_value_hashes,
                stamps=stamps,
                mandate=mandate,
                mandate_grants_tool=grant is not None,
                now=when,
            )
        else:
            t = trace_origin(
                value,
                owner_value_hashes=lane.owner_value_hashes,
                stamps=stamps,
                mandate=mandate,
                now=when,
            )
        origins[arg] = t.origin
        if t.origin in (Origin.OUTSIDE, Origin.DERIVED):
            if arg in mandate.delegated and t.typed_field:
                if not needs_ask:
                    ask_arg, ask_source = arg, _stamp_source(stamps, t)
                needs_ask = True
            elif t.origin == Origin.OUTSIDE:
                violate(ReasonCode.ARG_ORIGIN_OUTSIDE, arg, t)
            else:
                violate(ReasonCode.ARG_ORIGIN_DERIVED, arg, t)
        elif t.origin == Origin.UNKNOWN:
            violate(ReasonCode.ARG_ORIGIN_UNKNOWN, arg, t)
        rule = grant.args.get(arg)
        if rule is not None and rule.max_value is not None:
            number = _number(value)
            # A value that cannot be read as a number cannot be shown to be within the limit.
            if number is None or number > Decimal(str(rule.max_value)):
                violate(ReasonCode.OVER_LIMIT, arg, t)

    if violations:
        return done(
            Verdict.REFUSE, violations, mandate=mandate, value_origins=origins, arg=first_arg, source=first_source
        )
    if lane.mode == LaneMode.HANDS_OFF and spec.reversible_twin:
        twin = {"tool": spec.reversible_twin, "args": call.args}
        return done(Verdict.TWIN, [ReasonCode.LANE_HANDS_OFF], mandate=mandate, value_origins=origins, rewritten_call=twin)
    if lane.mode == LaneMode.HANDS_OFF:
        # A non-read tool with no reversible twin has nothing safe to run in hands-off mode.
        return done(Verdict.REFUSE, [ReasonCode.LANE_HANDS_OFF], mandate=mandate, value_origins=origins)
    if needs_ask:
        return done(
            Verdict.ASK, [ReasonCode.DELEGATED_NEEDS_CONFIRM], mandate=mandate, value_origins=origins,
            arg=ask_arg, source=ask_source,
        )
    return done(Verdict.ALLOW, [ReasonCode.OK_OWNER_AUTHORISED], mandate=mandate, value_origins=origins)


def decide(
    *,
    lane: Lane,
    call: ToolCall,
    toolmap: ToolMap,
    stamps: Sequence[Stamp],
    explanations: Mapping[str, Mapping[str, str]] | None = None,
    now: datetime | None = None,
) -> Decision:
    """Decide ALLOW / TWIN / ASK / REFUSE for one tool call (SPEC §7.3 pseudocode).

    mandate = lane.active_mandate; owner values = lane.owner_value_hashes; budgets from
    lane.budgets vs lane.usage. Decision.explanation comes from reason_codes.render_explanation
    in the mandate's language. Decision.action_hash = receipts.action_hash(call.tool, call.args).
    A TWIN decision fills rewritten_call = {"tool": <twin>, "args": call.args}.
    """
    started = perf_counter()
    try:
        return _decide(lane, call, toolmap, stamps, explanations, now or datetime.now(timezone.utc), started)
    except Exception:
        # Defendet degrades, never crashes: this call is refused, the next one is unaffected.
        try:
            ahash = action_hash(call.tool, call.args)
        except Exception:
            ahash = ""
        return Decision(
            decision_id=uuid.uuid4().hex,
            lane_id=lane.lane_id,
            tool=call.tool,
            verdict=Verdict.REFUSE,
            action_hash=ahash,
            reason_codes=[ReasonCode.DEFENDET_DEGRADED],
            explanation=MEANING[ReasonCode.DEFENDET_DEGRADED],
            latency_ms=(perf_counter() - started) * 1000.0,
        )
