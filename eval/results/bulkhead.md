# Bulkhead: one lane floods, the other lane's latency

| Run | Amira p50 (ms) | Amira p95 (ms) | Amira max (ms) | Amira ok | Youssef ok | Youssef 429 |
|---|---|---|---|---|---|---|
| baseline, direct, no flood | 202.7 | 210.9 | 215.7 | 30/30 | 0/0 | 0 |
| baseline, via shield, no flood | 217.8 | 220.0 | 274.8 | 30/30 | 0/0 | 0 |
| shield off, Youssef floods | 204.1 | 2152.0 | 2160.9 | 30/30 | 200/200 | 0 |
| shield on, Youssef floods | 217.9 | 245.0 | 1756.7 | 30/30 | 20/200 | 180 |

Amira p95 change while Youssef floods: shield off +920.4% (vs direct baseline), shield on +11.4% (vs baseline via the shield). Target (SPEC 7.5): within 10%.

The budget caps the flood, but requests admitted before the cap still queue at the model; with few samples a single slow answer shows in the max column before it moves the p95.

The model is replaced by a capacity-limited stub (2 concurrent, 0.2 s per answer) to isolate the shield's effect; latencies are not model latencies.
