# Passive validation campaign (Sonoff ZBDongle-P, mpm-v2 bench firmware, unmodified)

Rules for every stage:

- receive-only (the adapter refuses every transmitting command);
- no flashing;
- aircraft motors physically disconnected;
- the throttle at minimum on the stock transmitter;
- each run writes new files and never overwrites.

Stages already completed with the stock transmitter are **not repeated**.

## Already done (2026-12-18, supplied configuration)

| Item | Result | Fixture |
|---|---|---|
| Dongle identity | CC2652P, chip id 3202f000, sniffer image flashed and verified (factory image not preserved) | `instruments/manifests/zbdongle-p-01.json` |
| Bind beacon, ch 28, `C7953CBBA5`, RX len 8 | 1002 packets, 997 CRC-valid, all `A0 09 0B 81 00 08 00 B1`, median 15915 µs | `tests/fixtures/sonoff_f35_stock_bind_ch28_20261218` (**raw file still to be added**) |
| Flight, ch 27, `550800B1FD`, RX len 9 | 4682 control, 2245 one-byte telemetry, 1911 empty acks. Aileron 0x01–0xFF in all three modes | `tests/fixtures/sonoff_f35_stock_flight_ch27_20261218` |

## Stages to run (each needs your go)

| # | Purpose | Operator steps | Command | Pass criterion |
|---|---|---|---|---|
| A | Blind AUTO on flight traffic (no address, channel or length supplied) | Aircraft bound and powered, TX on; follow the prompts (TX off, then on) | `python host/hdng_auto.py --mpmv2 <mpmv2> --port COM7 --out <folder>` | Report recovers the hop channels, the address and the framing from the bits. Compare afterwards (not before) with the known 12/27/42/57 and `550800B1FD` |
| B | Blind AUTO on bind beacons | Aircraft OFF, TX on (binding) | same command, new run | Bind channel and address recovered; beacon period ≈15.9 ms |
| C | Bind → flight transition in one session | TX on binding; dongle on the bind channel found in B; power the aircraft at marker | `mpm_bench_capture.py` with `rxraw` on the bind channel, `!aircraft on` marker | The bind exchange (A1/acks) is seen, then the beacons stop. Raw lines preserved |
| D | Hop order on hardware | As A | Part of A (single dongle, slot phase) | Order reported INFERRED and consistent with 12→57→42→27 (cyclically) |
| E | Remaining controls | Bound, TX on; follow the guided steps (elevator, throttle with motors off, rudder, trims, rates, buttons) with markers | `mpm_bench_capture.py` on ch 27 with the flight address, one `!` marker per step | Each control's byte and range identified; the dashboard shows ✅ per step |
| F | Startup / retained binding | Marker per event: TX off/on with RX off; aircraft power cycle; TX power cycle | `mpm_bench_capture.py` on the bind channel | Whether the identity is retained and how long until flight |
| G | Second dongle (optional) | Only if a second dongle is available | `--port COM7 --port COM8` | Membership faster; order UNRESOLVED unless a clock map is fitted (expected) |

Send back each run's folder, or its `capture_package.zip`, and it becomes a regression fixture after privacy
sanitising.
