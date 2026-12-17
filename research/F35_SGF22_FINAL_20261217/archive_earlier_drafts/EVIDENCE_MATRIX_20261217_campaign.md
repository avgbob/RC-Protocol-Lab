# SAYZON F35 receiver — evidence matrix, bench 2026-12-17 (HOPDIAG3.2 / 3.3)

Receiver recovery behaviour only. Nothing here is a direct measurement of a factory transmitter's traversal; the
receiver-to-transmitter correspondence is validated on the two captured identities (08 00 92, 08 00 B1) only.
Motors physically disconnected throughout. Raw logs: `hopdiag33\lab\bench-1217-v33\`, `agent3\lab\bench-1217-act\`.
Declarations (written before the data they govern): `hdbridge\declarations\`.

Statistics: unit = round (blocks permuted within rounds). Cycle tests use the zero-centred within-round Kendall
statistic (`f35sr_strat.py`); the earlier pooled-Spearman frozen-cycle p values had an off-centre null and are superseded
(conclusions unchanged). "Preferred" = best of six cycles, selection-corrected p < 0.05. "Uniquely established" = in
addition all 12 transitions observed and consistent. No identity is uniquely established (the lowest channel is rarely
the initial anchor, so 2-3 transitions are usually unobserved).

| # | Question | Experiment | Direct observation | Supported | Contradicted | Remaining ambiguity | Confidence | More hardware? |
|---|---|---|---|---|---|---|---|---|
| 1 | Does control-payload content or change alter telemetry? | Mode P, 5 conditions, activated (50 trials) and not activated (52 trials), payload verified per packet | All conditions within ~2.5 pp of neutral, none significant after Holm | No detectable payload effect | Payload-content / payload-change responders (at this sensitivity) | Effects < ~3-4 pp; not equivalence | Moderate | No (for now) |
| 2 | Why did stick movement raise replies (Dec 15)? | Handling test: radio flat/lifted x sticks still/moving, 3 rounds; mode-byte (SA) test | Lifted 94-97 % vs flat 85 %; sticks add nothing; SA position no effect | Radio position/antenna geometry | Stick-input effect; CH5 mode effect | Exact geometry not modelled | High | No |
| 3 | Does the receiver answer off its anchor? | Mode X, frequency-matched controls, rows 3 and 0, retune check ok | No off-anchor replies (X_NONE, both rows) | Replies only on the channel addressed (the anchor) | Off-anchor telemetry | Does not show non-anchor packets are ignored | High | No |
| 4 | What does a new identity need to bind? | Runtime bind B1 with/without power cycle; bindid with INIT AUTO | ACK alone -> no telemetry; power cycle + fresh bind + throttle step -> telemetry on the expected row (12 identities) | Binding confirmed only after a throttle step | "A0 ACK = accepted" | Whether throttle is required or just one valid-control event | High | No |
| 5 | Pascal: does cutting to one channel interrupt? | Retain-one (3.3 Mode S Compl 1), each channel kept, no-cut controls, cut instant from per-slot records | Always a short dropout (~0-4 tours) even with the stock order; latency steps ~1 tour per channel | Receiver re-finds the kept channel by stepping one channel per tour along a fixed cycle | "No interruption with the correct order" (as literally stated) | Why the correct order still drops | High | No |
| 6 | Does recovery follow the transmitted order? | Same identity under ASC, DESC, TABLE (B1, 92, 97, 8E, OWN, 93) | Same cycle in every transmitted order | Fixed internal recovery order | Follows transmitted traversal (H4) | — | High | No |
| 7 | Reception quality / schedule / fixed scan as alternatives? | Held-out-round prediction vs kept-only, anchor-only, schedule-only, per-transition models | Cycle model best or equal-best in every identity; kept/anchor/schedule models clearly worse | Single cycle per identity | Channel quality, fixed-frequency scan, scheduling | — | High | No |
| 8 | Does the receiver keep stepping when it hears nothing? | 64 ms full blackouts on 97 (15) | First reply 2 cycle steps beyond the pre-gap anchor in 15/15 | Free-running cycle, one step per tour | Static parking on the last channel | Longer blackouts untested (firmware cap 64 ms); ran under stock-like timing | Moderate (exploratory) | Yes (longer gaps: firmware) |
| 9 | Is the cycle per row or per identity? | Same-row pairs B1/8E (row 0), 92/97 (row 4) | B1 desc vs 8E asc; 92 asc vs 97 1-4-2-3 | Identity-dependent order | Row-fixed (H2), global (H3) | — | High | No |
| 10 | Does sum parity predict direction (declared)? | PARITY_4ID declaration | B1 LOWER, 8E HIGHER, 92 HIGHER, 97 UNRESOLVED (non-monotone) | — | Parity as declared (97 unresolved -> not supported); quotient-plus-parity (failed 95, 90, 96; retired) | Parity still matches direction of every resolved cycle | Declared verdicts as stated | — |
| 11 | Which selector maps an identity to its cycle? | OWN 2F 00 3D, declared three selectors | Best 21-52-36-68 (tau_w 0.56, p 0.0003); id2 cycle negative; xor cycle below | `(id0+id2) & 3` | `id2 & 3`, `(id0 ^ id2) & 3` | id1 never varied (always 00) | Moderate-high (one discriminating identity) | Yes (09 00 91, 08 01 xx: firmware) |
| 12 | Does the mapping predict a new identity? | 93 declared prospective validation | Predicted 12-57-27-42 best of six, tau_w 0.58, p 0.0002, 10/12 transitions, 0 mismatches | Mapping 0 table / 1 desc / 2 asc / 3 table-reversed (sorted ranks 1324 / 1432 / 1234 / 1423) | — | Does not separate selectors (all predict the same) | Moderate-high | — |
| 13 | Rows 1-3 screening | 94, 8F, 95, 90, 96, 91: TABLE x 5 rounds | 94 1324 (p .005), 95 1432 (.010), 90 1324 (.020), 96 1234 (.023); 8F tie (p .56), 91 p .36 | All four preferred cycles match the mapping | — | 8F, 91 UNRESOLVED (not counted); screening only | Moderate | Yes (confirm 8F, 91) |
| 14 | Does the receiver order match the factory TX? | Compare with stock captures TX1 08 00 92, TX2 08 00 B1 | Exact match for both (incl. direction) | Correspondence on 2 identities | — | Untested for every other identity | Moderate | Yes (more stock captures) |
| 15 | Stock-like vs uniform slot timing | LIVE neutral 2 x 2 blocks; retain-one under stock-like timing | 81.9/81.8 vs 81.1/79.7 %; 97 cycle unchanged | No detectable timing effect | — | Underpowered (2 blocks each) | Low-moderate | Optional |
| 16 | Scheduler integrity | Per-slot SEND deviation audit (all runs) | 0 anomalies inside measured windows; one ~100-400 us glitch per trial ~1.05 s before the cut, receiver re-settled (>= 31 replies) | Results timing-valid | — | Trial-summary formatting runs in the RF path (fix queued) | High | No (firmware fix later) |
| 17 | Control acceptance per channel | Servo tag | Cancelled (operator decision) | — | — | Unresolved; needs direct servo-output measurement | — | Yes |

## Candidate mapping (receiver recovery order), exploratory with two prospective checks

`v = (id0 + id2) & 3` (id1 = 00 in every test), applied to the row's four channels in sorted order (ranks 1-4,
starting from the lowest): v = 0 -> 1-3-2-4 (the SGF22 table order of every row); v = 1 -> 1-4-3-2 (descending);
v = 2 -> 1-2-3-4 (ascending); v = 3 -> 1-4-2-3 (table order reversed). Consistent with every resolved identity
(B1, 92, 97, 8E, 94, 95, 90, 96, OWN, 93) and both stock captures. Found post hoc on 10 identities (about 46 simple
features searched); then OWN (selector discrimination) and 93 (new residue class S mod 8 = 3) were declared and passed.

## Smallest next set (all need a later firmware update allowing arbitrary identities)

1. **09 00 91** — sum, id2 and xor selectors predict three different cycles (asc / desc / table): independent replication
   of the selector test with a different first byte.
2. **08 01 92** (or any id1 != 0) — does id1 enter the sum? (with id1: v = 3 -> 1-4-2-3; without: v = 2 -> ascending).
   Note: 08 01 92 (RX03) failed to bind in the earlier identity-validation firmware.
3. Confirmation of **8F** and **91** with the current firmware (one power cycle each).
4. Additional stock transmitter captures, if any are available: the only direct test of receiver = factory order.

## Unsupported today, for one targeted firmware update

09 00 xx / id1 != 0 identities; interruptions > 64 ms and failsafe timing; trial-summary formatting outside the RF path;
servo-output instrumentation for control acceptance.
