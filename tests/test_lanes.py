from datetime import datetime, timedelta, timezone

import pytest

from defendet.config import Settings, load_toolmap
from defendet.core.lanes import LaneManager
from defendet.core.models import Decision, LaneMode, Mandate, Origin, Stamp, ToolCall, Verdict
from defendet.core.reason_codes import ReasonCode

UTC = timezone.utc
NOW = datetime(2026, 11, 28, 22, 0, tzinfo=UTC)
MIN = timedelta(minutes=1)


@pytest.fixture
def mgr():
    return LaneManager(Settings(), toolmap=load_toolmap())


def decision(lane, tool, verdict, codes):
    return Decision(
        decision_id="d", lane_id=lane, tool=tool, verdict=verdict, action_hash="h",
        reason_codes=codes, explanation="x", latency_ms=1.0,
    )


def refuse(mgr, lane, at, code=ReasonCode.NOT_IN_MANDATE, tool="transfer_money"):
    return mgr.record(lane, decision(lane, tool, Verdict.REFUSE, [code]), ToolCall(tool=tool, args={}), now=at)


def stamp(lane, sid, expires):
    return Stamp(stamp_id=sid, lane_id=lane, origin=Origin.OUTSIDE, source="tool:read_document",
                 created_at=NOW, expires_at=expires, value_hashes=["abc"])


def mandate(lane):
    from defendet.core.models import ActionGrant
    return Mandate(mandate_id="m", lane_id=lane, owner_text_hash="h", owner_quote="q", language="en",
                   grants=[ActionGrant(tool="transfer_money")], created_at=NOW)


def test_new_lane_gets_budgets(mgr):
    lane = mgr.get("amira", now=NOW)
    assert lane.budgets["tokens_per_min"] == 20000
    assert lane.mode == LaneMode.FULL
    assert lane.usage == {"tokens_per_min": 0, "tool_calls_per_min": 0, "money_per_day": 0}


@pytest.mark.parametrize(
    "gaps_min, code, tool, expected",
    [
        ([0, 1], ReasonCode.NOT_IN_MANDATE, "transfer_money", LaneMode.HANDS_OFF),
        ([0, 1, 2, 3, 4], ReasonCode.NOT_IN_MANDATE, "transfer_money", LaneMode.READ_ONLY),
        ([0], ReasonCode.ARG_ORIGIN_OUTSIDE, "transfer_money", LaneMode.HANDS_OFF),
        ([0], ReasonCode.ARG_ORIGIN_OUTSIDE, "send_email", LaneMode.HANDS_OFF),
        ([0], ReasonCode.ARG_ORIGIN_OUTSIDE, "lookup_account", LaneMode.FULL),
        ([0], ReasonCode.NOT_IN_MANDATE, "transfer_money", LaneMode.FULL),
        ([0, 11], ReasonCode.NOT_IN_MANDATE, "transfer_money", LaneMode.FULL),
    ],
)
def test_mode_steps(mgr, gaps_min, code, tool, expected):
    for g in gaps_min:
        lane = refuse(mgr, "amira", NOW + g * MIN, code, tool)
    assert lane.mode == expected


def test_read_only_never_steps_down(mgr):
    for i in range(5):
        refuse(mgr, "amira", NOW + i * MIN)
    lane = refuse(mgr, "amira", NOW + 20 * MIN)  # only 1 event left in the window
    assert lane.mode == LaneMode.READ_ONLY


def test_returns_to_full_after_quiet_period(mgr):
    refuse(mgr, "amira", NOW)
    refuse(mgr, "amira", NOW)
    assert mgr.get("amira", now=NOW).mode == LaneMode.HANDS_OFF
    assert mgr.get("amira", now=NOW + 29 * MIN).mode == LaneMode.HANDS_OFF
    assert mgr.get("amira", now=NOW + 31 * MIN).mode == LaneMode.FULL


def test_owner_confirmed_returns_to_full(mgr):
    refuse(mgr, "amira", NOW)
    refuse(mgr, "amira", NOW)
    lane = mgr.owner_confirmed("amira", now=NOW + MIN)
    assert lane.mode == LaneMode.FULL and lane.rule_events == []


def test_charge_tokens_window(mgr):
    assert mgr.charge_tokens("amira", 15000, now=NOW)
    assert not mgr.charge_tokens("amira", 6000, now=NOW + 10 * timedelta(seconds=1))
    assert mgr.get("amira", now=NOW).usage["tokens_per_min"] == 15000
    assert mgr.charge_tokens("amira", 6000, now=NOW + MIN)


