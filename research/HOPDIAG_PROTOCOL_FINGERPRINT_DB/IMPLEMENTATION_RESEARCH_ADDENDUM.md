# KF8XX Two-Motor RC Aircraft Protocol — Implementation Research Addendum (For Codex)

- **Date:** 2026-12-18 (America/New_York)
- **Repository / Branch:** `avgbob/RC-Protocol-Lab` — `research/hopdiag-protocol-fingerprint-db` (additive to `ff96ed7f22a054e85844ae5efa4e57f60cfa0324`)
- **Cross-Audited Artifact:** Claude's engineering handoff at commit `e442fa7` on `research/hopdiag-ng-auto-discover` (`hopdiag-ng/handoff/two_motor_toy_aircraft_20261218/`)
- **Scope:** Independent research, adversarial audit, and evidence verification only. **Zero production transmitter firmware.** All prior preregistrations, amendments, and `validation/implementation_test_vectors.json` (SHA-256 `f97d0a22898fd263e0406dec98b9622583c9dafd51d36997857af524fce52d1d`) are preserved untouched.

### Epistemic Labels
- **CONFIRMED:** Directly measured in SHA-256-verified receive-only captures and/or bit-exact across independent codec implementations.
- **INFERRED:** Consistent with all measured evidence but not yet directly proved across all units/conditions (e.g., `N=2` or `N=3` generalizations, stick/trim semantics without motor-driver measurement).
- **UNRESOLVED:** Open; competing explanations remain consistent with existing captures.

---

## 1. Executive Reconciliation vs. Claude's `e442fa7` Handoff

Full claim-by-claim audit: `multi_device_discovery/ADVERSARIAL_AUDIT_CLAUDE_E442FA7.md`.

| Area | Claude (`e442fa7`) | Our Verified Corpus (`ff96ed7f`) | Reconciled Verdict for Codex |
|---|---|---|---|
| **PHY, sync, FEC, 4x4 interleaver, bit-reversed PN9, outer CCITT, inner MODBUS, RX additive `pt[6]`** | CONFIRMED (448 distinct frames, 3 codecs agree) | CONFIRMED (bit-exact across all units, 240/240-bit blind `RX3` pass) | **CONFIRMED — 100% agreement.** |
| **Operational tail `pt[9:12]`** | **Found NOT invariant**: `00 20 60` (37,364 frames, 98.95%), `00 20 A0` (299 frames, 36 distinct), `00 1F 60` (98 frames, 1 distinct) in `AUTO_SCAN_01` #46-#47 | Earlier docs described `00 20 60` as invariant | **CONFIRMED (credit to Claude).** Codex MUST NOT hardcode `pt[9:12]` as immutable constants if trim/mode support is desired; neutral baseline is `00 20 60`. |
| **RX active-window & silent-gap accounting** | Reported `Active 77.19-77.33 ms` + `silent 38.77-38.82 ms` = **`116.0 ms`** vs `109.66 ms` period | Superframe `109.63-109.75 ms` (A/B), `110.15 ms` (RX3); gap `38.77-39.01 ms` | **BUG IN CLAUDE'S `emitters.py:window_structure` CORRECTED.** Claude double-counted `T0` (`act = b - a + T0` while `gap` already includes the final `T0`). True burst span `b - a ~ 70.3-70.9 ms`; interarrival gap `38.77-38.82 ms`; RF silence `~37.62 ms`; effective radio RX listen window **`~36.6-37.3 ms`** (Section 3). |
| **Duplicate spacing (`+1,312 us` / `+1,316 us`)** | Marked `INFERRED (not re-derived)`; commit `84c11f66` claimed unobservable in 40-byte captures | Directly measured in 40-byte tails (`1,615/1,615 = 100%` on CH52 `TX1` at `+328 bits = 1,312 us`) AND 64-byte `TX3` (`3/3` at `+329 bits = 1,316 us`) | **CONFIRMED** on two independent transmitters (`TX1`, `TX3`). |
| **Off-channel `~97 ms` vs `102.4 ms`** | Marked `UNRESOLVED` in `HANDOFF.md` despite `timing.json` showing `102,382-102,419 us` on CH48/50/52 | Proven `102.395 ms = 99.995 TU` (exact 100 TU 802.11 Wi-Fi beacon un-squelching of weak leakage copies) | **RECONCILED.** `~97 ms` is `102.4 ms - 1*T0` on sparse/2-frame off-channel bursts; both are the same 100 TU Wi-Fi artifact, unrelated to the `~109.7 ms` RX superframe. |
| **Operational hopping (`CH52` vs `55/77/81` & `CH63`)** | Marked `UNRESOLVED`, `CH63` called "unexplained" | `CH52` is continuous `199.89 Hz` (`0%` hopping away); `CH55/63/77/81` are `-25..-44 dB` leakage gated at `102.4 ms` | **NARROWED.** Interference-free link sits continuously on `ch0` (`CH52` for `TX1/TX3`). Remaining open question is solely whether `[ch1,ch2,ch3]` are AFH fallback channels. |
| **`TX2` CH51 bind/op collision** | Not flagged in `HANDOFF.md` | Flagged in `tx2_rx2_beacon_verification.json`: `TX2` advertises `[51,54,76,80]` where `ch0=51` collides with RX bind `CH51` | **CRITICAL OPEN TEST (`E7_PAIR_TX2_RX2`).** Codex must not assume `TX2` operates on `CH51` vs `CH52` vs `CH54` until `E7` runs. |
| **`RX3` `110.15-110.25 ms` superframe** | Called confounded by startup; steady-state marked `UNRESOLVED` | `short_dt` (`+3,365..+4,151 ppm`), `silent_gap` (`+4,972..+5,802 ppm`), and `superframe` (`+3,974..+4,739 ppm`) all scale together | **CONFIRMED** as a genuine `~+0.4%` slower RC/ceramic oscillator on Aircraft C (within `+/-0.5%` cross-unit tolerance), even if the first second after power-on has minor startup jitter. |

