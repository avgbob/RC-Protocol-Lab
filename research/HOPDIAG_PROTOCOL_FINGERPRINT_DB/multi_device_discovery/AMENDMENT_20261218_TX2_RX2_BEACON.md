# Preregistration Amendment 1 — TX2/RX2 Beacon Verification & Conditional EIG Update

- **Amendment ID:** `AMENDMENT_20261218_TX2_RX2_BEACON`
- **Timestamp:** `2026-12-18 15:05 EST (UTC-5)`
- **Amends:** Original preregistration committed at `10865f631897251ac7837fdf570be3267ac9d701` (`MULTI_DEVICE_DISCOVERY_PLAN.md`, `COMPETING_HYPOTHESES.csv`, `MINIMUM_CAPTURE_SEQUENCE.md`, `ADAPTIVE_EXPERIMENT_DECISION_TREE.md`, `EXPECTED_INFORMATION_GAIN.csv`, `HELD_OUT_VALIDATION_PREREGISTRATION.md`).
- **Original Preregistration Preservation:** All original preregistration files and `validation/implementation_test_vectors.json` remain **100% byte-for-byte untouched**.
- **Held-Out Isolation:** `TX4` / `RX4` remain **strictly sealed and uninspected**. No held-out predictions have been frozen yet.
- **Machine-Readable Companion Artifacts:**
  - `validation/tx2_rx2_beacon_verification.json`
  - `multi_device_discovery/AMENDMENT_20261218_POSTERIOR_AND_EIG.csv`

---

## 1. Independent Raw Verification of `rxtxbeacon.zip` (TX2/RX2)

### 1.1 Archive Integrity & Deduplication (`MEASURED`)
- **Archive:** `rxtxbeacon.zip` (`191,379` bytes, SHA-256 `086844ac1ba6e5d4fc6ea1b61b4b8872fdf14b309f194a64bbfed6e591b1eb74`).
- **Structure:** **8** top-level `.log` files (`01_CH48.log` through `07_CH50.log` plus `FINAL_STOP.log`), **0** nested ZIP archives, **0** duplicate files.
- **Capture Window:** `2026-12-18 14:46:41 EST` to `14:48:34 EST` (`19:46:41`–`19:48:34 UTC`), 7 active `rxraw 40 75` segments (~15.7 s each) with **both TX2 and RX2 powered on simultaneously**.
- **Totals:** **7,490** raw `@raw` packets captured; **7,242 / 7,490 (96.69%)** passed outer CC2500 `CRC-16/CCITT` using the exact Unit 1 K=3 (7,5) FEC + 4×4 interleaver + TI PN9 decoder (`5,253` TX-origin + `1,989` RX-origin).

### 1.2 Exact Decoded Plaintexts & CRC Verification (`MEASURED`)
Across all 7,242 outer-CRC-valid frames in the entire archive, exactly **2** unique 15-byte plaintexts appear (**0** operational frames):

1. **TX2 Bind Frame (`BIND_PAIRED`, 5,253 packets):**
   - Plaintext: `20 5F 43 44 6B 33 36 4C 50 63 E1 E7 E5 72 96`
   - `pt[0]` = `0x20` (header, identical to TX1)
   - `pt[2..4]` = **`43 44 6B`** (**TX2 identity** — independently confirms preliminary `43 44 6B`)
   - `pt[5..8]` = `33 36 4C 50` = **`[51, 54, 76, 80]`** (advertised 4-channel table; relative offsets **`[0, 3, 25, 29]`**)
   - `pt[9..11]` = **`63 E1 E7`** (paired RX ID field — `BIND_PAIRED`, **not** `EDEDED`)
   - Inner `CRC-16/MODBUS` over `pt[5..11]`: **`0x5FE5`** (`pt[1]=0x5F`, `pt[12]=0xE5`) — **5,253 / 5,253 (100.0%) OK**
   - Outer `CRC-16/CCITT`: **`0x7296`** (`pt[13..14]`) — **5,253 / 5,253 (100.0%) OK**
   - *Classifier note:* In `04_CH51.log`, 2 of the 66 weak off-channel TX2 bleed-through packets (`-66 / -65 dBm`, 6 Viterbi errors) had random noise in `raw[35..39]` that tripped the bit-tolerant `has_bit_tolerant_dup_tail` heuristic, causing the automated analyzer to label them `OP_CONTROL`. Direct plaintext inspection confirms both decoded to the exact `BIND_PAIRED` plaintext `205F43446B33364C5063E1E7E57296`; **0 genuine operational frames** exist in `rxtxbeacon.zip`.

