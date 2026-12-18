# Bench verification preparation (stage 4): experimental profile, Sonoff over-the-air check

**Status: preparation only.** Nothing has been built for a radio, flashed or transmitted. Every step below that
transmits needs a separate, explicit authorization from the owner.

Interlocks (unchanged from HOPDIAG):

- motors/propellers physically disconnected;
- throttle forced to rest unless an INIT window is open (enforced in `host/encoding/profile.py` and in the HOPDIAG
  engine);
- no automatic flashing;
- production MultiProtocol, V11, V13, PR #1231 and HOPDIAG 3.4.1 untouched.

## What exists

| Item | File | Verified by |
|---|---|---|
| Generic encoding primitives | `host/encoding/primitives.py` | `test_encoding_vectors.py`: 8 vectors byte-for-byte at every stage, plus an independent encoder |
| Profile (data) for the owner's two-motor aircraft | `profiles/experimental/two_motor_toy_aircraft.json` | `test_tx_profile.py`: 7 transmitter-side vectors from profile data, interlock, independent timing parameters |
| Receive-only OTA checker | `host/encoding/verify_ota.py` | `test_verify_ota.py`: 1615 real stock-TX frames recognised; synthetic schedule checked |
| Channel-confidence scoring | `host/blindrf/channel_confidence.py` | `test_channel_confidence.py` |

## Not yet built (next deliverable, needs your go-ahead)

A transmitter backend that sends the profile's frames. The radio facts for whoever builds it are in the profile:

- nRF24L01 at 250 kbit/s;
- 5-byte address `E6E7E7E7E7` (its MSB gives preamble `AA`);
- hardware CRC off;
- 30-byte static payload, which is the coded block.

The intended home is the HOPDIAG-NG engine's NRF24 backend, not a dedicated firmware.

## Measured vs configured (keep both visible)

| Parameter | Profile (configured) | This analysis (dongle clock) | Note |
|---|---|---|---|
| Operational slot period | 5003 µs (Grok b3fd560) | 5000.3 ± 1.3 µs (CH52 dwell, 1615 frames) | 2.7 µs ≈ 540 ppm apart. Real clock offset between the TX and the dongle, or estimator difference: unresolved. The baseline stays 5003 µs as instructed |
| Duplicate spacing | 1312 µs | not observable with 40-byte captures | Needs captures ≤ 32 bytes after `sync e7e7e7e7` (derived by `min_capture_bytes`) |
| ~5450 µs intervals | not modelled | off-grid intervals counted, not explained | Unresolved |
| Operational channel | 52 (fixed_channel) | 52 strongest. 55/63/77 UNRESOLVED, 81 not observed | Sequential dwells cannot separate weaker hop channels from leakage |
| Channel selection / fallback | not modelled | — | Unresolved |

## Procedure

Each stage needs your go. Each one runs `verify_ota.py` on a new capture folder, and earlier files are never
overwritten.

| # | Purpose | Setup | Pass |
|---|---|---|---|
| V0 | Checker calibration on the STOCK transmitter (receive-only, can run now) | Stock TX bound to the aircraft (props off), dongle on `ch 52`, `sync e7e7e7e7`, `rxraw 32 75`, then `rxraw 40 75` | Frames match the profile's operational frames. Period within 60 µs. Duplicates observable with 32-byte captures: measures the dongle's real re-arm time, which is currently ASSUMED to be 200 µs |
| V1 | Experimental TX, **aircraft receiver OFF**, bind frames | Authorized transmission from the bench backend, low power, 0.3–1 m; dongle on the profile's bind channel | Every decoded frame equals `bind_unpaired`. Cadence as configured. No unexpected frames |
| V2 | Experimental TX, receiver OFF, operational frames at REST | Throttle interlock active (no INIT window) | Every frame equals the rest frame. Period and duplicates as configured. Channel(s) as configured |
| V3 | Steering only, receiver OFF | Steering left / centre / right, throttle still forced to rest | Only the steering byte changes. Frames match the profile frames for those states |
| V4 | Bind with the aircraft receiver ON, props off | Only after V1–V3 pass | The receiver's bind-ACK (expected-RX frame in the profile) is observed. No control commands yet |

Stop rules:

- any unexpected valid frame;
- a period or spacing outside tolerance;
- any frame while the interlock should hold the throttle at rest showing a non-rest throttle;
- any reaction of the aircraft before V4.

Throttle above rest needs its own later authorization (INIT window, props off).
