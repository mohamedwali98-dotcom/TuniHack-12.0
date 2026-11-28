# Copyright 2026 Sentinel Solution (HARIS)
# Licensed under the Apache License, Version 2.0 (Apache-2.0).
# Copied from Faouzi-Blibech/Sentinel-solution/tests/test_service.py at Sentinel-solution main (407daab),
# changed: imports re-pointed to shield.agent.haris.* and tests.haris.*; whole module skipped
# (HARIS HTTP service (service.py) is not copied; the shield calls HarisGuard directly)
import pytest

pytest.skip("HARIS HTTP service (service.py) is not copied; the shield calls HarisGuard directly", allow_module_level=True)
from fastapi.testclient import TestClient

from shield.agent.haris.service import app

client = TestClient(app)


def test_healthz_returns_200():
    assert client.get("/healthz").status_code == 200


def test_decision_never_raises_on_garbage():
    """fail_mode is CLOSED upstream, so a 500 would block every action."""
    response = client.post("/v1/decision", json={"nonsense": True})
    assert response.status_code == 200
    body = response.json()
    assert body["decision"] in {"allow", "block", "escalate", "rewrite"}
    assert 0.0 <= body["risk_score"] <= 1.0