2. **RX2 Autonomous Bind Beacon (`BIND_ACK_RX`, 1,989 packets):**
   - Plaintext: `20 CA DE 63 E1 E7 D3 00 00 00 00 00 00 3E A0`
   - **100.0% byte-for-byte identical** to RX1's `BIND_ACK_RX` frame.
   - `pt[3..5]` = **`63 E1 E7`** (**RX2 advertised identity** — identical to RX1)
   - Inner `CRC-16/MODBUS`: **none** (`0 / 1,989`, matching RX1)
   - Outer `CRC-16/CCITT`: **`0x3EA0`** — **1,989 / 1,989 (100.0%) OK**

### 1.3 Per-Segment Role-Separated Verification & Simultaneous Selectivity Proof (`MEASURED`)

| Seg | File | CH (MHz) | Role | Valid Pkts | 0-Err / Vit-Rec | RSSI (p10 / med / p90 dBm) | `Δf` vs True | `ΔRSSI` | Short `Δt` Med | Generalized `R_max` @ Peak Period | Classification |
|---:|---|---:|---|---:|---|---:|---:|---:|---:|---|---|
| 1 | `01_CH48.log` | 48 (2448) | RX2 | 156 | 134 / 22 (85.9%) | `-56 / -56 / -55` | `-3 MHz` | `-27 dB` | `6,384 µs` | `0.9490` @ `102.39 ms` | `gated_off_channel_bleedthrough` |
| 1 | `01_CH48.log` | 48 (2448) | TX2 | 0 | — | — | `-2 MHz` | `< -40 dB` | — | — | Zero-packet notch (`±2 MHz`) |
| 2 | `02_CH49.log` | 49 (2449) | TX2 | 169 | 61 / 108 (36.1%) | `-65 / -65 / -65` | `-1 MHz` | `-31 dB` | `5,339 µs` | `0.9406` @ `102.46 ms` | `gated_off_channel_bleedthrough` |
| 2 | `02_CH49.log` | 49 (2449) | RX2 | 0 | — | — | `-2 MHz` | `< -40 dB` | — | — | Zero-packet notch (`±2 MHz`) |
| **3** | `03_CH50.log` | **50 (2450)** | **TX2** | **2,383** | **2,383 / 0 (100.0%)** | **`-35 / -34 / -34`** | **`0 MHz`** | **`0 dB`** | **`5,340 µs`** | **`0.0118` @ `59.31 ms`** | **`true_tx_continuous` (True TX2)** |
| 3 | `03_CH50.log` | 50 (2450) | RX2 | 49 | 40 / 9 (81.6%) | `-62 / -61 / -60` | `-1 MHz` | `-32 dB` | `6,535 µs` | `0.9589` @ `102.39 ms` | `gated_off_channel_bleedthrough` |
| **4** | `04_CH51.log` | **51 (2451)** | **RX2** | **1,576** | **1,576 / 0 (100.0%)** | **`-30 / -29 / -29`** | **`0 MHz`** | **`0 dB`** | **`6,390 µs`** | **`0.3583` @ `109.69 ms`** (`R_gap=0.9515`) | **`true_tx_continuous` (True RX2)** |
| 4 | `04_CH51.log` | 51 (2451) | TX2 | 66 | 5 / 61 (7.6%) | `-66 / -65 / -63` | `+1 MHz` | `-31 dB` | `5,317 µs` | `0.9338` @ `102.36 ms` | `gated_off_channel_bleedthrough` |
| 5 | `05_CH52.log` | 52 (2452) | RX2 | 147 | 87 / 60 (59.2%) | `-62 / -61 / -60` | `+1 MHz` | `-32 dB` | `6,386 µs` | `0.9489` @ `102.36 ms` | `gated_off_channel_bleedthrough` |
| 5 | `05_CH52.log` | 52 (2452) | TX2 | 0 | — | — | `+2 MHz` | `< -40 dB` | — | — | Zero-packet notch (`±2 MHz`) |
| 6 | `06_CH53.log` | 53 (2453) | TX2 | 259 | 168 / 91 (64.9%) | `-62 / -61 / -59` | `+3 MHz` | `-27 dB` | `5,343 µs` | `0.9309` @ `102.39 ms` | `gated_off_channel_bleedthrough` |
| 6 | `06_CH53.log` | 53 (2453) | RX2 | 0 | — | — | `+2 MHz` | `< -40 dB` | — | — | Zero-packet notch (`±2 MHz`) |
| **7** | `07_CH50.log` | **50 (2450)** | **TX2** | **2,376** | **2,376 / 0 (100.0%)** | **`-35 / -34 / -34`** | **`0 MHz`** | **`0 dB`** | **`5,341 µs`** | **`0.0146` @ `58.82 ms`** | **`true_tx_continuous` (True TX2)** |
| 7 | `07_CH50.log` | 50 (2450) | RX2 | 61 | 43 / 18 (70.5%) | `-62 / -61 / -60` | `-1 MHz` | `-32 dB` | `6,367 µs` | `0.9824` @ `102.39 ms` | `gated_off_channel_bleedthrough` |

