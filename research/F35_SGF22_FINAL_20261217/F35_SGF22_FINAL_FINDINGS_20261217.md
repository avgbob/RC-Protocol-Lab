# SAYZON F35 on the SGF22 family: final findings (2026-12-17)

**Status:** final consolidation. The physical investigation is closed, and no further experiments or firmware were produced for this report.

**Editorial clarification:** The binding and suppression-test wording was corrected after consolidation to distinguish telemetry acquisition from throttle activation and telemetry interruption from unmeasured servo interruption. No underlying observations or analyses were changed.

**Scope:** one SAYZON (Park10) F35 aircraft receiver, an IRX4 Plus 4-in-1 module (STM32F103 + nRF24L01 running XN297 emulation), and a Q X7 radio. Motors were physically disconnected for every bench session.

**Companion files:**

| File | Purpose |
|---|---|
| `EXECUTIVE_SUMMARY.md` | One-page summary |
| `EVIDENCE_MATRIX_FINAL_20261217.csv` / `.md` | Consolidated evidence matrix |
| `audit/FINAL_CORRECTNESS_AUDIT_20261217.md` | Final correctness audit |
| `cross_family/CROSS_FAMILY_EVIDENCE.md` | Cross-product evidence |
| `PASCAL_FINAL_TECHNICAL_UPDATE.md` | Draft for Pascal (not posted) |
| `README.md` | How to reproduce |
| `PROVENANCE.md` | Provenance |

---

## 1. Research question and Pascal's suppression proposal

The question started with dropouts on the F35 when it was flown with MultiProtocol's SGF22 F35 sub-protocol. That sub-protocol hops the four channels of an SGF22 row in one fixed table order for every identity. Two stock F35 transmitters, captured with XN297Dump, hop the same rows in different orders:
- **TX1, 08 00 92:** 24-39-55-71, ascending.
- **TX2, 08 00 B1:** 12-57-42-27, descending.

Pascal proposed a direct test of whether traversal order matters to the receiver. Suppress all but one channel, so the receiver must find the single remaining channel. If the receiver expects a particular traversal, the time it takes to re-find the kept channel should depend on where that channel sits in its expected sequence. Pascal proposed observing servo motion: a correctly ordered traversal might avoid a visible control interruption. The retain-one experiment instead measures telemetry recovery, which is a different observable.

The investigation turned that proposal into a controlled bench method, the "retain-one" test, and then asked two questions:
- What order does this receiver use to recover after it loses its channel?
- How does that order, and the hop row itself, depend on the identity bytes?

## 2. Stock transmitter vs MultiProtocol

These are the facts established before today, and re-verified by Grok's census (`cross_family/`):

| Item | Stock F35 transmitters (captured) | MultiProtocol SGF22 / F35 path (V11 `7c1116f9`) |
|---|---|---|
| Identity | three bytes `id0 id1 id2`; both captures have id1 = 00 | three bytes in the F35 path |
| Flight address | `55 id0 id1 id2 crc8` (poly 0x07, init 0): TX1 `…14`, TX2 `…FD` | same construction |
| Hop row | five-row SGF22 table | `uint8(id0+id2) % 5` (middle byte not used) |
| Traversal of the row's four channels | identity-dependent: TX1 ascending (1-2-3-4 by frequency rank), TX2 descending (1-4-3-2) | fixed SGF22 table order for every identity (1-3-2-4 by rank) |
| Slot timing | 4 dwells ≈ 7.95 ms, 2 packets each; tour ≈ 31.8 ms | same nominal period |

Neither capture tells us anything about identities with id1 ≠ 00. That gap is what HOPDIAG 3.4.1 was built to fill.

## 3. Harness development and validation

I built a programmable, computer-controlled experimentation harness on the IRX4 Plus module. All real-time RF work stays on the STM32. The host only stages configurations and reads logs.

| Version | Key additions | Branch head (DIY fork) |
|---|---|---|
| HOPDIAG3 | autonomous diagnostic program, passive USB log | `f466da70` |
| 3.1 | frequency-matched X controls, isolated mode M, EdgeTX-safe Lua | `d99c892a` |
| 3.2 | USB command interface, gated INIT, neutral payloads, payload mode P; file-driven agent (`hdagent`) | `f1d814e0` |
| 3.3 | retain-one mode S, `bindid` (power cycle + rebind + INIT AUTO + telemetry check), stratified analyzers | `5e3673f4` |
| 3.4 | arbitrary identities (IDENT3), targeted retain (TMAP), frozen gaps up to 5 s, D/F-style records | `d1f4663c` |
| 3.4.1 | host-settable hop-row override (`ROW`) for the custom identity with the address unchanged; radio wake before frozen-gap end; F and L records; `bindrows` | `0acc1a85` |

