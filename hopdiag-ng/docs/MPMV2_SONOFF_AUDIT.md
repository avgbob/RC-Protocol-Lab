# mpm-v2 / Sonoff ZBDongle-P source audit for HOPDIAG-NG

Status: desk audit of the source only. No hardware was touched, nothing was flashed or transmitted. Every capability
below is classed by what backs it:

- **upstream-measured**: mpm-v2's own documents report a bench measurement.
- **source-only**: the code does it, but no measurement was found.
- **ours-unverified**: needed by HOPDIAG, never shown for the F35 or the stock XN297.

Audited revision: `raphaelcoeffic/mpmv2` `cb6da60883eed6183e11b6d31d16efda0027a960` (2026-12-16), GPL-3.0. Read in
full: `src/hal/radio.h`, `src/core/frame.h`, `src/hal/bench_port.h`, `docs/radio-interface.md`, and the ZBDongle-P
board (`board.h`, `board.c`, `bench_port.c`, `board.cmake`). Read in the sections that matter here: `docs/bench.md`
(hardware, ZBDongle-P, host tools, line protocol, gotchas), `docs/cc2652-radio-assessment.md`,
`docs/interop-results.md` (ESB, XN297), `docs/status.md`, `docs/mpm-core.md` (protocol files, XN297 emulation),
`src/core/frame.c` (XN297 enhanced encode, decode and length), `src/core/bench.c` (command table, `info`, `rx`,
`rxraw`, `ack`, packet reporting), `src/mpm/multi/xn297.c`, `tools/bench/mpm_bench.py`, `raw_capture.py`,
`xk_sniff.py`, `tools/rom_flash.py`, `tools/sniffer_web/index.html` (guided capture) and `radio.html` (Futaba test
radio).

## 1. What mpm-v2 is, as far as HOPDIAG is concerned

mpm-v2 turns a single CC26xx/CC27xx SoC into the four MULTI-Module chips:

- `radio.h`: a raw 2-(G)FSK packet engine (preamble, sync word, fixed or length-from-header payload) with
  timestamps, RSSI, frequency offset, carrier sense, RX and TX scheduled at a set time, and chained TX→RX.
- `frame.c`: every chip's framing in software, including XN297 standard and enhanced mode (scrambling, the 10-bit
  packet control field, CRC and xorout).
- On top of these, two applications:
  - **bench**: a line-protocol command shell. The ZBDongle-P "sniffer" image is this bench.
  - **MPM port**: the MULTI-Module core and protocol files over chip emulations. The ZBDongle-P "Futaba test radio"
    image is this port.

The host side is `tools/bench` (Python, pyserial). The web pages flash and drive the dongle over Web Serial.

## 2. Reuse inventory

Legend: **R** reuse directly (unmodified, pinned) · **A** integrate through a HOPDIAG adapter · **L** learn from
(design pattern, no code taken) · **N** not applicable.