**Simultaneous Selectivity Confirmation (`MEASURED`):** With TX2 on CH50 and RX2 on CH51 simultaneously, both transmitters independently exhibit the identical CC2652P receiver selectivity profile: `0 dB` / `100% 0-err` on-channel, `-31 to -32 dB` gated bleed-through at `±1 MHz`, a `> 40 dB` zero-packet notch at `±2 MHz`, and a `-27 dB` gated side-lobe at `±3 MHz`. On CH51, RX2 exhibits **141** periodic silent gaps (median **`38,776 µs`**) repeating every **`109.710 ms`** (`R_gap = 0.9515`, 17-slot superframe), cleanly distinguished from off-channel periodic gating (`R_max > 0.93` near `102.4 ms`).

---

## 2. Quantitative Comparison: TX2/RX2 vs TX1/RX1

| Parameter | Unit 1 (`TX1` / `RX1`) | Unit 2 (`TX2` / `RX2`) | Difference (`Δ`) | Epistemic Status | Interpretation |
|---|---|---|---|---|---|
| TX Identity (`pt[2..4]`) | `22 E4 56` | `43 44 6B` | Unique (`+0x21, -0xA0, +0x15`) | `MEASURED` | TX IDs are unique; no shared prefix or low sequential stride across `N=2`. |
| RX Advertised Identity (`pt[3..5]`) | `63 E1 E7` | `63 E1 E7` | **0 bytes (identical)** | `MEASURED` | Byte-for-byte identical 15-byte `BIND_ACK_RX`; falsifies unique per-RX advertised beacon IDs. |
| Advertised 4-Channel Table | `[52, 55, 77, 81]` | `[51, 54, 76, 80]` | `-1 MHz` uniform shift | `MEASURED` | Falsifies universal channel table; reveals universal relative offset template. |
| Relative Channel Offsets | `[0, 3, 25, 29]` | `[0, 3, 25, 29]` | **Identical** | `DERIVED` | `ch = [base, base+3, base+25, base+29]`; `TX_ID -> base` correlation `UNRESOLVED` at `N=2`. |
| Split-Frequency Bind Channels | TX `CH50` / RX `CH51` | TX `CH50` / RX `CH51` | **Identical (`+1 MHz`)** | `MEASURED` | Bind channels did NOT shift `-1 MHz` with `TX2.ch[0]`; strongly supports universal `CH50/CH51`. |
| TX Bind Period | `5,359.0 µs` | `5,340.0 µs` (`5,341.0 µs` seg 7) | `-19.0 µs` (**`-3,545 ppm`**) | `MEASURED` / `DERIVED` | Within `rc_ceramic_oscillator_band` (`~0.35%`, consistent with low-cost MCU internal RC clock). |
| RX Beacon Short Period | `6,386.0 µs` | `6,390.0 µs` | `+4.0 µs` (**`+626 ppm`**) | `MEASURED` / `DERIVED` | Within `rc_ceramic_oscillator_band` (`+0.063%`). |
| RX Beacon Silent Gap | `38,765.0 µs` | `38,776.0 µs` | `+11.0 µs` (**`+284 ppm`**) | `MEASURED` / `DERIVED` | Within `rc_ceramic_oscillator_band` (`+0.028%`). |
| RX Superframe Period | `109,665.0 µs` (17 slots) | `109,710.0 µs` (17 slots) | `+45.0 µs` (**`+410 ppm`**) | `MEASURED` / `DERIVED` | Same 17-slot superframe architecture across both aircraft. |
| PHY / FEC / Whitening / CRCs | CC2500 K=3 (7,5), 4×4, PN9, Dual CRC | Identical | **0 differences** | `MEASURED` | No hardware/firmware encoding revision between Unit 1 and Unit 2. |
| Operational ID & Primary Op Ch | `85 C5 3D` on `CH52` (`ch[0]`) | **Not yet captured** | — | `UNRESOLVED` | Critical next test: `TX2.ch[0] = CH51` collides with the RX bind channel! |

