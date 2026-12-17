# Final verification report: frozen mod-4 selector, upstream census

Branch: research/upstream-mod4-census-20261217 (on top of census commit 89023a2). Date: 2026-12-17.
Scope: a narrow, independent re-check of six items. It is not a new research campaign. Inputs were limited to:
- the preserved raw captures in NEWLY_RECOVERED_PRIMARY_CAPTURES/
- the upstream git clone at /workspace/mpm-research/upstream (master 85810ab2)
- the RC-Protocol-Lab git history
- one read-only re-download of the PR #1231 TX2 attachment, made to check its hash

No existing file was modified. No protocol source, firmware, release, V11, V12 or PR #1231 was touched, and nothing was posted.

Frozen hypothesis, unchanged: selector = (id0 + id1 + id2) & 3, mapping 0->1324, 1->1432, 2->1234, 3->1423. A cycle string lists the ranks of the four channels in numeric order. For two-byte IDs, id1 = 0x00.

Origin of the mapping: it emerged from controlled multi-identity F35 receiver experiments. The stock F35 TX1 and TX2 captures are consistent with it.

Evidence status used throughout: every observation here predates the freeze, so agreements are **retrospective corroboration**, not prospective validation. Earlier historical observations also informed the broader research. Prospective validation needs new captures made after the freeze, such as the targets in NEXT_COMMUNITY_VALIDATION_TARGETS.md.

Reproduce:

    python3 research/UPSTREAM_MOD4_CENSUS/scripts/independent_final_verification.py

The script is new and imports none of the earlier scripts. It writes:
- final_verification/independent_verification_results.json
- final_verification/VERIFICATION_TABLES.md (every raw sample, its classification and the six-cycle table for each capture)
- final_verification/cx10_defect_simulation.csv

## Method (common to items 1–3)

The XN297Dump AUTO phase 3 alternates between two steps:
1. It receives a packet on the reference channel and retunes to the target channel.
2. It receives the next packet on the target channel, prints the elapsed time, and retunes to the reference channel.

The script works through the capture as follows:
- It parses every "Time between CH:a and CH:b" block.
- It takes the period P and the intra-dwell spacing s from the reference channel's phase-2 RX deltas.
- It takes each target's steady value as the median of the largest cluster of samples within ±200 µs.
- It classifies every other sample as one of:
  - reference on the 2nd or 3rd packet of the dwell (−k·s)
  - a missed target packet (+k·s)
  - a missed cycle (+P)
  - UNEXPLAINED

It then tests each of the six cyclic orders two ways:
- **Ordinal test:** the order of the timed steady values must match the cycle. This needs no timing model.
- **Slot test:** the ordinal test passes and every timed channel lies within 0.5 slot of its predicted slot, where one slot D = P/4. This assumes four dwells of roughly equal length.

## 1. KF700 J20, ID 00 0B: independent reconstruction

Raw capture: NEWLY_RECOVERED_PRIMARY_CAPTURES/in_family_stock/1097_19524056_J20TX+Plane+6v.txt (SHA-256 de45829324735b6eda448a88180abe955fcf16055d133e8715714cbf70253036). The firmware banner reads Multiprotocol 1.3.4.31.

Phase 2 (line 101): 4 RF channels identified: 15[21] 30[21] 45[21] 61[10]. Line 102 keeps only 15*, 30 and 45, because ch61 had 10 packets against a cut-off of more than 14. Ch61's own phase-2 deltas are about 48204 µs, one packet per visit. That is the same period as the other channels, so ch61 is in the hop set.

Reference ch15: P = 48205 µs, s ≈ 1545 µs, 3 packets per dwell, D = 12051 µs.

| ref→target | raw samples (µs, log order) | steady | slot | note |
|---|---|---|---|---|
| 15→15 | 1541, 45099, 1551, 1543, 45099, 1554, 1550, 45099, 1552, 1544, 45101, 1538 | – | – | intra-dwell and dwell-to-dwell gaps |
| 15→30 | 23748, 25287, 25292, 25295, 25294, 25303, 25295, 25298, 25292, 25289 | 25294 (n=9) | 2.099 | 23748 = reference on the 2nd packet (−1·s) |
| 15→45 | 36139, 36139 | 36139 (n=2) | 2.999 | – |
| 15→61 | not measured | – | – | excluded by the >14 packet threshold |

Printed summary: 15:0, 15:1538, 30:23748, 45:36139.

