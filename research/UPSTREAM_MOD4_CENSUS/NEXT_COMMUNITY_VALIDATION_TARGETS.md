# Next community validation targets

Minimum evidence for any target: one XN297Dump AUTO session from the **stock** transmitter (aircraft off is fine) saved as raw text, containing the "Packet detected" identity line and the phase-3 "Time between CH:x and CH:y" sample lists for at least two of the three non-reference channels (with one-visit-per-cycle, two timed targets fix the cycle uniquely). Because of the phase-3 packet_count artifact, the printed "Channel order" summary must not be used on its own; post the full log. A second session from a different reference channel is a cheap cross-check.

Predictions below are computed with the frozen formula and are recorded **before** any of these captures exist.

| Rank | Product / identity | Who has it | Predicted factory traversal | Existing evidence | Missing | Info gain / falsification | Receiver-interrogation (HOPDIAG-style) applicable? |
|---|---|---|---|---|---|---|---|
| 1 | ParkTen F22S, ID 29 B4 (S=221, sel 1) | rdba2k (#1004, #1097) | 1432 on row 1: **15->61->45->30** | ch45-only capture (#1097 att. 19559351) | phase-3 timing | Highest: first A1-core test of a *sorted* (sel 1/2) prediction; any interleaved result contradicts | Yes in principle (MP F22S sub protocol exists); tests receiver, not TX |
| 2 | Cheerson CX-10 red TX B, ID 50 E1 (S=49, sel 1) | hexwell (#542/#1122) | 1432: **59->75->70->65** | contributor array 59,75,70,65 (claim, matches prediction) | raw AUTO log | High: converts an unverifiable agreement into a test; also checks for the same artifact as TX A | Yes (SGF22/CX10 exists) |
| 3 | SG F22 TX2, ID 27 51 (S=120, sel 0) | original reporter (RCGroups, unrecovered) | 1324 on row 0: **12->42->27->57** | ID in code comment only | any capture | High: same row as T28 (1423) and TX3 (prediction 1423); different predictions on one product and row | Yes |
| 4 | SG F22 TX3, ID 2B 0C (S=55, sel 3) | as above | 1423 on row 0: **12->57->27->42** | ID in code comment only | any capture | High (pairs with rank 3) | Yes |
| 5 | Any further SG F22 / J20 / T28 / F22S / FX922 stock TX | owners (#655 wiilover22, yawarts1; #1064 yawarts1 for FX922) | compute S = id2+id3 (8-bit) from payload bytes 2-3; sel = S&3 | none | identity + timing | Medium-high per capture; sel 1 or 2 identities are the most valuable | Yes |
| 6 | SAYZON F35, third transmitter | any F35 owner | S = id0 + id2 (payload bytes after A0 09 0B 81 00); sel = S&3 | two TXs (derivation set) | new TX | High for sel 0 or 3 (would predict interleaved order never yet seen on F35) | Already available (user's HOPDIAG work) |
| 7 | Sayzon V214 P-51D / A160 (#1195) | rise2Bfree-mh, Hilly13 | none until family is established (needs address, payload, channel set) | photos only | SPI or AUTO dumps (Pascal requested) | Tests the "shared reference design" question; only applicable if it proves SGF22-like | Not until supported |
| 8 | CX-10 red TX A, ID 4C D7 repeat capture | hexwell | 1423 (already observed) | one AUTO log | second session | Low (confirmation of artifact analysis) | - |

## Receiver interrogation versus factory capture

Receiver tests (Pascal's channel-drop method in #1231 c7814132833, or the user's HOPDIAG) can show which order a receiver *expects* for an MP-generated identity. They cannot by themselves establish the factory transmitter order, and they require firmware changes (not done here). A design that would make them decisive: pick MP identities whose sums fall on each selector value for one row, and test whether the receiver's preferred successor changes with S&3 as predicted. That is a test of the receiver-side rule, which the factory-capture targets above cannot provide.

## What would falsify the hypothesis

Any in-family stock capture whose timed positions exclude the predicted cycle (for example F22S 29 B4 showing 15->45->30->61). Partial captures count: two timed channels can already exclude a prediction.