---

## 2. Identity & Pairing Investigation (3 TX x 3 RX)

### 2.1 Confirmed Identities & Prospective Predictions

| Device | Confirmed ID | Advertised Table (`pt[5:9]`) | Evidence Source | Status |
|---|---|---|---|---|
| **TX1** | `22 E4 56` | `[52, 55, 77, 81]` (`+0,+3,+25,+29`) | `AUTO_SCAN_01`, `FRESH_BIND` | **CONFIRMED** |
| **TX2** | `43 44 6B` | `[51, 54, 76, 80]` (`+0,+3,+25,+29`) | `RX_BEACON_144641` (`rxtxbeacon.zip`) | **CONFIRMED** |
| **TX3** | `1A FD 28` | `[52, 55, 77, 81]` (`+0,+3,+25,+29`) | `LIVE_BLIND1` (`A010`, `A017`) | **CONFIRMED** |
| **RX1 (Aircraft A)** | `63 E1 E7` (`pt[6]=D3`) | — (RX beacon on CH51) | `RX_ID_ISOLATION` #02/#05, `RX_BEACON` | **CONFIRMED** |
| **RX2 (Aircraft B)** | `78 25 AB` (`pt[6]=F0`) | — (RX beacon on CH51) | `RX_ID_ISOLATION` #03/#06 | **CONFIRMED** |
| **RX3 (Aircraft C)** | `FD B4 51` (`pt[6]=AA`) | — (RX beacon on CH51) | `E2_RX3_SOLO` blind pass (322/323 valid, 240/240 bits) | **CONFIRMED** |

- **Confirmed Operational ID Rule (2 independent pairings, posterior `0.998638`):**
  `OP_ID[i] = (TX_ID[i] + RX_ID[i]) mod 256` (bytewise without carry).
  - `TX1 (22 E4 56) + RX1 (63 E1 E7) = 85 C5 3D` (carries at bytes 1, 2 suppressed) — **CONFIRMED**.
  - `TX3 (1A FD 28) + RX3 (FD B4 51) = 17 B1 79` (carries at bytes 0, 1 suppressed; `RX3` predicted blind before capture, `p ~ 2.33e-10`) — **CONFIRMED**.