| cycle | sequence from 15 | ordinal | slot residuals (30, 45) | slot model |
|---|---|---|---|---|
| 1234 | 15→30→45→61 | pass | +1.10, +1.00 | FAIL |
| 1243 | 15→30→61→45 | pass | +1.10, −0.00 | FAIL |
| 1324 | 15→45→30→61 | FAIL | – | FAIL |
| 1342 | 15→45→61→30 | FAIL | – | FAIL |
| **1423 (predicted)** | 15→61→30→45 | pass | +0.10, −0.00 | **pass** |
| 1432 | 15→61→45→30 | FAIL | – | FAIL |

Result:
- Directly established: 30 comes before 45 after 15. Survivors: 1234, 1243, 1423.
- Under the equal-dwell model, 1423 is the only survivor. Ch61 is placed by exclusion into the one free slot.
- 1234 and 1243 would need ch15's dwell to last about 25 ms (2.1 nominal dwells) while two dwells fit into about 10.8 ms. Nothing in the capture supports that.
- Prediction: sum 0x0B, selector 3 → 1423. **It is consistent with the data, but rests on two 15→45 samples and an untimed ch61.**

Carry-over check: 15→30 printed 10 samples, so packet_count was 20 or 21 at the timeout. 15→45 printed exactly 2 samples, both 36139 µs. If the count had been 21, the first sample would have been contaminated (time from the retune to an arbitrary ch15 packet). It is implausible that such a sample would equal the steady value to the microsecond. So the count was 20 and the J20 block is uncontaminated.

## 2. CX-10, ID 4C D7: XN297Dump defect reproduced

Raw capture: NEWLY_RECOVERED_PRIMARY_CAPTURES/in_family_stock/542_hexwell_GiornoMessed_AUTO_dump.txt (SHA-256 fee3e0887c27f0b755743feae5901ee922e30cdbf84b15344357482357b98e8d).

### 2.1 Source lines

The source is Multiprotocol/XN297Dump_nrf24l01.ino. Phase-3 timeout path, identical in substance at 86778c59 (2020-01-12, "XN297Dump: new auto mode") and at master 85810ab2:

```c
case 3:
    if(scan_counter>XN297DUMP_PERIOD_SLOW_SCAN)        // 86778c59: bind_counter>XN297DUMP_PERIOD_SCAN
    {   // Scan frequencies
        hopping_frequency_no++;
        scan_counter=0;
        ...
        time_rf[hopping_frequency_no]=-1;
        XN297_RFChannel(hopping_frequency[compare_channel]);   // back to the reference channel
        ...
        time=(timeH<<16)+timeL;                               // "reference" time = the retune instant
        //  <-- packet_count is NOT reset here
    }
```

Per-packet path (master; 86778c59 is the same except it resets at >6 and has no compare_channel):

```c
if(packet_count&1)
{
    time=(timeH<<16)+timeL-time;
    if(time_rf[hopping_frequency_no] > (time>>1))
        time_rf[hopping_frequency_no]=time>>1;             // keep the MINIMUM sample
    debugln("Time: %5luus", time>>1);
    XN297_RFChannel(hopping_frequency[compare_channel]);
}
else
{
    time=(timeH<<16)+timeL;                               // reference packet
    XN297_RFChannel(hopping_frequency[hopping_frequency_no]);
}
packet_count++;
if(packet_count>24)                                       // 86778c59: >6
{
    scan_counter=XN297DUMP_PERIOD_SLOW_SCAN+1;
    packet_count=0;                                       // reset ONLY on this path
}
```

The summary prints channels in ascending time_rf (minimum) order.

History:
- Commit 0d97af5a (2020-06-02, "Auto mode small fix") added packet_count=0 to the phase-2 timeout path only.
- In the phase-3 timeout path, packet_count is still not reset at master 85810ab2.
- The "Time between CH:x and CH:x" self-block and compare_channel came from 190ebaef (2025-01-13). The >24 reset dates from 02704205 (2021-02-12). The CX-10 log contains the self-block, so it was produced by a build at or after 190ebaef.

### 2.2 Trace on the logged samples

Timing on reference ch55: P = 51150 µs, s ≈ 4160 µs (with about 640 µs TX jitter), 3 packets per dwell, D = 12788 µs.

