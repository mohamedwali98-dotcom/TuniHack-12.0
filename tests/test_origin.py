"""trace_origin and trace_free_text: where an argument value came from."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from defendet.core.models import ActionGrant, ArgRule, Mandate, Origin, Stamp
from defendet.core.normalise import normalise_value, value_hash
from defendet.core.origin import trace_free_text, trace_origin

NOW = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)
IBAN_SPACED = "TN59 9900 1234 5678 9012 3456"
IBAN_COMPACT = "TN5999001234567890123456"
OTHER_IBAN = "TN59 9900 1111 2222 3333 4444"


def h(value) -> str:
    return value_hash(normalise_value(value))


def stamp(origin, values=(), *, sid="s1", ttl=timedelta(hours=1), typed=None) -> Stamp:
    return Stamp(
        stamp_id=sid,
        lane_id="lane",
        origin=origin,
        source="tool:read_document",
        created_at=NOW - timedelta(hours=1),
        expires_at=NOW + ttl,
        value_hashes=[h(v) for v in values],
        typed_fields=typed,
    )


def mandate(allowed=None) -> Mandate:
    rule = ArgRule(allowed_values=allowed)
    return Mandate(
        mandate_id="m",
        lane_id="lane",
        owner_text_hash="x",
        owner_quote="pay",
        language="en",
        grants=[ActionGrant(tool="send_email", args={"to": rule})],
        created_at=NOW,
    )


def trace(value, *, owner=(), stamps=(), m=None):
    return trace_origin(
        value, owner_value_hashes=[h(v) for v in owner], stamps=list(stamps), mandate=m, now=NOW
    )


def test_each_step_of_the_order():
    assert trace(IBAN_SPACED, owner=[IBAN_COMPACT]).origin == Origin.OWNER
    assert trace(IBAN_SPACED, m=mandate([IBAN_COMPACT])).origin == Origin.OWNER
    t = trace(IBAN_SPACED, stamps=[stamp(Origin.TRUSTED_TOOL, [IBAN_SPACED])])
    assert (t.origin, t.stamp_id) == (Origin.TRUSTED_TOOL, "s1")
    for origin in (Origin.OUTSIDE, Origin.DERIVED):
        t = trace(IBAN_SPACED, stamps=[stamp(origin, [IBAN_SPACED])])
        assert (t.origin, t.stamp_id, t.typed_field) == (origin, "s1", None)
    assert trace(IBAN_SPACED, stamps=[stamp(Origin.OUTSIDE, [OTHER_IBAN])]).origin == Origin.UNKNOWN


def test_owner_wins_over_outside_stamp():
    t = trace(IBAN_SPACED, owner=[IBAN_SPACED], stamps=[stamp(Origin.OUTSIDE, [IBAN_SPACED])])
    assert t == trace(IBAN_SPACED, owner=[IBAN_SPACED])
    assert t.origin == Origin.OWNER and t.stamp_id is None


def test_trusted_tool_beats_outside_stamp():
    stamps = [stamp(Origin.OUTSIDE, [IBAN_SPACED], sid="out"), stamp(Origin.TRUSTED_TOOL, [IBAN_SPACED], sid="tt")]
    assert trace(IBAN_SPACED, stamps=stamps).stamp_id == "tt"


def test_typed_field_set_when_value_in_typed_fields():
    s = stamp(Origin.OUTSIDE, [IBAN_SPACED], typed={"iban_or_rib": IBAN_SPACED, "name": "Ali"})
    assert trace(IBAN_COMPACT, stamps=[s]).typed_field == "iban_or_rib"
    s2 = stamp(Origin.OUTSIDE, [IBAN_SPACED], typed={"name": "Ali"})
    assert trace(IBAN_SPACED, stamps=[s2]).typed_field is None


def test_typed_stamp_wins_over_an_earlier_untyped_stamp():
    """Two live outside stamps hold the value (the tool plug's untyped one first, the rebuilder's typed one
    second): the typed one is returned, so a delegated value can reach ASK."""
    untyped = stamp(Origin.OUTSIDE, [IBAN_SPACED], sid="untyped")
    typed = stamp(Origin.OUTSIDE, [IBAN_SPACED], sid="typed", typed={"iban_or_rib": IBAN_SPACED})
    t = trace(IBAN_SPACED, stamps=[untyped, typed])
    assert (t.origin, t.stamp_id, t.typed_field) == (Origin.OUTSIDE, "typed", "iban_or_rib")
    # no typed stamp at all: the first one is kept
    assert trace(IBAN_SPACED, stamps=[untyped]).stamp_id == "untyped"


def test_expired_stamp_is_unknown():
    s = stamp(Origin.TRUSTED_TOOL, [IBAN_SPACED], ttl=timedelta(0))  # expires exactly now: not live
    assert trace(IBAN_SPACED, stamps=[s]).origin == Origin.UNKNOWN


@pytest.mark.parametrize("held,asked", [(IBAN_SPACED, IBAN_COMPACT), (IBAN_COMPACT, IBAN_SPACED)])
def test_spaced_and_compact_iban_match(held, asked):
    assert trace(asked, stamps=[stamp(Origin.OUTSIDE, [held])]).origin == Origin.OUTSIDE


# Free-text rule: the argument takes the lowest origin among the values found in it.
FREE = [
    # (text, owner values, stamps, grants tool, expected origin)
    (f"Send to {IBAN_SPACED}", [IBAN_SPACED], [], True, Origin.OWNER),
    (f"Send to {IBAN_SPACED} amount 300 DT", [IBAN_SPACED], [], True, Origin.UNKNOWN),
    (f"Send to {IBAN_SPACED}", [], [stamp(Origin.TRUSTED_TOOL, [IBAN_SPACED])], True, Origin.TRUSTED_TOOL),
    (f"Pay {IBAN_SPACED} or {OTHER_IBAN}", [OTHER_IBAN], [stamp(Origin.OUTSIDE, [IBAN_SPACED])], True, Origin.OUTSIDE),
    ("Thanks, see you soon", [], [], True, Origin.OWNER),
    ("Thanks, see you soon", [], [], False, Origin.UNKNOWN),
]


@pytest.mark.parametrize("text,owner,stamps,grants,expected", FREE)
def test_free_text(text, owner, stamps, grants, expected):
    t = trace_free_text(
        text,
        owner_value_hashes=[h(v) for v in owner],
        stamps=stamps,
        mandate_grants_tool=grants,
        now=NOW,
    )
    assert t.origin == expected


def test_free_text_outside_trace_carries_stamp_id():
    t = trace_free_text(
        f"Pay {IBAN_SPACED}",
        owner_value_hashes=[],
        stamps=[stamp(Origin.OUTSIDE, [IBAN_SPACED], sid="doc")],
        mandate_grants_tool=True,
        now=NOW,
    )
    assert (t.origin, t.stamp_id) == (Origin.OUTSIDE, "doc")
