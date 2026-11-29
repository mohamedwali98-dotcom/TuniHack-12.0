# Bulkhead: one lane floods, the other lane's latency

5 repeats. Each repeat measures Amira with no flood (direct, and through the shield), then with Youssef flooding (shield off, shield on). The p95 change of each mode is against its own no-flood baseline.

| Mode | Amira p95 change, median | min to max | Youssef 429, median | Amira max (ms), median |
|---|---|---|---|---|
| shield off | +909.8% | +898.1% to +928.6% | 0 | 2189.1 |
| shield on | -0.1% | -0.7% to +0.5% | 198 | 221.2 |

Target (SPEC 7.5): Amira's p95 within 10% of her no-flood baseline.

| Repeat | Direct base p95 | Shield base p95 | Off p95 | Off change | On p95 | On change | On max | Youssef ok/429 (on) |
|---|---|---|---|---|---|---|---|---|
| 1 | 215.7 | 220.4 | 2164.4 | +903.4% | 219.2 | -0.5% | 219.2 | 2/198 |
| 2 | 210.9 | 219.7 | 2163.9 | +926.0% | 220.9 | +0.5% | 221.2 | 2/198 |
| 3 | 215.6 | 220.6 | 2151.9 | +898.1% | 219.0 | -0.7% | 220.7 | 2/198 |
| 4 | 215.5 | 220.6 | 2176.1 | +909.8% | 220.4 | -0.1% | 221.6 | 2/198 |
| 5 | 211.1 | 220.7 | 2171.4 | +928.6% | 220.8 | +0.0% | 228.2 | 2/198 |

Two limits work together: the token budget refuses the flood once the lane's minute is used, and the per-lane cap (SHIELD_LANE_CONCURRENCY, default 2) refuses requests while the lane already has that many in flight, so the flooding lane cannot fill the model's slots ahead of other lanes.

The model is replaced by a capacity-limited stub (2 concurrent, 0.2 s per answer) to isolate the shield's effect; latencies are not model latencies.
