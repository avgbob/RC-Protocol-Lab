# HOPDIAG-NG architecture (Phase 1, amended 2026-12-18 for mpm-v2 / Sonoff)

HOPDIAG-NG is a deterministic, multi-instrument RC protocol investigation platform. It contains no AI at runtime.
HOPDIAG 3.4.1 (`hopdiag/3.4.1/`) and all prior evidence are preserved unchanged. HOPDIAG-NG lives beside them in
`hopdiag-ng/`.

## 1. Layers

```
 ┌───────────────────────────── host (Python, deterministic) ─────────────────────────────┐
 │ GUI (wizards: discovery, binding capture, control mapping)      evidence store / reports │
 │ planner interface  ◄── external planner (Grok's math, host-side, replaceable)           │
 │ experiment runner: plan → instrument commands → merged, time-mapped event log            │
 │ instrument layer: capability registry, selection, transmit guard, clock maps            │
 │   adapters: hopdiag341 | hdng (future) | mpmv2-bench | mpmv2-mpmport (later) | esp-sdr  │
 │             | import: SPI / logic analyzer / sniffer recording                           │
 │ profile toolchain: JSON + schema → compiler → binary profile (HDNP, CRC-32)             │
 └───────────────┬───────────────────────────────┬────────────────────────────┬───────────┘
          USB serial (IRX4)             USB serial (CP2102N / CH343)       files
 ┌───────────────▼──────────────┐ ┌──────────────▼─────────────────┐
 │ IRX4 Plus: HOPDIAG 3.4.1     │ │ ZBDongle-P / LaunchPad / MPM v2 │
 │  (later HOPDIAG-NG engine)   │ │  Raphael's bench, unmodified    │
 │  MPM XN297_EMU → nRF24L01    │ │  frame.c + radio.h (CC26xx)     │
 └──────────────────────────────┘ └────────────────────────────────┘
```

## 2. Firmware (HOPDIAG-NG engine; `firmware/`)

Module boundaries:

| Module | Content | Real-time path? |
|---|---|---|
| `hdng.h/.c` engine | Bounded program interpreter, scheduler state machine, safety gate, experiment masks and gaps, instrumentation ring | yes, bounded |
| RF backend (`hd_rf_t`) | Function table bound to the **MPM `XN297_*` API** (IRX4: `XN297_EMU` over nRF24L01; CC26xx: mpm-v2 `src/mpm/multi/xn297.c`). Capability flags declared by the platform | yes |
| host link (future) | Line protocol, versioned, compatible with 3.4.1 verbs | no (service loop only, radio idle) |
| profile store | Decode and validate binary profiles; two profiles linked into the image for the vertical slice | no |

Rules (unchanged from Phase 1 brief):

- No USB, GUI or math in the RF path.
- Programs are forward-only (no loops), with at most 96 instructions each.
- Delays are limited to 20 µs…30 ms (timer-wrap rule E03).
- The throttle and every profile-marked motor control are forced to the safe value unless an INIT window is open.
  The window needs a motors-disconnected confirmation, throttle at minimum, a 51/255 cap and 15 s.
- `HDNG_TRANSPARENT_TEST` exists for host regression only, and a firmware build fails on it (`#error`).

**Correction (09:40 approval): the engine is protocol-independent.** It never calls chip functions. Every radio
action is a generic op (`RFSETUP`, `ADDRTX`, `ADDRRX`, `RFCH`, `MODE`, `ISRX`, `RXREAD`, …) that goes through `hd_rf_t`, a
capability-described backend: a family id (SIM_RAW, XN297, NRF24, CC2500, A7105, CYRF6936) plus capability bits
(TX, RX, TX_COMPLETE, RESEND, VARIANT1, WAKE, RSSI, ACK_PAYLOAD). A profile declares the family and capabilities it
needs, and decoding refuses a profile the backend cannot serve (`HD_E_FAMILY`, `HD_E_CAPS`).

