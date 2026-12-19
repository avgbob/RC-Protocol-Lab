# Reuse of Raphael Coeffic's mpm-v2 bench work in HOPDIAG-NG (19 Dec 2026)

Inspected read-only (nothing built, flashed or run on hardware):

| Source | Ref | Files |
|---|---|---|
| `raphaelcoeffic/mpmv2` | `main` @ `374a1d4` (HOPDIAG vendors host files from `cb6da60`) | `docs/bench.md`, `tools/sniffer_web/index.html` (97 KB), `tools/sniffer_web/radio.html`, `tools/bench/*` |
| `raphaelcoeffic/DIY-Multiprotocol-TX-Module` | `mpm-bench` @ `cca9d64` | `Multiprotocol/_Bench.ino` (1,950 lines), `_Bench_User.ino`, `_Bench_Config.h` |

Licence: both GPL-3.0, as HOPDIAG-NG. Anything reused keeps its headers and attribution (`THIRD_PARTY.md`).

## 1. What each piece is

- **mpm-bench (STM32 4-in-1 firmware):** an *interoperability* bench. A host drives all four chips over native USB with
  one line protocol (`@ok` / `@err` answers, `@rx <us> <ch> <hex>` events). It transmits by design (`tx`, `txp`,
  `proto`, `user`, `ackpl`, raw register writes and strobes); receive is packet reception with presets taken from
  existing protocols. It does not wait for a radio and does not need the radio bay. Output goes through a 2 KB
  non-blocking ring with a dropped-line counter.
- **mpm-v2 CC2652 bench (Sonoff ZBDongle-P):** the same line protocol plus raw capture after a 1-4 byte sync (up to
  1400 bytes, carrier-sense start), `rssiscan`, `rssitrace`, follow-the-hops sniffers (`fasstrx`, `tfhssrx`, `fhrx`).
  HOPDIAG already uses it as its MPM-v2 instrument (vendored host files, receive commands only).
- **sniffer_web:** a single-page browser tool for *Futaba and Sanwa* helpers: flashes the bench image onto the Sonoff
  through the CC2652P ROM boot loader, then runs guided recordings (steps, timed prompts logged as `@mark`, surveys,
  raw captures with carrier sense, channel sweeps) and saves one `.txt` in a `.zip`. Some steps transmit (the Sanwa
  "clone" step uses `fhtx`).
- **HOPDIAG `irx4_rx`:** a receive-only firmware for the same IRX4 that speaks the **CC2652 bench's** command subset
  (`preset`, `phy`, `ch`, `sync`, `rxraw`, `rssiscan`, `rssitrace`, `chplan`, `info`, `stop`) on the four chips, with a
  register-level transmit guard (refused writes and strobes counted, `guard=` in `info`). Compiled, simulated, never run
  on a module.

## 2. Chip by chip (IRX4 hardware: CC2500, nRF24L01, A7105, CYRF6936)

| Chip | mpm-bench (STM32) | irx4_rx (HOPDIAG) | Hardware limit |
|---|---|---|---|
| CC2500 | packet RX with FrSky presets / `250k`; any register via `w`; TX | blind work: `rssiscan`, `rssitrace`, raw capture after a 16/32-bit sync or by carrier sense, any rate 1.2-500 kbit/s | 61-byte FIFO, 1 MHz grid in irx4_rx (fractional plans: bench presets show how) |
| nRF24L01 | payload RX, XN297 emulation in software (CRC, scramble, enhanced) at 1M / 250k; TX | raw capture with a 24-40 bit sync, XN297 preamble route | 32 bytes, exact address needed; 2 Mbit/s blind discovery impossible |
| A7105 | RX with ten protocols' init tables (calibration included); TX | second-chip check of a 32-bit ID | GIO pins are the RF switch: no direct mode (both agree) |
| CYRF6936 | **packet RX with DSM SOP / data codes (`preset dsm`, `dsmbind`)**; TX | energy survey only | no unsynchronised receive: a SOP code must be known (catalogue search possible, as the bench's presets show) |

## 3. Capability by capability

| Capability | Upstream | HOPDIAG | Verdict |
|---|---|---|---|
| Line protocol shared by IRX4 and Sonoff | yes (`docs/bench.md`) | irx4_rx already uses the CC2652 subset; the MPM-v2 adapter speaks it | **reused already**; keep the same grammar |
| Non-blocking USB output with drop count | 2 KB ring, `out_drop` | `n_drop` / `n_ovf` counters exist; ring not compared on hardware | **adapt**: port the ring's whole-line drop rule into irx4_rx (same licence) |
| Receive with known-protocol presets (A7105 tables, CYRF DSM codes, XN297 emulation) | yes | no (blind only, plus XN297 preamble) | **adapt into irx4_rx as receive-only presets**: it is the only route to CYRF6936 packets and to calibrated A7105 reception. Kept separate from blind discovery (a preset is an assumption of the recording) |
| Energy survey, burst trace, carrier-sense raw capture | CC2652 only | irx4_rx on CC2500; MPM-v2 adapter on the Sonoff | HOPDIAG's own (the STM32 bench has none) |
| Transmit guard | none (it is a TX bench) | register / strobe guard | **keep HOPDIAG's**; mpm-bench cannot be called receive-only |
| Starting the IRX4 firmware from DFU without writing (`mpm_start.py`) | yes | no | **reuse** the documented behaviour in the IRX4 validation sequence (the module waits in DFU at every power-up) |
| Sonoff firmware backup / install (ROM boot loader) | `rom_flash.py`, sniffer_web | none | **reuse as is** for the operator's Sonoff setup, as an operator-approved step; HOPDIAG does not flash |
| Guided recording: steps, timed prompts, notes, live counters, zip for contributors | sniffer_web (Futaba / Sanwa specific) | collection GUI: guided phases, operator log, notes, export zip with SHA256SUMS | **complement**: import sniffer_web recordings (done, below); borrow its timed-prompt `@mark` convention for the contributor workflow; do not copy the page |
| Adaptive channel selection | "the channel the transmitter added (quiet ones first)" | energy survey with on/off contrast, planner | equivalent; no change |
| Firmware build | `build_mpm.sh` (arduino-cli, same board package) | Codex's `build_irx4_candidate.py` | same toolchain; no new tool |

## 4. Could a receive-only adaptation of mpm-bench replace irx4_rx?

Not as is. mpm-bench's receive-only part would have to drop `tx`, `txp`, `seq`, `proto`, `user`, `ackpl`, `chan`, `fs`,
`telem`, `lua`, `sport`, `tfhssrx`'s answering mode, and restrict `w` and `s` (a register write or a strobe can start
transmission on every one of the four chips). That restriction is exactly irx4_rx's transmit guard, and it is
irx4_rx that already speaks the CC2652 bench's blind-capture commands the discovery engine uses (`rssiscan`,
`rssitrace`, `rxraw`), which mpm-bench does not have on the STM32. **Recommendation: keep irx4_rx as the receive-only
firmware and complement it with mpm-bench's receive presets (CYRF DSM codes, A7105 tables, XN297 emulation settings)
and its output ring, ported with attribution.** A firmware that can transmit stays TRANSMIT-CAPABLE in HOPDIAG's
identification states, so an unmodified mpm-bench on an IRX4 would be usable only through a host-side command
allowlist, which HOPDIAG does not treat as receive-only.