**Important `UNRESOLVED` Nuance on `BIND_PAIRED`:** Because TX2 and RX2 were powered on simultaneously during `rxtxbeacon.zip`, it is `UNRESOLVED` whether TX2 booted directly into `BIND_PAIRED` (`63 E1 E7`) from factory-retained memory or booted into `EDEDED` and heard RX2's beacon before `02_CH49.log` began. Solo TX2 restart (`E6_TX2_RESTART`, with RX2 OFF) will resolve this cleanly.

---

## 3. Conditional Bayesian Posterior Update

Updating the original 31 competing hypotheses in `COMPETING_HYPOTHESES.csv` via exact Bayes rule conditional on `rxtxbeacon.zip` reduces total campaign entropy from **`11.3148 bits`** to **`6.4587 bits`** (**`4.8561 bits` resolved**, 42.9% of total uncertainty) and **falsifies 8 hypotheses** (`posterior = 0.0000`):

| Domain | `H_prior` (bits) | `H_post` (bits) | `ΔH` Resolved | Leading Posterior Hypothesis | Falsified Hypotheses (`P = 0.0000`) |
|---|---:|---:|---:|---|---|
| `TX_ID` | 1.3190 | 0.9190 | `+0.4001` | `H_TXID_UNIQUE_STABLE` (**0.8000**) | `H_TXID_FIXED_GLOBAL` |
| `RX_ID` | 1.4166 | 0.3809 | `+1.0357` | `H_RXID_FIXED_GLOBAL` (**0.9259**) | `H_RXID_UNIQUE_STABLE`, `H_RXID_DYNAMIC_SESSION` |
| `OP_ID` | 1.9479 | **1.9479** | `0.0000` | `H_OPID_BYTEWISE_ADD` (**0.5500**) — *untouched!* | *(none — highest remaining entropy)* |
| `FREQ_TABLE` | 1.9261 | 0.6931 | `+1.2330` | `H_FREQ_TX_DERIVED_TABLE` (**0.8140**) | `H_FREQ_UNIVERSAL_TABLE`, `H_FREQ_PRIMARY_VARIES_TABLE_FIXED` |
| `SPLIT_BIND` | 1.0540 | 0.1900 | `+0.8640` | `H_SPLIT_UNIVERSAL_50_51` (**0.9709**) | `H_SPLIT_UNIT1_ANOMALY` |
| `BIND_BEHAVIOR` | 1.7129 | 1.3821 | `+0.3308` | `H_BIND_OPEN_CROSSPAIR_VOLATILE` (**0.5000**) | `H_BIND_TX_INITIATED_ONLY` |
| `TIMING` | 1.0540 | 0.6819 | `+0.3721` | `H_TIME_UNIVERSAL_OSC_DRIFT` (**0.8596**) | *(none)* |
| `ENCODING` | 0.8842 | 0.2638 | `+0.6204` | `H_ENC_UNIVERSAL_CC2500_DUALCRC` (**0.9552**) | `H_ENC_UNIT_SPECIFIC_SYNC_OR_WHITENING` |
| **Total** | **11.3148** | **6.4587** | **`+4.8561`** | — | **8 / 31 hypotheses falsified** |

Full hypothesis-by-hypothesis priors, likelihoods, and posteriors are recorded in `AMENDMENT_20261218_POSTERIOR_AND_EIG.csv`.

---

## 4. Conditional EIG Recalculation, Eliminated Captures & Cross-Pairing Reassessment

### 4.1 Recalculated Conditional EIG Table