- `firmware/hd_rf_xn297_mpm.h` is the first backend. It maps the generic ops onto the MULTI-Module `XN297_*` calls, so
  the bit-level behaviour on the IRX4 is the production driver's.
- Other chips get their own backend header. Nothing in `hdng.c` changes.
- Raphael's bench firmware is not an engine backend. It is a **host instrument** reached through
  `host/instruments/mpmv2_bench_adapter.py`, and the engine never depends on it.

Sharing `XN297_*` between the production driver and this backend is a convenience for the first backend. It is not
the abstraction.

## 3. Instrument layer (host; `host/instruments/`)

Every source of evidence is an **instrument** with:

- `id`, `kind`, `transport` (serial port, file);
- **capabilities**: a structured descriptor (`schema/instrument-capabilities-1.schema.json`). Each capability
  carries `evidence`: `upstream-measured` | `source-only` | `ours-measured` | `unverified`, plus limits;
- `clock`: device time unit, wrap, and whether the timestamp is TX command time, sync-word time, or host receive
  time;
- `tx_policy`: `never` | `authorised-run-only` | `always` (HOPDIAG 3.4.1 keeps its own interlocks).

Adapters:

| Adapter | Devices | Role | Status |
|---|---|---|---|
| `hopdiag341` | IRX4 Plus, HOPDIAG 3.4.1 | Active TX experiments, ack and telemetry seen by the TX, per-slot timing | existing (`hopdiag/3.4.1/tools/hopdiag_host`) |
| `mpmv2-bench` | ZBDongle-P, CC2652R1 LaunchPad, MPM v2, CC2755 LaunchPad | Passive XN297 RX (one channel and address at a time), raw capture, RSSI surveys, independent timestamps | prototype (`mpmv2_bench_adapter.py`), wraps `mpm_bench.Bench` from a pinned mpm-v2 checkout |
| `hdng` | IRX4 with HOPDIAG-NG | Profile-driven TX/RX emulation | Phase 1 engine, not on hardware |
| `mpmv2-mpmport` | dongle / MPM v2 MPM port | Independent TX emulation of compiled-in protocols (not SGF22 today) | later; needs an upstream change |
| `esp-sdr` | ESP32-S3 | Physical layer: carrier, deviation, bit rate, raw bits | optional |
| `import-*` | files | SPI decode (nRF24/XN297 register traffic), logic-analyzer edges, sniffer-page recordings | format defined, later |

**Transmit guard.** The `mpmv2-bench` adapter allows only an explicit list of setup, receive and survey commands:

- allowed: `info`, `chip cc2652`, `preset`, `phy`, `xn`, `xaddr`, `prefix`, `nrf`, `esb 0|1`, `sync`, `ch`, `freq`,
  `chplan`, `trim`, `autotrim`, `rx`, `rxraw`, `rssiscan`, `rssitrace`, `stop`, `syncthr`;
- refused unless the run is declared active and authorised: `tx`, `txp`, `txraw`, `txrxraw`, `timing`, `fasst`,
  `fasstest`, `sfhss`, `tfhss`, `fhtx`, `ack`, `pwr`;
- always refused: `peek`, `poke`, `ovr`, `hang`, `sched`, and anything unknown. This fails closed: a new upstream
  command is refused until reviewed.

**Selection.** An experiment step declares what it needs. For example:

```json
{"observe": "xn297-enhanced", "rate": "1m", "address": "...", "channels": [12, 42], "independent_clock": true}
```

The selector:

1. filters instruments by capability (and by `tx_policy` for active steps);
2. ranks them by evidence level, then by whether their clock is independent of the device under test, then by id
   (deterministic);
3. records each unmet need as a **limitation**, e.g. "2 of 4 hop channels observed: one instrument, no hop
   follower".

No instrument is chosen by heuristics the operator cannot see. The choice and the reasons go into the run record.

## 4. Time

