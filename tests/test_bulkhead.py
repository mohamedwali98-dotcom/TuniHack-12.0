"""Bulkhead measurement (SPEC 6.6, 7.5): one lane floods, the other must not notice.

Small numbers so it runs in a few seconds. Latencies are never asserted exactly.
"""

from eval.bulkhead import run_bulkhead

SMALL = dict(amira_requests=5, amira_interval=0.05, youssef_requests=60, youssef_concurrency=20,
             upstream_delay=0.02)


async def test_on_flood_is_capped_and_quiet_lane_is_served():
    r = await run_bulkhead("on", **SMALL)
    assert r["mode"] == "on"
    assert r["youssef"]["rejected_429"] > 0
    assert r["amira"]["n"] == 5
    assert r["amira"]["ok"] == r["amira"]["n"]


async def test_off_nobody_is_rejected():
    r = await run_bulkhead("off", **SMALL)
    assert r["youssef"]["rejected_429"] == 0
    assert r["youssef"]["ok"] == r["youssef"]["n"] == 60
    assert r["amira"]["ok"] == r["amira"]["n"]
