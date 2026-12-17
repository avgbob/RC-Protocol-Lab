# F35 hop-order diagnostic: install and operate (bench only)

**Bench only.** Motors physically disconnected, props off. The diagnostic sends throttle 0 in every packet, but it is not flight firmware. Re-flash V11 when finished.

## Files

| File | Use |
|---|---|
| `HOPDIAG31_USB.bin` | **Recommended (3.1).** Autonomous diagnostic with a radio summary, plus a passive machine-readable log on the module's native USB port. Mode X uses frequency-matched controls; Mode M has the isolated variant. |
| `HOPDIAG31.bin` | Same without USB logging (radio summary only) |
| `HOPDIAG3_USB.bin`, `HOPDIAG3.bin` | Version 3, preserved unchanged: anchor-only X controls, no isolated M |
| `f35hd.lua` | Radio script for the Taranis Q X7 (128×64), telemetry screen |
| `tools/hopdiag_host/f35hd_logger.py` | Passive PC recorder. It never sends anything. |
| `tools/hopdiag_host/f35hd_analyze.py` | Independent offline analysis and cross-check |

Flash a `.bin` the way the earlier diagnostic builds were flashed: Flash Multi on the PC with the IRX4 Plus on USB, or the radio's "Flash external module" from the SD card. Nothing in this kit flashes automatically.

## Radio setup (once)

1. Model: external module MULTI, protocol **SGF22**, subtype **F35**, channel order AETR. Throttle stick low.
2. Mixes, each weight 100 %, offset 0, no curve:
   - CH14 source **GV7**
   - CH15 source **GV8**
   - CH16 source **GV9**
3. Copy `f35hd.lua` to `/SCRIPTS/TELEMETRY/`. In the model's DISPLAY page, set a screen to Script → `f35hd`.
4. With the module on and the aircraft bound, open Telemetry → **Discover new sensors**. AccX, AccY, AccZ and Curr must appear.
5. Open the script screen (long press PAGE). The header shows `CALIB..` until the MAGIC record has been decoded, then `LINK`. If it stays at `CALIB..`, select **CALIB** on the setup page.

Pages: SETUP → RUN → TRIALS → PER CANDIDATE → RESULT → CELLS. Use the wheel or +/− to move, ENTER to edit or confirm, EXIT to leave edit mode.

## PC logging (USB build)

1. Connect the IRX4 Plus USB port to the PC. Find its COM port in Device Manager (a "Maple" / USB serial device, separate from the radio).
2. `py -m pip install pyserial` (once), then:
   `py f35hd_logger.py COM5 --dir logs`
3. Leave it running for the whole session. It writes `logs\f35hd_<date>_<time>.lines` (plus `.raw` with PC timestamps) and never overwrites an earlier log. Every 10 s it prints its line count, checksum errors and sequence gaps. Stop it with Ctrl+C.

The firmware does not need the PC. If the PC is disconnected or the logger is stopped, the run continues and its lines are dropped (counted in the next `H` line). The radio summary is unaffected.

## Running a program

On SETUP set **Mode**, **Ident**, **Rounds** (and **Order** for M), then **START**. The firmware binds each identity itself and runs the whole program. It repeats invalid trials (up to three attempts) and skips an identity whose acquisition fails three times. It pauses only if two identities in a row fail, which means the aircraft is off. Re-binding may need the aircraft power-cycled: the RUN page then shows `BIND: CYCLE AIRCRAFT`.

Suggested order, for one bench session (times simulated at the default reply rate):

| # | Mode | Ident | Rounds | Time | Question |
|---|---|---|---|---|---|
| 1 | **F FULL** | (fixed) | 10 | ≈ 40 min + 7 binds | stock baselines 92/B1 plus discriminators for all 5 rows, 6 orders each, randomized, then reacquisition probes |
| 2 | **X TX/RX** | REFS 92+B1 | 4 (3.1; max 4) | ≈ 10 min | does the receiver emit anything off the anchor, after a packet on another channel? retune path check |
| 3 | **S SUPPR** | REFS 92+B1 | 8 | ≈ 6 min | does suppressing a neighbour's packets change anchor telemetry, differently for the two factory directions? |
| 4 | **M TIMEMAP** | REFS 92+B1 | 4 (Order TBL), M var **continuous** | ≈ 7 min | after a confirmed reply, which neighbour answers, when, and does that match each stock transmitter's direction? |
| 5 | **M TIMEMAP** | REFS 92+B1 | 4 (Order TBL), M var **isolated** | ≈ 7 min | the same with the intervening transmissions suppressed: elapsed time vs packets heard in between. Analyse 4 and 5 together: `f35hd_analyze.py LOG4 LOG5` |

