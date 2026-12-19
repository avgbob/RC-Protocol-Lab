# MultiProtocol XN297Dump and CC2500 Scanner: what HOPDIAG-NG reuses

Audit of DIY-Multiprotocol-TX-Module at commit `a4c78ca` (the checkout used for this work), 19 Dec 2026. Read from
source only; neither tool was run on hardware for this audit.

## How the two tools are controlled and where their output goes

| | XN297Dump (`Multiprotocol/XN297Dump_nrf24l01.ino`) | CC2500 Scanner (`Multiprotocol/Scanner_cc2500.ino`) |
|---|---|---|
| Protocol number | `PROTO_XN297DUMP = 63` (`Multiprotocol.h:94`) | `PROTO_SCANNER = 54` (`Multiprotocol.h:85`) |
| Selected by | the radio: protocol, sub-protocol, RX number and option arrive in the radio's serial stream | the radio, the same way |
| Settings | sub-protocol = 250K / 1M / 2M / AUTO / NRF (`Multiprotocol.h:406-412`); RX number = address length 3-5; option = RF channel 0-84 or -1 to scan (lines 16-18) | none; scans CC2500 channels 0-249 (`SCAN_MAX_RADIOCHANNEL`, line 20), from 2400 MHz in about 333 kHz steps (register settings lines 33-50) |
| Output | `debug()` / `debugln()` text only. That text exists only in a build with `DEBUG_SERIAL` or `ARDUINO_MULTI_DEBUG` on an STM32 board, where it goes to the module's USB serial (`Multiprotocol.h:727-738`). Otherwise the calls compile to nothing | telemetry frames to the radio: `MULTI_TELEMETRY_SCANNER`, a start channel and 5 RSSI values per frame (`Telemetry.ino:269-276`), drawn by a radio-side spectrum script |
| Level scale | the nRF24L01 carrier-detect bit only (line 226) | relative 0-255, 0.5 dB per count, peak of 10 reads per channel (lines 82-94, 96-121) |
| Transmits? | no: it only switches between idle and receive (`NRF24L01_SetTxRxMode(TXRX_OFF / RX_EN)`, lines 48, 213-214, 274-275, ...) | no: receive mode only (`CC2500_SetTxRxMode(RX_EN)` and `SRX`, lines 54-56, 79, 139-143) |
| AUTO workflow | tries each bit rate on every channel until a frame passes the XN297 check, prints it, then identifies all channels in use and their timing (lines 284 onward) | not applicable |

## Can HOPDIAG-NG run them live? No, not from the code

- Both tools are chosen and configured by the radio's protocol stream. Neither has a host command interface: the
  module's USB port in a MultiProtocol build carries debug text out, not commands in.
- XN297Dump output exists only in a debug build. A stock release build prints nothing.
- Scanner output goes to the radio, not to a computer.
- HOPDIAG-NG's IRX4 path uses its own receive-only firmware (`hdng-rx`), which replaces MultiProtocol on the module.
  The two firmwares cannot run at the same time.

So HOPDIAG-NG does **not** claim to drive either tool. Running them stays a radio-menu operation done by the user,
outside the application.

## What is reused

| Reused | How | Where |
|---|---|---|
| XN297Dump text log format | imported as a capture format: per-packet lines, the tool's own settings lines and channel table. The original file is kept read-only and its labels are treated as unverified | `host/imports/formats.py` (`xn297dump-text`), import flow, 17 distinct real upstream dumps in the corpus |
| The meaning of the dump's "Time" field | interval to the previous received packet, not a packet period (source lines 489-494); the import says so | import findings `intervals` |
| XN297 scrambling and frame check | not taken from MultiProtocol: HOPDIAG-NG's XN297 recovery is a port of mpm-v2's `src/core/frame.c` (GPL-3.0), checked against it by `test_xn297_py.py`. It implements the same scrambling and CRC that the XN297Dump tool checks | `host/xn297probe/xn297_py.py`, IRX4 chip-family stage |
| AUTO's order of work | find the rate first, then the channels in use, then timing. HOPDIAG-NG's engine follows the same order (rate, sync, framing, membership, timing) with an energy survey first | engine questions Q1-Q10 |
| Scanner's channel-by-channel peak-RSSI survey | same method in the receive-only firmware's `rssiscan` (peak over a dwell per channel). HOPDIAG-NG reports dBm with a calibrated offset on a 1 MHz plan, where Scanner reports a relative scale on a 333 kHz plan | `firmware/irx4_rx/hdrx.c`, `rssiscan` |

## Not reused, and why

- **Scanner telemetry frames:** they reach only the radio. No logged form of them exists in the repository to import.
  If a radio-side script that writes them to a file is found, its format can be added as an import plugin.
- **XN297Dump as a live instrument:** see above.
- **An XN297Dump-format export of HOPDIAG-NG's decoded XN297 frames** (so users can compare with community dumps)
  would be cheap to add. It is not written yet.