| Component | Class | How HOPDIAG uses it | Evidence / limits |
|---|---|---|---|
| Bench firmware on the ZBDongle-P (`zbdongle-p-bench.bin`, unmodified) | **A** | Passive instrument: driven over its line protocol (921600 baud, `@ok/@err/@rx/@raw` lines) | Upstream-measured on LaunchPad / MPM v2. On the dongle: FASST/T-FHSS/Sanwa sniffing measured; XN297 on the dongle not reported (source-only) |
| Line protocol (`docs/bench.md`) | **A** | Instrument contract for every mpm-v2 device (dongle, LaunchPad, MPM v2) | One answer per command, async events start with `@`, debug otherwise; a watchdog reset prints `# mpm-v2 bench ready reset=...` and drops all settings |
| `tools/bench/mpm_bench.py` (`Bench`, `RxPacket`) | **R** (one override) | Transport for the adapter: imported from the pinned checkout, not copied | Has no host receive timestamps, so the adapter adds them. Its reader drops every line not starting with `@`, including the watchdog's `# mpm-v2 bench ready reset=...`. The adapter subclasses `_read_loop` to keep that one line; this was found by the pty test. A small upstream proposal would remove the override |
| `tools/bench/rig.py` (`run`, `drain`, `packets`) | **R** | Setup strings and draining in adapter scripts | |
| `xk_sniff.py` | **L** | Pattern for `f35_sniff`: hear bind on a known address and channel, derive the flight address and hops, re-park | Same structure as the F35 bind (fixed bind address C7 95 3C BB A5, channel 28, identity in payload) |
| `raw_capture.py`, bench `rxraw <len> [dbm]` | **A** | Raw demodulated bits after a chosen sync word (preamble/address), framing worked out offline | Up to 1400 air bytes on CC2652; carrier-sense start optional |
| `frame.c` / `frame.h` | **R** (host library) | Offline decode of `@raw` captures and logic-analyzer/SPI imports into XN297 payloads; reference encoder for test vectors | Builds on the host (`tests/frame`); 288 bit-exact XN297 cases against MPM code (upstream-measured). Unscrambled-enhanced xorout checked against CC2652 only, never a real XN297 |
| `src/mpm/multi/xn297.c` (MPM `XN297_*` API over `radio.h` + `frame.c`) | **R** (later firmware) | **The RF backend contract for HOPDIAG-NG firmware.** The same `XN297_*` functions exist on the IRX4 (MPM `XN297_EMU` over nRF24L01) and on CC26xx (this file). The engine binds to that API, so no HOPDIAG radio driver is written | `XN297_IsPacketSent()` = `radio_tx_done()`; RX one packet kept until read; TX starts at write (124 µs call→PA, upstream-measured) |
| `radio.h` (HAL) | **L** now, **R** later via `xn297.c` | Capability vocabulary (`tx_start_at`, chained `send_rx`, carrier sense, RAT timestamps) | HOPDIAG never calls it directly in Phase 1 |
| `src/platforms/cc26xx/*`, RF core patches | **N** (indirect) | Only inside an mpm-v2 build | TI files BSD-3-Clause |
| Bench `rssiscan`, `rssitrace` | **A** | Passive surveys independent of decoding: channel occupancy, burst length, period and dwell | `rssitrace` samples every ~13 µs, merges bursts, stores 600 per run (upstream-measured on a CYRF rig) |
| Bench `tx`/`txp`/`txraw`/`txrxraw`/`timing`/`fasst`/`sfhss`/`tfhss`/`fhtx`/`fasstest` | **A, blocked by default** | Transmit commands. The HOPDIAG adapter refuses them unless an active run is authorised (see section 5) | `timing` transmits too |
| Bench `ack` (ESB PTX with ack listen) | **N** for F35 | `ack` requires NRF ESB framing (`@err ack needs esb framing` with XN297) | Source: `_cmd_ack()` |
| MPM port on the dongle (`zbdongle-p-firmware.bin`) + `radio_sim.py` | **L** now; **A** later | Possible independent F35 TX emulator *if* the SGF22 file is added to its protocol list. Today it holds Bayang, V2x2, XK, MJXQ, Futaba, T-FHSS, FrSky, FlySky, AFHDS2A, DSM and their RX variants, not SGF22 | Adding SGF22 = a firmware change to Raphael's project (contribution, not a fork) |
| Futaba test radio page (`radio.html`) | **L** | Pattern for a browser driver of the MPM serial link (Web Worker frame clock, EEPROM kept in localStorage, telemetry frames) | Futaba only; no backup button on this page |
| Guided sniffer page (`index.html`) | **L** + format **R** | Data-driven guided steps (`SYSTEMS[...].steps` with title / what / secs / commands), a backup-before-flash button, and a single text capture file (`# key: value` header, then `@step`, `@system`, `@note`, `@time` and raw bench lines, zipped). HOPDIAG's binding and mapping wizards adopt this file layout as an import/export format | Web Serial (Chrome / Edge / Firefox 151+). Flashing in the browser is not used by HOPDIAG |
| `tools/rom_flash.py --sonoff` (`--info`, `--read`) | **R** | Board identity (chip id, ICEPick id, flash size) and a CRC-checked backup of the stock firmware before anything is written | Enters the ROM boot loader (resets the dongle), writes nothing with `--info` / `--read` |
| `tools/bench/sdr.py`, `sdr_compare.py` (ESP32-S3 esp-sdr) | **A** (optional instrument) | Physical-layer check of the stock TX: carrier, deviation, bit rate, raw bits | Separate project (esp-sdr) and licence to check before vendoring |
| `tools/bench/timing_saleae.py` | **L** / **A** | Logic-analyzer automation pattern (Saleae Logic 2 server) for the external-capture import | CC2755 LaunchPad only upstream |
| `tests/frame/esb_capture.c`, `hs6200_rf2500.c` | **L** | Test style: framings against captured air bits | |

