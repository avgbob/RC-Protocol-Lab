# Evidence matrix: HOPDIAG3.4.1 update (2026-12-17 16:45)

This updates `results_exp4\EVIDENCE_MATRIX_20261217_v34_r2.md`. Rows not listed are unchanged. Everything concerns
receiver behaviour, except where it is compared with the two stock captures.

| # | Question | New evidence (3.4.1) | Status |
|---|---|---|---|
| 8 | How does the receiver advance in silence? | E2 (declared, valid): steps increase with silence (tau 0.57, Holm p 0.0005). Frozen vs advancing transmitter state shows no detectable difference (p 1). About 1 step per 40-50 ms of silence. | **Supported:** receiver-clock-driven advance, independent of the transmitter's sequence and PID state. The 3.4 frozen-gap data and the 3.3 64 ms data stay invalid for their original tests. |
| 11 | Traversal selector | 08 01 91 check inconclusive (3 rounds, p 0.81). Earlier declared support unchanged (09 00 91, 08 05 92). | **(id0+id1+id2)&3 preferred**; 08 01 91 adds nothing either way. |
| 16b | Frozen-gap RF execution | E1: 0/3 TX timeouts after 40 ms gaps; TX complete in 520 us; resume exact. | **Fixed on hardware** (radio wake to standby 5 ms before gap end). |
| 20 | Does id1 enter the row? | 08 02 92 -> row 1 (runs 2-3; run 1 NEITHER); 08 01 92 -> row 0; 08 01 91 -> row 4. The module rule's row was silent in every case. | **Supported: row = (sum of all three bytes) % 5** (3/3 identities, both starting orders for 08 02 92). |
| 21 | Overflow arithmetic | 88 00 92 -> row 1 (8-bit wrap); row 2 (full-width) silent. | **8-bit wrap (equivalently the original carry-corrected 16-bit form) supported.** Overflow combined with a nonzero id1 is untested. |
| 22 | Dec 9 08 01 92 failure | Same address, bind packet, row 4 and order reproduce "bind ACK, no telemetry"; row 0 works. | **Explained by the hop row** (reproduced). That it was the cause on Dec 9 is inferred (no trace). |
| 23 | Is throttle needed for telemetry? | Every responding block had 297-330 replies in 6 s before any throttle step. | **No** for telemetry. Control acceptance is still not measured. |
| 4 | Binding | Every custom identity was ACKed, including 08 01 92 and 88 00 92. The "stale ACK" flag fires on any ACK before the operator's YES (procedural; no identity effect). | Unchanged; procedure note added. |

## Remaining tests (only if needed)

- Overflow with a nonzero id1, to settle where the 8-bit wrap applies (e.g. 88 01 92 vs a non-wrapping alternative).
  Not required for implementations that keep id1 = 00 or keep the sum below 256.
- Traversal selector with a nonzero id1 on a row-correct identity: more rounds than the 3 declared for 08 01 91.
- Control acceptance per channel (servo-output measurement).
- More stock transmitter captures: the only direct test of factory traversal.