All six branch from V11 `7c1116f9`. Production firmware, V11, V12 (`a7cf8418`) and upstream PR #1231 were not modified.

**Validation:**
- **Per-slot SEND audit.** Every SEND-to-SEND deviation over 50 µs is logged and invalidates the trial. In 3.4 and 3.4.1 there were 0 anomalies inside measured windows.
- **Logging stays out of the RF path.** Record formatting runs after LISTEN with the radio idle. USB output is non-blocking, and every line carries a sequence number and XOR checksum. The final runs had 0 checksum errors and 0 sequence gaps.
- **Simulator.** `tools/hopdiag_sim` provides a hopping-receiver model, a radio power model and regression suites. In the 3.4 vs 3.4.1 simulator regression, all 12 scenarios produced identical outputs; `test341.py` passed its 20 checks.
- **Safety.** Throttle interlocks were never removed. INIT AUTO, a single small throttle step, is accepted only after the operator confirms `MOTORS_DISCONNECTED`. Power cycles, motor disconnection and YES confirmations were always human steps.

**Defects found in the harness and fixed:**

| Defect | Effect | Disposition |
|---|---|---|
| 3.2/3.3 trial-summary formatting caused one SEND glitch per trial (~1 s before the cut) | none inside measured windows | fixed in 3.4 |
| 3.4 frozen gaps left the radio powered down; crystal restart exceeded the 600 µs TX timeout | first post-gap packet timed out in 72/72 frozen trials | EXP4 invalidated; fixed by the 3.4.1 wake chunk (E1: TX complete in 520 µs, 3/3) |
| The host computed the custom-identity row without the 8-bit wrap | label only | fixed before any 3.4.1 row data |
| `bindrows` could count tours queued from the previous row | counting | fixed: arms on the F record |
| Analyzer took `tx_row` from a post-session F record | label only (C2 labelled row 1) | fixed; audit §1 |

## 4. Methodology and controls

- **Retain-one (mode S, comp 1).** After a locked baseline, the transmitter keeps one of the row's four channels and suppresses the other three. The receiver's first reply on the kept channel gives the recovery latency. That latency is measured as excess slots over the first transmission opportunity on the kept channel. Conditions are shuffled within a round, and the transmitted order (TABLE / DESC / ASC) is varied across sessions.
- **Statistics:**
  - The unit is the round.
  - Cycle tests use the zero-centred within-round Kendall statistic, with permutation nulls within anchor strata.
  - Best-of-six carries a selection correction (max statistic).
  - Declared pairwise comparisons use a paired round-level sign-flip test.
  - Holm correction is applied where several tests were declared together.
- **Controls:**
  - No-cut controls.
  - Same identity under three transmitted orders: separates recovery order from the transmitted traversal.
  - Same-row identity pairs: separates identity from row.
  - Mode X frequency-matched controls: no replies off the addressed anchor.
  - Mode P payload variation: no detectable payload effect within about 3–4 pp.
  - Radio-position handling test: lifting the radio raised replies; sticks did not.
  - Weak-channel decomposition: 78,209 kept windows. Physical frequency explains reply-rate differences (15–21 and 49 weak).
- **Binding and activation.** A new identity requires successful acquisition; a bind ACK alone is not enough to establish it. Telemetry was observed before throttle initialization in every responding row-test block. The throttle step is associated with control-surface activation, not a prerequisite for telemetry. Every row test recorded telemetry separately before and after the step.
- **Preregistration.** Declarations in `records/hdbridge/declarations/` were written before the data they govern. Amendments and corrigenda are kept, and nothing was overwritten.

## 5. From parity to the four-permutation selector

1. **Parity (declared, 13:00, `PARITY_4ID`).** Sum parity was proposed to predict direction:

   | Identity | Result |
   |---|---|
   | B1 | lower |
   | 8E | higher |
   | 92 | higher |
   | 97 | UNRESOLVED (non-monotone) |

   Parity as declared was not supported. A quotient-plus-parity variant failed on 95, 90 and 96 and was retired.
2. **Identity-specific recovery cycle (exploratory, 13:20).** Each identity shows a fixed directed cycle that does not change with the transmitted order. The cycle model beat kept-channel-only, anchor-only and schedule-only models on held-out rounds.
3. **Mapping (post hoc on 10 identities).** About 46 simple features were searched. `v = sum & 3` selects one of four permutations of the row's frequencies sorted ascending (ranks 1–4):

   | v | Order | Description |
   |---|---|---|
   | 0 | 1-3-2-4 | the SGF22 table order |
   | 1 | 1-4-3-2 | descending |
   | 2 | 1-2-3-4 | ascending |
   | 3 | 1-4-2-3 | table reversed |