- **Preserved Prospective `TX2` Predictions (UNRESOLVED until `E7` / `E9`):**
  - **`TX2 x Aircraft A (63 E1 E7)` -> `A6 25 52`** (carries at bytes 1, 2)
  - **`TX2 x Aircraft B (78 25 AB)` -> `BB 69 16`** (carry at byte 2)
  - **`TX2 x Aircraft C (FD B4 51)` -> `40 F8 BC`** (carry at byte 0)
- **Held-Out 4th Set (`TX4` / `RX4`):** Strictly sealed until `E6` and `E7` complete and `predictions_tx4_rx4.json` is frozen.

### 2.2 Audit of Overlooked Evidence in Existing Captures
1. **TX Identity Persistence — UNRESOLVED:** No capture powers off and restarts the *same* transmitter. Posterior `P(unique_stable) = 0.851`, `P(dynamic_session) = 0.122`. Resolved in 1 min by `E6_TX2_RESTART`.
2. **RX Identity Persistence — CONFIRMED:** `RX1 (63 E1 E7)` and `RX2 (78 25 AB)` are unchanged across isolated power cycles (`RX_ID_ISOLATION` #02->#05 and #03->#06), and `63 E1 E7` appears in paired bind beacons of two distinct transmitters (`TX1` and `TX2`).
3. **Base-Channel Selection — UNRESOLVED (Severely Underdetermined at `N=3`):** Observed `22E456->52`, `43446B->51`, `1AFD28->52`. Multiple trivial functions fit 3/3 (`52 - (TX_ID[0] & 1)`, `52 - (TX_ID[2] & 1)`, `51 + ((TX_ID[0]+1) & 1)`), while `sum(TX_ID) & 1` and `XOR(TX_ID) & 1` fail. Do **not** infer a formula from `N=3`.
4. **Advertised Channel-Table Offsets — CONFIRMED (`N=3`):** Relative offsets `[+0, +3, +25, +29]` are invariant across all 3 transmitters (`[52,55,77,81]` and `[51,54,76,80]`).
5. **Bind Confirmation & Pair Retention — PARTIALLY CONFIRMED / CRITICAL WARNING:**
   - **NEVER infer physical RX identity from TX's advertised pairing field `pt[9:12]` alone.** During `rxtxbeacon.zip`, `TX2` advertised `63 E1 E7` (Aircraft A's ID) while both Aircraft A and B were on the bench; TX retained/advertised `63 E1 E7` continuously on CH50.
   - `TX1` alternates unpaired (`ED ED ED`) and paired (`63 E1 E7`) beacons every `5.32-5.35 ms` (`10.64-10.69 ms` per family); `TX2` sent paired-only at `5.340 ms`; `TX3` sent unpaired (`ED ED ED`) at `10.64 ms` (`2 x 5.32 ms`), suggesting an undecoded or silent alternate slot.
   - Whether a solo-booted TX starts with `ED ED ED` or retains its last paired `RX_ID` in non-volatile memory is **UNRESOLVED** (tested directly by `E6_TX2_RESTART`).
6. **Cross-Unit Hardware Compatibility — CONFIRMED:** Identical PHY, `K=3 (7,5)` FEC, `4x4` interleaving, bit-reversed PN9, dual CRC, and RX additive checksum hold across 3 TXs and 3 RXs, with measured RC/ceramic oscillator spread of `+/-0.35%-0.58%` (`3,365-5,802 ppm` across RX1/RX2/RX3; `-3,545 ppm` TX2 vs TX1).

---

## 3. RF Timing Reconciliation & Active-Window / Silent-Gap Correction

### 3.1 Reconciled 7-Regime Timing Table

