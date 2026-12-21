# Historical hardware evidence

Re-read of the preserved bridge tree, not of the earlier summary. The log is `f35bridge/hopdiag33/lab/bench-1217-v33/raw_20261217_123617.log` inside `research/F35_SGF22_FINAL_20261217/raw/f35bridge_tree_20261217.tar.xz`.

| Item | Value |
|---|---|
| Log sha256 | `64d16c74985d448fb97f2bbc359d0830792f7c4790c9a2b940f7bbbe75c814c5` |
| Log size | 75,109,087 bytes, 422,484 lines |
| Image named by the session | HOPDIAG 3.3 USB, bin sha256 `db8c08b5d2130b391d7334c097f1dcdeb00e874528aed2adec7dfbed5c940fd6` |
| First lines | 2026-12-17T17:36:17Z, `Z,... OK, hopdiag 3.3-usb` |

Parser: `repro/analyze_evidence.py hopdiag33`. Output: `logs/hopdiag33_reanalysis.json`.

## What was counted

`O` records are sparse (1,403 in this log), not one per slot. An event here means an `O` deviation greater than 30000 µs. There are 4.

`W` records (206,451) carry a module timestamp in the field after the eight small integers. Consecutive timestamps differ by 31760 µs in 96,829 tours, 31761 in 48,773, 31759 in 48,686. That is the normal tour. File order was used. Sorting the `W` records by their tour index and subtracting across a counter reset was not.

## The four events

| O slot | Deviation (µs) | Previous O deviation | Sum | Slot mod 8 | Previous mod 8 |
|---:|---:|---:|---:|---:|---:|
| 867696 | 32443 | 324 | 32767 | 0 | 7 |
| 876592 | 32441 | 327 | 32768 | 0 | 7 |
| 928952 | 32442 | 326 | 32768 | 0 | 7 |
| 1047365 | 32441 | 326 | 32767 | 5 | 4 |

Every sum is one timer revolution, to the recorded microsecond (32767 or 32768). That is the observation. It is not a proof that `CC1IF` was cleared.

The revolution-sized **tours** (W timestamp delta in 60–70 ms) are exactly four, and they are the only ones:

| Tour delta (µs) | Previous tour | Next tour |
|---:|---:|---:|
| 64204 | 32085 | 31760 |
| 64202 | 32087 | 31760 |
| 64202 | 32086 | 31760 |
| 64201 | 32086 | 31761 |

Previous-tour excess over 31760 plus this tour's excess over 31760 is again 32767 or 32768. The following tour is an ordinary 31.76 ms tour. File order contains **no** tour delta in `[0, 20000)` µs, so this log does not show a catch-up burst. An earlier write-up reported one tour under 20 ms; that count is not reproduced by walking the file in order. It is not used.

Three of the four O events are slot `mod 8 = 0` after a slot 7. The fourth is slot `mod 8 = 5`. "Always the tour boundary" is not what the four rows say.

## What this is, and is not

| Kind | Statement |
|---|---|
| Observed | Four O deviations above 30 ms, each summing with the previous O deviation to 32767 or 32768 µs. Four tours of 64.201–64.204 ms, each between a ~32.086 ms tour and a normal tour |
| Not observed | The value of `TIM2_SR`, `CCR1` or `CNT` at the clear. No register trace exists |
| Not a rate | 4 events in this log, 0 in the other nine `raw_*.log` files of this tar that sit under `hopdiag3*`. Those other logs are shorter and are whatever the bridge tree kept. Zero there is not a failure rate and not evidence the other images are immune |
| Emulator | Not used for these four rows. Do not quote the old 34/288 figure next to them |
| Alternative | A blocking delay of length `32768 − L` µs at the same point would print the same sum. The upstream scheduler has no such delay. HOPDIAG's in-callback job budget is commented as about 0.5 ms, which cannot by itself be a 32 ms stall. That makes the stall story weaker. It does not exclude a bug in the HOPDIAG callback that blocks for that long. The signature is specific; the mechanism is still an inference |

The permanent phase shift follows from 16-bit deadline arithmetic: once a revolution is inserted, both ends of the next tour move together, so the next delta is normal. That is consistent with USA-A. It is also what a one-shot 32.768 ms stall would do. The narrow preceding lateness (324–327 µs) fits a deadline that landed on the clear after a deterministic extra few hundred microseconds. It was read off the four rows after the fact. It is not a pre-registered hypothesis and it is not given a p-value here.

## The 14 images, instruction sequence only

Disassembled with capstone 5.0.6 from the ELFs next to the bins. Full rows in `logs/image_sequences.json`.

All of HOPDIAG 3, 3.1, 3.2, 3.3, 3.4, 3.4.1, each plain and USB (12), plus V11REF and R2: `str` to `CCR1+0x34`, `movw #0x1e5d`, `str` to `SR+0x10`, then reload `CCR1` and `CNT`. None of them has `diff == 0` as its own late path.

That shows the code path was in the firmware that produced the log. It does not show the path was taken on those four tours.

Lab TFIX1 is the opposite order and does have the `diff == 0` path. It is not one of the 14 and it was not on the air for this log.
