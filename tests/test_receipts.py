from datetime import datetime, timezone

from defendet.core.mandate import fallback_mandate
from defendet.core.models import Decision, Verdict
from defendet.core.receipts import action_hash, make_receipt


def _decision() -> Decision:
    return Decision(
        decision_id="d1", lane_id="L1", tool="transfer_money", verdict=Verdict.ALLOW,
        action_hash=action_hash("transfer_money", {"amount": 300}), reason_codes=["OK_OWNER_AUTHORISED"],
        explanation="ok", latency_ms=1.0,
    )


def test_receipt_quotes_owner():
    now = datetime(2026, 11, 28, tzinfo=timezone.utc)
    m = fallback_mandate(lane_id="L1", owner_text="ab3ath 300 dt l khouya")
    r = make_receipt(_decision(), m, now)
    assert r.owner_quote == "ab3ath 300 dt l khouya"
    assert r.decision_id == "d1" and r.verdict == Verdict.ALLOW
    assert r.action_hash == _decision().action_hash and r.executed_at == now
    assert make_receipt(_decision(), None, now).owner_quote == ""
