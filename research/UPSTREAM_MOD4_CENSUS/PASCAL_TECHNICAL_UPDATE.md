# Technical update: SGF22-family hop order vs transmitter ID (DRAFT, not posted)

_Draft for the user's review before anything goes to PR #1231 or elsewhere. Evidence files and the script are on branch research/upstream-mod4-census-20261217, under research/UPSTREAM_MOD4_CENSUS/: FINAL_VERIFICATION_REPORT.md, CONSOLIDATED_EVIDENCE_MATRIX.csv, final_verification/._

Hi Pascal,

Here is a short summary of what we found, sorted by how strong the evidence is.

## 1. Confirmed F35 receiver behavior
- Prior work found that the stock F35 receiver follows a hop order that depends on the transmitter ID.
- The rule we fitted, and have frozen since, is: selector = (id0 + id1 + id2) & 3. With the four row channels sorted low to high and ranked 1–4, the selector gives these cycles:

  | selector | cycle |
  |---|---|
  | 0 | 1-3-2-4 |
  | 1 | 1-4-3-2 |
  | 2 | 1-2-3-4 |
  | 3 | 1-4-2-3 |

- This four-permutation mapping emerged from our controlled multi-identity F35 receiver experiments. The stock F35 TX1 and TX2 captures are consistent with it.

## 2. Stock transmitter chronological evidence (XN297Dump AUTO phase 3, re-derived from the raw timestamps)
- **F35 TX1 08 00 92:** 24→39→55→71 (1234). This is the only cycle of the six that fits, and it matches selector 2.
- **F35 TX2 08 00 B1:** 12→57→42→27 (1432). This is the only cycle that fits, and it matches selector 1.
  - This is the file attached to PR #1231 (attachment 36495741).
  - Its SHA-256 is 4f91153226f317f1607ff1751e684574360e984128b3d461a0fc41be3aec6a85 (3,183,393 bytes). Separate copies agree: our repository copy, a fresh download of the attachment, and the original TX2_AUTO_RAW.txt committed on our research/pascal-dec17-auto-dumps branch.
- Both stock F35 captures are consistent with the mapping. Because it came from the controlled receiver experiments, they show consistency only.

## 3. Cross-family corroboration (retrospective: these captures predate the freeze, and earlier historical observations informed our broader research; none is a prospective validation)
- **FMS T28 0D B6** (#655, Dump 5): 12→57→27→42 (1423). All three channels are timed, the cycle is the only one that fits, and it matches selector 3.
- **CX-10 4C D7** (#542 dump): 55→71→60→66 (1423). All three channels are timed, the cycle is the only one that fits after one bad sample is removed (see section 4), and it matches selector 3.
- **J20 00 0B** (#1097, J20TX+Plane+6v): 30 at about 2.1 dwells and 45 at 3.0 dwells after ch15.
  - Ch61 was not timed because it fell under the packet threshold.
  - This gives 1423 only if we assume four equal dwells. Without that assumption, 1234 and 1243 also fit.
- **SG F22 1F 61** (#1097): 1324 under the same equal-dwell assumption. Ch68 was not timed. This is the order that MP already hard-codes.
- **No counterexamples** turned up within the family.
- Limits on this evidence:
  - Every independent example has selector 0 or 3, and in every historical stock capture in this census the middle ID byte is 0x00.
  - All of it is retrospective corroboration from existing data, not prospective validation on new data.
  - Other simple formulas fit the non-F35 data too.
- WPL KEI (1243/1342), YuXiang (1234) and FX (1234) are outside this family. They show the mechanism is not universal across XN297 devices.

## 4. Potential historical XN297Dump defect (from the source code plus the CX-10 log; not re-run on hardware)
- **Where it is:** in XN297Dump_nrf24l01.ino, phase 3 (case 3), the timeout path does not reset packet_count.
  - It is present from 86778c59 through master 85810ab2.
  - 0d97af5a fixed the same issue in phase 2 only.
- **What it does:** when a block times out with an odd count, the next block's first packet is taken as a "target" sample. That packet is actually on the reference channel, and it is timed from the moment the radio retuned.
  - The summary then sorts channels by the minimum sample, so this one bad value decides the printed order.
- **Effect on the CX-10 log:**
  - The 55→66 block starts with a bad 2636 µs sample. The genuine samples are 38065 and 38044.
  - The printed summary is 55, 66, 71, 60. That is exactly the array in PR #1122 (5289eff6) and in FORCE_SGF22_CX10_ORIGINAL_ID.
  - The raw timings say 55→71→60→66.
  - A simulation of the phase-3 code reproduces the failure mechanism and the printed 55-66-71-60: 35 runs reproduce both the logged sample counts (12/9/3/9) and that summary.
  - It does not reproduce the 2636 µs value exactly. In those 35 runs the bad sample is 3213 or 4164 µs, and the closest is 3213 µs.
  - With packet_count=0 added at the timeout, it never gets the order wrong.
- **Possible fix**, for you to judge:
  - Primary proposal: reset packet_count in the phase-3 timeout path.
  - Median instead of minimum is not enough on its own: in the simulation it still gave the wrong order in 48 of 420 defective runs.
  - The CX-10 50 E1 array (59,75,70,65) came from the same tool and has no raw dump, so its order is unverified.
  - We have not changed any code.

## 5. Unresolved arithmetic and implementation questions
- **The row formula:** MP's SGF22 row calculation works out to (uint8_t)(id2+id3) % 5. That is your reverse-engineered emulation, and it fits the captured SGF22-style channel sets, including both F35 units. CX-10 uses separate frequency sets and your explicit overrides, so this row formula does not apply to CX-10. It does not tell us what the factory MCU actually computes (for example, a formula or a lookup table).
- **Whether row and order share one byte sum** (sum % 5 for the row, sum & 3 for the order) in stock firmware is an untested inference.
- **Gaps in the data:**
  - In the historical stock captures in this census, id1 is always 0x00.
  - Outside the F35, no stock transmitter with selector 1 or 2 has been timed. A new capture of one would be a prospective test.
- **MP's current behaviour:** it walks every row in the fixed 1-3-2-4 order (hopping_frequency[packet_sent & 3]). Stock receivers have reportedly tolerated that. Whether a per-ID order is actually needed depends on the receiver, and we have not tested it.
- **Most useful next captures:**
  - an AUTO phase-3 dump of ParkTen F22S 29 B4 (predicted 15→61→45→30)
  - a raw dump of CX-10 50 E1 (predicted 59→75→70→65)
  - any SG F22 TX with ID 27 51 (predicted 12→42→27→57) or 2B 0C (predicted 12→57→27→42)
  - ideally captured with the phase-3 reset applied, or checked against the raw samples

No firmware, protocol source or PR content has been changed.
