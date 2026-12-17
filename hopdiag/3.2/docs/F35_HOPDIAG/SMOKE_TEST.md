# HOPDIAG bench smoke test and factory-order gate (≈ 20 min, before the 40-minute Mode F)

Firmware, SHA-256 (check before flashing):
- **3.1 (recommended):** `HOPDIAG31_USB.bin` `7ab9c769cbe607eb674f6406c86fd68b7ecee3785932e30a8e6c68e39679309e`. The logger's `H` line shows `hopdiag 3.1,hopdiag31-usb`.
- **3 (preserved):** `HOPDIAG3_USB.bin` `94ca9c03a8b261a775ff775a55e28bcd5219c33c85228b447bfc3c6cfc9d24c9`. `H` line `hopdiag 3,hopdiag3-usb`.

**Before you start:** motors physically disconnected, props off. Aircraft on the bench about 1 m from the module and bound to the module's normal identity (as with V11). Radio set up as in `OPERATING.md` (SGF22/F35, GV7–9 → CH14–16, script on a telemetry screen). Throttle stick low throughout.

## Part 1: smoke test (≈ 6 min). Stop at the first failure.

| # | Do | Pass | If it fails |
|---|---|---|---|
| 1 | Plug in the module's USB. Start `py f35hd_logger.py COMx --dir logs`. Power the radio. | Within 30 s the logger shows an `H` line with the version above. Its status line reports 0 checksum errors. | No lines: wrong COM port, or the USB build was not flashed. |
| 2 | Open the script screen. | Header goes from `CALIB..` to `LINK` within about 10 s. Telemetry list has AccX, AccY, AccZ, Curr. | Run Discover new sensors, then select **CALIB**. |
| 3 | SETUP: Mode **LIVE**, Ident **OWN**, Order **TBL 0213**. | After each change the RUN page shows `cmd n ok`, with no `...` lingering. | Check that the GV7–9 mixes are 100 % with no offset. |
| 4 | **START**. Watch RUN for 60 s, then **STOP**. | State goes ACQUIRE → LIVE within about 10 s. `live` reads a few tens of %. `ref ch` is one of the identity's four channels and stays the same. | No replies: aircraft not bound to OWN. Bind it once with V11's procedure, or select **OWN ID**. |
| 5 | SETUP: Mode **X TX/RX**, Ident **OWN**, Rounds **3**, START (≈ 2.5 min). | Runs to DONE with no PAUSE. This exercises every new RF path: retune, suppression, the detour control and the mid-window check. | — |
| 6 | Read the last `H` line in the log, or the logger's console. | Overruns 0, TX timeouts 0, drops 0. | Overruns > 0 with the logger running: repeat step 5 with the logger stopped. If they disappear, USB is the cause; use `HOPDIAG3.bin` for the investigation. |
| 7 | Stop the logger. Run `py f35hd_analyze.py logs\f35hd_<...>.lines`. | Last line `ANALYZER CROSS-CHECK: PASS`. Status: X session **COMPLETE**, LIVE session **NOT RECONSTRUCTED** (expected). The X session shows anchor replies via the detour close to normal. | Keep the log and report the mismatch. |

Step 5 with 3 rounds is a smoke test, not a result. With 3.1 the RESULT page should already show `retune ok`. On 3, three rounds usually leave the retune check "undetermined"; it is enough that the detour rate is not far below normal.

## Part 2: factory-order gate (≈ 7 min + 2 binds)

Restart the logger. SETUP: Mode **A REF**, Rounds **12**, START. The firmware binds 08 00 92 and then 08 00 B1 itself. If RUN shows `BIND: CYCLE AIRCRAFT`, power-cycle the aircraft; the bind continues.

| Mode A result | Meaning | Next |
|---|---|---|
| **VALIDATED** | Steady-state telemetry prefers ascending for 92 and descending for B1, the known factory directions. | Mode F (40 min) is worth running: its discriminator part can then speak to the parity/row question (as receiver preference). |
| **GENERIC** or **NOT VALIDATED** | Telemetry does not recover the known factory directions. The 15 Dec bridge session (no table/ascending difference) makes this the likelier outcome. | **Skip Mode F for the rule question**: its discriminator verdict would not be interpretable. Go to the receiver-interrogation routes, which test the factory directions differently: M REFS (≈ 7 min), S REFS twice (≈ 2 × 6 min), X REFS (≈ 9 min). |
| **INVALID** | Too few valid trials (overruns, migrations, binds). | Fix the bench first. The analyzer report lists the invalidation reasons. |

Run `f35hd_analyze.py` on the Mode A log as well. Its verdict line must say `agree`.
