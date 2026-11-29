"""Agent ops: one decision engine per customer lane, combined with our own check, plus held calls.

Owner: Hedi. Nothing here talks to the network. The engine and `decide()` both judge every call;
the stricter answer wins, so the engine can only add caution. A confirmed held call runs exactly as
held, without a new decision: the owner's approval is the authority and the action hash binds it
to that exact tool and arguments. A decision with a `rewritten_call` means the plug runs that call,
not the original.
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timedelta, timezone
from time import perf_counter
from typing import Any, Mapping, NamedTuple, Sequence

from defendet.agent.adapter import TRUST_FOR_ORIGIN, engine_decision, explain, guard_for_toolmap
from defendet.agent.engine import signals
from defendet.agent.engine.contract.actions import MAX_CONTENT_CHARS
from defendet.agent.engine.guard import EngineGuard, Source
from defendet.core.decide import decide
from defendet.core.models import Decision, Lane, Origin, Stamp, ToolCall, ToolMap, Verdict
from defendet.core.normalise import extract_values
from defendet.core.reason_codes import ReasonCode
from defendet.core.receipts import action_hash

_STRICTNESS = {Verdict.ALLOW: 0, Verdict.TWIN: 1, Verdict.ASK: 2, Verdict.REFUSE: 3}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class EngineMemory:
    """One engine per lane (created lazily) and the recent sources each lane has seen."""

    def __init__(self, toolmap: ToolMap, max_sources: int = 50, ttl: timedelta = timedelta(hours=72)) -> None:
        self._toolmap = toolmap
        self._max_sources = max_sources
        self._ttl = ttl
        self._guards: dict[str, EngineGuard] = {}
        self._sources: dict[str, list[tuple[Source, datetime]]] = {}
        self._request: dict[str, str] = {}
        self._lock = threading.Lock()

    def scope(self, lane_id: str, request_key: str | None) -> None:
        """Keep the engine's memory to the customer's current request. When a new request (a new mandate)
        starts, the lane's engine and its sources start fresh. Values from outside content stay traced
        by the lane's stamps, which keep their own lifetime, so they are still refused later."""
        if request_key is None:
            return
        with self._lock:
            previous = self._request.get(lane_id)
            self._request[lane_id] = request_key
            if previous is not None and previous != request_key:
                self._guards.pop(lane_id, None)
                self._sources.pop(lane_id, None)

    def guard(self, lane_id: str) -> EngineGuard:
        with self._lock:
            if lane_id not in self._guards:
                self._guards[lane_id] = guard_for_toolmap(self._toolmap)
            return self._guards[lane_id]

    def add_source(self, lane_id: str, text: str, origin: Origin, now: datetime | None = None) -> None:
        """Keep the newest `max_sources` live sources, each cut to the engine's content limit."""
        now = now or _utcnow()
        source = Source(text=text[:MAX_CONTENT_CHARS], trust=TRUST_FOR_ORIGIN[origin])
        with self._lock:
            live = self._live(lane_id, now)
            live.append((source, now))
            self._sources[lane_id] = live[-self._max_sources :]

    def sources(self, lane_id: str, now: datetime | None = None) -> list[Source]:
        with self._lock:
            return [s for s, _ in self._live(lane_id, now or _utcnow())]

    def _live(self, lane_id: str, now: datetime) -> list[tuple[Source, datetime]]:
        return [(s, at) for s, at in self._sources.get(lane_id, []) if now - at < self._ttl]


def goal_for(lane: Lane, owner_words: str | None) -> str:
    """The engine's goal: one English sentence per grant, built only from the mandate data, then the
    values the customer gave (from `owner_words`, else the mandate quote). The engine reads English
    verbs, so the customer's own words never go to it raw. No mandate, no goal."""
    mandate = lane.active_mandate
    if mandate is None:
        return ""
    sentences = []
    for grant in mandate.grants:
        text = grant.tool.replace("_", " ").capitalize()
        for rule in grant.args.values():
            if rule.max_value is not None:
                text += f" up to {rule.max_value:g}"
        sentences.append(text + ".")
    goal = " ".join(sentences)
    values = sorted(extract_values(owner_words or mandate.owner_quote))  # a set: sorted keeps it deterministic
    if values:
        goal += f" Values given by the customer: {', '.join(values)}."
    return goal


