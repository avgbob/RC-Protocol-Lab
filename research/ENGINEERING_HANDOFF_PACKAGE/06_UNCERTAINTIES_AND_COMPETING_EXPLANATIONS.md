# 06 — Known Uncertainties and Competing Explanations

Through Amendment 4 (`ff96ed7f`), total protocol entropy has been reduced from `11.3148 bits` to **`2.3782 bits`** (`79.0%` resolved; `12 / 31` hypotheses falsified). This document catalogs every remaining uncertainty, its current Bayesian posterior (`DERIVED` from `AMENDMENT_20261218_V4_POSTERIOR_AND_EIG.csv`), and the exact passive experiments designed to resolve it.

---

## 1. Residual Entropy & Posterior Summary Across All 8 Protocol Domains (`DERIVED`)

| Domain | Leading Hypothesis (Posterior) | Surviving Competing Hypotheses | Falsified Hypotheses (`P = 0.0000`) | Status |
|---|---|---|---|---|
| **`TX_ID`** | `H_TXID_UNIQUE_STABLE` (`0.8511`) | `H_TXID_DYNAMIC_SESSION` (`0.1216`), `H_TXID_SEQUENTIAL_LOT` (`0.0274`) | `H_TXID_FIXED_GLOBAL` | `UNRESOLVED` (needs `E6`) |
| **`RX_ID`** | `H_RXID_UNIQUE_STABLE` (`0.9559`) | `H_RXID_SEQUENTIAL_LOT` (`0.0441`) | `H_RXID_DYNAMIC_SESSION`, `H_RXID_FIXED_GLOBAL` | Near-resolved |
| **`OP_ID`** | `H_OPID_BYTEWISE_ADD` (`0.9986`) | `H_OPID_NONLINEAR_HASH_OR_LUT` (`0.0014`) | `TX_ONLY`, `RX_ONLY`, `RANDOM_PER_BIND`, `CARRY24_VARIANT` | **Resolved (`>99.86%`)** |
| **`FREQ_TABLE`** | `H_FREQ_TX_DERIVED_TABLE` (`0.9211`) | `H_FREQ_PAIRING_OR_RX_TABLE` (`0.0789`) | `H_FREQ_UNIVERSAL_TABLE`, `H_FREQ_PRIMARY_VARIES_TABLE_FIXED` | `UNRESOLVED` (needs `E7`/`E9`) |
| **`SPLIT_BIND`** | `H_SPLIT_UNIVERSAL_50_51` (`0.9996`) | `H_SPLIT_OFFSET_SHIFTED` (`0.0004`) | `H_SPLIT_UNIT1_ANOMALY` | **Resolved (`>99.96%`)** |
| **`BIND_BEHAVIOR`** | `H_BIND_OPEN_CROSSPAIR_VOLATILE` (`0.8145`) | `H_BIND_RETAINED_WITH_FALLBACK` (`0.1584`), `H_BIND_FACTORY_LOCKED` (`0.0271`) | `H_BIND_TX_INITIATED_ONLY` | `UNRESOLVED` (needs `E6`/`E7`/`E9`) |
| **`TIMING`** | `H_TIME_UNIVERSAL_OSC_DRIFT` (`0.9794`) | `H_TIME_PAIRING_DEPENDENT` (`0.0196`), `H_TIME_PROTOCOL_VARIANT` (`0.0010`) | — | Near-resolved |
| **`ENCODING`** | `H_ENC_UNIVERSAL_CC2500_DUALCRC` (`0.9963`) | `H_ENC_SILENT_HW_FW_REVISION` (`0.0037`) | `H_ENC_UNIT_SPECIFIC_SYNC_OR_WHITENING` | **Resolved (`>99.63%`)** |

---

## 2. Specific Technical Uncertainties & Competing Explanations (`UNRESOLVED`)

1. **Transmitter ID Persistence & Solo-TX Boot State (`UNRESOLVED`):**
   - *Competing explanations:* Does a transmitter retain its 24-bit `TX_ID` across power cycles (`H_TXID_UNIQUE_STABLE`, `0.8511`) or regenerate a session ID (`H_TXID_DYNAMIC_SESSION`, `0.1216`)? Does it boot unpaired (`EDEDED`) or advertise its last paired `RX_ID` (`63E1E7`)?
   - *Resolution:* `E6_TX2_RESTART` (solo power-cycle of `TX2` on CH50 with all aircraft OFF).
