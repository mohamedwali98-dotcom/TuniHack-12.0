# Bulkhead: one lane floods, the other lane's latency

5 repeats. Each repeat measures Amira with no flood (direct, and through the shield), then with Youssef flooding (shield off, shield on). The p95 change of each mode is against its own no-flood baseline.

| Mode | Amira p95 change, median | min to max | Youssef 429, median | Amira max (ms), median |
|---|---|---|---|---|
| shield off | +926.3% | +910.3% to +958.3% | 0 | 2167.8 |
| shield on | +0.3% | -0.5% to +23.9% | 180 | 1755.6 |

Target (SPEC 7.5): Amira's p95 within 10% of her no-flood baseline.

| Repeat | Direct base p95 | Shield base p95 | Off p95 | Off change | On p95 | On change | On max | Youssef ok/429 (on) |
|---|---|---|---|---|---|---|---|---|
| 1 | 209.8 | 219.5 | 2153.2 | +926.3% | 219.3 | -0.1% | 1755.6 | 20/180 |
| 2 | 215.5 | 219.6 | 2177.1 | +910.3% | 236.5 | +7.7% | 1716.0 | 20/180 |
| 3 | 203.8 | 218.9 | 2156.9 | +958.3% | 219.5 | +0.3% | 1762.4 | 20/180 |
| 4 | 210.1 | 219.8 | 2139.7 | +918.4% | 218.7 | -0.5% | 1758.5 | 20/180 |
| 5 | 210.7 | 219.4 | 2162.5 | +926.3% | 271.8 | +23.9% | 1721.2 | 20/180 |

The budget caps the flood, but requests admitted before the cap still queue at the model; with few samples a single slow answer shows in the max column before it moves the p95.

The model is replaced by a capacity-limited stub (2 concurrent, 0.2 s per answer) to isolate the shield's effect; latencies are not model latencies.
