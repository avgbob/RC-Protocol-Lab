# Operator validation: R2 consolidated bench image

**Image:** `P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin`, 63,060 bytes, SHA-256 `e41004b8e0a93db663ab6face0e4a4c754fa98b18d29dbd6f3e4f7fd675652e4`.

**Status:** bench-only, unvalidated. One flash. No flight testing.

**What changed from 6673e126.** The image differs by one byte: the SGF22 protocol-table entry now advertises the **Option** field (OPTION_OPTION). The instructions are identical (`BUILD_FIDELITY_AUDIT.md` §5). The earlier image hid the field because the build pipeline never compiled the `Multi_Protos.ino` change; it was not an EdgeTX fault.

**What stays valid.** The 6673e126 transmitter-only results were all measured with the option-independent code. R2 runs the same instructions:
- service maximum 214–216 µs;
- lateness 5 µs;
- 0 callbacks at 25 µs or later;
- 0 gaps or overflows;
- backlog recovery and tail verification OK;
- RX07 identity 090013.

Re-run A-1 on R2 to confirm this on the actual image. The option-dependent steps A-3, A-4 and B-1 (logging off) run here for the first time.

The safety rules, the Q X7 setup and Stages A–D are those of `../consolidated-build/OPERATOR_VALIDATION_CONSOLIDATED.md`. Run every command **from this directory**: the recorder here checks the R2 hash, and the one in `consolidated-build` checks 6673e126. Keep the 6673e126 image as the known historical baseline and the known-good module firmware for restoration.

## 0. Get and check the files (PowerShell)

```powershell
Set-Location .\p51-v13\consolidated-build-r2
(Get-FileHash .\P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin -Algorithm SHA256).Hash.ToLower()
Get-Content .\EXPECTED_SHA256.txt
(Get-Item .\P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin).Length
py -3 ..\tools\inspect_protocol_table.py - .\P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin
py -3 .\bench_recorder.py --help
```

**Pass:**
- the hash equals `e41004b8…52e4` and `EXPECTED_SHA256.txt`;
- the size is 63,060;
- the decode prints `"optionName": "OPTION_OPTION"` and `"raw": "61510e01086c0d01081608793f0008c1570008"`.

**Stop if any of these fails.** Do not flash.

Flash the module with your usual method. Then power-cycle the Q X7 with the module fitted, so that it reads the module's protocol list again.

## Stage 0: Option field (new; aircraft off, External RF off until 0-3)

| Step | Action | Pass |
|---|---|---|
| 0-1 | Model page: External RF = MULTI, protocol SGF22, subtype F35, channel order AETR. | An **Option** field is shown for SGF22. |
| 0-2 | Set Option = 0, RX = 07. | Option shows 0. |
| 0-3 | Start the recorder, then turn External RF on within 10 s: `py -3 .\bench_recorder.py --port COM4 --rx 7 --seconds 30 --out .\captures\R2-0-opt0` | A-1 pass criteria of the consolidated procedure. **Every LOG_METRICS line has c = 0**: this is the option value the module received. |
| 0-4 | External RF on. Set Option = 5, then start the recorder: `py -3 .\bench_recorder.py --port COM4 --rx 7 --seconds 15 --out .\captures\R2-0-opt5` | LOG_METRICS c = 5. Recording stays on (only 1 disables it). This proves that the value set on the Q X7 reaches the module. Set Option back to 0. |

**If 0-1 fails (no Option field on R2):**
- Stop. Do not run Stage A.
- Report: the step 0 decode output, the EdgeTX version, a photo of the model page, and whether the radio was power-cycled after flashing.
- Do not attribute this to EdgeTX until the decode result has been checked.

**If 0-3 or 0-4 shows a c value different from the value displayed:** stop and report both captures.

**Optional, for the historical record.** In the 6673e126 captures already taken, the LOG_METRICS c field shows which option byte the module received while the field was hidden.

## Stages A–D

Run them as written in `../consolidated-build/OPERATOR_VALIDATION_CONSOLIDATED.md`, with these differences:
- Every command runs from `consolidated-build-r2`. The recorder and `analyze_capture.py` here are the same tools; only the image name and hash differ.
- **A-1** is already covered by 0-3.
- **A-3, A-4 and B-1** set the Option field on the Q X7. They were not possible with 6673e126. Their pass criteria are unchanged.
- The acceptance criteria (L-1…F-1) and the Stage D preconditions are unchanged.

## What to return

For each capture:
- the whole `--out` directory;
- the R2 hash line printed in step 0;
- the EdgeTX version;
- whether the Option field was visible.

No result from this procedure is a hardware validation until those captures have been reviewed.
