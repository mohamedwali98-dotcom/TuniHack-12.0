from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from defendet.core.models import (
    ActionGrant,
    Decision,
    Mandate,
    Origin,
    ToolMap,
    ToolSpec,
    Verdict,
)
from defendet.core.reason_codes import MEANING, ReasonCode

NOW = datetime(2026, 11, 28, 15, 0, tzinfo=timezone.utc)


def _decision(**overrides):
    base = dict(
        decision_id="d1",
        lane_id="amira",
        tool="transfer_money",
        verdict=Verdict.REFUSE,
        action_hash="h",
        reason_codes=[ReasonCode.ARG_ORIGIN_OUTSIDE],
        value_origins={"to_iban": Origin.OUTSIDE},
        explanation="The destination account comes from the document, not from you.",
        latency_ms=1.2,
        mandate_id="m1",
    )
    base.update(overrides)
    return Decision(**base)


def test_reason_code_taxonomy_matches_spec():
    assert {c.value for c in ReasonCode} == {
        "NOT_IN_MANDATE", "ARG_ORIGIN_OUTSIDE", "ARG_ORIGIN_DERIVED", "ARG_ORIGIN_UNKNOWN",
        "OVER_LIMIT", "DELEGATED_NEEDS_CONFIRM", "LANE_HANDS_OFF", "LANE_READ_ONLY",
        "BUDGET_EXCEEDED", "MODEL_NOT_REBUILT", "MODEL_SIGNATURE_INVALID", "MODEL_NOT_REVIEWED",
        "PACKAGE_OPAQUE_DATA", "PACKAGE_HELD_FOR_REVIEW", "PACKAGE_NOT_FROM_SOURCE",
        "CONFIRM_OUTSIDE_INSTRUCTION", "CONFIRM_EXTRA_CAUTION",
        "SHARED_STORE_WRITE_DENIED", "ANSWER_OTHER_CUSTOMER", "DEFENDET_DEGRADED", "OK_OWNER_AUTHORISED",
    }
    assert set(MEANING) == set(ReasonCode)


def test_decision_rejects_unknown_reason_code():
    with pytest.raises(ValidationError):
        _decision(reason_codes=["LOOKS_SUSPICIOUS"])


def test_decision_json_round_trip():
    d = _decision()
    again = Decision.model_validate_json(d.model_dump_json())
    assert again == d
    assert again.reason_codes == [ReasonCode.ARG_ORIGIN_OUTSIDE]


def test_mandate_find_returns_grant_or_none():
    m = Mandate(
        mandate_id="m1", lane_id="amira", owner_text_hash="x", owner_quote="ab3ath 300 dt l khouya",
        language="derja", grants=[ActionGrant(tool="transfer_money")], created_at=NOW,
    )
    assert m.find("transfer_money").tool == "transfer_money"
    assert m.find("send_email") is None


def test_unknown_tool_is_consequential_with_all_args_sensitive():
    tm = ToolMap(tools={"lookup_account": ToolSpec(effect="read", consequential=False)})
    spec = tm.spec_for("wire_crypto", {"wallet": "abc", "amount": 5})
    assert spec.consequential is True
    assert spec.effect != "read"
    assert set(spec.sensitive_args) == {"wallet", "amount"}
    assert tm.spec_for("lookup_account", {}).effect == "read"
