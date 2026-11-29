# Bulkhead: one lane floods, the other lane's latency

5 repeats. Each repeat measures Amira with no flood (direct, and through Defendet), then with Youssef flooding (Defendet off, Defendet on). The p95 change of each mode is against its own no-flood baseline.

| Mode | Amira p95 change, median | min to max | Youssef 429, median | Amira max (ms), median |
|---|---|---|---|---|
| Defendet off | +940.5% | +926.6% to +949.0% | 0 | 2231.4 |
| Defendet on | -1.2% | -3.2% to +0.2% | 198 | 216.5 |

Target (SPEC 7.5): Amira's p95 within 10% of her no-flood baseline.

| Repeat | Direct base p95 | Defendet base p95 | Off p95 | Off change | On p95 | On change | On max | Youssef ok/429 (on) |
|---|---|---|---|---|---|---|---|---|
| 1 | 214.3 | 215.1 | 2219.9 | +935.9% | 215.4 | +0.1% | 215.9 | 2/198 |
| 2 | 216.2 | 219.6 | 2219.5 | +926.6% | 215.7 | -1.8% | 216.1 | 2/198 |
| 3 | 213.7 | 215.1 | 2241.8 | +949.0% | 212.6 | -1.2% | 216.6 | 2/198 |
| 4 | 213.3 | 214.8 | 2219.4 | +940.5% | 215.3 | +0.2% | 216.5 | 2/198 |
| 5 | 214.2 | 222.8 | 2229.1 | +940.7% | 215.7 | -3.2% | 221.8 | 2/198 |

Two limits work together: the token budget refuses the flood once the lane's minute is used, and the per-lane cap (DEFENDET_LANE_CONCURRENCY, default 2) refuses requests while the lane already has that many in flight, so the flooding lane cannot fill the model's slots ahead of other lanes.

The model is replaced by a capacity-limited stub (2 concurrent, 0.2 s per answer) to isolate Defendet's effect; latencies are not model latencies.
