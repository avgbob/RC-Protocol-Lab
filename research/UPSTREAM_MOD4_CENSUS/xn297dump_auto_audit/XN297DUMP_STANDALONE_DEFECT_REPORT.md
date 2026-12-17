# XN297Dump AUTO mode: two defects in the "Channel order:" summary

Scope: upstream `Multiprotocol/XN297Dump_nrf24l01.ino`, AUTO sub-protocol, Phase 3 ("Identifying RF channels order") and the `Channel order:` summary it prints.
Source inspected read-only in the upstream clone: `190ebaef`, its parent `e05bc7c4`, and master `85810ab2`. No upstream code was modified.
Evidence comes from the audited capture corpus (tracked repo captures + documented upstream GitHub attachments indexed in `corpus_inventory.csv` and `XN297DUMP_AUTO_DEFECT_AUDIT.csv`). No new captures were collected.
Reproduction of Bug 2: `python3 research/UPSTREAM_MOD4_CENSUS/xn297dump_auto_audit/reproduce_190ebaef_summary_omission.py` (pass `--attachments-dir <dir>` for the full 42-session post-`190ebaef` replay; omit it to run the 30-session repo-only subset).

| | Bug 1: Phase-3 `packet_count` carry-over | Bug 2: index-0 omission in the summary |
|---|---|---|
| Introduced | `86778c59` (2020-01-12, AUTO mode added) | `190ebaef` (2025-01-13) |
| Present in master `85810ab2` | yes | yes |
| Effect | a bogus first "Time:" sample can be recorded for the next channel pair; the summary sorts by each block's minimum, so one bogus sample can reorder the printed channels | the entry stored in `time_rf[0]` can be left out of the printed summary |
| Proposed fix | reset `packet_count = 0` on the Phase-3 timeout path | add `continue;` after `i=0;` in the summary loop |

---

## Bug 1: Phase-3 timeout does not reset `packet_count`

### Mechanism
In Phase 3 the tool alternates between the reference channel and one target channel:
- even `packet_count`: the received packet is on the reference channel and sets the time base; the radio then retunes to the target (master line 584-595);
- odd `packet_count`: the received packet is on the target; the interval is printed as `Time: ...us` and kept if it is smaller than the stored minimum (lines 584-590);
- a block ends normally when `packet_count > 24` (line 598; `> 6` before `02704205`), which forces the timeout and resets `packet_count = 0` (lines 600-601).

The per-block timeout path (master, lines 513-516):

```c
if(scan_counter>XN297DUMP_PERIOD_SLOW_SCAN)
{	// Scan frequencies
    hopping_frequency_no++;
    scan_counter=0;
```

This path moves to the next target without resetting `packet_count`. It is reached both after a normal end (where `packet_count` was already reset to 0) and when a block times out early. After an early timeout with an odd `packet_count`, the next block starts odd. (Note: a block that records zero samples before timing out does not *necessarily* leave `packet_count` odd—it leaves an odd count if a reference packet arrived before timeout, or retains an even count if no reference packet arrived at all.) Its first received packet, which is on the reference channel, is then treated as a target sample. The printed interval is the time from the start of the block to that first reference packet, not a reference-to-target interval.

The summary uses the minimum sample of each block (line 587 keeps the smallest value). A single bogus first sample that is smaller than the genuine samples becomes the block's minimum and can move that channel in the printed order.

Phase 2 has the corresponding reset. `0d97af5a` (2020-06-02, "XN297dump: Auto mode small fix") added `packet_count=0;` to the Phase-2 timeout path (master line 399). The Phase-3 timeout path was not given the same reset, in `0d97af5a` or in any later revision through `85810ab2`. Before `bb595822` the counter was `bind_counter`; the Phase-3 timeout path never reset `packet_count` under either name.

### Observed example (issue #542, CX-10 capture `542_hexwell_GiornoMessed_AUTO_dump.txt`, SHA-256 `fee3e0887c27f0b7...`)
```
L106  Keeping only RF channels with more than 14 packets: 55* 60 66 71
L122  Time between CH:55 and CH:60      -> 9 samples, block ends early
L132  Time between CH:55 and CH:66
L133  Time:  2636us                     <- first sample of this block; genuine samples are 38065 and 38044 us (L134-135)
L136  Time between CH:55 and CH:71      -> minima 8317 us
L148  Channel order:
L149  55:     0us
L150  66:  2636us
L151  71:  8317us
L152  60: 21423us
```
Block minima: 66 = 2636, 71 = 8317, 60 = 21423. The printed order is therefore 55-66-71-60. Without the 2636 µs sample the minima are 71 = 8317, 60 = 21423, 66 = 38044, which gives 55-71-60-66. Channel 66 has only two genuine samples.

Qualification: an earlier timing simulation reproduced the failure mechanism, the logged sample counts and the wrong summary, but none of the runs that matched both produced exactly 2636 µs (closest 3213 µs). The 55→60 block ending with an odd count is inferred from the early end and the off-pattern first sample; the firmware's `packet_count` is not logged.

