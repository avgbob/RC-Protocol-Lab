# Verified counterexamples to the frozen mod-4 hypothesis

Hypothesis (frozen, unchanged): `selector = (id0 + id1 + id2) & 3` (8-bit), 0->1324, 1->1432, 2->1234, 3->1423; two-byte identities use id1 = 0.

## In scope (applicability classes A1 SGF22 core and A2 F35 variant)

**None.** Every in-family stock chronology recovered upstream agrees with the prediction:

| Identity | S | sel | Predicted | Observed | Quality |
|---|---|---|---|---|---|
| SG F22 1F 61 | 128 | 0 | 1324 | 1324 | direct + exclusion |
| SG F22 2A DE | 8 | 0 | 1324 | 1324 | inference |
| KF700 J20 00 0B | 11 | 3 | 1423 | 1423 | direct + exclusion (new this study) and PID |
| FMS T28 0D B6 | 195 | 3 | 1423 | 1423 (Dump5); {1234,1423} (Dump3) | direct |
| CX-10 red 4C D7 | 35 | 3 | 1423 | 1423 | direct (artifact explained) |
| F35 08 00 92 | 154 | 2 | 1234 | 1234 | direct; derivation set |
| F35 08 00 B1 | 185 | 1 | 1432 | 1432 | direct; derivation set |

Items that could have been mistaken for counterexamples and why they are not:

1. **XN297Dump summary for CX-10 4C D7 (55, 66, 71, 60 = 1342)** and the identical MP array. The summary is produced by the phase-3 packet_count carry-over artifact (MULTIPROTOCOL_RUNTIME_TRAVERSAL_AUDIT.md section 3); every non-artifact sample gives 55->71->60->66. Not a stock observation.
2. **MP arrays for J20/T28/F22S/F35 (1324).** MultiProtocol-generated order, not stock chronology.
3. **CX-10 50 E1 array 59,75,70,65.** Agrees with the prediction but is an unverifiable contributor claim; counted neither way.

## Out of scope (not counted as failures)

WPL D12/KEI (#1120) uses 23->37->70->54 (1243) and 61->29->12->42 (1342) - a cycle class the frozen mapping never outputs. This is an unrelated XN297 protocol (different address, 16-byte payload, ~9.9 ms slots), so it is **not** a counterexample, but it does verify that the mapping is not a universal XN297 rule.

## Caveat on the absence of counterexamples

All seven chronologies were known before the hypothesis was frozen, and the four selector values are each anchored by at least one of them (sel 0: SG F22; sel 3: T28/J20/CX-10; sel 2: F35 TX1; sel 1: F35 TX2). Agreement is therefore retrospective consistency, not a prospective test. In the A1 core only selectors 0 and 3 (the interleaved cycles) have ever been observed; the sorted cycles predicted for selectors 1 and 2 have been seen only on the F35, where the hypothesis originated. The middle identity byte is 0x00 in every observation, so the id1 term is untested. See scripts/look_elsewhere_selector_check.py: without the F35 rows, 41 of 94 simple 2-bit identity functions fit the remaining data.
