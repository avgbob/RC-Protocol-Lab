# Evidence matrix

Machine-readable copy: `EVIDENCE_MATRIX.csv`.

| ID | Claim | Status | Evidence | n | Limitation |
|---|---|---|---|---|---|
| E1 | Grok's four direct-identity retain-one differences (V13 slower) reproduce | Measured | Same step counts per arm; pooled step-balanced +24.5 ms from cut (Grok +24.8), +25.1 from last anchor packet, +16.9 median-based; 4/4 identities | 4 identities / 223 trials | Sequential sessions, not interleaved; 4 identities cap the sign-flip p at 0.125 |
| E2 | Cut always starts at TX index 0; cut-referenced latency carries a 4.0-27.8 ms offset set by the anchor's tour position | Measured | Source (SETTLE->MEAS at pos 7; sr_phase 0) and every rebuilt trial | 519 | — |
| E3 | Receiver reaches cycle step j ~10j slots (39.7j ms) after the last anchor packet | Measured | Catch probability 0 at slots <=9/19/29, first catches at 10-11/20-21/30-33 for steps 1/2/3, all rows | 519 | Step length beyond the first window varies (late catches) |
| E4 | Missing replies in the last anchor dwell do not move the step boundaries | Measured | 60 trials with no reply in the last dwell align with the last transmitted packet | 60 | Small n per step |
| E5 | Two-constant receiver model (T0 ~41.7 ms, D 39.7 ms) predicts the first catch | Derived | Retain-one 404/519 exact (= reply probability 0.81), 443/519 within two; E2 (independent) 19/27 exact, 21/27 within two | 546 | 76 retain-one trials caught later than two candidates; one 929 ms outlier |
| E6 | Matched (V13) order is the slowest position at every step | Measured+Derived | Cell medians 17/27/37 slots vs 11-13/21-25/33-35; model gives the same slots | 519 | — |
| E7 | The effect appears in spontaneous migrations in normal transmission | Descriptive | Step-1 migrations: V13 order median 67.5 ms (n 38) vs other orders 47.6 ms (n 184), one-sided permutation p 0.0003 | 222 | Mostly mode-9 sessions; events pooled, not designed |
| E8 | No steady-state order effect | Measured | Reply-gap frequencies (>=9 slots 3.4-6.3 %) mixed signs across arms | 8 arms | Session drift ~2-4 pp |
| E9 | Anchor-only loss: V13 67.5 ms vs V11 mean 51.6 ms (selectors 1-3); identical for selector 0 | Derived | Model, confirmed by retain-one step-1 cells (equivalent situation) and spontaneous migrations | - | Servo output not measured |
| E10 | Broadband blackout: no meaningful V11/V13 difference (mean 18.3 vs 17.2-21.4 ms; worst 35.7 vs 51.6 ms) | Derived | Model, validated on E2 (table order only) | - | V13-order blackouts never run |
| E11 | Aircraft reply state pauses during outages | Measured | e/s alternation continues 402/519; PID +1 (mod 4) 360/519 | 519 | 2-bit PID |
| E12 | No production V13 binary was bench-run; V13 code and order ran in f35cal 4 builds | Measured | Bench PC V13 observation sheet is an empty template; release notes say not flashed; f35cal 4 r2/r3/r6 logs | - | — |
| E13 | Scheduler anomalies do not affect any comparable cut | Measured | 0 O records between 64 slots before the cut and the first reply | 519 | — |
