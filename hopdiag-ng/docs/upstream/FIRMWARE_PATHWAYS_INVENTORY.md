# Contributor firmware pathways: inventory and reuse (19 Dec 2026)

> **Re-prioritised 19 Dec evening (`docs/ROADMAP.md`):** pathway A (XN297Dump recorder) is a legacy collection option,
> frozen at capture-check spec 2.1.0. Development continues on pathway B (host-controlled `hdng-rx`).

Two contributor pathways, one front end (sniffer_web), one validator (`capture_check.py`), one export (sniffer_web's
`# fasst-capture 2` zip, already imported by `host/imports/formats.py`).

- **A.** An existing MULTI-Module **debug** build running **XN297Dump**. Passive serial recording; the radio is set to
  XN297Dump AUTO once, by hand.
- **B.** **Dedicated HOPDIAG receive-only firmware** (`firmware/irx4_rx`, `hdng-rx`), with host-controlled
  acquisitions and no radio configuration.

The Sonoff ZBDongle-P with mpm-v2 bench firmware stays the third, already-supported device of sniffer_web itself.

## 1. Inventory

| Component | Where | What it does | Status | Decision |
|---|---|---|---|---|
| HOPDIAG 3.0–3.4.1 firmware | `hopdiag/3.x/Multiprotocol` (SGF22 + F35_hopdiag_core.h) | F35 hop-order diagnostic: **transmits as the F35 transmitter**, can command a throttle step | **Hardware-used** on the IRX4 for every F35 finding | **Never a contributor or receive-only firmware.** Identified as TRANSMIT-CAPABLE (`identify.py`); not in any package |
| HOPDIAG native-USB output ring | `hopdiag/3.4.1/Multiprotocol/SGF22_nrf24l01.ino` (F35_HOPDIAG_USB) | 2 KB non-blocking ring; one 64-byte `usb_cdcacm_tx` packet per pass; drops counted | **Hardware-used** | **Reused now** in `irx4_rx.ino` (see §3) |
| HOPDIAG native-USB input | same | bounded `usb_cdcacm_rx` read, one line per pass, overlong lines refused | Hardware-used | irx4_rx's `Serial.read` per byte is equivalent; not changed |
| HOPDIAG USB build recipe | `hopdiag/3.4.1/tools/hopdiag_build/mkdiag_usb.sh` | board option Native USB Debugging (`-DSERIAL_USB -DARDUINO_MULTI_DEBUG`), bootloader_20 link, `do_version` footer | Hardware-used | irx4_rx's build uses the **same board option** (`debug_option=native`) through Codex's `tools/build_irx4_candidate.py`; the footer step is left out by design (unsigned inspection image) |
| HOPDIAG host serial layer | `hopdiag/3.4.1/tools/hopdiag_host/hdlab.py` (Link, SerialPort), `f35hd_logger.py`, `hdconsole.py` | line recording, command console | Hardware-used | Superseded by HOPDIAG-NG's vendored pyserial path and `identify.py` (same port settings: 115200, never "1EAF", no 1200-baud touch). Keep as reference |
| HOPDIAG checksummed log format | `hopdiag/3.4.1/docs/F35_HOPDIAG/LOG_FORMAT.md` | `X,n,...*CS` records | Hardware-used | Used only to **recognise** HOPDIAG 3.x (TRANSMIT-CAPABLE) |
| irx4_rx | `hopdiag-ng/firmware/irx4_rx` | receive-only capture: nRF24 / CC2500 / A7105 packets, CYRF6936 energy and (new) DSM bind; transmit guard | **Compiled (Windows, by Codex) and simulated; never run on hardware** | Pathway B. Validation sequence: `docs/hardware/IRX4_VALIDATION_SEQUENCE.md` |
| mpm-bench (Raphael) | DIY-Multiprotocol branch `mpm-bench` | bench commands on the MULTI firmware, including transmit | Upstream; used on hardware by its author | Presets ported (`MPM_BENCH_REUSE.md` §4a). An unmodified mpm-bench on the IRX4 would be TRANSMIT-CAPABLE, so it is not a contributor firmware |
| XN297Dump | upstream `XN297Dump_nrf24l01.ino`, debug build | prints received XN297 frames on the debug USB port (AUTO scans rate, address, channels) | Upstream; the F35 archive was recorded with it | Pathway A. Parsed by `formats.py` (both the AUTO and the fixed-channel "enhanced" output); recognised by `identify.py` (new, below) |
| sniffer_web (Raphael) | mpm-v2 `tools/sniffer_web/index.html` | Web Serial connection, guided steps with timed prompts and `@mark`, per-step notes, "Record again", zip export | Upstream; used by its contributors | **The contributor front end** |
| Capture validator | `hopdiag-ng/host/hdcoll/capture_check.py` | per-recording verdict and one instruction | Measured on 25 development cases | Attach to sniffer_web (§4) |

## 2. What already works for each pathway

**A (XN297Dump):**
- The output format is parsed and the F35 archive is the test material.
- The firmware is identified passively from its prints (new in `identify.py`). It stays TRANSMIT-CAPABLE: a MULTI build
  transmits whenever another protocol is selected. The host records only and **sends nothing**.