Use TBL (the V11 table order) for M and X: it is neither ascending nor descending, so the base traversal favours neither direction.

**Minimum rounds:** A, B, D, F, S ≥ 6; C ≥ 10; E ≥ 8; X ≥ 3; M ≥ 2.

**Maximum:** one identity's trials (both passes) must fit 192 stored trials with room for repeats. For example, X allows at most 4 rounds in 3.1 (7 in 3); otherwise START is refused with `TOO MANY TRIALS`.

**REFS** (both stock identities) is accepted only for X, S and M (`BAD CFG` otherwise).

## Afterwards

1. Stop the logger, then run:
   `py f35hd_analyze.py logs\f35hd_<...>.lines`
   It writes `report.txt` and CSV tables (trials, windows, probes, cells, contrasts, verdicts) next to the log. The last line must read `ANALYZER CROSS-CHECK: PASS`: every trial rebuilt from its slot records, every contrast and verdict reproduced. `FAIL` means the firmware's summary and the raw records disagree. Keep the log and report it.
2. **OWN ID** on SETUP rebinds the module's normal identity. Then re-flash the V11 release.

## Reading the results

Every result describes the **receiver**. Better telemetry under one order does not show that the factory transmitter uses that order. The RESULT page and `report.txt` keep inconclusive outcomes as inconclusive.

| Verdict | Means |
|---|---|
| A VALIDATED | Telemetry prefers ASC for 08 00 92 and DSC for 08 00 B1: the stock directions. Only then can B or F tell anything about other identities. |
| A GENERIC / NOT VALIDATED | Telemetry cannot recover the known factory directions. Do not use B for the parity/row question. |
| B FAVOURS PARITY / ROW / NEITHER / INCONCLUSIVE | Discriminators (rows 0–4) follow one rule, neither within ±3 pp, or no decision |
| X OFF-ANCHOR REPLIES | Replies in a TX/RX cell beyond its control (3.1: same slot, same frequency, TX suppressed; Bonferroni over 15 cells). The CELLS page shows which cell (`Ct..` = control). **Cross-channel reception of an ordinary reply remains an alternative explanation.** The analyzer report states it for each responsive cell. |
| X NO OFF-ANCH REPLIES / INCONCLUSIVE | Nothing heard above 2 % (one-sided 95 %) in any cell, or neither shown. **No replies is not evidence that packets were not accepted.** |
| X retune ok / ? / DEFICIT | 3.1: the detour retune path is at most 10 pp worse than the normal path (one-sided 95 %) / undetermined / significantly worse. 3: equivalence within ±5 pp. |
| S FLIPS WITH FACTORY DIR | Suppressing the descending vs ascending neighbour changes anchor success with opposite signs for 92 and B1. The response tracks the stock direction. About 1 null session in 10 claims some S effect (FLIPS or SAME), so **repeat the S session**: two agreeing sessions are needed. |
| S SAME EFFECT / NO EFFECT / INCONCLUSIVE | Same sign for both, equivalent within ±3 pp, or undecided |
| M MATCHES / CONTRADICTS FACTORY DIR | Neighbour replies after an accepted packet favour the ascending neighbour for 92 and the descending one for B1 (or the reverse) |
| M SAME DIR BOTH / NO NEIGHBOUR REPLIES / INCONCLUSIVE | Generic direction, no neighbour above 3 %, or undecided |

Only "MATCHES FACTORY DIR" (M) or "FLIPS WITH FACTORY DIR" (S) would mean a measurement carries information about factory traversal. Even then, that holds for these two identities only. Applying it to other rows needs a stock capture of those rows.