4. **Declared tests that followed:**

   | Test | Result |
   |---|---|
   | OWN 2F 00 3D | preferred, p 0.0003; id2 and XOR selectors rejected |
   | 93 | 10/12 transitions, p 0.0003 |
   | EXP1 09 00 91 | sum beat XOR and id2 10:1 each, Holm p ≤ 0.008 |
   | EXP2 08 05 92 | id1-included cycle beat ascending 9:0 rounds, p 0.004 |

   EXP2 is the evidence that **the middle byte enters the selector**.

## 6. Retrospective vs prospective evidence

| Class | Identities / tests | Notes |
|---|---|---|
| Fitted (exploratory, post hoc) | B1, 92, 97, 8E, 94, 95, 90, 96 | the mapping was derived from these; they cannot test it |
| Declared confirmations of fitted cycles | B1, 97 | confirm the cycle, not the mapping |
| Prospective, declared (selector) | OWN, 93, 09 00 91, 08 05 92 | independent of the fit |
| Prospective, declared (row) | B (conditional, see §9), C1, C2, D, F | direct row tests in 3.4.1 |
| Consistent but not independent | stock TX1 / TX2 captures | the mapping agrees with both captures, but they guided its development |
| Retrospective cross-product | Grok census (§12) | corroboration, not prediction |
| Unresolved / partial | 8F (partial, one transition), 08 00 91 (unresolved), C2 selector (inconclusive) | not counted |

## 7. Middle-byte participation

**In the traversal (selector).** EXP2 08 05 92 is declared, and it prefers the three-byte selector (`(8+5+0x92)&3 = 3` → 24-71-39-55) over the two-byte selector (`&3 = 2`, ascending) by 9:0 rounds (p 0.004). EXP2 tests one id1 value. C2 (08 01 91) was declared to test a second: the three-byte selector predicts ascending, the two-byte selector descending. It was inconclusive: 10 cut trials in 3 rounds, best of six ascending with corrected p 0.808, declared descending cycle p 0.916, and ascending vs descending 1:0 rounds with 2 ties (sign-flip p 1). It favours neither selector to any useful degree.

**In the row.** Before 3.4.1, the module always hopped on `uint8(id0+id2) % 5`, so a failed bind could not show which row the receiver used. 3.4.1 added a `ROW` override that changes only the hop row and keeps the address, bind payload and CRC. `bindrows` then alternates candidate rows within one bound state. A row "responds" if every block on it has at least 30 replies, all on its own channels; it is "silent" if every block has fewer than 5.

| Test | Identity | Two-byte row | Three-byte row | Observed |
|---|---|---|---|---|
| B | 08 02 92 | 4 | **1** | row 1 (runs 2 and 3); run 1 NEITHER |
| C1 | 08 01 92 | 4 | **0** | row 0 |
| C2 | 08 01 91 | 3 | **4** | row 4 |

In every row-test block that responded, replies appeared before the throttle step (about 300 per 6 s) and continued after it. The silent rows had 0 replies in every block. There were 0 off-row replies in all row tests. Counts were rebuilt from raw logs (audit §2).

**The middle byte participates in the row.** C1 and C2 are single-run, unambiguous outcomes that agree with each other.

## 8. 8-bit overflow

**D, 88 00 92:**
- Full-width `id0+id2` = 282 → row 2.
- 8-bit wrapped = 26 → row 1.
- Observed: **row 1** (311/526 and 332/545 replies; row 2 silent).

The sum wraps at 8 bits. D has id1 = 00, so it tests the wrap but not the middle byte.

## 9. The 08 02 F7 three-hypothesis discriminator

**F, 08 02 F7**, declared 16:50 before any data:

| Hypothesis | Sum | Row |
|---|---|---|
| X, middle byte excluded | `id0+id2` = 255 | 0 |
| F, three-byte full width | 257 | 2 |
| W, three-byte with 8-bit wrap | 257 mod 256 = 1 | 1 |

This is the first identity where the wrap applies only because of the middle byte.

**Result:** ONLY_ROW_1.
- Rows 0 and 2 had 0 replies in all eight sessions.
- Row 1 had 315/527 and 311/535 replies, all on channel 30.
- All blocks were valid.