Not found, so HOPDIAG still needs it (gaps):

1. **XN297 hop follower.** `rx` stays on one channel and one address. The F35 flight link uses 4 channels, so one
   dongle hears 2 of every 8 packets. Full coverage needs four dongles, four runs, or a new bench command. A new
   command is a firmware change: propose it upstream.
2. **XN297 receiver emulation.** No auto-ack PRX: the bench has no PRX, and the NRF emulation "does not emulate
   acks as a PRX". So the dongle cannot stand in for the aircraft.
3. **F35 transmitter emulation on CC26xx.** SGF22 is not among the MPM-port protocols (see above).
4. **Packet id / no-ack bit of XN297 enhanced packets.** These are not printed (`pid=` only for NRF ESB and HS6200).
   TX packets and acks are told apart by length and content instead (F35: 8–9 bytes vs 0–1).
5. **Cross-instrument time base.** Timestamps are the dongle's own `micros()` (1 µs, from the RF core timer at
   sync-word detection). No sync input or output exists on the dongle without hardware work. The absolute
   demodulator delay is unmeasured upstream.

## 3. Capability findings for each investigation item

| Item | Finding | Class |
|---|---|---|
| XN297 normal and enhanced capture | `xn <crc> <scramble> <250k> 0 <enhanced>` + `xaddr` + `ch` + `rx <max>` (variable length from the PCF) or `rx <max> fixed`. MPM↔CC2652 100% in all modes at 1 Mbps and 250 kbps. | upstream-measured (MPM emulation), ours-unverified (stock XN297) |
| Enhanced ack capture (len 0 / 1) | Decoder accepts size 0. Var-length RX re-arms about 70 µs after the end-of-packet interrupt, which comes 20 bit times + 40 µs after the last bit (~130 µs at 1 Mbps). An XN297 ack can start ~130 µs after the TX packet ends, and the dongle needs its sync bytes, which lie past the preamble and address. **Whether acks right after a TX packet are heard is unknown.** `rx 9 fixed` is the alternative to test | ours-unverified, risk |
| F35 bind capture | Bind address C7 95 3C BB A5, channel 28, 1 Mbps, enhanced, scrambled, CRC: all inside the supported mode. A0 payload bytes 5–7 give the identity | source-only |
| F35 flight capture | Address 55 id1 00 id3 CRC8, one of 4 channels per run | source-only |
| Raw demodulated capture | `rxraw` after any 1–4 byte sync word (`sync`, `phy`), `@raw <us> <ch> <hex> rssi=` | upstream-measured |
| Passive frequency survey | `rssiscan` (128 µs busy windows per channel, max RSSI) and `rssitrace` (bursts on one channel) | upstream-measured |
| Independent RF timing | `@rx` time = sync word found, 1 µs units, RF-core timer converted to `micros()`. Constant demodulator delay unmeasured. 32-bit µs wraps every 71.6 min | upstream-measured (relative), unmeasured (absolute) |
| Hardware timestamp sync | None between instruments. PA/LNA edge timing exists on LaunchPad/MPM v2, not on the dongle (`bench_port_timing()` returns false) | source-only |
| Simultaneous active + passive | IRX4 transmits while the dongle only receives; separate USB ports; host merges streams | design (section 5) |
| Receiver emulation | Not available on the dongle (gap 2). Remains an open capability for every instrument | gap |
| Transmitter emulation | Bench: single-channel `txp`. MPM port: protocols compiled in, not SGF22 | gap for F35 |
| Guided capture | Data-driven steps + one recording file; reusable format | upstream (web) |
| Capability reporting | `info` returns `bench=1 sniffer=<n> dev=<chip> phy=... framing=... esb= ack= pwr= trim= hposc=`; `sniffer` version gates command behaviour (13 at this revision) | source-only |

