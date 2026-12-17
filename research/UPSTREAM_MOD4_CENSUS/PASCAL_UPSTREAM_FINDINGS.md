# Upstream findings: does the F35 traversal selector appear elsewhere in MultiProtocol?

Scope: all GitHub-hosted upstream material of pascallanger/DIY-Multiprotocol-TX-Module up to master 85810ab2 (2026-12-16): 3,548 commits incl. 319 PR heads, 139 protocol files (incl. 14 deleted), 1,053 issues/PRs, 7,515 comments, 16 review comments, 141 discussions, 381 attachments. Off-GitHub sources (RCGroups) could not be retrieved. Frozen hypothesis evaluated unchanged: `(id0+id1+id2) & 3` -> 0:1324, 1:1432, 2:1234, 3:1423.

## 1. Where the hypothesis applies

Applicability was fixed from code and packet characteristics before any result was scored (PROTOCOL_FAMILY_APPLICABILITY_MATRIX.csv):

* **A1 SGF22 core**: F22, F22S, J20, T28, CX10 (and FX922 flags): shared address C7 95 3C BB A5, XN297 1 Mbps scrambled, 12-byte payload, 3 packets per dwell, sequence +4 per cycle. Confirmed family.
* **A2 F35** (PR #1231 only): same bind address, CRC-8 flight address, 9-byte payload, 2 packets per dwell. The hypothesis was derived here, so F35 data cannot validate it.
* **B unrelated XN297** (about 40 protocols incl. WPL, YuXiang, FX, XK2, Bayang, old CX10): not applicable. Shared brand or model names (Park10 J3 Cub = XK2; "J20" in #801 = FX9630; old CX-10 green/blue) are superficial.

## 2. Evidence

In-family stock chronologies recovered and re-derived from raw phase-3 samples (scripts/reconstruct_traversal.py, data/raw_phase3_timing_tables.csv):

| Identity | sel | Predicted | Observed | Status |
|---|---|---|---|---|
| SG F22 1F 61 | 0 | 1324 | 1324 (68 by exclusion) | match |
| SG F22 2A DE | 0 | 1324 | 1324 (inference) | match |
| KF700 J20 00 0B | 3 | 1423 | 1423 (**new direct timing** from the J20TX+Plane+6v order block, 61 by exclusion; agrees with prior PID result) | match |
| FMS T28 0D B6 | 3 | 1423 | 1423 (all four timed); Dump3 partial also compatible | match |
| CX-10 red 4C D7 | 3 | 1423 | 1423 (all four timed; one artifact sample explained) | match |
| F35 08 00 92 / 08 00 B1 | 2 / 1 | 1234 / 1432 | same | match (derivation set) |
| F22S 29 B4, CX-10 50 E1, SG F22 27 51, SG F22 2B 0C | 1, 1, 0, 3 | - | none / claim only | unresolved |

**Verified counterexamples: none in scope.** But all observations predate the freeze and anchor the mapping; in the A1 core only the interleaved cycles (sel 0 and 3) have ever been observed, and id1 is always 0x00. Without the F35 rows, 41 of 94 simple 2-bit identity functions fit the data (scripts/look_elsewhere_selector_check.py). The current evidence is consistency, not confirmation.

## 3. New findings from upstream history

1. **The order MultiProtocol uses came from one transmitter.** 31a9f686 copied "Original dump=>21,52,36,68" (SG F22 1F 61). The 5-row table (rdba2k #944 c1951424555 -> 5f9ac82e) wrote every row in that same interleave. The other rows' membership came from a fixed-channel option scan (#944 c1948052465, c1950959772); their chronology was never observed. F22S, J20 and T28 then reused the table. **No upstream implementation computes an identity-dependent order.**
2. **The factory row selector is already an 8-bit identity byte sum.** The carry-corrected `((id2<<8|id3) - carry) % 5` (rdba2k #944 c2066977634/c2073825970 -> 9d383432) is exactly `(uint8_t)(id2+id3) % 5`. The same 8-bit sum S gives the row (S mod 5) and, under the frozen hypothesis, the order (S mod 4), and together they are S mod 20. This is a structural reason the hypothesis is plausible for A1, not evidence that it is correct. Upstream described the correction empirically. It was first written as a byte sum in PR #1231 (the user's own work). CX-10 red does not follow the S mod 5 row rule (#542 c3124679032).
3. **MultiProtocol's CX-10 4C D7 array is an XN297Dump artifact.** XN297Dump phase 3 never resets packet_count between target channels, and it prints the minimum sample. In hexwell's log this reorders the summary to 55,66,71,60, which PR #1122 (5289eff6) hard-coded and which is still in master. The non-artifact samples give 55->71->60->66 (1423), matching the prediction. Every upstream "Channel order" summary therefore needs to be checked against its sample lists (MULTIPROTOCOL_RUNTIME_TRAVERSAL_AUDIT.md section 3).
4. **The previously missing F35 TX2 raw AUTO log is public.** PR #1231 attachment 36495741 has SHA-256 4f911532..., byte-identical to the missing file. Independent re-derivation gives 12->57->42->27.
5. **Precedent for the same arithmetic, in an unrelated protocol.** V2X2 (nRF24L01, ported from Deviation, in MP since at least 2016) computes `sum = id1+id2+id3` and uses `sum & 0x03` to select one of four hop tables. This shows the idiom is used in toy-RC firmware. It does not show shared ancestry with SGF22.
6. **The frozen mapping is not a universal XN297 rule.** WPL D12/KEI stock transmitters (#1120, two identities, five dumps) use the {1243,1342} cycle class, which the mapping can never output. YuXiang E190 and FX/QF009 are ascending. These are out of scope and are not counted as failures.
7. **No one upstream has documented an identity-dependent traversal.** Pascal described the F35 orders as "scrambled and not even following the same pattern" (#1231 c7799682322). No commit, comment or discussion mentions a modulo-4, parity or direction selector for hopping order. This is based on text and code search plus reading of the family threads, so novelty is not claimed beyond that.

## 4. Runtime audit (MULTIPROTOCOL_RUNTIME_TRAVERSAL_AUDIT.md)

SGF22 master transmits array index 0->3 ascending, starting at index 2 (packet_sent=0x26), with 3 packets x 1,550 us and 11,950 us per channel for **every** sub protocol, and no phase slip at the 0x7C wrap. Result: SG F22 1F 61 is an exact cycle match. J20 and T28 have the same membership but reversed direction. CX-10 4C D7 has a different cycle and different timing (stock 4.16 ms/12.8 ms). F35 in PR #1231 has the same membership but different traversal for both stock identities. If the hypothesis holds, MP's fixed order equals the factory order for only about one identity in four.

## 5. Receiver tolerance (DOCUMENTED_RECEIVER_TOLERANCE.md)

Demonstrated functionally upstream:
* MP's single order bound and controlled SG F22 across identities covering all four selector values (#944).
* J20 and T28 flew with the reverse direction (#1018, #655 c5342228301).
* CX-10 red worked "flawlessly" with a different cycle and different packet timing, across identities with selectors 0-3 (#542).
* SG F22 gave control while MP transmitted on one fixed channel (#944 option scan).

Not tolerated: a wrong sequence start in bind (0x02), a wrong address byte, wrong row membership. Because the XN297 has no autonomous hopping, the tolerance is application-level receiver logic by elimination. RF aliasing between row members spaced 15/16 channels apart is a speculative contributor. This tolerance explains why a per-identity order could go unnoticed. It does not show that receivers ignore order: the F35 recovery-latency differences in the user's prior work suggest they do not.

## 6. Answer to the study question

The F35 discovery exposes a real, previously undocumented gap. Every SGF22-family traversal upstream is one transmitter's order reused for all identities, and every functional test would have passed regardless. The upstream evidence is consistent with the frozen selector across the SG F22, J20, T28 and CX-10 transmitters, and consistent with its building block (an 8-bit identity byte sum) being used by the factory row selector. However, the evidence is retrospective, sparse (5 non-F35 transmitters, only selectors 0 and 3) and not independent. It does not justify changing upstream traversal yet.

## 7. Recommended next evidence (NEXT_COMMUNITY_VALIDATION_TARGETS.md)

1. ParkTen F22S 29 B4 AUTO log (sel 1; predicts 15->61->45->30). This is the first A1 test of a sorted cycle.
2. Raw AUTO log for CX-10 red 50 E1 (sel 1; predicts 59->75->70->65).
3. Any capture of SG F22 TX2 27 51 (predicts 12->42->27->57) or TX3 2B 0C (predicts 12->57->27->42). These are the same row with different predictions.
4. More stock transmitters of any A1 product, especially with S&3 = 1 or 2, and a third F35.
For each, post the full XN297Dump log, not only the printed channel order.

Restrictions honoured: no firmware built, no experiments, no upstream or PR #1231/V11/V12 changes, nothing posted.
