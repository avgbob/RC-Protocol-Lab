# Operator requirements (revision 2, corrected)

**Who does what:**
- Nothing in this file runs by itself. Claude puts a request file into `hdbridge\requests` only at a checkpoint, after your "go".
- Claude never flashes. Every flash is done by you.
- Stage 3 is **not** part of this campaign. It needs your separate approval after you have seen Stage 2's results.

**Order of the campaign:** S1.0 identity check and Stage 2 run first on HOPDIAG, then Stage 1 on the production V13, then the normal firmware is restored.
- This uses the same three flashes as the original order (r6 → HOPDIAG → V13 → normal, instead of r6 → V13 → HOPDIAG → normal).
- It lets HOPDIAG measure the identities *before* Stage 1 depends on them.

## Standing safety (every step)

- **Motors physically disconnected** (EDF unplugged) before the aircraft battery goes in, for the whole campaign.
- **Radio throttle at minimum** whenever the aircraft is powered, except for the brief activation blip in Stage 1 (return to minimum at once).
  - HOPDIAG refuses START and INIT unless the throttle is low.
  - HOPDIAG's interlocks (radio throttle interlock, 20 % cap, 15 s window, idle-only INIT) are unchanged.
- **Activation:** the aircraft's surfaces respond only after a small throttle input. This is needed after every bind **and after every aircraft power cycle**.
  - Under HOPDIAG, the proven `bindid` procedure sends the module's own small throttle step.
  - Under V13 and the normal firmware, you give the blip with the radio.
- Questions in the hdagent window (power cycle, motors disconnected, YES) are answered **only by typing in that window**.
- **Abort** (unplug the aircraft battery; Claude places STOP in `hdbridge\requests`) if any of these happens:
  - a motor is found connected;
  - the aircraft beeps or behaves unexpectedly;
  - smoke or heat;
  - you are unsure.

## Equipment and files

| Item | Check before starting |
|---|---|
| IRX4 Plus in the Q X7, USB to the bench PC | It currently holds the r6 calibration build |
| Q X7 | The normal F35 model. You will read its RX number (= **n0, measured**) |
| SAYZON F-35 | Motors disconnected, battery charged |
| `f35bridge\hopdiag341\bin\HOPDIAG341_USB.bin` | SHA-256 begins `b543dba4` |
| `f35bridge\F35_V13\F35_V13_AETR.bin` | SHA-256 begins `3276faf4` |
| Normal firmware to restore at the end | **You name it at checkpoint 5.** On the bench now: V11 release `F35_V11_AETR_reference.bin` (`c47958a6…`), production V13 `F35_V13_AETR.bin` |

## Checkpoint 1: flash HOPDIAG, start the agent (about 2½ min)

1. Flash `HOPDIAG341_USB.bin`.
2. From `f35bridge\hopdiag341\host_r3`, run `python hdagent.py COM<n> --name bench-<date>-s2`.
3. Tell Claude the COM port is open.

## S1.0 identity verification (about 4 min; aircraft OFF)

4. Read the RX number of the normal F35 model and tell Claude: this is n0.
5. With RX number n0 set, wait 40 s and say "n0 set". Claude reads the identity from HOPDIAG's H record.
6. Repeat for n0+1, n0+2, n0+3 (and n0+4 if Claude asks).
   - If the identity does not change after an RX change, switch the radio off and on, then wait 40 s.
7. Set the RX number back to n0.
8. Claude reports each identity, its selector and which RX numbers Stage 1 will use (rule in PREREG_S1).

## Checkpoint 2: Stage 2 prelude (about 2 min)

9. After your "go", Claude queues `S2_blackout_clock_v2_0_prelude`. This is the proven 17 Dec bind and initialisation (`r30c`):
   - `bindid 92`: the window asks you to unplug the aircraft battery, wait 5 s, plug it back in and answer YES. The module sends its own small throttle step (bind confirmation and activation).
   - Then a 20 s LIVE link check.
10. Claude checks that LIVE showed replies and the module is bound and idle. If not, step 9 is repeated. There is no new procedure.

## Checkpoint 3: Stage 2 main (about 10½ min)

11. After your "go", Claude queues `S2_blackout_clock_v2_1_main`: 24 sessions.
    - **Do not touch the radio or the aircraft** while it runs.
    - Claude reports progress from `hdbridge\status.json`.
12. At the end, the firmware defaults are restored (`tmap 9 9 9 9`, `sr 504 0 0 0`). Unplug the aircraft battery.
13. Claude copies the raw log and the bridge result under new names and runs the scoring:
    - `f35sr_gapscan.py` → `f35b_trials.py` → `f35b_report.py`;
    - **Stage 2 results are reported before anything else happens.**

## Checkpoint 4: Stage 1, production V13 (about 7½ min including the flash)

14. Flash `F35_V13_AETR.bin`. Close the hdagent window first; the production firmware has no console.
15. Run S1.1–S1.4b exactly as in PREREG_S1, at the RX numbers from S1.0:
    - radio at RX number → plug in the aircraft → Bind → activation blip → telemetry → sticks.
    - After the S1.4a power cycle: blip again, no rebind.
    - S1.4b: note whether a blip was needed.
16. Claude states PASS / FAIL / INCONCLUSIVE per check.

## Checkpoint 5: restore normal firmware (about 3½ min)

17. **You name the normal firmware.** Claude confirms its SHA-256 against the bench copy.
18. Flash it, and set the F35 model's RX number back to n0.
19. Bind at n0 (plug in the aircraft → Bind → blip), check the surfaces and telemetry briefly, then unplug.
20. Claude records the final module firmware (name and SHA-256) and the RX number in the campaign log.

## Wall-clock budget

| Step | Minutes | Basis |
|---|---|---|
| Flash HOPDIAG + start hdagent | 2.5 | Estimate |
| S1.0 identity (4–5 RX numbers × about 50 s) | 4.0 | H record every 30 s + operator change |
| Stage 2 prelude + check | 2.0 | `r30c`: `bindid` 36.8 s, LIVE 20 s |
| Stage 2 main, 24 × 25.8 s + host | 10.5 (worst 11.3) | E2 timings (session overhead 5.6 s, trial 5.04 s) |
| Flash V13 | 2.0 | Estimate |
| Stage 1 checks (blips included) | 5.5 | Estimate |
| Restore normal firmware + bind check | 3.5 | Estimate |
| **Bench total** | **≈ 30** | of which about 6 min is flashing (3 flashes) |
| Scoring after Stage 2 | ≈ 3 | Not bench time; done before Stage 1 continues |

**Why this is over the 15 min target:**
- **Three flashes (about 6 min) are unavoidable:** the diagnostic firmware, the production binary and the normal firmware are three different images.
- **Identity verification (4 min) was added on request.**
- **Stage 2 is the smallest schedule that meets its goals.** The essential test work (S1.0, Stage 2, Stage 1) is about 22 min.

A lean Stage 2 variant (6 blocks) would save about 2½ min; it is not recommended (PREREG_S2 §5).