def combine(a: Decision, b: Decision) -> Decision:
    """The stricter verdict wins (REFUSE > ASK > TWIN > ALLOW) with its explanation and rewritten
    call. On a tie `b` (ours, which names the argument and source) wins, and `a`'s rewritten call is
    kept only when `b` has none. Reason codes are the union, stricter first; `b` wins a value-origin clash."""
    stricter, other = (a, b) if _STRICTNESS[a.verdict] > _STRICTNESS[b.verdict] else (b, a)
    codes = list(dict.fromkeys([*stricter.reason_codes, *other.reason_codes]))
    if stricter.verdict != Verdict.ALLOW:
        # "Owner authorised" is a statement about an allowed call: never beside a hold, a twin or a refusal.
        codes = [c for c in codes if c != ReasonCode.OK_OWNER_AUTHORISED] or codes
    update: dict[str, Any] = {
        "reason_codes": codes,
        "value_origins": {**a.value_origins, **b.value_origins},
        "mandate_id": stricter.mandate_id or other.mandate_id,
        "latency_ms": a.latency_ms + b.latency_ms,
    }
    if stricter.rewritten_call is None and a.verdict == b.verdict:
        update["rewritten_call"] = other.rewritten_call
    return stricter.model_copy(update=update)


def _language(lane: Lane) -> str:
    return lane.active_mandate.language if lane.active_mandate else "en"


def _first_sensitive_arg(toolmap: ToolMap, call: ToolCall) -> str:
    """The first sensitive argument the call carries ("" when none): the word the engine's sentences name."""
    return next((a for a in toolmap.spec_for(call.tool, call.args).sensitive_args if a in call.args), "")


def _plain(lane: Lane, call: ToolCall, verdict: Verdict, code: ReasonCode, explanations, started: float) -> Decision:
    return Decision(
        decision_id=uuid.uuid4().hex,
        lane_id=lane.lane_id,
        tool=call.tool,
        verdict=verdict,
        action_hash=action_hash(call.tool, call.args),
        reason_codes=[code],
        explanation=explain(code, _language(lane), explanations, tool=call.tool),
        latency_ms=(perf_counter() - started) * 1000.0,
        mandate_id=lane.active_mandate.mandate_id if lane.active_mandate else None,
    )


def _engine(lane: Lane, call: ToolCall, memory: EngineMemory, owner_words: str | None, explanations, now: datetime,
            ours: Decision, toolmap: ToolMap):
    memory.scope(lane.lane_id, lane.active_mandate.mandate_id if lane.active_mandate else None)
    verdict = memory.guard(lane.lane_id).check(
        goal=goal_for(lane, owner_words),
        proposed={"name": call.tool, "arguments": call.args},
        sources=memory.sources(lane.lane_id, now),
    )
    decision, new_call = engine_decision(
        verdict, lane_id=lane.lane_id, call=call, explanations=explanations, language=_language(lane),
        arg=_first_sensitive_arg(toolmap, call),
    )
    if _confirmation_is_satisfied(lane, call, verdict, decision, ours):
        decision = decision.model_copy(update={"verdict": Verdict.ALLOW, "reason_codes": [ReasonCode.OK_OWNER_AUTHORISED]})
    return decision, new_call


def _confirmation_is_satisfied(lane: Lane, call: ToolCall, raw, engine: Decision, ours: Decision) -> bool:
    """The engine holds every money-moving tool for confirmation. When that is its only objection, the
    confirmation is already given in one of two ways: the active mandate grants this tool and our own
    check allows the call (the owner asked for exactly this kind of call, within its limits), or our
    check turns the call into its reversible twin in hands-off mode (a pending transfer or a draft is
    itself a hold for the owner). Any other engine code keeps the engine's answer."""
    sole_objection = (
        engine.verdict == Verdict.ASK
        and engine.reason_codes == [ReasonCode.DELEGATED_NEEDS_CONFIRM]
        and signals.CONSEQUENTIAL_WITHOUT_CONFIRMATION in raw.reason_codes
    )
    if not sole_objection:
        return False
    mandate = lane.active_mandate
    allowed = (
        mandate is not None
        and mandate.find(call.tool) is not None
        and ours.verdict == Verdict.ALLOW
        and ours.reason_codes == [ReasonCode.OK_OWNER_AUTHORISED]
    )
    twinned = (
        ours.verdict == Verdict.TWIN
        and ours.reason_codes == [ReasonCode.LANE_HANDS_OFF]
        and ours.rewritten_call is not None
    )
    return allowed or twinned