| # | Regime | Measured Value | Status | Physical / Instrument Reconciliation |
|---|---|---|---|---|
| 1 | **Operational cadence** | **`5.003 ms`** (IRX4 XN297Dump `5,002.6 us`; CC2652P `4,985-5,011 us`, 21 segments) | **CONFIRMED** | Primary TX control loop (`199.89 Hz`). Larger intervals are integer multiples from dongle re-arm losses. |
| 2 | **Duplicate spacing** | **`+1.312 ms`** (`TX1`: `+328 bits`, 40-byte tail `1,615/1,615`) / **`+1.316 ms`** (`TX3`: `+329 bits`, 64-byte `3/3`) | **CONFIRMED** | Immediate back-to-back retry of the identical 36-byte frame (`1.152 ms` on-air + `~160 us` turnaround). |
| 3 | **`~5.42-5.45 ms` alternate regime** | `LIVE_BLIND1#22` (`A023`, `TX3` op, 74/744 valid, `-62 dBm`, 64-byte `sync 373f3f3f`): median `5,422 us` (`p10=5,216`, `p90=5,455`) | **UNRESOLVED** | Only observed in low-RSSI 64-byte capture with 5-bit-early `373f3f3f` sync where 670/744 frames were DC-biased invalid triggers (`~5,000/10,033 us` multiples). Likely 64-byte DMA/timestamp latency or degraded-capture artifact, vs. a `+8.4%` slower `TX3` op clock. Resolved cleanly by `C2_TX3_TIMING_40B_RECHECK`. |
| 4 | **TX bind cadence** | **`5.34 ms`** (`TX1 5,359 us`, `TX2 5,340 us`, `TX3 5,319.7 us` half-slot; `10.64-10.69 ms` per alternating family) | **CONFIRMED** | Single `~5.34 ms` bind slot (`-3,545 ppm` TX2 vs TX1). Alternating paired/unpaired doubles per-family spacing to `~10.68 ms`. |
| 5 | **RX beacon cadence** | **`6.39 ms`** (`RX1 6,389 us`, `RX2 6,384 us`, `RX3 6,410.5 us`) | **CONFIRMED** | Within-burst CH51 beacon slot (`+3,365..+4,151 ppm` RX3 vs A/B). |
| 6 | **RX superframe** | **`109.7 ms`** (`RX1 109.71-109.74 ms`, `RX2 109.59-109.63 ms`, `RX3 110.15 ms`; Rayleigh `R = 0.92-0.996`) | **CONFIRMED** | 17.17-slot periodic cycle (`12` TX beacon slots + `~5.17` skipped slots). |
| 7 | **`102.4 ms` artifact** | **`102.395 ms`** (`99.995 TU`, `R = 0.922-0.984` on off-channel CH48/50/52/55/63/77; `R = 0.022` on CH51) | **CONFIRMED (EXTERNAL)** | Standard 802.11 Wi-Fi 100 TU beacon interval un-squelching weak off-channel RF leakage. Also explains Claude's `~97 ms` (`102.4 ms - 1*T0`). |

### 3.2 Explicit Correction of Claude's Active-Window / Silent-Gap Accounting
In Claude's `e442fa7` handoff (`hopdiag-ng/host/passive/emitters.py:window_structure`), active duration and silent gap were computed as:
```python
act  = [b - a + T0 for a, b, _ in w]           # adds +T0 to burst span
gaps = [w[i + 1][0] - w[i][1] ...]             # start(next) - start(last), ALREADY contains T0
```
This **double-counted `T0 ~ 6.38 ms`** on every steady-state CH51 capture (`77.26 + 38.77 = 116.03 ms` vs. measured superframe `109.66 ms`, error = `+6.37 ms = +1.00 * T0`).

**Corrected Exact Accounting (Aircraft A, `RX_BEACON_04_CH51`, `T0 = 6.388 ms`, on-air frame `t_air = 36 B * 8 / 250 kbps = 1.152 ms`):**