| block | samples (µs) | count at start → end | interpretation |
|---|---|---|---|
| 55→55 | 4150, 42833, 4796, 4784, 42233, 4174, 4813, 42201, 4159, 4150, 42824, 4168 (12) | 0 → 25 → reset 0 | normal |
| 55→60 | **21423**, 25581, 25600, 25557, 25582, 25589, 25543, 25612, 25578 (9) | 0 → timeout at **19** | 21423 = 25582 − 4159: the first reference was the 2nd packet of a ch55 dwell (genuine but heterogeneous). After the 9th sample the count is 18; the ch55 reference packet 18 arrives and the count becomes 19; then the timeout fires. **The count is not reset.** |
| 55→66 | **2636**, 38065, 38044 (3) | **19 (odd)** → 25 → reset | The timeout retuned to ch55 and set time = the retune instant. The first packet, a **ch55** packet, arrives with an odd count, so it is logged as a "55→66" sample measured from the retune: 2636 µs. Samples 21 and 23 are genuine: 38065 and 38044. |
| 55→71 | **8317**, 12476, 12453, 12472, 13101, 13106, 13132, 13111, 13104 (9) | 0 → timeout | 8317 = 12470 − 4153: reference on the 2nd packet (genuine but heterogeneous) |

Why 2636 cannot be a genuine 55→66 interval:
- Ch66's dwell starts 38.05 ms after ch55's, and only 13.1 ms before the next ch55 dwell.
- A ch66 packet 2.6 ms after any ch55 packet is therefore impossible at a period of 51.15 ms.
- Its offset from the steady value (35418 µs) matches none of −2s, −s, +s or +P.

Phase-3 sample counts cannot tell a starting count of 18 from 19, because both give 3 samples; the timing physics decides it.

Minimum selection:
- Min per channel: 66 = 2636 (contaminated), 71 = 8317 (2nd-packet reference), 60 = 21423 (2nd-packet reference).
- That gives the printed **55, 66, 71, 60**, which is rank 1342.
- This is exactly the array in PR #1122 (5289eff6, CX10_nrf24l01.ino: 55, 66, 71, 60) and in SGF22_nrf24l01.ino under FORCE_SGF22_CX10_ORIGINAL_ID (0x37, 0x42, 0x47, 0x3C).

### 2.3 Simulation

The script replays the master phase-3 state machine against a synthetic CX-10 schedule built from the measured P, s, 3 packets per dwell and the steady slot offsets. It runs 420 combinations of scan timeout (8.5–10.5 P) and start phase.
- **As written (no reset):** 258 of 420 runs suffer carry-over contamination; 87 print a wrong min-summary.
  - 120 runs reproduce the logged sample counts 12/9/3/9.
  - Of those, 54 contaminate the 55→66 block, and **35 reproduce both the logged counts and the incorrect summary 55-66-71-60**.
  - **Mechanism and summary versus the exact event:** these 35 runs reproduce the failure mechanism (carry-over contamination of the 55→66 block) and the erroneous printed summary. They do **not** reproduce the historical 2636 µs value exactly. Their contaminated 55→66 samples are 3213 µs (17 runs) or 4164 µs (18 runs). None is 2636 µs, and the closest is **3213 µs**. Checked against final_verification/cx10_defect_simulation.csv.
  - The 2636 µs sample itself is explained by the deterministic trace in 2.2: a reference-channel packet timed from the retune instant. The simulation uses idealised timing, so it reproduces the mechanism without reproducing that exact interval.
- **With packet_count = 0 added at the phase-3 timeout:** 0 of 420 contaminated and 0 wrong summaries.
- **Median selection alone is not a fix:** across all 420 as-written (defective) runs, summarising by the median instead of the minimum still gave the wrong order in **48/420** runs. A median estimator happened to give the correct order in all 120 runs that reproduce the logged counts, but that subset result does not make median selection reliable.
- **Primary proposed correction:** reset `packet_count` on the phase-3 timeout. With that reset, 0/420 runs were contaminated and 0/420 summaries were wrong, with either minimum or median selection.

### 2.4 What survives correction

The corrected chronology is the same with any of three estimators:
- dropping 2636 and taking the minimum
- the median of all logged samples
- the steady cluster

All three give **55→71→60→66, rank 1423**. That equals the frozen prediction: sum 0x23, selector 3.

