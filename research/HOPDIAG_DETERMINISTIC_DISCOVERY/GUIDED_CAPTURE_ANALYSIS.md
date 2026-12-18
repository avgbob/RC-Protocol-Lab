# Guided Capture Analysis Specification

**Module:** `hopdiag_discovery/guided_capture.py`  
**Goal:** Deterministically map transmitter control bytes, flags, trims, and switches from operator-instructed bench capture segments while flagging capture anomalies and strictly separating TX output changes from confirmed RX acceptance.

---

## 1. Supported Operator Instructions (All 11)

1. `center_all_sticks` (mandatory baseline)
2. `move_aileron_lr`
3. `move_elevator_ud`
4. `move_rudder_lr`
5. `move_throttle_positions`
6. `trim_step`
7. `change_flight_mode`
8. `change_rates`
9. `button_press_hold_release`
10. `power_cycle_tx_or_rx`
11. `begin_binding`

---

## 2. Deterministic Anomaly & Field Detectors (All 10)

| # | Detector | Deterministic Criterion |
|---|---|---|
| 1 | **Valid movement** | Stable endpoint plateaus (`>= 3` frames within `±2` counts at both min and max), OR CUSUM/Pettitt change-point detected, OR discrete multi-state toggle for mode/rate/button/trim instructions. |
| 2 | **Stable endpoints** | Contiguous runs of `>= 3` frames at both `min` and `max` of primary byte(s). |
| 3 | **Extraneous movement** | Any non-counter, non-checksum byte changing with excursion `< 35%` of the primary moving byte's excursion (e.g., cross-axis gimbal bump on rudder while sweeping aileron). |
| 4 | **Multiple simultaneously changing fields** | `len(primary_bytes) > 1` (e.g., 16-bit split channel, dual-rate coupled byte, or unintended two-axis motion). |
| 5 | **Derived checksums** | Automatically detected via `recover_modular_checksum()` on baseline + segment payloads and excluded from control-byte attribution. |
| 6 | **Counters unrelated to operator movement** | Automatically detected via `recover_sequence_counters()` on baseline + segment payloads and excluded from control-byte attribution. |
| 7 | **Conditional fields** | Detected via `detect_conditional_fields()`: bytes with zero variance in one discrete mode/flag state and non-zero variance in another. |
| 8 | **Insufficient capture quality** | Triggered if valid CRC-OK TX packets `< min_packets` (default 12), CRC pass rate `< 85%`, or inter-packet timing `IQR / median > 0.35`. |
| 9 | **Inconsistent results requiring repetition** | Multiple repeated segments for the same instruction yield different `primary_bytes` tuples -> verdict `REPEAT_REQUIRED`. |
| 10 | **TX output vs confirmed RX acceptance** | See Section 3 below. |

---

## 3. Mandatory Separation: TX Output vs. Confirmed RX Acceptance

A change in transmitter RF payload bytes proves **only** that the transmitter encodes the stick/switch input in those bytes. It does **not** prove that the receiver accepts or acts on those bytes (for example, F35 requires throttle initialization before control surfaces activate, even though telemetry replies are already present).

Accordingly, `analyze_guided_capture()` enforces two distinct verdicts:
- `TX_FIELD_MAPPED_RX_UNCONFIRMED`: Valid, clean, repeatable TX byte mapping observed, but `rx_servo_or_output_confirmed == False`.
- `CONFIRMED_TX_AND_RX`: Only emitted when `rx_servo_or_output_confirmed == True` (backed by direct motor-disconnected servo/PWM/SBUS observation).