Dongle-specific facts from the board files:

- The CC2652P RF switch stays on the normal path (DIO29 low). The 20 dBm PA is unused.
- TX power words are the CC2652R's and unmeasured on the P.
- No LED, no PA/LNA edge capture.
- Console UART0 at 921600 baud over the CP2102N. RTS resets the chip, DTR drives BOOT (DIO15).
- The CCFG keeps Sonoff's boot loader backdoor. Anything else and only a debugger can recover it.
- 352 KB image at 0x0 replaces the Zigbee firmware. Restoring it means flashing the saved image back.

## 4. Licence compatibility and attribution

- mpm-v2: GPL-3.0 (repository `LICENSE`; files carry no per-file headers). HOPDIAG and RC-Protocol-Lab are
  GPL-3.0, as is DIY-Multiprotocol-TX-Module. **Compatible.**
- Vendored TI driverlib / RF patches: BSD-3-Clause. pyserial: BSD-3-Clause. SEGGER RTT: SEGGER's BSD-style
  licence. All GPL-3.0 compatible.
- Requirements if HOPDIAG reuses code:
  - pin the upstream commit;
  - keep the files unmodified where possible;
  - add `THIRD_PARTY.md` naming Raphaël Coeffic / mpm-v2 with the commit and URL;
  - keep the GPL-3.0 notice;
  - give binaries their corresponding source (for unmodified upstream images, the pinned commit and build recipe);
  - mark any change to an upstream file as such.
- mpm-v2's README also credits the 38C3 "Beyond BLE" work. Keep that credit wherever RF-core knowledge is
  reproduced.
- esp-sdr: licence not audited here. Check it before vendoring `sdr.py`'s dependency.
- Preference stated by the user: integrate the serial interface **without changing Raphael's firmware**. Any gap
  fix above goes to him as a proposal, not as a HOPDIAG fork.

## 5. What this changes in the HOPDIAG-NG design

See `ARCHITECTURE.md` (multi-instrument amendment) and `HW_VALIDATION_PLAN_SONOFF.md`. In short:

1. The firmware RF backend binds to the MPM `XN297_*` API that both the IRX4 (MPM) and mpm-v2 (CC26xx/CC27xx)
   implement. HOPDIAG writes no radio driver.
2. The host gains an instrument layer: adapters for HOPDIAG 3.4.1 (IRX4), the mpm-v2 bench (dongle, LaunchPad,
   MPM v2), future HOPDIAG-NG firmware, the ESP32 SDR, and file imports (SPI, logic analyzer, sniffer recordings).
   Each declares capabilities with their evidence level.
3. Passive instruments run under a transmit guard: the mpm-v2 adapter allows only receive and survey commands
   unless a run is explicitly authorised as active.
4. Time: every event keeps its device timestamp and a host receive time. A per-instrument clock map (offset + rate)
   is fitted from packets both instruments saw, and its residuals are reported. No hardware sync is claimed.