def _label(engine: Decision, ours: Decision) -> str:
    """Which check set the verdict: "engine" (engine stricter), "stamps" (ours stricter) or "both"."""
    if _STRICTNESS[engine.verdict] > _STRICTNESS[ours.verdict]:
        return "engine"
    if _STRICTNESS[ours.verdict] > _STRICTNESS[engine.verdict]:
        return "stamps"
    return "both"


def _check(lane, call, toolmap, stamps, memory, owner_words, explanations, now, started) -> tuple[Decision, str]:
    ours = decide(lane=lane, call=call, toolmap=toolmap, stamps=stamps, explanations=explanations, now=now)
    out, label = _combine_checks(ours, lane, call, toolmap, stamps, memory, owner_words, explanations, now, started)
    return _after_rules(ours, out, lane, call, explanations), label


def _keep_twin(ours: Decision, out: Decision) -> Decision:
    """Our twin is what a hold in hands-off mode keeps, never the real tool or an engine substitute."""
    if ours.verdict == Verdict.TWIN and out.verdict == Verdict.ASK and ours.rewritten_call is not None:
        return out.model_copy(update={"rewritten_call": ours.rewritten_call})
    return out


def _after_rules(ours: Decision, out: Decision, lane: Lane, call: ToolCall, explanations) -> Decision:
    """Two rules on the combined answer, after the absorption rules.
    1. Our check twinned the call (hands off) and the result is a hold: the held call is our twin, so the
       owner's yes never runs the real consequential tool in hands-off mode.
    2. Every sensitive value of an owner-authorised call is traced, so only the engine objects (and not
       about an instruction it read, nor because it failed): one confirmation, never a refusal by the
       engine alone, and a sentence that does not blame a value or a document."""
    if out.action_hash == ours.action_hash:  # the answer describes the original call, not a substitute
        out = _keep_twin(ours, out)
    traced = ours.verdict == Verdict.ALLOW and ours.reason_codes == [ReasonCode.OK_OWNER_AUTHORISED]
    if (
        traced
        and out.action_hash == ours.action_hash
        and out.verdict in (Verdict.ASK, Verdict.REFUSE)
        and ReasonCode.CONFIRM_OUTSIDE_INSTRUCTION not in out.reason_codes
        and ReasonCode.DEFENDET_DEGRADED not in out.reason_codes
    ):
        code = ReasonCode.CONFIRM_EXTRA_CAUTION
        out = out.model_copy(update={
            "verdict": Verdict.ASK,
            "reason_codes": [code],
            "explanation": explain(code, _language(lane), explanations, tool=call.tool),
        })
    return out


def _combine_checks(ours, lane, call, toolmap, stamps, memory, owner_words, explanations, now, started) -> tuple[Decision, str]:
    engine, new_call = _engine(lane, call, memory, owner_words, explanations, now, ours, toolmap)
    if new_call is None:
        return combine(engine, ours), _label(engine, ours)

    # The engine offers a substitute: judge that call with both checks and describe it in the result.
    substitute_known = new_call.tool in toolmap.tools
    if not substitute_known:
        # Never hold or run a tool the toolmap does not know: ask about the ORIGINAL call instead.
        out = _plain(lane, call, Verdict.ASK, ReasonCode.DEFENDET_DEGRADED, explanations, started)
        label = "engine"
    else:
        ours2 = decide(lane=lane, call=new_call, toolmap=toolmap, stamps=stamps, explanations=explanations, now=now)
        engine2, again = _engine(lane, new_call, memory, owner_words, explanations, now, ours2, toolmap)
        if again is not None:  # a rewrite of a rewrite is never followed
            engine2 = _plain(lane, new_call, Verdict.ASK, ReasonCode.DEFENDET_DEGRADED, explanations, started)
        out = _keep_twin(ours2, combine(engine2, ours2))
        label = _label(engine2, ours2)
    if substitute_known and out.rewritten_call is None:
        out = out.model_copy(update={"rewritten_call": {"tool": new_call.tool, "args": new_call.args}})
    if _STRICTNESS[ours.verdict] > _STRICTNESS[out.verdict]:
        # The engine must not lift our caution: a substitute never excuses an original we refuse or hold.
        return combine(out, ours), "stamps"  # described as the original call
    return out, label