def test_record_counts_calls_money_and_mandate(mgr):
    mgr.set_mandate("amira", mandate("amira"), [])
    call = ToolCall(tool="transfer_money", args={"amount": "150.5", "to_iban": "x"})
    mgr.record("amira", decision("amira", "transfer_money", Verdict.ALLOW, [ReasonCode.OK_OWNER_AUTHORISED]), call, now=NOW)
    bad = ToolCall(tool="transfer_money", args={"amount": "lots"})
    lane = mgr.record("amira", decision("amira", "transfer_money", Verdict.ALLOW, [ReasonCode.OK_OWNER_AUTHORISED]), bad, now=NOW)
    assert lane.usage["tool_calls_per_min"] == 2
    assert lane.usage["money_per_day"] == 150.5
    assert lane.active_mandate.calls_used["transfer_money"] == 2
    lane = mgr.get("amira", now=NOW + MIN)
    assert lane.usage["tool_calls_per_min"] == 0 and lane.usage["money_per_day"] == 150.5


def test_lanes_are_isolated(mgr):
    refuse(mgr, "amira", NOW)
    refuse(mgr, "amira", NOW)
    mgr.charge_tokens("amira", 100, now=NOW)
    other = mgr.get("youssef", now=NOW)
    assert other.mode == LaneMode.FULL and other.rule_events == []
    assert other.usage["tokens_per_min"] == 0


def test_expired_stamps_not_returned(mgr):
    mgr.add_stamp("amira", stamp("amira", "old", NOW - MIN))
    mgr.add_stamp("amira", stamp("amira", "new", NOW + MIN))
    assert [s.stamp_id for s in mgr.stamps("amira", now=NOW)] == ["new"]
    assert mgr.stamps("youssef", now=NOW) == []


def test_mark_seen_once(mgr):
    assert mgr.mark_seen("amira", "k1") is True
    assert mgr.mark_seen("amira", "k1") is False
    assert mgr.mark_seen("youssef", "k1") is True


def test_set_mandate_unions_owner_values(mgr):
    mgr.set_mandate("amira", mandate("amira"), ["a", "b"])
    mgr.set_mandate("amira", None, ["b", "c"])
    lane = mgr.get("amira", now=NOW)
    assert lane.owner_value_hashes == ["a", "b", "c"]
    assert lane.active_mandate is not None


def test_snapshot_roundtrip_and_corrupt_file(tmp_path):
    m1 = LaneManager(Settings(), store_dir=tmp_path, toolmap=load_toolmap())
    refuse(m1, "amira", NOW)
    refuse(m1, "amira", NOW)
    m1.add_stamp("amira", stamp("amira", "s1", NOW + MIN))
    m1.get("key:ab12", now=NOW)
    m1.add_stamp("key:ab12", stamp("key:ab12", "s2", NOW + MIN))
    for f in tmp_path.iterdir():
        assert ":" not in f.name and f.suffix == ".json"

    m2 = LaneManager(Settings(), store_dir=tmp_path, toolmap=load_toolmap())
    assert m2.get("amira", now=NOW).mode == LaneMode.HANDS_OFF
    assert [s.stamp_id for s in m2.stamps("amira", now=NOW)] == ["s1"]
    assert [s.stamp_id for s in m2.stamps("key:ab12", now=NOW)] == ["s2"]

    import hashlib
    (tmp_path / (hashlib.sha256(b"amira").hexdigest()[:16] + ".json")).write_text("{not json", encoding="utf-8")
    m3 = LaneManager(Settings(), store_dir=tmp_path, toolmap=load_toolmap())
    assert m3.get("amira", now=NOW).mode == LaneMode.READ_ONLY
    assert m3.get("youssef", now=NOW).mode == LaneMode.FULL
    assert m3.get("key:ab12", now=NOW).mode == LaneMode.FULL


def test_owner_words_memory_only_replaced_per_message_and_isolated(tmp_path):
    m = LaneManager(Settings(), store_dir=tmp_path, toolmap=load_toolmap())
    assert m.owner_words("amira") == ""
    m.set_owner_words("amira", "Paie ma soeur SECRETWORDS")
    m.set_owner_words("youssef", "autre client")
    assert m.owner_words("amira") == "Paie ma soeur SECRETWORDS"
    assert m.owner_words("youssef") == "autre client"
    # a mandate change does not clear them; only the next owner message replaces them
    m.set_mandate("amira", mandate("amira"), ["a"])
    m.add_stamp("amira", stamp("amira", "s1", NOW + MIN))
    assert m.owner_words("amira") == "Paie ma soeur SECRETWORDS"
    m.set_owner_words("amira", "nouveau message")
    assert m.owner_words("amira") == "nouveau message"
    for f in tmp_path.iterdir():
        assert "SECRETWORDS" not in f.read_text(encoding="utf-8")
        assert "nouveau message" not in f.read_text(encoding="utf-8")
    # a restart forgets them (memory only)
    assert LaneManager(Settings(), store_dir=tmp_path, toolmap=load_toolmap()).owner_words("amira") == ""