**Hypothesis W is supported.** This result is independent of B.

**Caveat on B.** Under the combination rule declared at 16:00 (AMENDMENT_2), B run 1 NEITHER followed by run 2 ONLY row 1 is classified "acquisition-dependent". Run 3 was added after runs 1–2, though declared before its own data. It gave ONLY row 1 and attributes run 1 to operator timing, a cause that remains uncertain. B is consistent with the three-byte row, but its support is conditional. The row conclusion rests on C1, C2, D and F.

## 10. Final algorithm (receiver recovery order and hop row)

```c
uint8_t sum = (uint8_t)(id0 + id1 + id2);   // 8-bit wrap
uint8_t row = sum % 5;                      // SGF22 hop-table row
uint8_t selector = sum & 3;
static const uint8_t order[4][4] = {
    {0,2,1,3},   // v=0: 1-3-2-4  (= SGF22 table order)
    {0,3,2,1},   // v=1: 1-4-3-2  (descending)
    {0,1,2,3},   // v=2: 1-2-3-4  (ascending)
    {0,3,1,2},   // v=3: 1-4-2-3  (table order reversed)
};
```

**The indices in `order` refer to the row's four frequencies sorted numerically ascending. They are not positions in the interleaved SGF22 hop table.**

The SGF22 table stores each row interleaved, for example row 4 as `0x18,0x37,0x27,0x47` = 24, 55, 39, 71. Sorted ascending, that row is 24, 39, 55, 71. To translate with the existing table, and without changing upstream code:

1. Take the four channels of row `row` from the existing SGF22 table.
2. Sort a copy ascending: `s[0] < s[1] < s[2] < s[3]`.
3. The traversal is `s[order[selector][0]]`, `s[order[selector][1]]`, `s[order[selector][2]]`, `s[order[selector][3]]`.

Because every row of the SGF22 table is interleaved the same way (table position → sorted rank 1, 3, 2, 4), the same orders can also be written directly as table positions:

| v | sorted indices | table positions | example row 4 |
|---|---|---|---|
| 0 | 0,2,1,3 | 0,1,2,3 | 24-55-39-71 |
| 1 | 0,3,2,1 | 0,3,1,2 | 24-71-55-39 |
| 2 | 0,1,2,3 | 0,2,1,3 | 24-39-55-71 |
| 3 | 0,3,1,2 | 0,3,2,1 | 24-71-39-55 |

Sorting the row is the safer translation. The table-position form depends on the interleaving staying as it is.

**What this algorithm describes:**
- **Row:** the hop row the receiver listens on, verified directly by B (conditional), C1, C2, D and F, plus telemetry on the predicted row for every other identity (non-discriminating, because id1 = 00 and there is no overflow).
- **Traversal:** the receiver's recovery order after losing its channel. It agrees with the factory transmitter's traversal on the two captured identities: TX1 08 00 92, v = 2, 24-39-55-71; TX2 08 00 B1, v = 1, 12-57-42-27.

**What it does not establish:**
- That it is the factory source code.
- That every synthetic identity's stock transmitter would traverse this way. Only two stock captures exist, both with id1 = 00.
- That matching the traversal eliminates dropouts. Retain-one shows short dropouts even with the stock order.
- Improved flight performance.
- Per-channel control acceptance. Servo-output measurement was cancelled.

## 11. Receiver recovery and the corrected blackout tests

- **Recovery is internal and fixed.**
  - It runs one fixed directed cycle per identity and does not follow the transmitted order.
  - Cutting to one channel can produce a short telemetry interruption of about 0–4 tours, even with the stock order. This rejects a zero-telemetry-interruption interpretation, not Pascal's original servo-motion prediction. Control-output interruptions were not measured.
  - Latency grows about one tour per cycle step.
  - The receiver answers only on the channel it is listening on (mode X).
- **Blackouts: invalid earlier tests.**
  - EXP4 (3.4): 72/72 frozen trials had a TX timeout on the first post-gap packet.
  - 3.3 64 ms gaps on 97: 15/15 had the same timeout, uncounted. The "one step per tour" interpretation is withdrawn.
- **Blackouts: valid 3.4.1 results.**
  - E1: wake fix verified.
  - E2 (declared, 08 00 92, 27 valid trials, 0 excluded): steps increase with frozen-gap duration (Kendall tau 0.569, p 0.00025, Holm 0.0005):

    | Frozen gap | Steps |
    |---|---|
    | 24–32 ms | 1 |
    | 48 ms | 1–2 |
    | 64–80 ms | 2 |
    | 95 ms | 2–3 |

  - Frozen vs advancing at matched durations: T 0.333 steps, p 1. **No detectable difference. This is not a demonstration of equivalence.**

