# IRX4 Plus: firmware identity, port safety and the smallest hardware-validation sequence

**Status: prepared, not run.** Flashing, opening an unidentified port and any RF transmission need the operator's
explicit approval, step by step. Firmware build, bootloader and recovery tooling are Codex's assignment; this
document states what the receive path needs from them and does not duplicate it.

## 1. What is on the module today

HOPDIAG 3.4.1 (`hopdiag 3.4.1-usb`), the F35 transmit diagnostic. It is **TRANSMIT-CAPABLE**: it transmits whenever
the radio drives the module. It is never treated as receive-only.

## 2. Device states (implemented: `host/irx4/identify.py`)

| State | Meaning | A capture session may start? |
|---|---|---|
| UNIDENTIFIED | only the USB ID is known (it names the USB chip or bootloader, never the firmware) | no |
| TRANSMIT-CAPABLE | MultiProtocol, HOPDIAG 3.x, or the MPM-v2 bench firmware identified | IRX4: no. The bench may run as the MPM-v2 instrument, where the adapter refuses transmit commands |
| RECEIVE-ONLY | the hdng-rx firmware answered `info` with `hdng-rx=1 … tx=never … guard=0` and a firmware version | yes (IRX4 instrument) |

A boot line, a simulator (`fw=none`, `sim=`), or an hdng-rx reply reporting transmit or guard trouble is not accepted
as RECEIVE-ONLY. The IRX4 session start (`Link.verify`) already refuses anything without that `info` reply.

## 3. How firmware is identified, and port-open side effects

| Firmware | Passive (LISTEN: port opened, nothing sent) | Active (PROBE: `info` sent once) |
|---|---|---|
| HOPDIAG 3.x | checksummed records `<T>,<seq>,…*XX`; an `H` record with `hopdiag 3.4.1-usb` every 30 s (`F35_hopdiag_core.h:24, 1314`) | unchecksummed input gets `Z,…,ERR,…` and is not executed (`HOST_CONTROL.md`) |
| MultiProtocol release | silent on USB | ignored |
| hdng-rx | `# hdng-rx ready …` at boot only | `@ok hdng-rx=1 fw=… tx=never … guard=0 …` |
| MPM-v2 bench (Sonoff) | `# mpm-v2 bench ready …` after a reset | `@ok bench=1 sniffer=13 dev=cc2652p …` |

The order is LISTEN first, then PROBE only if listening identified nothing. Each step needs approval for one named
port: the application's **Hardware check** page asks for the typed confirmation `I approve opening <port>`.

Port-open side effects, from the source:

- **IRX4 (STM32duino USB serial, board core multi4in1 STM32F1 1.3.1, `cores/maple/usb_serial.cpp` 248-330):** the
  module resets into its USB bootloader only on 1200 baud after a DTR falling edge, or on the bytes `1EAF` received
  right after a DTR falling edge. HOPDIAG-NG opens at 115200 and never sends `1EAF`. Closing the port drops DTR; this
  alone resets nothing.
- **Sonoff ZBDongle-P (CP2102N):** RTS drives the CC2652P reset and DTR its BOOT pin (mpm-v2 `docs/bench.md`).
  Opening the port may restart the bench firmware; it prints its ready line, which the adapter recognises. The bench
  tool already used on this hardware opens it the same way.

## 4. Smallest validation sequence (in this order; stop at the first failure)

| # | Step | Approval | Evidence kept | Pass |
|---|---|---|---|---|
| V1 | Hardware check, no port opened | none | `hwdiag-*.json` | the module's port appears as `1EAF:0004`, driver working |
| V2 | Identify the present firmware by LISTENING (radio off, motors disconnected) | open the port | `identify-*-listen-*.json` | HOPDIAG 3.4.1 identified as TRANSMIT-CAPABLE, nothing sent |
| V3 | Safe recovery exists before any flash: the current firmware image and the recovery path (Flash Multi over USB, the Maple bootloader kept) | Codex's procedure | image hash, procedure | the operator can return the module to HOPDIAG 3.4.1 / stock MultiProtocol |
| V4 | Flash the hdng-rx image built and signed by Codex's firmware pipeline | **flash approval** | image SHA-256, flasher log | flasher reports success; module re-enumerates as `1EAF:0004` |
| V5 | Identify by PROBE (`info`) | open the port | `identify-*-probe-*.json` | RECEIVE-ONLY with the flashed version; `tx=never guard=0` |
| V6 | USB communication: the command allowlist (45 refused attempts as in `test_irx4_link.py`), `stop`, `info` repeated, unplug and replug recovery | open the port | session transcript | every refused command refused, every allowed command answered; no reset lines except after replug |
| V7 | Energy survey: `rssiscan` with the operator's transmitter off, then on | collection session (IRX4) | captures A###, provenance LIVE-UNVALIDATED | transmitter channels rise above the off scan; the guard counter stays 0 |
| V8 | Passive reception: the same 18 Dec transmitter, full guided session | collection session | collection export | same acceptance table as the Sonoff session (rate, framing, channel 52, throttle 5, steering 8) |
| V9 | Return to the operator's normal firmware | flash approval | flasher log | module identifies as before V4 |

V3 must pass before V4. V8 passing on both the IRX4 and the Sonoff makes the IRX4 path HARDWARE-VALIDATED for these
operations only.

## 5. What the receive path needs from the firmware pipeline (for Codex)

- A version the radio's flasher accepts in the image footer. The 0.2.0 image carries `multi-x000000fd-00000000`:
  version 0 and channel order bits `11111`. Codex found the Windows `do_version` hook failing (`0xffffffff`) and an
  unsigned rebuild byte-identical to the packaged body. HOPDIAG 3.4.1 carries `multi-x00001b81-01030477`.
- The footer must not claim what the image does not do. hdng-rx has no `CHECK_FOR_BOOTLOADER` serial handler and no
  radio telemetry, so those flags should stay clear, or the radio-menu route should not be used for it. The USB
  route (Flash Multi, Maple bootloader) does not depend on the footer.
- `HDRX_VERSION` in `firmware/irx4_rx/hdrx.h` is the version `info` reports. The footer and `info` should carry the
  same version so V5 can tie the running firmware to the flashed image.
- Receive-side changes to `firmware/irx4_rx/` stay with the RX side; build, sign, flash and recover stay with Codex.
