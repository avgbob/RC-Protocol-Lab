# Independent acceptance report: two-receiver alignment v2

**Verdict: not accepted.** The candidate fixes every historical failure as originally stated, and is far safer than the version it replaces. But it can still report a confident alignment between captures that share no transmission, and it understates its own uncertainty. Three blockers must be closed first.

| Verdict on | Result | Why |
|---|---|---|
| 1. Offline software correctness | **FAIL** | The contract's central guarantee is false in reproducible cases with every declared bound true (IA-01, IA-03) |
| 2. Synthetic alignment accuracy | **FAIL** | Exact at segment midpoints once identity is right (0 misses in 3,750), but identity can be wrong (IA-01, IA-02) |
| 3. Integration readiness | **FAIL** | Unsafe as an evidence source. Existing wiring is fail-closed for actions: no result can be `valid`, and nothing retunes |
| 4. Physical timing calibration | **NOT TESTED** | No simultaneous two-receiver capture exists in the repository |
| 5. Overall operational readiness | **FAIL** | Follows from 1–4 |

## Subject and independence

- Candidate `b5339e6a62fdd60d62fce1ad1c62c6576ff6d5b5`; Codex original `483d9e249d7e3b7188720274df05f6162be8f3bc`; original audit `70b51b9a1f7a0611d5428080a231e05b22d6c964`. All verified on the remote.
- **Limit on independence:** the reviewer is a separate Claude session that wrote none of this code, but it is the same model family as the author. Shared blind spots are possible. The reference generator and solver import nothing from the candidate.

## What was run

| Check | Result |
|---|---|
| 26 original probes on `483d9e2` | 5 pass, 21 fail; every outcome identical to the preserved record |
| 60 ms false alignment on `483d9e2` | Reproduced: `valid`, 60,500 µs against a true 500 µs |
| 26 probes ported to the v2 interface | 26 pass, with controls showing results can be accepted |
| Candidate's own suites (6) | 71 tests pass |
| Independent adversarial suite | 37 cases: 17 held, 20 broken (11 physically plausible, 8 defensive, 1 physical limit) |
| Live experiment, simulated receivers | 4 scenarios; found IA-04 and IA-05 |
| Real cross-session pairs | 6 of 6 refused |

The combined regression (`run_combined_regression.sh`) was not rerun; it is mostly unrelated to alignment. Its reported 39/2 result is unverified here.

## The mathematics

| Question | Answer |
|---|---|
| Is the search complete within its bounds? | Yes for *observed* pairs inside the window. No for unobserved repeats (IA-01) |
| Are offset and drift justified? | Yes at the segment midpoint. Interval intersection is the right method, and no drift point estimate is claimed. The proof omits a small term (IA-10) |
| Are competitors represented? | Yes. Every observed cluster counts, whatever its support. AR-02 and AR-03 are properly fixed |
| Do repeated or correlated packets inflate confidence? | No. Confidence is not derived from counts. The 10-pair retune threshold adds no identity evidence |
| Is ambiguity detection sound near boundaries? | Yes for search bins, which no longer exist. No for the slot grid (IA-02) |
| Does uncertainty propagate? | No (IA-03) |
| Can it refuse? | Usually, and well: 102 malformed inputs, none accepted, none raised |

## Can integration proceed?

- **As a fail-closed diagnostic display:** tolerable, because no action follows from it. Hide the mapped timeline until IA-03 is fixed.
- **As evidence, or as an input to any analysis or retune:** no.

## What remains before the bench

1. Close IA-01, IA-02 and IA-03, keeping the fixtures here as permanent tests.
2. Close IA-04 and IA-05, or drop automatic retune from the design. IA-06 to IA-09 before other consumers are added.
3. Have the corrected version reviewed again, preferably by a different model.
4. Then run the session in `HARDWARE_CALIBRATION_PLAN.md`. It is receive-only and does not depend on items 1–3, so the raw capture could be collected earlier.