2. **`TX2` CH51 Operational vs. RX Bind Collision (`UNRESOLVED`):**
   - *Issue:* `TX2` advertises operational hop table `[51, 54, 76, 80]`, whose primary channel `CH0 = 51` is identical to the universal RX bind-ACK channel `CH51`.
   - *Competing explanations:* (a) `TX2` actually transmits operational control on CH51 (relying on `OP_ID` + inner MODBUS separation from RX beacons), (b) `TX2` shifts operational primary to `CH54` (`CH1`) or `CH52` to avoid CH51, or (c) the hop table changes upon pairing with `RX2`.
   - *Resolution:* `E7_PAIR_TX2_RX2`.
3. **Base-Channel Selection Formula (`UNRESOLVED`):**
   - `TX1` (`22 E4 56`) and `TX3` (`1A FD 28`) advertise base `52` (`[52,55,77,81]`), while `TX2` (`43 44 6B`) advertises base `51` (`[51,54,76,80]`). With only 3 transmitters, the base-channel selection rule (TX_ID bit/hash vs firmware bin vs random-at-boot) is not yet uniquely identified.
4. **Operational Control Payload Bit Map (`pt[9..11]`) & Unused Axes (`pt[6..7]`) (`UNRESOLVED`):**
   - Default `pt[9..11] = 00 20 60` accounts for `98.90%` of Unit 1 operational frames, with `00 20 A0` (rate/mode bit flip) and `00 1F 60` (-1 trim step) observed briefly. Complete mapping of every switch, gyro/stabilizer toggle, and trim button requires isolated single-input passive captures.
5. **Operational Hop Visit Order & Multi-Channel Dwell (`UNRESOLVED`):**
   - Single-dongle captures confirm continuous primary traffic on CH52 (`5.005 ms` base slot), while detections on CH55/77/81 showed `102.4 ms` gating. Synchronized multi-channel passive capture is required to establish true visit order and dwell time.
6. **Cause of `102.4 ms` Periodicity on Non-Primary / `A023` Captures (`UNRESOLVED`):**
   - Competing explanations: nearby 802.11 Wi-Fi beacon (`100 TU = 102.400 ms`) gating sniffer detection, receiver AGC behavior, or a transmitter-side excursion.
7. **Environmental & Oscillator Drift Bounds (`INFERRED` / `UNRESOLVED`):**
   - Cross-unit oscillator offsets span `-825 ppm` to `+5,802 ppm` across 3 receivers (`~0.66%` total spread at bench room temperature). Temperature/voltage drift limits have not been measured.

---

## 3. Ranked Remaining Passive Experiments by Expected Information Gain (`DERIVED`)

From `AMENDMENT_20261218_V4_POSTERIOR_AND_EIG.csv`:

| Priority | Experiment ID | Status | Conditional EIG (bits) | Bench Time (min) | EIG / min | Primary Domains Resolved |
|---:|---|---|---:|---:|---:|---|
| **1** | **`E6_TX2_RESTART`** | `ESSENTIAL_NEXT` | **`1.2259`** | `1.0` | **`1.2259`** | `TX_ID` (`0.5339`), `BIND_BEHAVIOR` (`0.6920`) |
| **2** | **`E7_PAIR_TX2_RX2`** | `ESSENTIAL_REMAINING` | **`0.7791`** | `2.5` | **`0.3116`** | `FREQ_TABLE` (`0.3985`), `BIND_BEHAVIOR` (`0.1799`), `TIMING` (`0.1503`), `ENCODING` (`0.0355`), `OP_ID` (`0.0149`) |
| **3** | **`E9_CROSSPAIR_TX2_RX3`** | `ESSENTIAL_REMAINING` | **`0.7324`** | `3.5` | **`0.2093`** | `FREQ_TABLE` (`0.3985`), `BIND_BEHAVIOR` (`0.1799`), `TIMING` (`0.1391`), `OP_ID` (`0.0149`) |
| **4** | **`E10_HELDOUT_TX4_RX4`** | `HELD_OUT_SEALED` | **`0.4540`** | `4.0` | **`0.1135`** | Strictly sealed out-of-sample validation after `E6` & `E7` + frozen `predictions_tx4_rx4.json` |