| Experiment | Amended Status | Orig EIG (bits) | Cond EIG (bits) | Bench Time | Cond EIG/min | Decision / Rationale |
|---|---|---:|---:|---:|---:|---|
| **`E7_PAIR_TX2_RX2`** | **`ESSENTIAL_NEXT`** | 3.7215 | **2.9180** | 2.5 min | **1.1672** | **#1 total EIG**; attacks untouched `OP_ID` with double-carry `(43446B, 63E1E7)`, resolves `CH51` bind/op channel collision, zero hardware swap (TX2/RX2 already on bench). |
| `E5_TX3_SOLO` | `ESSENTIAL_REMAINING` | 2.5402 | 2.5689 | 1.5 min | 1.7126 | Highest EIG/min; `N=3` TX_ID lot & `ch[0]` correlation test plus solo TX boot state (`EDEDED` vs retained). |
| `E6_TX2_RESTART` | `ESSENTIAL_REMAINING` | 1.4618 | 1.5127 | 1.0 min | 1.5127 | Tests TX2 restart ID stability and absorbs residual solo-TX2 boot check (`EDEDED` vs `63E1E7`) with RX2 OFF. |
| `E8_PAIR_TX3_RX3` | `ESSENTIAL_REMAINING` | 2.9996 | 2.6542 | 2.5 min | 1.0617 | `N=3` independent `OP_ID` and operational channel confirmation. |
| `E2_RX3_SOLO` | `ESSENTIAL_REMAINING` | 2.5250 | 0.8347 | 1.5 min | 0.5565 | Tests whether `RX_ID = 63E1E7` is universal (`N=3`) vs 2-unit lot coincidence; gates `E9`. |
| `E10_HELDOUT_TX4_RX4` | `HELD_OUT_SEALED` | 4.1073 | 2.0618 | 4.0 min | 0.5155 | Strictly sealed until `predictions_tx4_rx4.json` is frozen with SHA-256. |
| `E9_CROSSPAIR_TX2_RX3` | **`DOWNGRADED_CONDITIONAL`** | 3.9504 | **0.6048** | 3.5 min | **0.1728** | **84.7% EIG collapse** (`OP_ID` EIG collapsed **97.1%** from `1.7335` to `0.0502 bits`). See §4.2. |
| `E1_RX2_SOLO` | **`SATISFIED`** | 4.0088 | 0.0000 | — | — | Fully satisfied by `rxtxbeacon.zip` (`04_CH51.log` + off-channel sweep). |
| `E4_TX2_SOLO` | **`SATISFIED`** | 4.9149 | 0.0000 | — | — | Satisfied by `rxtxbeacon.zip` (`03_CH50.log`, `07_CH50.log`); solo-boot `EDEDED` check absorbed into `E6_TX2_RESTART`. |
| `E3_RX2_POWERCYCLE` | **`ELIMINATED`** | 0.9380 | 0.0000 | — | — | Redundant: `H_RXID_DYNAMIC_SESSION` and `H_BIND_TX_INITIATED_ONLY` are already falsified. |

**Net Bench Savings:** Eliminating `E1`, `E4`, `E3`, and downgrading `E9` saves **7.5 minutes** and **5 power cycles** of essential bench work (remaining essential pre-freeze bench time: ~9.0 min across `E7`, `E6`, `E5`, `E2`, `E8`).

### 4.2 Rigorous Reassessment of Cross-Pairing (`E9_CROSSPAIR_TX2_RX3`)
In the original preregistration, `E9_CROSSPAIR_TX2_RX3` was essential (`3.9504 bits`, including `1.7335 bits` on `OP_ID`) because unique `RX2_ID ≠ RX3_ID` was expected to separate `H_OPID_BYTEWISE_ADD` from `H_OPID_TX_ONLY_DERIVED`.

Conditional on `RX1_ID == RX2_ID == 63 E1 E7` (`P(H_RXID_FIXED_GLOBAL) = 0.9259`):
1. **Identifiability collapse on `OP_ID`:** If `RX3_ID == 63 E1 E7`, then `(TX2, RX3) = (43446B, 63E1E7)` has the **exact same advertised ID pair** as `(TX2, RX2)`. Thus cross-pairing yields **0.0000 bits** for separating `bytewise_add(TX_ID, RX_ID)` from `bytewise_add(TX_ID, const_63E1E7)` — the two formulas are extensionally identical across all aircraft if `RX_ID` is a universal constant! Expected conditional `OP_ID` EIG drops **97.1%** (`1.7335 -> 0.0502 bits`, solely from the `0.0741` residual probability that `RX3_ID != 63E1E7`).
2. **What cross-pairing still tests:** Only (a) `BIND_BEHAVIOR` (`0.5033 bits` on `H_BIND_FACTORY_LOCKED` — whether `RX3` rejects stock `TX2` due to factory lock) and (b) whether an **unadvertised/hidden RX hardware ID** alters `OP_ID` or `FREQ_TABLE` despite identical advertised `63 E1 E7`.
3. **Amended Rule for `E9_CROSSPAIR_TX2_RX3`:**
   - **Promoted back to `ESSENTIAL`** if and only if `E2_RX3_SOLO` discovers `RX3_ID != 63E1E7`.
   - **Otherwise `DOWNGRADED_CONDITIONAL`** (optional single check after `E8` to test factory-lock policy and rule out hidden RX hardware IDs).

