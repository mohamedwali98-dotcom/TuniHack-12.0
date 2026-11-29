from datetime import datetime, timezone

import pytest

from defendet.core.lanes import lane_id_from_request
from defendet.core.models import DefendetEvent
from defendet.core.normalise import value_hash
from defendet.core.receipts import action_hash
from defendet.events import emit


def test_action_hash_ignores_key_order():
    a = action_hash("transfer_money", {"to_iban": "TN59 1000", "amount": 300})
    b = action_hash("transfer_money", {"amount": 300, "to_iban": "TN59 1000"})
    assert a == b
    assert len(a) == 64


@pytest.mark.parametrize(
    "tool, args",
    [
        ("transfer_money", {"to_iban": "TN59 1000", "amount": 301}),
        ("transfer_money", {"to_iban": "TN59 1001", "amount": 300}),
        ("create_pending_transfer", {"to_iban": "TN59 1000", "amount": 300}),
    ],
)
def test_action_hash_changes_with_value(tool, args):
    assert action_hash(tool, args) != action_hash("transfer_money", {"to_iban": "TN59 1000", "amount": 300})


def test_value_hash_is_sha256_hex():
    assert value_hash("2000") == value_hash("2000")
    assert value_hash("2000") != value_hash("2001")
    assert len(value_hash("x")) == 64


@pytest.mark.parametrize(
    "body, headers, expected",
    [
        ({"user": "amira"}, {"x-defendet-user": "youssef", "authorization": "Bearer k1"}, "amira"),
        ({}, {"x-defendet-user": "youssef", "authorization": "Bearer k1"}, "youssef"),
        ({}, {}, "anonymous"),
    ],
)
def test_lane_id_precedence(body, headers, expected):
    assert lane_id_from_request(body, headers) == expected


def test_different_api_keys_get_different_lanes():
    a = lane_id_from_request({}, {"authorization": "Bearer key-a"})
    b = lane_id_from_request({}, {"authorization": "Bearer key-b"})
    assert a.startswith("key:") and b.startswith("key:")
    assert a != b
    assert "key-a" not in a  # the API key itself never appears in the lane id


async def test_emit_never_raises_when_dashboard_down():
    event = DefendetEvent(kind="decision", lane_id="amira", at=datetime.now(timezone.utc))
    assert await emit(event, dashboard_url="http://127.0.0.1:9") is False
