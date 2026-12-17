# Executive summary: SAYZON F35 / SGF22 investigation (closed 2026-12-17)

## Result

On this F35 receiver, the hop row and the recovery order are both set by one 8-bit sum of all three identity bytes:

```c
uint8_t sum = (uint8_t)(id0 + id1 + id2);
row = sum % 5;                 // SGF22 hop-table row
selector = sum & 3;            // recovery permutation
order[4][4] = {{0,2,1,3},{0,3,2,1},{0,1,2,3},{0,3,1,2}};
// indices into the row's channels SORTED ASCENDING, not into the interleaved SGF22 table
```

## Evidence

**Row: direct tests in HOPDIAG 3.4.1.** The hop row was overridden, with the same address, bind payload and CRC, inside one bound session. Counts were rebuilt from raw logs.

| Test | Identity | What it tests | Rows tried | Observed |
|---|---|---|---|---|
| C1 | 08 01 92 | middle byte | 4 vs 0 | **row 0** |
| C2 | 08 01 91 | middle byte | 3 vs 4 | **row 4** |
| D | 88 00 92 | 8-bit wrap | 1 vs 2 | **row 1** |
| F | 08 02 F7 | three hypotheses | 0 / 2 / 1 | **row 1** (only three-byte with 8-bit wrap fits) |
| B | 08 02 92 | middle byte | — | row 1 in runs 2–3; run 1 NEITHER |

- **B is conditional.** Its 16:00 combination rule classifies it as acquisition-dependent, and run 3 was added afterwards.
- **Silent rows** gave 0 replies in every block. **Responding rows** gave about 300 replies per 6 s, before and after the throttle step. There were 0 off-row replies.

**Selector:**
- Fitted post hoc on 10 identities.
- Then passed declared tests on OWN 2F 00 3D, 08 00 93 and 09 00 91, which rejected the id2 and XOR selectors.
- 08 05 92 showed the middle byte enters the selector (9:0 rounds, p 0.004).
- Agrees with both stock captures: TX1 08 00 92 ascending, TX2 08 00 B1 descending. These captures guided the mapping, so this is consistency, not an independent test.

**Recovery behaviour:**
- The receiver recovers along a fixed cycle that does not follow the transmitted order.
- Cutting to one channel always costs a short dropout, even with the stock order.
- Blackout steps grow with gap length: valid 3.4.1 data, tau 0.569, p 0.00025.
- Frozen vs advancing transmitter state: no detectable difference, which is not a demonstration of equivalence.

**Cross-product (Grok census, `2658208a`):** retrospective corroboration on FMS T28, KF700 J20 and SG F22, plus CX-10 after a tool correction. WPL, YuXiang and FX are out of family. Two XN297Dump AUTO defects were found and are reported separately.

## Open or limited

- 8F: partial.
- 08 00 91: unresolved.
- C2 selector: inconclusive.
- B run 1: cause uncertain.
- Factory traversal is known directly for only two identities, both with id1 = 00.
- One aircraft.
- Not shown: dropout elimination, flight improvement, per-channel control acceptance, universality across XN297 devices.

## Package

Everything needed to check or redo the analysis is in this folder:
- raw logs (all original files, per-file SHA-256);
- preregistrations and results;
- firmware source as a git bundle and patch series on top of V11 (public fork);
- the exact tested binaries, with a reproducible rebuild;
- build kit, host tools and audit scripts.

Start with `README.md`.