---

## 5. Frozen Predictions for `E7_PAIR_TX2_RX2` (Frozen Before Operational Capture)

Because `TX2_ID = 43 44 6B` and `RX2_ID = 63 E1 E7` exercise **carries in BOTH byte 1 (`0x44 + 0xE1 = 0x125`) and byte 2 (`0x6B + 0xE7 = 0x152`)**, `E7_PAIR_TX2_RX2` cleanly separates all competing closed-form `OP_ID` formulas in a single capture:

| Competing `OP_ID` Model | Formula on `(43 44 6B, 63 E1 E7)` | Frozen Predicted `OP_ID` |
|---|---|---|
| **Bytewise mod-256 addition** *(primary hypothesis; extensionally equal to `TX + const 63E1E7 mod 256`)* | `(43+63)&FF, (44+E1)&FF, (6B+E7)&FF` | **`A6 25 52`** |
| 24-bit big-endian addition with carry | `(0x43446B + 0x63E1E7) & 0xFFFFFF` | `A7 26 52` |
| 24-bit little-endian addition with carry | `(0x6B4443 + 0xE7E163) & 0xFFFFFF` | `A6 25 53` |
| Bytewise XOR | `43^63, 44^E1, 6B^E7` | `20 A5 8C` |
| TX-only identity | `TX2_ID` | `43 44 6B` |
| RX-only identity | `RX2_ID` | `63 E1 E7` |
| RX-only / global Unit 1 constant | `OP1_ID` | `85 C5 3D` |

**Primary Operational Channel Predictions for `TX2 × RX2`:**
- **`CH51` (`TX2.ch[0]`, primary hypothesis):** Operational traffic follows each TX's advertised `ch[0]` (matching Unit 1's `CH52 = TX1.ch[0]`) — which **also proves operational packets can share `CH51` with the RX bind channel**.
- **`CH52` (universal fixed primary):** Operational traffic stays on `CH52` regardless of `TX2.ch[0] = 51`.
- **`CH54` (`TX2.ch[1]`, bind-avoidance):** TX2 skips `CH51` to avoid the RX bind channel and operates on `ch[1] = CH54`.

---

## 6. Exact Next Passive Acquisition: `E7_PAIR_TX2_RX2`

### Operator Instructions (~2.5 min bench time)
1. **Safety check:** Confirm **all propellers are physically removed** from `RX2`, and `TX1`, `RX1`, `TX3`, `RX3`, `TX4`, `RX4` are **powered OFF** (`TX4`/`RX4` remain sealed).
2. **Keep geometry fixed:** Place `RX2` and `TX2` on the marked bench pad (~30 cm from the Sonoff CC2652P antenna).
3. **Power-on & complete normal bind into operational mode:**
   - Power ON `RX2`, then power ON `TX2`.
   - Perform the normal stock throttle arming/bind gesture (throttle stick **up then down**, or wait for the stock solid LED indicating paired operational control) so the pair transitions from bind beacons into active operational control packets.
   - *(Tip: Briefly bump throttle slightly above idle or hold neutral — either produces valid `OP_CONTROL` frames; keep hands clear of motor shafts.)*
4. **Run the single capture command below** (replace `COMx` and `path\to\mpm_bench_capture.py` with your local values; add `-DryRun` first if you want to preview the commands without opening the serial port):

```powershell
.\scripts\Invoke-MultiDeviceCapture.ps1 `
  -Port COMx `
  -CaptureToolPath "path\to\mpm_bench_capture.py" `
  -ExperimentId "E7_PAIR_TX2_RX2" `
  -Phase "Phase3_FactoryPairs" `
  -ActiveTx "TX2" `
  -ActiveRx "RX2" `
  -PairingContext "factory_pair" `
  -Channels @(
    @{ Channel = 50; Seconds = 15; NegativeControl = $false },
    @{ Channel = 51; Seconds = 20; NegativeControl = $false },
    @{ Channel = 52; Seconds = 12; NegativeControl = $false },
    @{ Channel = 54; Seconds = 12; NegativeControl = $false },
    @{ Channel = 49; Seconds = 8;  NegativeControl = $true  }
  ) `
  -OutputDir ".\bench_captures" `
  -PropellersRemoved
```

5. **After capture finishes:** Power OFF `RX2` and `TX2`, and zip the `Phase3_FactoryPairs` logs (plus `capture_manifest.json`) for verification. Do **not** power on `TX3`, `RX3`, `TX4`, or `RX4` yet.
