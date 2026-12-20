# SAYZON Recorder 0.5.3 correction candidate: offline regression

Branch: `codex/recorder-052-correction`. Source base: `63c8ff0a` (the exact
0.5.2 candidate source). Duet Stage 1 and Stage 2: `2fe1726`, `407bdfa`,
cherry-picked in full. Receiver firmware: the unchanged, byte-verified 0.3.1
image (`d852e201b1afcae492f6a38d81d88d95423b6fec57dd28274f92416e846c0790`).

Candidate package: `build/recorder-correction-final-v8/SAYZON-Recorder-0.5.3-candidate.zip`,
SHA-256 `e48c2a59e77905c20a56c21eaa54731db10a44a64b8d51b3e4c15b6dd0b0349e`.
It contains one launcher, the existing recovery instructions, the unchanged
receiver image, and the capture pipeline. The collection export includes
`raw_store.jsonl` and `bind_transition.json` when a live raw store exists.
Two builds from the same checked-out tree and firmware image produced the
same ZIP SHA-256.

## Reproduced defects and corrections

| Evidence | Old recorder | Candidate | Status |
|---|---|---|---|
| Duet simulated 8.3 s host stall, 150-400 frames/s | Module USB ring dropped 231,030-295,470 bytes depending on host buffer | Continuous reader stored all 8,000/8,000 frames, `usbdrop=0` | Simulated proof of code path |
| Duet boundary simulation | Old action window included 349/1,266 pre-prompt frames (28%) | Module-clock action segment included zero pre-prompt frames | Simulated proof |
| Original P-51 R1/R2 retrospective replay | Old action spans: median 18.69/15.51 s; 40%/44% of frames pre-prompt | 30/14 rebuilt action segments had zero pre-prompt frames and RF spans no longer than requested | Retrospective, not a new hardware capture |
| 0.5.2 contributor display | A capture with module USB loss could still say “Good recording” | The contributor view marks loss, missing counter bracket, incomplete action, malformed line, timestamp reversal or disconnect as integrity unresolved | Focused seven-case gate test |
| Stock P-51 R2 A048 | One empty ACK 480 us after A0; two further observed A0; nine observed A1; one 51 response | Dedicated analyzer reports each separately, with A1 total as a lower bound and a missing-slot candidate explicitly inferred | Frozen physical fixture replay |
| Stock P-51 R2 A079 | Same-channel short/long gaps 3,974/27,876 us | Complete revisit candidate 31,850 us; eight-slot candidate 3,981.25 us, reported separately from bind cadence | Frozen physical fixture replay; clock uncalibrated |
| Stock P-51 R2 A048 + A079 | A0 cadence 15,917 us; four operational slot candidates total 15,925 us | Difference -8 us, shown as a descriptive comparison of separate capture intervals | Neither equal scheduling path nor external clock accuracy is assumed |
| P-51 phase-inconsistent ch20/37/53 | CRC-valid receptions could appear in raw channel lists | Once a family prediction is corroborated on the air, only its channels enter the guided ranking; other receptions remain reported | Focused ranking test; exact artifact mechanism unresolved |

`test_contrib_recorder.py` passed (0 failures; 149 stored acquisitions and 25 armed action steps). `test_runner_handles.py` cannot run on Windows because its emulated serial port requires POSIX `os.openpty`. Duet's `test_ng_reader.py` and `test_ng_readerlink.py` pass. `test_ng_segments.py` passes on Windows when the virtual stream is accelerated 5x instead of 20x; the 20x stress case timed out awaiting an `info` reply on this host, so it is not used as a hardware conclusion. `test_recorder_integrity_gate.py` and `test_ng_transition_p51.py` pass.
`test_ng_channel_validation.py` and `test_recorder_raw_export.py` also pass.
`test_recorder_reconnect_store.py` verifies that runner recovery reuses one
reader and raw store while rechecking the receiver identity; it does not
simulate a physical USB unplug.
The extracted-package test completed with zero failures on the first 0.5.3
candidate: browser workflow, one ZIP export, firmware/EdgeTX checks, F35 S03,
P050/P051, ACK-heavy frame scoring, continuous capture and contributor suites.
The final ZIP includes later focused transition and channel-ranking changes;
its 1,675 member checksums and the focused tests passed. The full extracted
package workflow was not repeated after those changes.
On the final source, `test_contrib_scan.py` and `test_frame_classes.py` both
passed with zero failures after the channel-ranking change. A second run of
`test_contrib_recorder.py` was stopped as redundant after its extracted-package
run had passed; it is not counted as a final-source pass.
The older `test_c1_hw_p51.py` full-protocol reanalysis was stopped after its
hash and identity checks: Stage 2 already replayed both original exports and
the focused transition test exercised their bind frames. That stop is not a
pass for the full test.

## Integrity accounting

The exported `raw_store.jsonl` keeps every received line, host-time mark,
partial line and link event. Capture evidence reports module `usbdrop`,
firmware `drop`, FIFO `ovf`, malformed records, undecodable-byte records,
timestamp reversals, partial lines, disconnects, receiver coverage and the
module-clock boundary uncertainty independently. A module counter without a
bracketing pair is *unknown*, not zero. The serial protocol provides no
host-driver overrun counter or line sequence number; `host_drops` is explicitly
unknown rather than inferred from RF silence.

## Limits of the candidate

The transition export is bounded to bind-channel observations and early
post-A1 frames. It reports A0/A1 cadence, ACK delay, post-ACK A0 count,
confirmation responses, observed versus response-aligned inferred versus
unknown confirmation slots, first observed control time and hop position, and a
same-channel complete-revisit timing candidate when enough control frames
exist. Its host-relative clock fit reports rate and uncertainty separately
from bind cadence; there is no external RF clock calibration. A first observed
control frame, if found after retuning, is an upper bound on the start delay.
The analyzer does not claim to prove reply
direction or exact A1 count when lines were lost. The current hop inventory
already scores the operational payload class and groups adjacent channels;
the four P-51 channels and traversal remain independently established by the
published forensic report, not by new hardware validation of this candidate.
This correction does not claim an independent host-drop count, an externally
calibrated RF clock, or complete automatic hop traversal reconstruction.

The candidate is for offline/package review. No hardware was flashed, no RF
was transmitted, and no release or merge was made.