### Corpus extent
Across 110 unique AUTO sessions, the Phase-3 carry-over is classified as Corrected traversal in 6 sessions and Strongly supported contamination in 10, with 12 more Suspected and 64 Insufficient evidence. The printed order changed in the 6 Corrected sessions, including captures outside the protocol family that supplied the example above.

One upstream channel array matches a carry-contaminated printed summary: `SGF22_nrf24l01.ino` lines 175-182 (`FORCE_SGF22_CX10_ORIGINAL_ID`, `0x37,0x42,0x47,0x3c` = 55,66,71,60). **This is the only verified affected upstream implementation identified in the audited corpus.** It is not a statement that no other upstream order was affected: 64 sessions have Insufficient evidence, and dumps that were never captured or archived are outside the corpus.

### Smallest proposed correction (not applied)
Add one line to the Phase-3 timeout path, matching Phase 2 line 399:

```diff
--- a/Multiprotocol/XN297Dump_nrf24l01.ino
+++ b/Multiprotocol/XN297Dump_nrf24l01.ino
@@ -513,6 +513,7 @@
 					if(scan_counter>XN297DUMP_PERIOD_SLOW_SCAN)
 					{	// Scan frequencies
 						hopping_frequency_no++;
 						scan_counter=0;
+						packet_count=0;
 						if(hopping_frequency_no>=rf_ch_num)
```

Secondary hardening only: replacing the per-block minimum with a median or another robust statistic reduces the effect of one bad sample, but it does not remove the bad sample. In the earlier simulation of the CX-10 capture, median selection alone still gave a wrong summary in 48 of 420 defective runs, while the `packet_count` reset gave 0 of 420 with either minimum or median. The reset is the primary correction.

---

## Bug 2: `Channel order:` can omit the entry in `time_rf[0]` (since `190ebaef`)

### What `190ebaef` changed
Before `190ebaef`, the Phase-3 reference was always `hopping_frequency[0]`, Phase 3 started at `hopping_frequency_no=1`, and index 0 was never a timed entry. `190ebaef` made the reference `hopping_frequency[compare_channel]`: the kept channel with the most Phase-2 packets, marked `*` on the "Keeping only" line. It also started Phase 3 at `hopping_frequency_no=0`. From then on, index 0 can hold a timed entry. That entry is the first kept channel when `compare_channel != 0`, or the reference's own self-block (`Time between CH:X and CH:X`) when `compare_channel == 0`.

The summary loop's restart was not adapted. Before `190ebaef` (parent `e05bc7c4`, lines 486-507): start `i=1`, inner search `j=2`, restart `i=0;` followed by `i++;`, which resumes at index 1, the first candidate. `190ebaef` shifted the start to `i=0` and the inner search to `j=1`, but kept the same restart, which now resumes at index 1 and skips index 0.

### Faulty code path (master `85810ab2`, lines 520-541; identical in `190ebaef`, lines 520-541, and in every later revision of this file on any ref)
```c
520  debugln("\r\n\r\nChannel order:");
521  debugln("%d:     0us",hopping_frequency[compare_channel]);
522  uint8_t i=0;
523  do
524  {
525      time=time_rf[i];
526      if(time!=0xFFFFFFFF)
527      {
528          next=i;
529          for(uint8_t j=1;j<rf_ch_num;j++)
530              if(time>time_rf[j])
531              {
532                  next=j;
533                  time=time_rf[j];
534              }
535          time_rf[next]=-1;
536          debugln("%d: %5luus",hopping_frequency[next],time);
537          i=0;
538      }
539      i++;
540  }
541  while(i<rf_ch_num);
```

1. `time_rf[k]` holds the minimum sample of the block for `hopping_frequency[k]`, or `0xFFFFFFFF` if that block recorded no sample. `time_rf[0]` is initialised to `0xFFFFFFFF` when Phase 3 starts (line 444).
2. On the first pass `i=0`. If `time_rf[0]` holds a sample, `next=i` makes index 0 a candidate, and the inner loop (line 529) replaces it only if some `j>=1` has a strictly smaller value. So index 0 is printed here only if it holds the smallest stored minimum (ties included).
3. After any entry is printed, line 537 sets `i=0` and line 539 increments it to 1. Every later pass therefore starts at index 1.
4. The inner search starts at `j=1`, so later passes never look at index 0 either.
5. `time_rf[0]` is therefore examined only on the first pass. If it holds a sample but is not the smallest minimum, it is never printed.

**Exact condition:** the `time_rf[0]` entry is dropped if and only if `time_rf[0] != 0xFFFFFFFF` **and** `time_rf[0]` is strictly greater than the smallest stored minimum of the timed entries.
- `compare_channel != 0`: a real hop channel (`hopping_frequency[0]`) is missing from the summary.
- `compare_channel == 0`: the repeated reference entry from the self-block is missing.