| conclusion | status |
|---|---|
| CX-10 4C D7 channel set {55, 60, 66, 71} | survives (phase 2 is unaffected) |
| Factory chronology 55→71→60→66 (1423), all three non-reference channels directly timed | survives; ch66 rests on 2 valid samples |
| XN297Dump summary / PR #1122 array 55, 66, 71, 60 describes factory chronology | **does not survive** |
| "CX-10 uses a different cycle than its siblings" (1342) | **does not survive**; the raw data give 1423, like J20 and T28 |
| PR #1122 array for 50 E1 (59, 75, 70, 65 → 1432) as evidence | **does not survive as evidence.** It was made with the same tool, has no raw dump, and could be right or wrong. Its agreement with the prediction is not counted |
| Receiver-tolerance observation (a CX-10 RX reportedly flew with the 1342 array) | unchanged; it is a documented report, and this verification adds nothing to it |
| Minimum selection alone mis-orders this capture | **no.** Heterogeneous references shift values by at most 2s = 8.3 ms, which is less than D = 12.8 ms. The wrong order needs the carry-over contamination |
| The phase-3 carry-over is still present in master | yes, by source inspection (no hardware re-run) |

## 3. F35 TX2, ID 08 00 B1: integrity and re-derivation

### 3.1 Integrity

| copy | bytes | SHA-256 |
|---|---|---|
| Repo: NEWLY_RECOVERED_PRIMARY_CAPTURES/user_own_f35_public_attachments/1231_36495741_TX2_0800B1_XN297Dump_AUTO_2026-12-16.1.txt | 3183393 | 4f91153226f317f1607ff1751e684574360e984128b3d461a0fc41be3aec6a85 |
| Census download cache /workspace/mpm-research/att_raw/ (not committed) | 3183393 | 4f91153226f317f1607ff1751e684574360e984128b3d461a0fc41be3aec6a85 |
| Fresh re-download, 2026-12-17 20:50:20 UTC (3:50 PM EST), HTTP 200, of https://github.com/user-attachments/files/36495741/TX2_0800B1_XN297Dump_AUTO_2026-12-16.1.txt (PR #1231, comment https://github.com/pascallanger/DIY-Multiprotocol-TX-Module/pull/1231#issuecomment-7804768840) | 3183393 | 4f91153226f317f1607ff1751e684574360e984128b3d461a0fc41be3aec6a85 |
| Pre-recovery record: commit 46e235cdac0b0e4f82fbdf3e29ba0d2f05741698 (2026-12-16, 2026-12-16-hop-direction-provenance.md) lists "TX2_AUTO_RAW.txt (3183393 bytes)" | 3183393 | 4f91153226f317f1607ff1751e684574360e984128b3d461a0fc41be3aec6a85 |

| Original user-uploaded capture, committed on another branch: origin/research/pascal-dec17-auto-dumps : research/PASCAL_DEC17/original_captures/TX2_AUTO_RAW.txt (git blob 95c1ad3a, the same blob as the repo copy) | 3183393 | 4f91153226f317f1607ff1751e684574360e984128b3d461a0fc41be3aec6a85 |

**Status: cross-copy match.** Four separately stored file copies agree in full, all 64 hex characters plus the byte count: the repo copy, the download cache, the fresh re-download, and the original TX2_AUTO_RAW.txt. The commit 46e235c entry is a recorded hash value, not a file copy, and it matches too.

**User confirmation:** in the 2026-12-17 audit of commit 21ac05c, the user independently confirmed this TX2 SHA-256 against the original user-uploaded 3,183,393-byte capture.

Correction to earlier wording:
- The census called the attachment "byte-identical" to the missing file.
- The 21ac05c version of this report said the original TX2_AUTO_RAW.txt was still not in the repository. That was wrong: it is committed at research/PASCAL_DEC17/original_captures/TX2_AUTO_RAW.txt on origin/research/pascal-dec17-auto-dumps (and branches containing it), though not on this branch.
- A full SHA-256 and size match is cryptographic identity, not a byte-by-byte comparison.

**Other captures:** the census files for J20, CX-10, SG F22 1F61/2ADE and T28 Dump3/Dump5 also exist at earlier paths in this repo (for example research/SGF22_ANCESTRY/...) as the same git blobs, so their hashes match across copies. A capture that exists only as a single copy would be reported as "single-copy hash recorded", never as cross-copy verified. The user separately reported verifying all seven raw capture hashes in the audit.

### 3.2 Re-derivation

Phase 2 (line 30222): 13 channels were seen, but only 12[51], 27[51], 42[46] and 57[51] pass the >34 cut. Reference ch12: P = 31833 µs, s ≈ 3968 µs, 2 packets per dwell, D = 7958 µs.