| Quantity | Formula | Value (A/B) | Value (RX3) | Meaning |
|---|---|---|---|---|
| **Burst timestamp span** | `b - a` (`11 * T0` for 12 beacons) | `70.27-70.89 ms` | `71.15 ms` | Start of 1st beacon to start of last beacon |
| **Interarrival gap** | `start(next) - b` | `38.77-38.82 ms` | `39.01 ms` | Start of last beacon to start of next burst (`~ 6.07 * T0` = 1 own slot + `~5.07` skipped slots) |
| **Exact superframe sum** | `(b - a) + gap` | **`109.66 ms`** | **`110.15 ms`** | **Matches measured Rayleigh period with 0.0 ms discrepancy** |
| **True RF on-air burst span** | `(b - a) + t_air` | `71.42-72.04 ms` | `72.30 ms` | Start of 1st beacon to RF end of last beacon |
| **True RF end-to-start silence** | `gap - t_air` | **`37.62-37.67 ms`** | **`37.86 ms`** | True RF carrier silence between consecutive bursts |
| **Effective radio RX listen window** | `gap - t_air - t_turnaround` | **`~36.6-37.3 ms`** | **`~36.9-37.6 ms`** | Subtracts TX->RX & RX->TX PA ramp, PLL retune (CH51<->CH50), and LNA settle (`~0.3-1.0 ms` total) |

**Implementation takeaway for Codex:** A `~36.6-37.3 ms` RX listen window covers **`~6.8x`** the `5.34 ms` TX bind slot (or `~3.4x` the `10.68 ms` alternating unpaired/paired cycle), guaranteeing multiple TX bind packets arrive inside every RX listen window without tight phase synchronization.

---

## 4. Historical Protocol, FCC & Radio-Chip Verdict

We searched FCC OET filings (`fccid.io`, `fcc.report`), MultiProtocol (`pascallanger/DIY-Multiprotocol-TX-Module`, all 107 protocols / all 29 at 250 kbps), DeviationTX, OpenRC, RCGroups, and 2.4 GHz transceiver datasheets (`CC2500`, `XN297`, `nRF24L01`, `LT8900/LT8920`, `BK2425`) comparing **actual packet framing and encoding**, not model names:

- **Manufacturer & FCC:** `KFPLAN` (`KF800`, `KF801`, `KF804` 2CH gyro mini foam/MPP planes) is sold by **Shantou Kaishengfeng Toys Co., Ltd.** (`ksftoys.com`, FCC Grantee **`2AROI`**, FRN `0027975804`). Across all 9 `2AROI` FCC filings (`2AROI-2066` drones, `2AROI-KF13..90` cars, `2AROIZ61` telecontrolled aircraft via Change-in-ID from `2ARPMZ60` on `2407-2475 MHz`), **no dedicated FCC filing covers `KF800/801/804`** and `2AROIZ61`'s band does not reach `2481 MHz` (CH81).
- **Direct Framing Comparison (All Negative):**
  - `KF606` (`KF606_ccnrf.ino`): XN297 scrambling, sync `E7E7E7E7E7`, 4-byte payload, bind CH7, 3.0 ms, 2 hop channels — **unrelated**.
  - `FX816/FX620/FX9630/FX8820` (`FX_nrf24l01.ino`): XN297, 6-8 byte payload, no FEC/PN9 — **unrelated**.
  - `V761` (`V761_nrf24l01.ino`): XN297, 8-byte payload, bind CH40, 7.06 ms — **unrelated**.
  - `XK/XK2` (`XK_ccnrf.ino`, `XK2_ccnrf.ino`): XN297, 9/16-byte payload, no FEC — **unrelated**.
  - `E016Hv2` (`E016HV2_cc2500.ino`): CC2500 250 kbps, 11-byte payload, bind CH5, 10 ms, **no FEC** — **unrelated**.
  - `LT8900/LT8920`: Hardware FEC is 13-bit/23-bit block code (FEC13/FEC23), **not** TI DN504 `K=3 (7,5)` convolutional FEC + `4x4` interleaver + PN9.
