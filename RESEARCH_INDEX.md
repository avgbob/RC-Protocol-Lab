# Research index

## Status key

| Status | Meaning |
|---|---|
| **Final** | The authoritative result |
| **Supporting** | Valid, but consolidated into Final |
| **Superseded** | Replaced by a later analysis |
| **Withdrawn** | The interpretation was retracted |
| **Invalid** | Data affected by a known defect |
| **Unresolved** | Data inconclusive |

## Final

| Item | Location in this repository | Commit |
|---|---|---|
| Final findings, evidence matrix, correctness audit | `research/F35_SGF22_FINAL_20261217/` | working-history commit `6e624664` (public copy: see its README, "Public-release changes") |
| Raw bench data and preregistrations for HOPDIAG 3.2–3.4.1 | `research/F35_SGF22_FINAL_20261217/raw/`, `records/` | same |
| Cross-family census and XN297Dump AUTO-mode defects | `research/UPSTREAM_MOD4_CENSUS/` | working-history commit `8489e750`, unchanged |
| HOPDIAG diagnostic firmware and tools, versions 3.0–3.4.1 (readable source) | `hopdiag/` | from the diagnostic branches; commits in `hopdiag/history/` |
| Experimental firmware V13 | link | DIY fork `sayzon-f35-v13-experimental` @ `0030585a` (firmware change `66279e95`) |
| V11 vs V13 recovery re-analysis from slot-level raw logs: receiver step timing model, retain-one disadvantage explained, reconciliation with the V11/V13 audit | `research/F35_V11_V13_RECOVERY_REANALYSIS_20261217/` | analysis only; raw data from `research/F35_SGF22_FINAL_20261217/raw/` |
| TX-completion and receive-window timing calibration (14 and 17 Dec): W520/P95/D600/R700 retained; RF_CH-write cost; firmware-dependent completion shift; compiled send-path comparison | `research/F35_TIMING_CALIBRATION_20261217/` | f35cal 4 patches on `0030585a`; f35cal 3 `36d77b8` |

## Findings by topic

| Topic | Result | Status |
|---|---|---|
| Hop row rule | `uint8(id0+id1+id2) % 5` (C1, C2, D, F direct; B conditional) | **Final** |
| Recovery-order selector | `sum & 3` → four permutations (declared tests on 2F003D, 080093, 090091, 080592) | **Final** (receiver behaviour) |
| Factory traversal | Matches on stock TX1 08 00 92 and TX2 08 00 B1 only | **Final**, limited to two identities |
| Recovery is a fixed internal cycle, not the transmitted order | Same cycle under three transmitted orders | **Final** |
| Retain-one dropout | Short dropout even with the stock order | **Final** |
| Blackout timing (3.4.1 E2) | Steps increase with gap length; frozen vs advancing shows no detectable difference (not shown equivalent) | **Final** |
| TX completion edge (current driver) | Two-step: second packets complete ~8 µs before first (RF_CH write); 100 % by W500–509 depending on build; 0 misses in 134,000 W520 slots | **Final** |
| Receiver recovery timing | Step j about 10·j slots (39.7·j ms) after the last anchor packet; two-constant model predicts 404/519 retain-one and 19/27 E2 first catches | **Final** (measured); model **Derived** |
| V13 retain-one recovery disadvantage | Reproduced (4/4 identities); deterministic near-miss of the factory order at every receiver step; also in spontaneous migrations | **Final** (bench); flight relevance **Unresolved** |
| V11 vs V13 broadband blackout recovery | Predicted equal on average (model); V13 order never blacked out on the bench | **Unresolved** |
| Calibration-build completion shift | Follows the firmware (A–B–A); about two thirds explained by extra instructions before the payload write | **Final** (measured); remainder **Unresolved** |
| Production V13 completion edge | Predicted W500–502 from compiled-code comparison | **Unresolved** (not measured on hardware) |
| Standby start between slots (K=1) | Aircraft stopped acknowledging; this configuration only | **Final** (observation), mechanism **Unresolved** |
| Scheduler `diff == 0` timer-wrap stall (P=20) | Observed once; mechanism hypothesis | **Unresolved** |
| Payload content effect | None detectable (about 3–4 pp sensitivity) | **Supporting** |
| Weak channels 15–21, 49 | Tied to physical frequency | **Supporting**, exploratory |
| 08 00 8F order | Partially supported (one transition) | **Unresolved** |
| 08 00 91 order | Not separated | **Unresolved** |
| 08 01 91 selector check | Inconclusive | **Unresolved** |
| Sum-parity direction rule | Not supported as declared | **Superseded** |
| Quotient-plus-parity | Failed on three identities | **Withdrawn** |
| 64 ms blackouts "one step per tour" (3.3) | Timing-contaminated | **Withdrawn** |
| EXP4 frozen-gap timing (3.4) | 72/72 trials hit a TX timeout | **Invalid**; replaced by 3.4.1 E2 |
| Per-channel control acceptance | Not measured | **Unresolved** |
| Flight benefit of matching traversal | Not measured | **Unresolved** |

## Earlier analyses (kept in the private working archive, not published here)

| Archive branch | What it was | Status |
|---|---|---|
| `research/rf-methods-20261215`, `foundation/review-20261214` | Tooling foundation, methods survey | Supporting |
| `research/f35-hop-direction-20261216` | First stock-direction analysis | Superseded |
| `research/receiver-model-correction-20261216`, `main` | Source-derived receiver models | Superseded (exploratory) |
| `research/sgf22-ancestry-20261216` | SGF22 family history, product hardware | Supporting (contains manual and FCC images, not republished) |
| `research/factory-traversal-direction-20261217`, `research/confirmation-bias-audit-20261217` | Parity-direction candidate and its adversarial audit | Superseded |
| `research/f35-retainone-adversarial-20261217` | Independent retain-one re-analysis | Supporting |
| `research/cross-family-mod4-validation-20261217`, `research/upstream-mod4-census-20261217` | Cross-family census | Supporting (third-party captures cited by link) |
| `research/pascal-dec17-auto-dumps`, `research/scanner-offsets-20261217` | Stock AUTO dumps, scanner offsets | Supporting |
| `research/receiver-reacquisition-20261217` | HOPDIAG 3/3.1/3.2 records | Consolidated into `data/` |

## Sanwa 92224 (open)

| Item | Location in this repository | Status |
|---|---|---|
| Step 8 read. The path to a minted identity is `PLAN.md` in that folder (captured Aero #1 first, then one new `c` in each band, then a reject, then four free bytes). Not run. The earlier `0xA5` comparison is kept and superseded. | `research/SANWA_92224_STEP8_NEXT_20261228/` | **Unresolved** |

The F-35 findings above are unchanged.

