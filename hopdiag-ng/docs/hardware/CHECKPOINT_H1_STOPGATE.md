# Hardware checkpoint H1: zero-RF stop-gate for the hdng-rx image (prepared 19 Dec 2026, not run)

> **To run it, follow `H1_OPERATOR_PROCEDURE.md`** (exact files, commands, expected outputs, stop conditions, recovery).
> This file keeps the reasoning and the reconciliation with Grok §8.2.

The first operator-assisted step towards a hardware-validated IRX4 receive path. It reconciles:
- Grok's smallest safe test (`HOPDIAG_RX_FIRMWARE_COMPATIBILITY_INVESTIGATION.md` §8.2, `research/hopdiag-independent-audit`);
- our sequence V1–V9 (`IRX4_VALIDATION_SEQUENCE.md` §4–5).

Neither investigation is repeated here. **Nothing in H1 transmits.** Every flash and every port opening is the
operator's own step, done after the operator says go.

## The image (exact)

| | |
|---|---|
| Source | `research/hopdiag-ng-irx4-beta` `23af1fe6bbfa296321a121702c20b5d42d115280`; firmware unchanged since `0f71b87` (0.2.1-candidate, `HDRX_VERSION "0.2.1-candidate"`) |
| Build | `python tools/build_irx4_candidate.py --out <new empty folder>`, Windows, Arduino CLI 1.5.1, `multi4in1:STM32F1@1.3.1`, FQBN `multi4in1:STM32F1:multistm32f103cb:debug_option=native` |
| Reproducibility | **Done (milestone M0, Codex `973a53a`, `results/irx4_build_23af1fe/HANDOFF.md`):** two unchanged-source builds gave identical images |
| File | `hdng-rx-irx4plus-UNSIGNED-INSPECTION-ONLY.bin`, **25,960 bytes** |
| SHA-256 | **`05b46c39c6f53c90e83029bc1aa0d0ca57f8da751b3c22383433bf3877829a86`** |
| Layout | application base `0x08002000`, initial SP `0x20005000`, reset vector `0x080046a1`, no MultiProtocol footer |
| Status | **unsigned, inspection only.** It becomes a flashing image for this checkpoint only, and only on the operator's approval. It is not distributed |

Grok's §8.2 names the older 25,024 / 25,048-byte images. **H1 uses only the image above.** A file with any other hash
is not flashed.

## Restore images (known good, hashed now)

Which one is the right restore depends on what the module runs **today**. That is established in step H1-2, not
assumed.

| Image | Bytes | SHA-256 | Where | Note |
|---|---|---|---|---|
| XN297Dump USB-debug 1.3.4.77 | 59,116 | `dac441a363f7fabd6a527593e2585deb875520a0d994fb96153e2dfe46bf9bb2` | Actions run 50358761601, artifact 17253499512 | probably on the module after today's physical recorder session |
| HOPDIAG 3.4.1 USB | 93,216 | `b543dba4876fd94242b6e352382b05190e8aac538d8483d682d399a6b4441a19` | `research/F35_SGF22_FINAL_20261217/firmware/bin/HOPDIAG341_USB.bin` | the F35 transmit diagnostic |
| F35 V11 (flight) | 117,700 | `c47958a66827f7354a88a8c58f958809302f42d0460d2cdb738d9bc67eafa14d` | `research/F35_TIMING_CALIBRATION_20261217/firmware/production_reference/F35_V11_AETR.bin` | Grok's suggested restore |

All three are MultiProtocol-based and **transmit when the radio drives them**. Restore them with the module out of the
radio or the radio off, as you normally flash.

## Steps (stop at the first failure; each step needs your go)

| # | What you do | What is recorded | Pass |
|---|---|---|---|
| H1-0 | Take the IRX4 out of the radio (or switch the radio off). No aircraft powered. Keep the module on USB only for the whole checkpoint | — | — |
| H1-1 | Run `Check-Hardware.cmd` (V1; opens no port) | `hwdiag-*.json` | module port present as `1EAF:0004` |
| H1-2 | In HOPDIAG-NG, identify the module by **listening** (V2; sends nothing) | `identify-*-listen-*.json` | firmware named (XN297Dump debug, HOPDIAG 3.4.1 or other). This selects the restore image |
| H1-3 | Hash the chosen restore image and the hdng-rx image on your PC (`certutil -hashfile <file> SHA256`) | both hashes | both match the tables above (V3) |
| H1-4 | Flash the hdng-rx image over USB: Maple DFU `dfu-util -a 2 -d 1eaf:0003 -D <image>` (Grok §7.3 / our §5), never from the radio menu, never at `0x08000000` | flasher output, verbatim | flasher reports success; the port re-enumerates as `1EAF:0004` (V4) |
| H1-5 | Look at the module LED | note | two short flashes every 2 s (the hdng-rx pattern) |
| H1-6 | In HOPDIAG-NG, identify by **probe** (`info` once; V5) | `identify-*-probe-*.json` | RECEIVE-ONLY, `fw=0.2.1-candidate`, `tx=never`, `guard=0`; `chips=` shows which of the four ICs answered (Grok §8.1 item 2) |
| H1-7 | USB communication (V6): the refused-command list, `stop`, repeated `info`, unplug and replug | session transcript | refused commands refused, allowed ones answered; `usbdrop=0` |
| H1-8 | **Restore immediately** over USB only (no BOOT0): flash the image chosen in H1-2 with your normal USB route (Flash Multi or DFU) | flasher output | module identifies as in H1-2 again (V9) |

**Pass criterion (Grok §8.2):** enumeration, the `info` reply and a clean USB-only restore all succeed.

**If H1-4 or H1-8 fails:** follow recovery in `IRX4_VALIDATION_SEQUENCE.md` §5, in order:
1. USB DFU re-flash.
2. Unplug, start the flasher, then replug to catch the bootloader window.
3. BOOT0 with a 3.3 V serial adapter.

Stop and report the flasher output before trying anything else.

**Not in H1 (next checkpoint, after H1 passes):**
- V7 energy survey, which needs your transmitter on;
- the Sonoff check that the IRX4 emits nothing;
- H4–H9 reception, timing and USB load;
- V8, the full guided session.

## Outstanding validation items carried into H1

- `test_irx4_firmware_sim.py` was **skipped** in Codex's Windows environment (no C compiler there). That is an open
  item, not a pass. In this Linux workspace it runs and passes with gcc at the same firmware source; that does not
  substitute for running it in the Windows build environment.
- "No warnings" is not established: the board recipe compiles with `-w`.
- Command parity across firmware, host and simulator (11 verbs, Codex) says nothing about timing, RSSI calibration,
  USB loss or CYRF reception on hardware.