The entries that are printed keep their relative order.

### Minimal reproduction
Synthetic 4-channel input, kept channels `10 20* 30 40` (`compare_channel = 1`), block minima `time_rf = [3000, 9000, 1000, 2000]`:

| Loop | Printed summary |
|---|---|
| stock `190ebaef`/`master` | `20:0  30:1000  40:2000  20:9000` (channel 10 missing) |
| proposed fix | `20:0  30:1000  40:2000  10:3000  20:9000` |
| pre-`190ebaef` layout, same timings | `20:0  30:1000  40:2000  10:3000` |
| stock, with index 0 minimum changed to 500 | `20:0  10:500  30:1000  40:2000  20:9000` (index 0 kept because it is first) |

Real capture, QF009 SU35, issue #1103, `research/UPSTREAM_MOD4_CENSUS/NEWLY_RECOVERED_PRIMARY_CAPTURES/out_of_family_stock/1103_19653584_su35_planeoff.txt` (SHA-256 `71967e7f...`):
```
L88   Keeping only RF channels with more than 11 packets: 19 39* 59 79
      block minima: 19 = 11479, 39 (self) = 19470, 59 = 2525, 79 = 6274 us
L133  Channel order:
L134  39:     0us
L135  59:  2525us
L136  79:  6274us
L137  39: 19470us          <- channel 19 (11479 us) missing
```

### Corpus check
`reproduce_190ebaef_summary_omission.py` replays the translated loop on every post-`190ebaef` session in the audit table. The replay equals the printed `Channel order:` in all 42 replayable sessions; 3 sessions are skipped because no channel was kept. SHA-256 of each capture matches the audit table.

Index-0 target channel dropped (8 sessions, the rows flagged `index0_omitted_from_summary`):

| Session | Issue / product | Kept | Printed | With entry restored |
|---|---|---|---|---|
| 71967e7f | #1103 QF009 SU35 | 19 39* 59 79 | 39-59-79-39 | 39-59-79-19-39 |
| cbe3b291 | #1069 Park10 | 64 67* | 67-67 | 67-67-64 |
| 0d10b119 | #1069 Park10 | 64 67* | 67-67 | 67-67-64 |
| 25df258c#0 | #1069 Park10 | 66 67* | 67-67 | 67-67-66 |
| 64f72017 | #655 FMS T28 Dump3 | 27 42* | 42-42 | 42-42-27 |
| 025dea4e#3 | #1054 EAT15 | 45 51* 52 58 59 67 | 51-67-52-51-58-59 | 51-67-52-51-58-45-59 |
| 0bf45a20 | #1054 EAT15 | 44 45* | 45-45 | 45-45-44 |
| 1b1bffe6 | #1120 WPL | 12 29 42 61* | 61-29-42-61 | 61-29-12-42-61 |

Reference self-block entry dropped (`compare_channel == 0`, 7 sessions): 279d83a6 (#1149), 697d9250 (#1057), 0176ca62, 7a165c1d, 89d52849 (#1120), 7f6d5fd7 (#1062), fee3e088 (#542). In these sessions only the repeated reference entry is missing.

Index 0 is not always dropped when it is not the reference. In f7c82f38 (#1120, kept `12 29* 42 61`), channel 12 has the smallest minimum (9674 µs) and is printed: `29-12-42-61-29`.

### Smallest proposed correction (not applied)
```diff
--- a/Multiprotocol/XN297Dump_nrf24l01.ino
+++ b/Multiprotocol/XN297Dump_nrf24l01.ino
@@ -534,6 +534,7 @@
 									}
 									time_rf[next]=-1;
 									debugln("%d: %5luus",hopping_frequency[next],time);
 									i=0;
+									continue;	// restart the scan at index 0
 								}
 								i++;
```
`continue` skips the `i++` on line 539, so the next pass starts at `i=0`. With the fix, the replay prints every timed entry in ascending-minimum order in all 42 replayable sessions.

Changing only the inner loop from `j=1` to `j=0` is **not** sufficient. Index 0 would then be considered only while some pass still selects an entry. If the remaining passes find only already-printed or untimed indices, the loop ends with index 0 unprinted. This happens in the 2-channel sessions cbe3b291, 0d10b119, 25df258c#0, 64f72017 and 0bf45a20, and in the self-block cases.

Side effect of the fix: when `compare_channel == 0`, the reference's self-block entry is printed again, as it already is when `compare_channel != 0`. If that repeated reference entry is unwanted, skipping the self-block (`hopping_frequency_no == compare_channel`) would be a separate change.

---

## Interaction of the two bugs
They are independent. Bug 1 changes which value a block stores; Bug 2 can drop the stored value of index 0 from the printout. In the CX-10 capture (fee3e088), the Bug 1 sample 2636 µs is printed, and the reference self-block minimum 4150 µs is dropped by Bug 2. Restoring that self entry does not change the relative order of 66, 71 and 60.