### 4a. Ported so far (19 Dec, compile and simulation only)

- **CYRF6936 DSM bind capture** (`preset dsmbind`, irx4_rx `0.2.1-candidate`). The one passive CYRF6936 capture that
  needs no transmitter-specific codes: DSM bind frames use the public code PN row 0 / column 8, 64-chip SDR, no SOP, no
  length, no CRC. Register values and code come from upstream `DSM.ino` as loaded by mpm-bench `preset dsmbind`.
  Adaptation, not a copy: of `DSM_init_vals` only the receive-relevant writes are used (TX_CTRL, TX_LENGTH,
  TX_OVERRIDE and the preamble are not written; TX_CFG keeps code length and data mode with PA bits 0, where upstream
  writes the bind power). Frames are emitted raw; upstream's bind validity rule (two running sums, ID repeated) stays a
  host-side known-protocol check, outside blind discovery. Tested only in the register-level simulator
  (`test_irx4_cyrf_dsmbind.py`: 24 of 24 eligible frames received byte for byte; frames with another code or channel not
  received; the simulator's safety oracle, which now also aborts on a CYRF PA setting, never fired; guard counter 0).
  The packaged `0.2.0-candidate` binary is unchanged; no new binary is published.
- Not ported: DSM data frames (need the transmitter's SOP / data codes and CRC seed, which come from its ID: a
  follow-up after a bind capture, not blind), A7105 protocol tables (irx4_rx already uses the FLYSKY table; the others
  differ in values the passive search sets itself), the output ring (irx4_rx's line output has not overflowed in the
  simulator; revisit after hardware validation).

## 5. sniffer_web in the collection-first GUI

Reusable, passive: Web Serial connection handling, timed prompts with `@mark` timestamps, per-step notes, the zip
layout. Not reusable for contributors as is: it flashes the stick (needs approval), its systems are Futaba / Sanwa, and
the Sanwa clone steps transmit. HOPDIAG's GUI stays the contributor front end (Python on the PC, no browser serial
access needed); recordings made with sniffer_web are imported:

- **Implemented:** `host/imports/formats.py` parser `mpmv2-sniffer-web` (`# fasst-capture 2`), `.zip` input in the
  import flow. Raw captures are analysed at raw level, decoded packets at payload level (never mixed in one analysis).
  The page's header, steps, system names, notes, timed prompts, surveys and bench answers are kept in
  `imports/annotations.json`; they are statements, not read by the blind analysis (tested: a different system name and
  note give identical findings). The bench's acknowledged settings (channel, sync, preset) are the tool-reported
  settings. The original zip is stored unchanged with its SHA-256 (`test_import_sniffer_web.py`, built on real 18 Dec
  bench lines because no contributor recording exists in the repository yet).

## 6. HOPDIAG components that could be retired

| Component | Status |
|---|---|
| A custom browser capture page | none was written; not needed |
| HOPDIAG-specific Sonoff firmware | none exists; the upstream bench image is used |
| `firmware/irx4_rx` | **not retired**: it is the only receive-only firmware with blind-capture commands; extended with the upstream DSM bind preset (4a) |
| `host/instruments/mpmv2_bench_adapter.py` | kept: it is the upstream host tool plus HOPDIAG's receive-only guard |
| IRX4 DFU start procedure in HOPDIAG docs | replace with upstream `mpm_start.py` behaviour (reference) |

## 7. Hardware-limited (no software reuse changes these)

2 Mbit/s blind discovery; A7105 direct mode; CYRF6936 without a known SOP code; anything beyond 32 bytes on the
nRF24L01; on-hardware behaviour of every path above (none has run under HOPDIAG).

## 8. Excluded from contributor workflows

Every transmit path of both upstream benches (`tx`, `txp`, `proto`, `user`, `ackpl`, `fhtx`, the Sanwa clone steps,
`radio.html`). Flashing the Sonoff or the IRX4 is an operator-approved step outside the contributor workflow.
