# Timing and Sequence Rules Analysis

*Supporting data:* `data/family_packets_and_timing.json`, `research/F35_TIMING_CALIBRATION_20261217/REPORT.md`, `research/F35_V11_V13_CONFIRMATION_RUN_20261217/FINAL_INTERPRETATION.md`, branch `research/f35-stock-timing-completeness-20261217` (`f35ce5b6`).

## 1. Cross-Family Raw OTA Timing Reconstruction `[MEASURED]`

| Variant / Capture | Pkts / Dwell | Intra-Dwell (µs) | Inter-Dwell Gap (µs) | Full 4-Ch Tour (ms) | Mean Ch Slot (ms) | Bind Period (ms) | Sequence Rule |
|---|---:|---:|---:|---:|---:|---:|---|
| **SG F22 (`1F 61`)** | 3 | `1,548` | `44,775` | `47.87` | `11.97` | ~11.95 | `+4`/tour, `02..7A` (+ opt `0x80`), const in dwell |
| **SG F22 (`2A DE`)** | 1–3 | `1,549` | `36,275` | `36.28` | `9.07` | ~9.1–10.2 | `+4`/tour, const in dwell |
| **KF700 J20 (`00 0B`)** | 3 | `1,547` | `45,113` | `48.21` | `12.05` | ~12.05 | `+4`/tour, `02..7A`, const in dwell |
| **FMS T28 (`0D B6`, D5)** | 2–3 | `1,552` | `46,979` | `48.53` | `12.13` | ~12.13 | `+4`/tour, `82..FA` (bit 7 set) |
| **SGF22-CX10 (`4C D7`)** | 3 | **`4,160`** | `42,825` | **`51.14`** | **`12.79`** | uncaptured | **`+1`/packet inside dwell** (`D0,D1..`), non-Enhanced |
| **SAYZON F35 TX1 (quiet)** | 2 | `3,968.0` | `27,855.0` (t7) | `31.823` | `7.956` | `15.911` (half-tour) | 120-pkt (15-tour) `((slot>>1)&3C)|(slot&1)|0x80` |
| **SAYZON F35 TX1 (ACK)** | 2 | `3,979.0` (+11 µs) | `27,843.0` (t7) | `31.822` | `7.956` | `15.910` | Same; Enhanced 2-bit PID wraps continuously `A1->flight` |
| **SAYZON F35 TX2 (quiet)** | 2 | `3,969.0` | `27,865.0` (t7) | `31.834` | `7.959` | ~`15.91` | Identical to TX1 |

### Do These Derive from One Common Timer Constant? `[DERIVED / REFUTED]`
- **No single fixed timer constant unifies all four clusters** (`1,548 µs`, `3,968 µs`, `4,160 µs`, and tour periods `31.82 ms`, `36.28 ms`, `47.87–48.53 ms`, `51.14 ms`).
- Within Gen-1 core (`1F 61`, `00 0B`, `0D B6`), `1,547–1,552 µs` (±0.16%) and `47.87–48.53 ms` (±0.7%) are consistent with a **single Gen-1 firmware timer configuration** subject to ±0.5–1% internal RC oscillator spread `[INFERRED]`.
- Notice **SG F22 `2A DE` (`36.28 ms` tour)** and **SGF22-CX10 (`4,160 µs` intra-dwell, `51.14 ms` tour)** prove that even within Gen-1, slot and intra-dwell timers were reconfigured per hardware/product revision `[MEASURED]`.
- **SAYZON F35** is a distinct Gen-2 scheduler: `15.91 ms` bind = exact `1/2` of the `31.82 ms` 8-slot flight tour (`~3,978 µs` mean slot).

---

## 2. Strict Separation of OTA vs. MCU-Side vs. Derived vs. Simulated Timing (F35)

Incorporating `F35_TIMING_CALIBRATION_20261217`, `f35ce5b6`, and `F35_V11_V13_CONFIRMATION_RUN_20261217`:
- **MCU-side `[MEASURED]`:** In MultiProtocol (`f35cal4 r6`, STM32F103 + nRF24L01), `TX_DS` completion occurs at `W ≈ 501 µs` (2nd pkt of dwell) vs. `W ≈ 509 µs` (1st pkt of dwell) — an **8 µs split** caused by the `XN297_RFChannel()` SPI write on `pkt1`. Constants `W520, P95, D600, R700` achieve 0/134,000 misses.
- **OTA spacing `[DERIVED]`:** Assuming constant TX PLL ramp, MultiProtocol V11/V13's derived OTA spacing is `3,962 / 3,978 µs` (`31,760 µs` tour), vs. stock TX1/TX2 `[MEASURED]` OTA `3,968–3,969 / 3,988–3,990 µs` (`31,823–31,834 µs` tour). Whether the `+63..74 µs/tour` (`+1,984..2,330 ppm`) difference is oscillator tolerance, intentional reload, or stock MCU overhead remains `UNRESOLVED`.
- **F35 Receiver Synchronization `[MEASURED + MODEL-DERIVED]`:**
  - Pre-registered Dec 17 confirmation run (`FINAL_INTERPRETATION.md` R3–R4) selected the **40–42 ms timeout + sequential scan step model** (`log-LR >= 70.8` vs. all 3 alternatives, rejecting the `31.76 ms` free-running tour clock), with 95% profile plateau `T0 ≈ 36–46 ms`, `D ≈ 37.5–46.5 ms`, jointly constrained along `T0 + D ≈ 78–84 ms`.
  - Earlier invalid frozen-blackout trials are permanently excluded.
- **Factory Fidelity vs. RF Recovery Performance `[MEASURED vs. SIMULATED]`:**
  - **Full blackouts (8–164 ms, sel 2, `n = 48`):** `[MEASURED]` 0 failed recoveries; `V13 − V11 = −1.2 ms` (`p = 0.875`, 95% CI `−11.7 to +9.3 ms`; equivalence within `±7.94 ms` NOT established — INCONCLUSIVE).
  - **Single-channel / anchor-only loss:** `[SIMULATED]` only (not producible in HOPDIAG 3.4.1). Over the R4 plateau, the model predicts V13 is `+15.9 ms` slower for `T0 >= 40 ms` but `−7.3 ms` **faster** for `T0 <= 39.5 ms` (sign undetermined; exploratory retain-one fit leans toward `T0 >= 40 ms`).
  - **Telemetry vs. control acceptance limit:** Missing telemetry is NOT proof of a missing control packet (asymmetric return loss can inflate TX-observed outage while RX still resets its timeout on accepted control frames `[SIMULATED]`).
