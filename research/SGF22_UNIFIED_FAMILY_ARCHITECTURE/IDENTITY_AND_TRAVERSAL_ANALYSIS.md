# Identity and Traversal Rule Analysis

*Supporting data:* `research/UPSTREAM_MOD4_CENSUS/`, `research/F35_SGF22_FINAL_20261217/`, `data/family_packets_and_timing.json`.

## 1. Frozen Starting Hypothesis

For an identity of `k` bytes (`k = 3` for SAYZON F35 `[id0, id1, id2]`; `k = 2` for legacy SGF22 `[id0, id1]`):
```c
uint8_t sum      = (id0 + id1 [+ id2]) & 0xFF;  // 8-bit wrapping sum
uint8_t row      = sum % 5;                     // 5x4 SGF22 frequency table row
uint8_t selector = sum & 3;                     // traversal rank cycle
```
Sorted-frequency traversal rank cycles (where `1 < 2 < 3 < 4` are the four frequencies in ascending order):
- `selector = 0`: `1324` (MultiProtocol's fixed SGF22 table order, e.g. `24 -> 55 -> 39 -> 71`)
- `selector = 1`: `1432` (descending from lowest, e.g. `24 -> 71 -> 55 -> 39`)
- `selector = 2`: `1234` (ascending, e.g. `24 -> 39 -> 55 -> 71`)
- `selector = 3`: `1423` (reversed table order, e.g. `24 -> 71 -> 39 -> 55`)

---

## 2. Classification of All Variants and Observations

| Product / Identity | ID Bytes | `sum8` | `row` | `sel` | Predicted | Observed | Observation Type & Independence | Status |
|---|---|---:|---:|---:|---|---|---|---|
| **SAYZON F35 TX1** | `08 00 92` | `0x9A` | 4 | 2 | `1234` | `1234` | Direct stock AUTO (3 ch timed); guided mapping | **Consistent (derivation)** `[MEASURED]` |
| **SAYZON F35 TX2** | `08 00 B1` | `0xB9` | 0 | 1 | `1432` | `1432` | Direct stock AUTO (3 ch timed); guided mapping | **Consistent (derivation)** `[MEASURED]` |
| **SAYZON F35 RX (4 declared tests)** | `2F 00 3D`, `08 00 93`, `09 00 91`, `08 05 92` | varies | all | 0,1,2,3 | all 4 | **4/4 match** | **Prospective** HOPDIAG RX interrogation (incl. `id1=05`, 9:0, `p=0.004`) | **Independent RX support** `[MEASURED]` |
| **SAYZON F35 RX50–53** | `2F 00 6A..6D` | `99..9C` | 3,4,0,1 | 1,2,3,0 | `1432,1234,1423,1324` | **4/4 functional** | Dec 17 Stage 1 V13 bench smoke checks | **Consistent (functional)** `[MEASURED]` |
| **FMS T28 (Dump5)** | `0D B6` | `0xC3` | 0 | 3 | `1423` | `1423` | Direct stock AUTO (3 ch timed, 12 samples/ch); retrospective | **Independent stock support** `[MEASURED]` |
| **KF700 J20** | `00 0B` | `0x0B` | 1 | 3 | `1423` | `1423` | Equal-dwell stock AUTO (2 ch timed, ch61 untimed); retrospective | **Supporting (equal-dwell)** `[MEASURED/DERIVED]` |
| **SG F22 TX1** | `1F 61` | `0x80` | 3 | 0 | `1324` | `1324` | Equal-dwell stock AUTO (ch68 untimed); known before mapping | **Consistent (known prior)** `[MEASURED/DERIVED]` |
| **SG F22 TX4** | `2A DE` | `0x08` | 3 | 0 | `1324` | `1324` | Prior capture inference | **Supporting** `[INFERRED]` |
| **SGF22-CX10 TX A** | `4C D7` | `0x23` | n/a | 3 | `1423` | `1423` | Bug-1-corrected stock AUTO (printed `1342` was artifact); retrospective | **Independent stock support** `[MEASURED]` |
| **SGF22-CX10 TX B** | `50 E1` | `0x31` | n/a | 1 | `1432` | (`1432` claimed) | Contributor array only; no raw AUTO log | **Not counted (unverified)** `[UNRESOLVED]` |
| **ParkTen F22S** | `29 B4` | `0xDD` | 1 | 1 | `1432` | ch45 only | Single-channel capture only; no timing | **Insufficient evidence** `[UNRESOLVED]` |
| **SAYZON F35 `08 00 91`** | `08 00 91` | `0x99` | 3 | 1 | `1432` | inconclusive | Earlier HOPDIAG anomaly; unresolved | **Unresolved anomaly** `[UNRESOLVED]` |
| **WPL D12, YuXiang E190, FX/SU35** | various | n/a | n/a | n/a | n/a | `1243`/`1342`/asc | Out-of-family XN297 captures | **Out of scope** `[MEASURED]` |

---

## 3. Statistical Strength & Selection-Bias Audit

Under the null hypothesis that each independent identity picks uniformly among the **6 possible directed 4-cycles** (`p = 1/6` per match) `[DERIVED]`:
- **2 strictly direct, non-derivation stock captures** (FMS T28 `0D B6`, SGF22-CX10 `4C D7`): `p = (1/6)^2 = 0.0278`.
- **3 non-derivation retrospective stock captures** (adding KF700 J20 `00 0B`, excluding SG F22 `1F 61` because it was known prior): `p = (1/6)^3 = 0.00463`.
- **4 prospective F35 declared receiver tests** (`2F 00 3D`, `08 00 93`, `09 00 91`, `08 05 92`): `p = (1/6)^4 = 0.000772`.
- **Combined 7 non-derivation observations:** `p = (1/6)^7 = 3.57 × 10^-6`.

**Adversarial caveats preserved `[DERIVED / UNRESOLVED]`:**
1. **Selector coverage gap outside F35:** Every non-F35 raw stock capture in the entire corpus falls on `sel = 0` (`1F 61`, `2A DE`) or `sel = 3` (`0D B6`, `00 0B`, `4C D7`). There are **zero** verified non-F35 raw stock captures on `sel = 1` or `sel = 2`! (ParkTen F22S `29 B4` and CX-10 TX B `50 E1` are both `sel = 1` and are the highest-value missing stock captures.)
2. **Receiver-interrogation vs. factory TX distinction:** F35 HOPDIAG tests establish the **receiver's** expected traversal on 14+ identities, whereas direct factory TX chronology is measured on only **2** F35 stock transmitters (both with `id1 = 0x00`).
3. **Shared internal variable `sum` vs. separability:** On F35, `08 05 92` proved `id1` enters both `row = sum % 5` and `selector = sum & 3`, strongly supporting one shared 8-bit accumulator `sum = (uint8_t)(id0 + id1 + id2)` `[MEASURED / INFERRED]`. Yet **`SGF22_CX10` proves that frequency-set selection and mod-4 traversal are architecturally separable** — it replaces the 5×4 row table with `[55..75]` while keeping `selector = sum & 3` `[MEASURED]`.
4. **No additional ID-derived parameters detected:** Bind channel, packet period, and header byte are fixed per model/subprotocol, not functions of `sum` `[MEASURED]`.

---

## 4. Explicit Accounting for XN297Dump AUTO Defects

Two upstream bugs in `XN297Dump_nrf24l01.ino` (master `85810ab2`) previously corrupted printed "Channel order:" summaries `[MEASURED]`:
- **Bug 1 (`86778c59`):** Phase-3 timeout path fails to reset `packet_count = 0`, injecting a bogus first sample that reordered CX-10 `4C D7`'s printed summary from true `1423` to false `1342`.
- **Bug 2 (`190ebaef`):** Summary print loop can omit `time_rf[0]`.
All chronologies in this investigation were therefore extracted directly from raw `Time:` sample lists, never from printed summaries or MultiProtocol's legacy hardcoded arrays.
