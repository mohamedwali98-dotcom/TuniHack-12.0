from datetime import datetime, timezone

from defendet.core.mandate import fallback_mandate, is_expired, owner_text_hash


def test_owner_text_hash_stable():
    assert owner_text_hash("ab3ath 300 dt") == owner_text_hash("ab3ath 300 dt")
    assert owner_text_hash("a") != owner_text_hash("b")
    assert len(owner_text_hash("a")) == 64


def test_fallback_mandate_is_degraded_with_no_grants():
    text = "x" * 500
    now = datetime(2026, 11, 28, tzinfo=timezone.utc)
    m = fallback_mandate(lane_id="L1", owner_text=text, now=now)
    assert m.degraded is True
    assert m.grants == []
    assert m.owner_quote == text[:200]
    assert m.owner_text_hash == owner_text_hash(text)
    assert m.lane_id == "L1" and m.language == "mixed" and m.created_at == now


def test_is_expired_after_turns():
    m = fallback_mandate(lane_id="L1", owner_text="hi")
    n = m.expires_after_turns
    assert not is_expired(m, n - 1)
    assert is_expired(m, n)