| ref→target | raw samples (µs) | steady | slot | non-steady samples |
|---|---|---|---|---|
| 12→57 | 3981, 7950, 7958, 7958, 7960, 7962, 7956, 7956, 7956, 7957, 7953, 7962 | 7957 (n=11) | 1.000 | 3981: reference on the 2nd packet |
| 12→42 | 11947, 15914, 15914, 47746, 15916, 47746, 15911, 15917, 11941, 15914, 11947, 15912 | 15914 (n=7) | 2.000 | 3 × reference on the 2nd packet, 2 × missed cycle |
| 12→27 | 27847, 27835, 23879, 23875, 23878, 23870, 23862, 23872, 23873, 23868, 55712, 23870 | 23872 (n=9) | 3.000 | 2 × missed target packet, 1 × missed cycle |

There are no unexplained samples. Every block reached 25 packets and reset, so no carry-over was possible. The printed summary is 12:0, 12:3971, 57:3981, 42:11941, 27:23862.

| cycle | sequence from 12 | ordinal | slot model |
|---|---|---|---|
| 1234 | 12→27→42→57 | FAIL | FAIL |
| 1243 | 12→27→57→42 | FAIL | FAIL |
| 1324 | 12→42→27→57 | FAIL | FAIL |
| 1342 | 12→42→57→27 | FAIL | FAIL |
| 1423 | 12→57→27→42 | FAIL | FAIL |
| **1432 (predicted)** | 12→57→42→27 | **pass** | **pass** (residuals 0.000) |

Result: **12→57→42→27 = 1432**, uniquely established without any slot assumption. It equals selector 1 (sum 0xB9). TX2 is a stock capture consistent with the mapping, which emerged from the controlled multi-identity F35 receiver experiments, so this is a consistency check, not an independent test.

The same script also re-derives F35 TX1 08 00 92 as 24→39→55→71 = 1234, unique (selector 2), and T28 Dump5 as 12→57→27→42 = 1423, unique.

## 4. Documented upstream arithmetic vs. inferred factory arithmetic

**A. Documented in upstream MultiProtocol (reverse-engineered transmitter emulation code):**

1. SGF22_initialize_txid() (SGF22_nrf24l01.ino, master 85810ab2):

```c
uint16_t val = ( rx_tx_addr[2] << 8 ) | rx_tx_addr[3];
if ( rx_tx_addr[2] > ( 0xFF - rx_tx_addr[3]) ) val--;
val %= 5;
memcpy(hopping_frequency, &hop[val], 4);   // 5-row table {0C,2A,1B,39},{0F,2D,1E,3D},{12,31,21,41},{15,34,24,44},{18,37,27,47}
```

   - The script checks all 65,536 (id2, id3) pairs: this code equals (uint8_t)(id2 + id3) % 5 with 0 mismatches.
   - The source never writes it as a byte sum. "Byte sum mod 5" is our algebraic restatement of Pascal's code.
   - **Scope:** this 5-row formula covers the SGF22-style rows only. **CX-10 uses separate frequency sets**, and upstream replaces them with explicit overrides: FORCE_SGF22_CX10_ORIGINAL_ID in SGF22_nrf24l01.ino (0x37,0x42,0x47,0x3C for 4C D7 and 0x3B,0x4B,0x46,0x41 for 50 E1), and the hard-coded arrays in PR #1122 / CX10_nrf24l01.ino. The SGF22 5-row formula therefore does not apply to CX-10.
2. MP traversal: XN297_Hopping(packet_sent & 0x03) walks the row in array order.
   - Every one of the 5 rows has rank cycle **1324**, for every ID.
   - The FORCE_SGF22_CX10_ORIGINAL_ID arrays give 1342 (4C D7) and 1432 (50 E1).
   - The original 1F 61 array (0x15, 0x34, 0x24, 0x44) is 1324.
   - The source comment reads: "??? from the dumps I can't really say how hop and seq are sync, there could be an offset (0,1,2,3)...".
3. V2X2_set_tx_id(): sum = rx_tx_addr[1] + rx_tx_addr[2] + rx_tx_addr[3]; then base row = sum & 0x03 and increment = (sum & 0x1e) >> 2. This is a documented 3-byte sum & 3 selecting one of four tables. It is a different protocol with no shared ancestry shown.
4. Nothing upstream computes an ID-dependent traversal order for SGF22, J20, T28, CX-10 or F35.

**B. Observed: stock-transmitter or receiver behaviour.**
- Channel sets of the captured transmitters.
- Their chronological orders: items 1–3 and the matrix.
- F35 receiver behaviour, from prior work outside this branch's scope.

