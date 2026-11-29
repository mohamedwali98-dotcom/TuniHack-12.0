"""Where does an argument value come from? (SPEC §7.3 trace_origin). Owner: Hedi.

Argument-origin logic in the style of the decision engine's defendet/agent/engine/dataflow.py.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Collection, Sequence

from defendet.core.models import TRUST_RANK, Mandate, Origin, OriginTrace, Stamp
from defendet.core.normalise import extract_values, normalise_value, value_hash


def _trace_normalised(
    norm: str,
    *,
    owner_value_hashes: Collection[str],
    stamps: Sequence[Stamp],
    mandate: Mandate | None,
    now: datetime,
) -> OriginTrace:
    """The search order, starting from an already normalised value."""
    digest = value_hash(norm)
    # 1. The owner said it: this wins even when an outside stamp holds the same value.
    if digest in set(owner_value_hashes):
        return OriginTrace(origin=Origin.OWNER)
    if mandate is not None:
        for grant in mandate.grants:
            for rule in grant.args.values():
                if rule.allowed_values and any(normalise_value(a) == norm for a in rule.allowed_values):
                    return OriginTrace(origin=Origin.OWNER)

    live = [s for s in stamps if now < s.expires_at and digest in s.value_hashes]
    # 2. A trusted tool produced it.
    for s in live:
        if s.origin == Origin.TRUSTED_TOOL:
            return OriginTrace(origin=Origin.TRUSTED_TOOL, stamp_id=s.stamp_id)
    # 3. Outside or derived content holds it: it stays outside; name the stamp and typed field.
    # Several stamps may hold it (the tool plug's plain one, the rebuilder's typed one): prefer the typed
    # one, so a value the owner delegated can reach ASK; otherwise the first.
    first: OriginTrace | None = None
    for s in live:
        if s.origin in (Origin.OUTSIDE, Origin.DERIVED):
            field = None
            for name, held in (s.typed_fields or {}).items():
                if normalise_value(held) == norm:
                    field = name
                    break
            found = OriginTrace(origin=s.origin, stamp_id=s.stamp_id, typed_field=field)
            if field is not None:
                return found
            first = first or found
    if first is not None:
        return first
    # 4. Nobody vouches for it.
    return OriginTrace(origin=Origin.UNKNOWN)


def trace_origin(
    value: Any,
    *,
    owner_value_hashes: Collection[str],
    stamps: Sequence[Stamp],
    mandate: Mandate | None = None,
    now: datetime | None = None,
) -> OriginTrace:
    """Search order on normalise_value(value):
    1. owner_value_hashes or a mandate ArgRule.allowed_values entry -> OWNER
    2. a live stamp with origin TRUSTED_TOOL holding the value hash -> TRUSTED_TOOL
    3. a live stamp with origin OUTSIDE or DERIVED holding it -> that origin (+ stamp_id, and
       typed_field when the value equals one of the stamp's typed_fields)
    4. otherwise -> UNKNOWN
    Pure: no I/O, no model calls."""
    return _trace_normalised(
        normalise_value(value),
        owner_value_hashes=owner_value_hashes,
        stamps=stamps,
        mandate=mandate,
        now=now or datetime.now(timezone.utc),
    )


def trace_free_text(
    text: str,
    *,
    owner_value_hashes: Collection[str],
    stamps: Sequence[Stamp],
    mandate: Mandate | None = None,
    mandate_grants_tool: bool,
    now: datetime | None = None,
) -> OriginTrace:
    """Origin of a free-text argument such as send_email.body: trace every value found by
    extract_values(text); the argument takes the lowest origin among them. No values found ->
    OWNER when the mandate grants the tool, otherwise UNKNOWN. Pure."""
    when = now or datetime.now(timezone.utc)
    traces = [
        _trace_normalised(
            norm, owner_value_hashes=owner_value_hashes, stamps=stamps, mandate=mandate, now=when
        )
        for norm in sorted(extract_values(text))
    ]
    if not traces:
        return OriginTrace(origin=Origin.OWNER if mandate_grants_tool else Origin.UNKNOWN)
    return min(traces, key=lambda t: TRUST_RANK[t.origin])
