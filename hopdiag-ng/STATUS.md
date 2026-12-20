# HOPDIAG-NG status (2026-12-19)

## Current: HOPDIAG-NG 0.4.0-candidate (integrated RX + TX + corpus)

**The current state is in `docs/beta/BETA_STATUS.md` Part A.** Everything below this section is history and may be
superseded (for example the 0.2.0 build size of 25,016 bytes: the packaged image is 25,048 bytes, a 25,024-byte body
plus a fallback footer; see `docs/hardware/IRX4_VALIDATION_SEQUENCE.md` §5).

- Receive-only collection application; protocol assessment, review and offline simulation through Codex's
  `hdng-tx-service/1`; missing-evidence follow-up and reassessment.
- **Hardware-verified: nothing in the 0.3/0.4 line.** No port opened, nothing flashed or transmitted.
- Audit items fixed in this line (Grok `8ddbc95`): P0-1 corpus-gap evidence (`ecc2d40`), P0-2 handle leak (`39f38ea`),
  P1-2 outcome projection and P1-3 single capability source (`a45ef7d`).

# History (superseded where the current section differs)

## IRX4-only beta candidate (2026-12-19 morning): HOPDIAG-NG Collections 0.2.0-candidate [superseded]

Receive-only, offline, collection-based application with the IRX4 Plus as the only capture instrument. See
`docs/beta/BETA_STATUS.md` (criteria, evidence, known issues), `docs/beta/USER_GUIDE.md`,
`docs/beta/CAPABILITIES_AND_LIMITS.md` and `docs/beta/HARDWARE_VALIDATION_CHECKLIST.md`.

- **Simulation-verified:** application workflow, collections, IRX4 firmware core against chip models, engine on
  simulated transmitters.
- **Historical-capture-verified:** the 18 Dec corpus replays inside a collection with the known findings.
- **Build-verified:** `firmware/irx4_rx` (25,016 bytes, reproducible).
- **Hardware-verified:** nothing on the IRX4 path. No firmware was flashed; nothing was transmitted.

## Earlier status (2026-12-18)

Nothing has been flashed or transmitted by this work.

## Passive discovery engine (added 2026-12-18 afternoon)

See docs/PASSIVE_DISCOVERY.md. Receive-only. The engine chooses its own acquisitions, and an operator GUI is included.

- **Acceptance corpus replay** (results/passive_20261218): 12 of 14 manual findings reproduced, 2 partial.
- **CH51**: reached at channel step 3 in the blind replay.
- **Grok 4eb1dee channel-confidence corpus**: 39 of 41 agree, 2 unresolved, 0 contradicted. Every period is derived.
- **Held-out synthetic scenarios**: 0.96 to 1.00 accuracy.
- **Unseen simulated transmitters** on the live code path: 2 of 2 pass.
- **Not yet done**: a previously unseen REAL transmitter (needs the operator's receive-only hardware run).

## Experimental transmitter for the owner's two-motor aircraft

- **Protocol specification**: PRESERVED in profiles/experimental/two_motor_toy_aircraft.json.
- **Host encoder**: VERIFIED against all 8 reference vectors (host/encoding).
- **Embedded transmitter implementation**: OUTSTANDING. Development stopped at a platform restriction; no backend code
  was written.
- **Receiver acceptance**: OUTSTANDING. No frame produced by HOPDIAG-NG has been transmitted.
- **Operational-ID derivation** (bytewise sum): CONFIRMED on two independent pairings (85C53D, 17B179; RX3 FDB451 predicted
  before capture).
- **Engineering handoff package**: handoff/two_motor_toy_aircraft_20261218/HANDOFF.md (specification, vectors,
  reference codec and 20 tests, timing, provenance; confirmed / inferred / unresolved). Contains no transmitter firmware.

The only hardware evidence is two passive captures of the stock F35 transmitter, made by the operator on a ZBDongle-P
running Raphael's unmodified bench firmware, with the RF configuration supplied.

## Implemented

- Protocol-independent engine `firmware/hdng.c`: bounded VM, generic radio ops, capability-described backends, motor
  gate.
- XN297 backend (`hd_rf_xn297_mpm.h`).
- Profile compiler and schema. Profiles: F35 V13, SGF22 F22, SGF22 J20.
- Planner interface (`schema/experiment-interface-1.schema.json`, `host/planner_interface.py`).
- mpm-v2 bench adapter, capture logger with markers (`mpm_bench_capture.py`) and capture analysis.
- Blind XN297 recovery: C plus a pure-Python fallback.
- Grok engine vendored unmodified. 15-stage pipeline. AUTO DISCOVER (`hdng_auto.py`) with signature DB, text / JSON /
  CSV / zip exports.
- Dashboard / guided-capture page (`gui/`).

## Simulated (passes)

- Engine vs production driver:
  - 276/276 identical event streams;
  - 7/7 negative controls detected;
  - motor gate held;
  - 300k-mutation profile fuzz clean.
- One engine binary runs three profiles loaded at run time (no rebuild).
- Target (Cortex-M3, -Os):

  | Item | Size |
  |---|---|
  | engine code | 4844 B |
  | profile index RAM | 436 B |
  | context RAM | 576 B |
  | profile F35 | 791 B |
  | profile F22 | 669 B |
  | stack, F35 | 208 B |
  | stack, F22 | 140 B |

  Worst callback is 23–78 µs at 72 MHz (estimated from instruction counts). Delay sequences match the driver.
- Blind AUTO discovery of the F35 on the emulated bench (1 and 2 dongles, flight and bind). See `docs/AUTO_DISCOVER.md`.
- Operator CLI end to end with all exports.

## Hardware-verified

- The ZBDongle-P with the bench firmware receives a real stock enhanced-XN297 F35 transmitter with the RF configuration
  supplied (bind ch 28, flight ch 27, replies at 489 µs).
- Offline analysis of the flight capture recognises aileron 0x01–0xFF, independent of the three mode states, without
  F35-specific code.

## Proposed / not yet done

- Engine on the IRX4.
- Blind AUTO on the real transmitter (campaign stages A–G in `docs/PASSIVE_VALIDATION_CAMPAIGN.md`).
- Bind→flight transition capture.
- Non-XN297 host decoders.
- Clock map for multi-dongle order.
- Active experiments (need authorisation, a TX-capable instrument and the interlocks).

## Pending from the operator

- Bind capture raw file.
- SHA-256 of the flashed sniffer image.
- Checkpoint 5 (RX 50 rebind on production V13).