## 12. Historical 08 01 92 failure: reproduced vs inferred

On Dec 9 the identity-validation firmware (DIY fork `f192b162`, RX03 slot) used 08 01 92, flight address `55 08 01 92 01`. The operator observed a bind failure.

| | Status |
|---|---|
| That firmware hopped row 4 (`SGF22_set_hops(08,92)`, 24/55/39/71) | **verified by source reading** |
| Its bind packet construction is identical to 3.4.1's apart from whitespace and variable names | **verified by source comparison** |
| In 3.4.1, with the same address, bind payload and CRC (01), row 4 is silent and row 0 responds (C1) | **reproduced on hardware** |
| The Dec 9 failure was caused by the row | **inferred**. The historical binary was not re-run, and no raw log of the failure exists; the original record is an operator observation |

## 13. Cross-family evidence (summary; details in `cross_family/`)

The original census was referenced at historical commit `2658208a43c9ade6544f681473116c510c2a702b` on `research/upstream-mod4-census-20261217`. After repository sanitization/reconstruction, the publicly accessible copy is [UPSTREAM_MOD4_CENSUS](https://github.com/avgbob/RC-Protocol-Lab/tree/main/research/UPSTREAM_MOD4_CENSUS). The historical identifier is retained for provenance, not as a current branch link.

| Category | Cases |
|---|---|
| Direct chronological stock observations | F35 TX1 1234 and TX2 1432 (these guided the mapping); FMS T28 0D B6 1423 (Dump5) |
| Equal-dwell reconstructions | KF700 J20 00 0B 1423; SG F22 1F 61 1324 |
| Corrected XN297Dump observation | CX-10 4C D7 1423 after removing a tool artifact (CX-10 uses its own frequencies, so the SGF22 row rule does not apply) |
| Weak inference | SG F22 2A DE |
| Out of family | WPL D12 (1243 / 1342, which the mapping can never output); YuXiang and FX (ascending). These are scope limits, not counterexamples |
| Unresolved | ParkTen F22S 29 B4; code-comment IDs 27 51 and 2B 0C |

All of this is retrospective corroboration. The two XN297Dump AUTO-mode defects (Phase-3 `packet_count` carry-over since `86778c59`; index-0 summary omission since `190ebaef`) are an independent contribution, documented in Grok's standalone report.

## 14. Rejected, withdrawn and inconclusive findings

| Finding | Disposition |
|---|---|
| Correct order → no telemetry interruption | contradicted (§11); the original servo-motion prediction remains untested |
| Recovery follows the transmitted traversal | contradicted |
| Row-fixed or global cycle | contradicted (same-row pairs differ) |
| Sum parity predicts direction (declared) | not supported (97 unresolved); quotient-plus-parity retired |
| Selector `id2 & 3`, `(id0 ^ id2) & 3`, id1 excluded | rejected (OWN, EXP1, EXP2) |
| Row rule excluding id1; full-width row arithmetic | rejected (C1, C2, F; D, F) |
| 3.3 64 ms "one step per tour" | withdrawn (timing-contaminated) |
| EXP4 frozen-gap timing | invalid (harness defect) |
| EXP4 amendment naming 08 05 92 | corrigendum: the run used preset 08 00 92 |
| 8F | partial (rule closer on 61→15 only) |
| 08 00 91 | unresolved |
| C2 selector (08 01 91) | inconclusive |
| B run 1 | NEITHER; cause uncertain |
| Payload effects; stock-like vs uniform timing | no detectable effect (underpowered for small effects; not equivalence) |
| Control acceptance per channel | unresolved (servo-tag cancelled) |
| Weak channels 15–21, 49 | exploratory: tied to physical frequency; transmitter vs receiver vs environment not separable |

## 15. Limitations

- **One aircraft and one receiver.** Other F35 receivers, and other SGF22-family products, are not tested here; cross-product evidence is retrospective.
- **Factory traversal is directly known for only two identities, both id1 = 00.** For every other identity, the traversal given here is the receiver's recovery order.
- **The row rule is direct for five identities** (B conditional). Selector participation of id1 rests on one declared identity (08 05 92); the second (C2) was inconclusive.
- **No identity has all 12 transitions observed;** the lowest channel is rarely the initial anchor.
- **Receiver timeout constants** are only described, not modelled.
- **Not demonstrated:** improved flight performance, elimination of dropouts, per-channel control acceptance, or applicability to every protocol, chip or XN297 device.