- **VERDICT:** **GENUINELY PREVIOUSLY UNDOCUMENTED PROTOCOL.** No open-source RC project documents a 250 kbps link combining `AA E6 E7 E7 E7 E7`, TI DN504 `K=3 (7,5)` FEC + `4x4` interleaving + bit-reversed CC2500 PN9 (`0x1FF`), outer `CRC-16/CCITT` + inner `CRC-16/MODBUS`, split CH50/CH51 bind, and `OP_ID = (TX_ID + RX_ID) mod 256`. The coding pipeline matches **TI CC2500 / DN504 hardware FEC+whitening** (with bit-reversed whitening bytes) and can also be carried as a raw 30-byte software-coded payload on an nRF24L01-class radio with hardware CRC/auto-ack disabled.

---

## 5. Uncertainties Ranked by Implementation Impact for Codex

### Implementation-Blocking / High-Impact (Resolve Before Finalizing Production TX Logic)
1. **`TX2` Operational Channel & `OP_ID` (`E7_PAIR_TX2_RX2`):** Does `TX2` (`[51,54,76,80]`) operate on `CH51` (colliding with RX bind), `CH52` (universal), or `CH54` (`ch1` fallback)? Also confirms `OP_ID = BB 69 16` (3rd independent pairing).
2. **`pt[9:12]` Tail Bytes (`C1_TRIM_AND_BUTTON_TAIL_MAP`):** `00 20 60` (neutral), `00 1F 60` (`pt[10] = 0x20 - 1`, likely trim), `00 20 A0` (`pt[11] = 0xA0`, likely mode/rate/gyro switch). Single-button logged capture maps exact bits.
3. **Bind Confirmation & Pair Retention (`E6_TX2_RESTART`):** Does a solo TX boot with `ED ED ED` or retained `RX_ID`, and is `TX_ID` persistent across power cycles?

### Non-Blocking / Verification-Only
4. **`5.42-5.45 ms` `TX3` Operational Timing (`C2_TX3_TIMING_40B_RECHECK`):** Confirm whether `5.003 ms` is universal when `TX3` is captured cleanly with `rxraw 40` and `e7e7e7e7`/`cfcfcfcf` sync.
5. **Link-Loss Failsafe Timeout (`C3_TX_POWEROFF_FAILSAFE_RX_PASSIVE`):** Observe aircraft CH51 beacon re-emergence after TX power-off.
6. **AFH / Multi-Channel Fallback:** Only matters under heavy `ch0` interference; interference-free link runs 100% on `ch0`.
7. **Held-Out 4th Aircraft (`E10_HELDOUT_TX4_RX4`):** Strictly sealed final blind validation.

---

## 6. Verified Reference Vectors & Provenance

Preserved canonical vector file: `validation/implementation_test_vectors.json` (SHA-256 `f97d0a22898fd263e0406dec98b9622583c9dafd51d36997857af524fce52d1d`).