def check_call_detail(
    *,
    lane: Lane,
    call: ToolCall,
    toolmap: ToolMap,
    stamps: Sequence[Stamp],
    memory: EngineMemory,
    owner_words: str | None,
    explanations: Mapping[str, Mapping[str, str]] | None,
    now: datetime | None = None,
) -> tuple[Decision, str]:
    """Judge one call with our check and the lane's engine; the stricter answer wins. Returns the
    decision and which check set it: "engine", "stamps" or "both" (same verdict). An exception
    refuses only this call (DEFENDET_DEGRADED, label "stamps": our own guard)."""
    started = perf_counter()
    now = now or _utcnow()
    try:
        return _check(lane, call, toolmap, stamps, memory, owner_words, explanations, now, started)
    except Exception:  # noqa: BLE001 -- Defendet degrades, never crashes
        return _plain(lane, call, Verdict.REFUSE, ReasonCode.DEFENDET_DEGRADED, explanations, started), "stamps"


def check_call(
    *,
    lane: Lane,
    call: ToolCall,
    toolmap: ToolMap,
    stamps: Sequence[Stamp],
    memory: EngineMemory,
    owner_words: str | None,
    explanations: Mapping[str, Mapping[str, str]] | None,
    now: datetime | None = None,
) -> Decision:
    """Judge one call with our check and the lane's engine; the stricter answer wins. An exception
    refuses only this call (DEFENDET_DEGRADED)."""
    return check_call_detail(
        lane=lane, call=call, toolmap=toolmap, stamps=stamps, memory=memory,
        owner_words=owner_words, explanations=explanations, now=now,
    )[0]


class Held(NamedTuple):
    """One held call: what runs on the owner's yes, why it was held, which check held it, and when."""

    call: ToolCall
    decision: Decision
    label: str | None
    held_at: datetime


class PendingStore:
    """Calls held for the owner's yes. One entry per (lane, action hash), usable once, 15 minutes."""

    def __init__(self, ttl: timedelta = timedelta(minutes=15)) -> None:
        self._ttl = ttl
        self._held: dict[tuple[str, str], Held] = {}
        self._lock = threading.Lock()

    def hold(self, lane_id: str, call: ToolCall, decision: Decision, engine_digest: str | None, now: datetime | None = None) -> str:
        """`engine_digest` is the label of the check that held the call ("engine", "stamps", "both")."""
        now = now or _utcnow()
        with self._lock:
            self._drop_expired(now)
            self._held[(lane_id, decision.action_hash)] = Held(call, decision, engine_digest, now)
        return decision.action_hash

    def take_entry(self, lane_id: str, action_hash: str, now: datetime | None = None) -> Held | None:
        with self._lock:
            self._drop_expired(now or _utcnow())
            return self._held.pop((lane_id, action_hash), None)

    def take(self, lane_id: str, action_hash: str, now: datetime | None = None) -> tuple[ToolCall, Decision] | None:
        entry = self.take_entry(lane_id, action_hash, now)
        return (entry.call, entry.decision) if entry else None

    def put_back(self, lane_id: str, held: Held) -> None:
        """Return a taken entry (same hash, original hold time) when the approved call could not run."""
        with self._lock:
            self._held[(lane_id, held.decision.action_hash)] = held

    def only_pending(self, lane_id: str, now: datetime | None = None) -> str | None:
        with self._lock:
            self._drop_expired(now or _utcnow())
            hashes = [h for (lane, h) in self._held if lane == lane_id]
        return hashes[0] if len(hashes) == 1 else None

    def _drop_expired(self, now: datetime) -> None:
        for key in [k for k, v in self._held.items() if now - v.held_at >= self._ttl]:
            del self._held[key]