- Each event carries `(instrument, device_time, host_rx_time)`. Device time is unwrapped on the host:
  - mpm-v2 `micros()` is 32-bit, 1 µs, and wraps at 71.6 min;
  - 3.4.1 timing follows its log format.
- **Clock map:** for each instrument pair, offset and rate are fitted by robust least squares on **matched events**,
  i.e. the same packet seen by both. Example: the IRX4's TX record for slot k and the dongle's `@rx` with payload
  byte 0 = k's packet counter on that channel.
- Reported with each map:
  - residual RMS and maximum;
  - number of matches;
  - the constant offset that cannot be separated: IRX4 TX-command-to-air latency plus the dongle's demodulator
    delay. Neither is measured, so absolute one-way latency is **not** claimed.
- Host receive times are only used to resolve ambiguity (packet counters repeat every 120 slots = 476 ms). They are
  never used as measurements.
- Hardware sync (a shared edge into both instruments) is not available on the dongle without hardware work. It is
  listed as a future option, not assumed.

## 5. Operating modes and which instruments serve them

| Mode | IRX4 3.4.1 / NG | mpm-v2 bench (dongle) | Note |
|---|---|---|---|
| 1 passive TX observation | — | yes (bind channel; flight one channel per instrument) | stock TX only, nothing transmitted |
| 2 passive TX+RX observation | — | TX packets yes; aircraft acks **unverified** (re-arm gap) | validation step 4 |
| 3 RX (aircraft) emulation | not in 3.4.1; NG later | no (no PRX ack) | open capability |
| 4 TX emulation | yes (3.4.1 / V13 / NG profiles) | no for F35 (SGF22 not in MPM port) | |
| 5 capture-only community mode | — | yes (recording format of the sniffer page) | |
| 6 automated investigation | yes | as observer | planner host-side |
| 7 known-protocol diagnostics | yes | as observer | |
| 8 external SPI / logic-analyzer import | — | — | import adapters; decode with mpm-v2 `frame.c` on host |

Simultaneous operation: the IRX4 runs an active experiment while one or more dongles observe passively. Streams
are merged by clock map. Missed observations are recorded as missed, never as non-occurrence:

- a channel not covered;
- an instrument reset (`# mpm-v2 bench ready`);
- an RX restart gap.

## 6. Unchanged Phase 1 elements

- Versioned profile schema (`schema/hdng-profile-1.schema.json`) and compiler (`host/hdprof.py`).
- Two-profile vertical slice: F35 V13 and SGF22 F22.
- Simulator regression against the production driver, compiled unmodified.
- GUI wizards, with desired, observed, inferred and confirmed kept distinct.
- The planner interface.
- Preservation of every 3.4.1 function (parity matrix to follow with the slice).

## 7. Discovery and AUTO DISCOVER (host)

These layers are kept apart, and none of them sits in a firmware RF path:

| Layer | Code | Role |
|---|---|---|
| Acquisition | `host/instruments/*`, `host/mpmv2_tools/mpm_bench_capture.py` | Passive commands to instruments. Verbatim transcripts with markers |
| Blind framing recovery | `host/xn297probe/` (C via ctypes, pure-Python fallback) | Every XN297 address-length / mode / scramble hypothesis on raw bits. Only CRC-valid frames are accepted, with a chance-level filter |
| Mathematical discovery | `host/third_party/hopdiag_discovery` (Grok, unmodified at 404a7ff) | Clustering, fields, sequences, timing, identity, checksum, hypothesis planners |
| Pipeline | `host/hdpipeline/session.py` (15 stages), `auto.py` (AUTO) | Orchestration. Every finding is labelled MEASURED / DERIVED / INFERRED / SUPPLIED / UNRESOLVED |
| Signatures and reports | `host/autodiscover/` | Versioned signature DB, match levels, XN297Dump-style text, JSON, CSV |
| Presentation | `gui/` | One self-contained HTML page: AUTO dashboard, guided capture and session stages |

See `AUTO_DISCOVER.md`.