| Vector | Family | Plaintext (15 B) | 30-Byte Coded Block (after `E6 E7 E7 E7 E7`) | Provenance |
|---|---|---|---|---|
| `TX1_BIND_UNPAIRED` | TX Bind (CH50) | `205E22E45634374D51EDEDED4B1169` | `99C7EA1445172D9CE0231D8949FD8116CA8DFD9DFF36147704FF9DB3B891` | `AUTO_SCAN_01`, `implementation_test_vectors.json` |
| `TX1_BIND_PAIRED_A` | TX Bind (CH50) | `207222E45634374D5163E1E7AE21F6` | `99C7EA3455172D9CE0231D8949FD811653528A8B397A906F1CE0A69BB8DF` | `AUTO_SCAN_01`, `implementation_test_vectors.json` |
| `TX2_BIND_PAIRED_A` | TX Bind (CH50) | `205F43446B33364C5063E1E7E57296` | `99C7EBF804F52C6A11B33D8B49FF813453528A8B397A90740D676DA8B899` | `tx2_rx2_beacon_verification.json` |
| `TX3_BIND_UNPAIRED` | TX Bind (CH50) | `205E1AFD2834374D51EDEDED4B2594` | `99C7EAF03DF7AD4C82B61D8949FD8116CA8DFD9DFF36147704FF9DAF8171` | `tx3_opid_and_frozen_rx3_prediction.json` |
| `RX1_A_BEACON` | RX Beacon (CH51) | `20CADE63E1E7D30000000000003EA0` | `99C71631C0640E5C45238A352EA5A4D08B6478B7392E8BF1E69A3C92D170` | `rx_id_isolation_verification.json` |
| `RX2_B_BEACON` | RX Beacon (CH51) | `20CADE7825ABF00000000000007C25` | `99C71639F385989B75A37939F97A73B8778C78B7392E8BF1E69A3C6E29AD` | `rx_id_isolation_verification.json` |
| `RX3_C_BEACON` | RX Beacon (CH51) | `20CADEFDB451AA0000000000009826` | `99C71625A188AD4C4D432B27069162502ABEB41BB6B05DF1E69A3C839A4F` | `e2_rx3_solo_blind_verification.json` (blind PASS) |
| `TX1_OP_NEUTRAL` | TX Op (CH52) | `20F685C53D04808080002060702B2B` | (see `implementation_test_vectors.json`) | `AUTO_SCAN_01`, `implementation_test_vectors.json` |
| `TX1_OP_TAIL_20A0` | TX Op (CH52) | `206685C53D038080800020A006CF8D` | (225 frames, `AUTO_SCAN_01` #46-#47) | Claude `e442fa7` `observed_frames.json` |
| `TX1_OP_TAIL_1F60` | TX Op (CH52) | `20C785C53D1D808080001F60E9585D` | (98 frames, `AUTO_SCAN_01` #46) | Claude `e442fa7` `observed_frames.json` |
| `TX3_OP_REST` | TX Op (CH52) | `20F617B179048080800020607050C7` | `99C773101EF54E1BE20DDB27C26926D0E63EB41BD0F07B7DE07083EF7052` | `tx3_opid_and_frozen_rx3_prediction.json` |

---

## 7. Ranked Minimal Next Captures

Full machine-readable ranking: `multi_device_discovery/CODEX_EXPERIMENT_PRIORITY_RANKING.csv`.
Automated operator capture script (receive-only, propellers removed): `multi_device_discovery/scripts/Run-CodexImplementationCaptures.ps1`.

1. **`E7_PAIR_TX2_RX2`** (2.5 min, EIG `0.7791 bits`, **IMPLEMENTATION_BLOCKING**) — Resolves `TX2` CH51 bind/op collision AND verifies prospective `OP_ID = BB 69 16` (3rd pairing).
2. **`E6_TX2_RESTART`** (1.0 min, EIG `1.2259 bits` / `1.2259 bits/min`, **IMPLEMENTATION_BLOCKING**) — Resolves `TX_ID` restart persistence and solo-TX boot state (`ED ED ED` vs retained `RX_ID`).
3. **`C1_TRIM_AND_BUTTON_TAIL_MAP`** (2.0 min, **IMPLEMENTATION_BLOCKING** for aux/trim) — Single logged press per trim/mode button on `TX1` (CH52) to map `pt[9:12]` (`00 20 60` / `00 1F 60` / `00 20 A0`).
4. **`C2_TX3_TIMING_40B_RECHECK`** (1.0 min, **HIGH_IMPLEMENTATION_VALUE**) — Clean `rxraw 40` `TX3` operational capture on CH52 to confirm `5.003 ms` vs `5.42 ms` artifact.
5. **`C3_TX_POWEROFF_FAILSAFE_RX_PASSIVE`** (1.5 min, **HIGH_IMPLEMENTATION_VALUE**) — Switch off TX mid-session while monitoring CH51 to measure aircraft link-loss timeout.
6. **`E9_CROSSPAIR_TX2_RX3`** (3.5 min, EIG `0.7324 bits`, **VERIFICATION**) — Cross-pairing test predicting `OP_ID = 40 F8 BC`.
7. **`E10_HELDOUT_TX4_RX4`** (4.0 min, EIG `0.4540 bits`, **HELD_OUT_SEALED**) — Final blind verification after freezing `predictions_tx4_rx4.json`.