**C. Inferred: hypotheses about factory firmware, not demonstrated.**
1. That the factory MCU computes rows with (id2 + id3) % 5, or any arithmetic at all. A lookup table, a different formula with the same outputs on the IDs seen, or per-unit programming would all produce the same captures. For the SGF22-style rows (not CX-10, which uses separate frequency sets and upstream overrides), the MP formula reproduces the observed channel sets, including both F35 units: 154 % 5 = 4 → {24, 39, 55, 71}, and 185 % 5 = 0 → {12, 27, 42, 57}. It is an emulation that fits; **it is not proof of factory code.**
2. That the factory traversal is selected by (id0 + id1 + id2) & 3. This is the frozen hypothesis, which emerged from controlled multi-identity F35 receiver experiments. The upstream stock captures are consistent with it, but only as retrospective corroboration. None is a prospective validation, and earlier historical observations informed the broader research.
3. That row and order share one byte sum (S % 5 and S & 3) in stock firmware. This is a plausibility argument only.
   - In every historical stock capture in this census, id1 = 0x00, so the id1 term is untested by those captures. This says nothing about the controlled F35 receiver experiments, which are outside this census.
   - Non-F35 data cover only selectors 0 and 3.
   - The census found that 41 of 94 simple 2-bit formulas also fit the non-F35 data. That figure was carried over and not re-run here.
4. That V2X2's sum & 3 idiom is related. There is no evidence for this.

## 5. Consolidated evidence matrix

Full file: CONSOLIDATED_EVIDENCE_MATRIX.csv (9 required columns, 12 rows).

| product / ID | chronological | predicted | quality | direct / inferred | contradictions | relation to hypothesis development | confidence |
|---|---|---|---|---|---|---|---|
| F35 TX1 08 00 92 | 1234 (unique) | sel 2 → 1234 | high | direct | none | stock capture consistent with the mapping from the controlled multi-identity F35 receiver experiments | high chronology; consistency only |
| F35 TX2 08 00 B1 | 1432 (unique) | sel 1 → 1432 | high | direct | none | stock capture consistent with the mapping from the controlled multi-identity F35 receiver experiments | high chronology; consistency only |
| KF700 J20 00 0B | 1423 (slot model); ordinal {1234, 1243, 1423} | sel 3 → 1423 | medium | direct + exclusion (61) | none | no; retrospective corroboration | moderate |
| CX-10 4C D7 | 1423 (unique after removing 1 artifact) | sel 3 → 1423 | medium-high | direct | tool summary / PR #1122 array 1342 = artifact | no | moderate-high |
| CX-10 50 E1 | claim 1432, no raw data | sel 1 → 1432 | none | secondary | made with the defective tool | no | not counted |
| SG F22 1F 61 | 1324 (slot model); ordinal {1324, 1342, 1432} | sel 0 → 1324 | medium | direct + exclusion (68) | none | no (source of MP's fixed order) | moderate |
| SG F22 2A DE | 1324 (prior inference) | sel 0 → 1324 | low-medium | inference | none | no | supporting only |
| FMS T28 0D B6 Dump5 | 1423 (unique) | sel 3 → 1423 | high | direct | none | no | high |
| FMS T28 0D B6 Dump3 | {1234, 1423} | sel 3 → 1423 | low | direct (partial) | none | no | no added discrimination |
| F22S 29 B4; SG F22 27 51 / 2B 0C | unknown | 1432 / 1324 / 1423 | none | ID or membership only | – | no | prospective targets |
| WPL KEI, YuXiang, FX | 1243 / 1342 / 1234 | n/a | – | – | not in family | no | shows non-universality |

Verified in-family counterexamples: **none**. The non-F35 direct chronologies that fully discriminate are T28 0D B6 and CX-10 4C D7 (both selector 3). They are retrospective corroboration, not prospective validation. J20 and 1F 61 discriminate only under the equal-slot assumption. **No non-F35 transmitter with selector 1 or 2 has a raw chronology.**

## 6. Pascal update

See PASCAL_TECHNICAL_UPDATE.md. It is a draft for the user to review and has not been posted.

## Limitations of this verification

- No hardware re-runs. The CX-10 defect is shown from source, a deterministic trace and a simulation, not by re-dumping a transmitter.
- Steady positions deviate from equal P/4 slots by up to 0.13 D (J20 ch30 +0.10, 1F61 −0.10, T28 ch57 +0.13). Dwells are not exactly equal. Exclusion placements depend on the equal-slot model; ordinal results do not.
- 2A DE, the out-of-family rows and the 41-of-94 alternative-formula count were carried over from earlier artifacts and not re-derived.