- When the module prints a protocol selection without dump output, the one instruction is: "on the radio, select
  protocol XN297Dump, sub-protocol AUTO".
- Not supplied by HOPDIAG-NG: the debug build itself (the contributor already has it, or installs it by the upstream
  route; nothing here flashes).

**B (hdng-rx):**
- Command set, guard, simulator, Python model and identification (`info`: `hdng-rx=1 tx=never guard=0`) exist.
- Hardware validation and the recovery route (USB DFU, `IRX4_VALIDATION_SEQUENCE.md` §5) are separate,
  operator-approved gates. **Pathway B is offered to contributors only after those gates pass.** Until then it is a
  research path.

## 3. Reused now: the proven USB output path in irx4_rx (0.2.1-candidate)

`irx4_rx.ino` now writes through HOPDIAG 3.4.1's non-blocking ring instead of `Serial.write`. HOPDIAG's build notes say
the framework's own prints block on USB, which is why HOPDIAG wrote its own ring. Adaptation: whole lines only, and
drops are reported by `info` as `usbdrop=`. Firmware simulation, the Python model and identification tests pass.
**Not yet compiled for the STM32 here (no ARM toolchain in this workspace): the next Windows build with
`tools/build_irx4_candidate.py` must compile it before any hardware step.** No binary was published.

## 4. One front end: attaching to sniffer_web without duplicating it

**Status 19 Dec: pathway A implemented** (`tools/build_contrib_page.py`, `contrib/sniffer_web/xn297_addon.js`):
- the capture check runs in the page under spec 2.1.0, with shared golden vectors (`docs/contributors/CAPTURE_CHECK_SPEC.md`);
- a simulated contributor drove the whole page with replayed F35 recordings (`host/tests/test_contrib_page.py`);
- local test package: `tools/make_contrib_test_package.py`.

Pathway B (hdng-rx in the page) follows after the IRX4 hardware gates. The design below was followed for A.

**Pathway A firmware (identified by Codex, 90a096b):** `mm-stm-xn297dump-usbdebug-v1.3.4.77.bin`, 59,116 bytes, SHA-256
`dac441a3…bf9bb2`, from avgbob/DIY-Multiprotocol-TX-Module `xn297dump-auto-fixes` 0a44b6ff (Actions run 50358761601,
artifact 17253499512). Its footer reports version 1.3.4.77, native USB debug, the bootloader flags and application base
0x08002000. It is transmit-capable MultiProtocol firmware, used listen-only with the XN297Dump model selected. It is the
**expected** build, not a validated one, until a physical capture has passed. The recorder shows the version the module
prints, but only as information: other builds can report the same version, so the version is never a gate or a proof.
The file is identified by its SHA-256 (the package's read-only file check); nothing flashes.
The P-51 collection does not depend on the dedicated RX firmware.

sniffer_web defines each radio system as a command recipe and finds its device through `info` (`bench=1 sniffer=N`).

1. **A "SAYZON / XN297 toy aircraft" system** with the six guided steps of `contrib_steps.json`, in the page's own
   step format (title, seconds, plain instruction, timed prompts). The steps are protocol-free, so the same entry
   serves other XN297-family aircraft.
2. **Device adapters**, selected by what the port says, never by guessing:
   - *mpm-v2 bench* (unchanged);
   - *MULTI XN297Dump, listen only*: open, send nothing, record every line; refuse to start if the prints show another
     protocol, and show the radio instruction;
   - *hdng-rx*: accepted only from its `info` reply (`tx=never guard=0`), driven with its own receive commands.
   hdng-rx must not imitate the bench's `bench=1` identity: sniffer_web would then offer its transmit tools.
3. **Validator in the page.** sniffer_web runs in the browser and contributors must not install Python, so the checks
   run in JavaScript. To avoid two diverging rule sets, the JS port is tested against the same cases as the Python
   reference: `tools/eval_capture_check.py` exports its 25 cases and expected verdicts as vectors, and both must agree.
   On "stop", the page shows the verdict and the one instruction next to its existing "Record again" button. A required
   repeat blocks only that step.
4. **Export unchanged:** each recording's verdict is added as `@check` lines inside its segment. `formats.py` keeps
   these as annotations, never as evidence.

Upstream attribution and licence: sniffer_web is Raphael Coeffic's (licence of the mpm-v2 repository). Changes are kept
as a separate, attributable patch, offered upstream only with your approval.

## 5. Safety and compatibility distinctions kept

- Identification states are unchanged: only hdng-rx's own `info` reply makes a device RECEIVE-ONLY. A MULTI debug
  build, HOPDIAG 3.x and the mpm-v2 bench stay TRANSMIT-CAPABLE.
- Nothing in either pathway flashes. Installing hdng-rx is an explicit, separate step with the recovery route in
  `IRX4_VALIDATION_SEQUENCE.md`.
- Active F35 diagnostic firmware (HOPDIAG 3.x, V11/V13 research builds) is never packaged for contributors.
- Motors disconnected (or propellers off) remains the first instruction of every session.
