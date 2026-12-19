# Mathematical continuation: identity-dependent properties, emitter attribution and validator-to-EIG sufficiency

Status: **implementation-ready mathematics, pseudocode and reference code with 33 deterministic tests, all
emulator/simulated** (constructed inputs; no hardware, no RF, no recorded capture). Reference code:
`math_continuation_reference/` (stdlib only). Results: `math_continuation_reference/results/continuation_test_results.json`.

**Relation to the published specification.** `research/hopdiag-independent-audit` @ `0c3a311`,
`HOPDIAG_RX_MATHEMATICAL_SPEC_FOR_CLAUDE.md`, already covers:
- period inference and its hygiene (§1, including the sub-harmonic problem in §1.4);
- open-set family-hierarchical identification (§2, including channel-table classes and one derivation predicate in §2.6);
- evidence blocks and repetition (§3);
- the EIG planner (§4);
- the epistemic-state separation (§5).

None of that is restated here. This addendum adds what the capture-validator work exposed and those five areas do not
cover:

| New | Question | Section |
|---|---|---|
| I1 | Parameters as functions of transmitter identity and phase; a likelihood for any enumerable channel-generator family | I1 |
| I2 | Why pooling unattributed emitters inflates sufficiency (the 033809 class), and the attribution-robust statistic | I2 |
| I3 | Telling operator-driven bytes from counters, sequence numbers, phase fields and channel indices | I3 |
| S | Sufficiency as realised information about the step's own question; counterfactual repeat resolution; coupling to the 0c3a311 planner | S1-S4 |

Notation: bits = log₂, bans = log₁₀. A recording ("take") r; the step s; the step's question Q_s; the session context
𝒦 (accepted takes).

---

## I1. Identity-dependent properties

### I1.1 Model

Every protocol field is a function of the transmitter identity and the link phase:

    θ_field = f_field(tx_id, phase),   phase ∈ {search/bind, operation}

There are three classes, decided per field from a source audit (the 0c3a311 §2.6 classes are the channel-table
instance):
- **CONSTANT**: f does not depend on tx_id or phase (frame length of most toys, bit rate).
- **ID_DERIVED**: f(tx_id) is a deterministic generator g_φ with φ = h(tx_id) taking values in a finite set Φ. Examples:
  hop tables, address bytes, per-device start channel and stride, LFSR-seeded tables.
- **PHASE_DEPENDENT**: f(·, bind) ≠ f(·, operation). Bind address, bind channel(s), bind period and bind payload layout
  legitimately differ from operation. Often the operational values are *carried* in the bind payload.

Consequences:
1. A property measured in one phase is evidence only for that phase's field. A bind interval is not a packet period.
2. A per-device field is never contradicted because a *different device* used other values (0c3a311 §2.6). It is
   contradicted only if no φ ∈ Φ explains the observation.
3. The session's identity is a pair (id_bind, id_op). The validator's `bound_identity` is id_op.

### I1.2 Generator likelihood (any enumerable family)

Let S be the set of **distinct** channels attributed to one emitter in one phase, with k = |S|. Only the set enters:
repeated visits of a channel are dependent observations (0c3a311 §3.2). The family G has parameter φ uniform on Φ, and
the transmitter visits its table T_φ uniformly. The open-set null H₀ draws the k channels uniformly from the n_scan
scanned channels:

    P(S | G)  = (1/|Φ|) · Σ_{φ ∈ Φ} 1{S ⊆ T_φ} / C(|T_φ|, k)
    P(S | H₀) = 1 / C(n_scan, k)
    LR_G(S)   = P(S | G) / P(S | H₀)          evidence = log₁₀ LR_G  (bans; enters ONE channel block of 0c3a311 §3.1)
    Φ_S       = { φ : S ⊆ T_φ },    H(φ | S) = log₂ |Φ_S|   (uniform posterior)

**Checked against the published special case** (test 01). For the affine pair {c, c+3}, 9 ≤ c ≤ 72 (|Φ| = 64), the set
S = {20, 23} gives |Φ_S| = 1 and LR = C(84,2)/64 = 3486/64 = 54.47, i.e. 1.736 bans. This is exactly 1/p₀ for the
0c3a311 §2.6 value p₀ = 64/C(84,2) = 0.018, before that section's 1/17 floor.

**Worked family** (tests 03-04): modular progression c_j = 2 + (a + j·s) mod 40, j = 0..7, s ∈ {1,3,5,7,11,13},
|Φ| = 240, true φ = (7, 3), n_scan = 42.

| own channels k | consistent φ | H(φ \| S) bits | LR | bans |
|---|---|---|---|---|
| 1 | 48 | 5.585 | 1.05 | 0.021 |
| 2 | 13 | 3.700 | 1.67 | 0.222 |
| 3 | 8 | 3.000 | 6.83 | 0.835 |
| 4 | 5 | 2.322 | 33.3 | 1.523 |
| 8 | 1 | 0.000 | 4.9·10⁵ | 5.692 |

The evidence a single own channel carries about a per-device table is essentially zero (0.02 bans). That is the formal
reason why "≥ 3 channels" is a sufficiency condition at all, and why channels lent by another emitter are so damaging (I2).

**Next channel to listen to.** For each unseen channel c, π_c = |{φ ∈ Φ_S : c ∈ T_φ}| / |Φ_S| (`channel_prediction`).
Listening on c has a deterministic seen / not-seen outcome under each φ, so EIG(c) = H₂(π_c), the binary entropy. This
is the channel-activity probe of the 0c3a311 §4.1 table, with the TX_ID_DERIVED row upgraded from "population marginal"
to an exact predictive distribution whenever the generator family is known.

Test 02: a set outside every T_φ gives LR = 0. That contradicts the **family**, not H₀. It means either a wrong family
or wrong attribution (I2), and must not be reported as "contradicts protocol X" without first ruling out attribution.

### I1.3 Pseudocode (drop-in for the channel block)

    def channel_block(h, S_attributed, n_scan, scan_was_hypothesis_independent):
        if not scan_was_hypothesis_independent:            # tool/operator chose channels (0c3a311 §2.6): p0 = 1
            return 0.0
        if h.table_class == "ID_DERIVED" and h.generator:   # new: any enumerable family
            ev = generator_evidence(h.generator, S_attributed, n_scan)
            if ev.contradicted:
                return CONTRADICT_FAMILY                    # handled as a block value of -1.69 bans (0c3a311 eps floor)
            return min(ev.bans, 1.69)                       # block cap of 0c3a311 §4.1
        return published_rule(h, S_attributed)              # FIXED / PARTIAL / predicate as in 0c3a311 §2.6

### I1.4 Identity change across startup and normal operation

The observed identity sequence is i₁, i₂, … (address if printed, else length; `SHARED_VALIDATOR_BEHAVIORAL_SPEC` §S7.1).
A **phase transition** b → o is supported in tiers (`transition_evidence`):

| tier | condition | use |
|---|---|---|
| NONE | one identity, or o interleaves with b by more than max_gap records (two emitters on air at once) | no transition. Treat as mixture (I2) |
| ORDER_ONLY | b's last record precedes o's first (within max_gap) | weak: bind step still needs context |
| SUPPORTED | ORDER_ONLY, plus b was seen in `tx_alone` and o was not | validator bind step VALID, bound_identity = o |
| STRONG | SUPPORTED, plus o's address bytes occur inside b's payloads | the bind payload carries the operational identity |

Interleaving is the discriminator between "one transmitter changed phase" and "a second transmitter was switched on"
(test 07). A phase change is a single change point. Two emitters produce alternation. Sufficient statistics are kept
**per phase** and never pooled (`per_phase`, test 09): pooling a 9 ms bind interval with a 4 ms operational one makes
the 0c3a311 §1.3 lattice estimator return their common divisor.

---

## I2. Mixtures of emitters and the 033809 class

### I2.1 Per-emitter sufficient-statistic partition

A take is partitioned as {(e, 𝒞_e, 𝒯_e, 𝒱_e)}, where 𝒞_e is the channel multiset, 𝒯_e the device-clock times (or printed
intervals with both ends in e), and 𝒱_e the per-position byte-value multisets. Every step question is a statistic of
**one** element, the session's transmitter e* (spec §S7.2), never of the union.

### I2.2 Pooling can only make an insufficient take look sufficient

Let s be a sufficiency statistic that is monotone under union. Examples: channel coverage |{c : 𝒞(c) ≥ 3}|, number of
held values at a position, number of distinct intervals, identity regimes. Then for any partition

    s(∪_e 𝒳_e) ≥ s(𝒳_{e*})

because 𝒳_{e*} ⊆ ∪_e 𝒳_e and s is monotone. So pooling never turns a sufficient take into an insufficient one, but it
can turn an insufficient one into an apparently sufficient one. **Every error introduced by pooling is a false
acceptance** (test 11: in every one of 200 random three-emitter draws that contain the main emitter, inflation ≥ 0).

The same holds for the movement statistic. By the law of total variance, for a byte pooled over emitters,

    Var_pool = E_e[Var_e] + Var_e(E[b | e]),

so a byte constant within every emitter (E[Var_e] = 0) shows pooled variance equal to the between-emitter term (test
12: 0x55 × 100 with 0x56 × 40 gives within 0, between > 0). An ID byte therefore "moves" and a rest take "contains
movement", or a control take "contains the control", purely because two emitters were pooled.

**033809 class, formally:** s = coverage, s(pool) = 4, s(e*) = 1, inflation 3 (test 10; public vector EQ-14).

### I2.3 Attribution-robust statistic

When identity is weak (no address: identity by length), the attribution itself is uncertain. Let 𝒜 be the set of
attributions the data cannot exclude: each is a predicate "this record belongs to e*". Each must be consistent with:
- (a) printed addresses;
- (b) partition bytes (spec §S7.3: per-channel-pure bytes that split the channels into 2..k−1 groups);
- (c) the period lattice (I2.4).

The statistic the validator may use is

    s_robust = min_{A ∈ 𝒜} s(records attributed to e* under A)

and sufficiency requires s_robust ≥ τ. Taking the minimum over admissible attributions bounds false acceptance by the
data's own ambiguity. Its cost is at most one extra request, because the counterfactual policy (S2) stops asking once a
repeat is no longer expected to remove the ambiguity (test 29). Test 13: attributions {all len-8 frames, frames with
byte0 = 0x55} give coverage [4, 1], so s_robust = 1.

### I2.4 Period-lattice test for interleaving (device clock)

For one emitter with packet period P and missed packets, consecutive own differences lie near k·P. Define

    Λ(P, δ) = (1/(n−1)) · #{ i : |d_i − k_i P| ≤ δ },   k_i = max(1, round(d_i / P)),   d_i = (t_i − t_{i−1}) mod 2³²

If records are pooled with an independent emitter whose share is w, a consecutive pair is own-own with probability
about (1 − w)², and any other pair lands near the lattice only by chance 2δ/P:

    E[Λ] ≈ (1 − w)² + (1 − (1 − w)²) · 2δ/P

With w = 0.375 and δ/P = 150/7000 this gives E[Λ] ≈ 0.39 + 0.61 · 0.043 = 0.42. Test 14 (simulated) measures
Λ = 1.000 for the pure emitter and Λ = 0.279 for the mixture. **Rule:** flag ATTRIBUTION_AMBIGUOUS when Λ(P̂, δ) < 0.8 with
P̂ from 0c3a311 §1.3 run on the main emitter, δ = max(3 % P̂, 3σ_jitter). Printed-interval tools (XN297Dump AUTO) measure
inter-arrival over all emitters, so the test applies to them only when both ends of an interval are attributed to e*.

---

## I3. Byte roles: control fields versus counters, sequences, phases and channel indices

Values of one byte position b_t of e*'s modal frames, channels c_t, runs R (consecutive equal values collapsed):

| measure | definition | counter / phase | sequence with drops | channel index | operator control |
|---|---|---|---|---|---|
| h_run | H(R_{k+1} \| R_k) | **0** | > 0 | – | **> 0** (back-and-forth) |
| step law | (R_{k+1} − R_k) mod M | concentrated | **monotone, all in 1..M/4** | – | both signs |
| i_ch | I(b; c) / H(b) | ≈ 0 | ≈ 0 | **≈ 1** | ≈ 0 |
| mean run | frames / \|R\| | **< 5** | **< 5** | any | **≫ 5** (holds of seconds) |
| rest contrast | held values in a rest take | ≥ 2 | ≥ 2 | ≥ 2 if ≥ 2 channels | **1** |

Frame-level predictability H(b_t | b_{t−1}) is **not** a usable discriminator. A held control is extremely predictable
from its previous frame, because persistence makes the conditional entropy small for controls too. The run level
removes persistence, and the mean run length separates machine-rate changes from operator holds.

Decision (`byte_role`, first match):
1. CONSTANT (≤ 1 held value);
2. CHANNEL_INDEX (≥ 3 channels and i_ch ≥ 0.9);
3. COUNTER (mean run < 5 and [h_run = 0 over ≥ 2 cycles, or monotone step law over ≥ 8 runs]);
4. NOT_CONTROL (varies inside the rest take);
5. CONTROL.

Tests 15-22b:
- rolling counter, resent counter, a 2-bit phase every 2nd frame, and a sequence number with drops of 1-3 → COUNTER;
- channel index → CHANNEL_INDEX (i_ch = 1.000);
- back-and-forth throttle → CONTROL;
- a byte that varies at rest → NOT_CONTROL;
- a switch toggled 8 times with 40-frame holds (a deterministic 2-cycle, but slow) → CONTROL.

The rest contrast is the strongest single discriminator, and it is free: the rest step already exists. The validator
should pass the accepted rest take's per-position held sets into the control step.

**Documented limit** (test 22): a one-way ramp at machine rate (a value per frame) is indistinguishable from a sequence
number. The instruction "one end, middle, other end, and back" is what breaks the ambiguity, which is a reason never to
shorten it.

The validator's deterministic-cycle rule (spec §S8.2 rule 4) is rule 3 of this decision, restricted to what can be
computed from one take. Public vectors EQ-16 (caught), EQ-17 and EQ-26 (spared).

---

## S1. Sufficiency is realised information about the step's own question

A recording is sufficient when it reduced the uncertainty of **its step's question** Q_s, not when it holds many valid
packets:

    ΔI_realised(r) = H(q_prior(Q_s | 𝒦)) − H(q_post(Q_s | 𝒦, r))     sufficient ⇔ ΔI_realised ≥ τ_s

Q_s and its likelihoods per step (`sufficiency_eig.py`):

| step | Q_s (finite) | observation | key modelling choice |
|---|---|---|---|
| control | which byte position carries the control (n positions + "none") | set of moved non-masquerading positions (I3) | latent compliance m: if the operator did not move, y = ∅ is uninformative about the position |
| link_rest (channels) | φ ∈ Φ of the generator family, or 0c3a311 §2.6 class | S of **attributed** channels | I1.2 |
| link_rest (timing) | packet period on a grid | distinct interval values (one block each) | missed-packet law P(k) = (1 − μ)μ^{k−1}, μ = 0.1 |
| bind | transition tier (I1.4) | identity sequence | SUPPORTED/STRONG resolve it |

Numbers (tests 23-25; emulator/simulated):

| case | H prior | H post | ΔI | τ | verdict |
|---|---|---|---|---|---|
| control, byte 1 moved (n = 8, compliance 0.9) | 3.170 | 0.011 | **3.159** | 2.0 | sufficient |
| control, nothing moved | 3.170 | 2.325 | 0.845 | 2.0 | insufficient: the information went into "the operator did not move", not the position |
| channels: 1 own channel (modular, I1.2) | 7.907 | 5.585 | 2.322 | – | far less than 3 own channels (4.907) |
| channels: 1 own + 2 foreign | 7.907 | 7.907 | 0 | – | **family contradicted**: the attribution failure shows up instead of being hidden |
| period: 80 intervals at 7000 µs, 10 % missed, grid 3000-12000/500 | 4.248 | 1.5·10⁻⁷ | **4.248** | 1.5 | sufficient; MAP 7000, not the sub-harmonic 3500 |
| period: tool prints no time | 4.248 | 4.248 | 0 | 1.5 | insufficient, and no repeat can help (S2) |

The missed-packet law is what resolves the 0c3a311 §1.4 sub-harmonic: P/2 explains every interval, but only with
k = 2 everywhere, paying μ per interval.

## S2. Counterfactual repeat resolution

Before instructing a repeat a, the validator must expect it to resolve the missing evidence:

    E[ΔI(a) | f, κ] = p_resolve(f, a, κ) · ΔI_full(Q_s)        issue a only if E[ΔI(a) | f, κ] > τ_resolve

Here f is the failure cause (from the reason code), κ the declared capabilities/pathway, and ΔI_full the gain of a fully
successful take. p_resolve is the posterior mean of Beta(α_{f,a}, β_{f,a} + failures), so each earlier repeat that failed
with the same signature lowers it. Among feasible actions choose the best rate E[ΔI(a)] / cost(a) (contributor seconds).

Planning defaults (α, β), fixed in advance and **to be replaced by rates measured on held-out sessions**:

| cause (reason codes) | action → (α, β) | pathway A | pathway B |
|---|---|---|---|
| operator, no movement (INS_NO_MOVEMENT) | repeat with instruction (9, 1) | ask | ask |
| started late (INS_BIND_STARTED_LATE) | repeat with instruction (8, 2) | ask | ask |
| same file (CON_REPEATED_RECORDING) | new recording (19, 1) | ask | ask |
| other emitter (INS_CHANNELS_FROM_OTHER_EMITTER, CON_FOREIGN_EMITTER) | remove devices (3, 2) | ask once | ask once |
| transport loss (INS_TRANSPORT_LOSS) | page in front (4, 1) | ask | ask |
| wrong device mode (CON_WRONG_DEVICE_MODE) | select XN297Dump AUTO (9, 1); repeat same (1, 99) | select AUTO | n/a |
| fixed-channel tool (LIM_FIXED_CHANNEL) | repeat same (0, 1); select AUTO (7, 3); host sweep (9, 1) | **select AUTO** | **host sweep (no contributor effort)** |
| tool prints no time (LIM_TIMING_NOT_PROVIDED) | repeat same (0, 1) | **instrument-limited** | **instrument-limited** |
| scanning-tool timing (LIM_IRREGULAR_SCAN_TIMING) | repeat same (0, 1); host fixed-channel listen (8, 2) | instrument-limited | host listen |

**Bounded effort emerges** (tests 29-30). With ΔI_full = 3 bits and τ_resolve = 1.5 bits:
- the "other emitter" cause is asked about at most **once** (0.6 · 3 = 1.8 > 1.5; after one failure 0.5 · 3 = 1.5, stop →
  accept with limits and flag ATTRIBUTION_AMBIGUOUS);
- operator causes may be asked up to 8 times, but the expected number of requests is 1.11;
- transport loss is capped at 3, with 1.24 requests expected.

In deployment a per-step budget (recommended: 2) bounds the operator causes as well.

## S3. Coupling to the 0c3a311 planner: accept and move on

A take that is not fully sufficient should still be accepted (with its limits listed) when the session gains more by
moving on. With rate_next = max_{a'} EIG(a')/cost(a') from the 0c3a311 §4.2 planner over the remaining steps:

    if E[ΔI(repeat)] / cost(repeat) < rate_next:   accept-with-limits, defer the repeat to the end of the session

Test 31: transport loss with ΔI_full = 1 bit gives 0.8 bits / 80 s = 0.01 bits/s. It is deferred when the next step offers
0.05 bits/s, and asked when that step offers 0.001 bits/s. This turns "maximise useful information from the first
session while minimising repeats" into one comparison of rates.

## S4. Pseudocode: one finished take

    def validate_take(take, step, ctx, caps, pathway):
        canon = canonical_layer(take)                                   # SHARED_VALIDATOR_BEHAVIORAL_SPEC S2-S6
        if integrity_failure(canon):  return integrity_verdict(canon)  # S10.1, deterministic codes
        P = partition(canon.records)                                    # I2.1
        e_star = session_identity(P, ctx)                               # S7.2
        A = admissible_attributions(P, e_star, canon)                   # addresses, partition bytes, lattice (I2.3-I2.4)
        roles = {j: byte_role(V_j(e_star), ch(e_star), rest_held(ctx)) for j in positions}   # I3
        q_prior = question_prior(step, ctx)                             # Q_s given accepted takes
        q_post  = min_over(A, lambda a: posterior(step, q_prior, stats(P, e_star, a, roles)))  # robust: least informative
        gain = H(q_prior) - H(q_post)
        if gain >= tau[step]:  return VALID(limits=instrument_limits(caps))
        f = failure_cause(step, canon, P, roles, caps)                  # maps to a reason code (spec S11)
        c = choose_correction(f, pathway, full_gain(step), tau_resolve, failures=ctx.failures(step, f),
                              next_step_rate=planner.best_rate(ctx))
        if c.action:  return verdict_for(f, repeat=True, instruction=c.action)
        return INSTRUMENT_LIMITED(f) if f in INSTRUMENT_CAUSES else ACCEPT_WITH_LIMITS(f)

The deterministic reason codes of the shared specification remain what Python and JavaScript must agree on. The gain,
τ and Beta parameters are additional, versioned outputs (`hdng-capture-sufficiency/0`) and are not yet part of the
equivalence contract.

## Acceptance criteria for an implementation (emulator/simulated unless stated)

1. Reproduces tests 01-32 (33 tests) of `test_math_continuation.py` numerically.
2. On the public vectors: EQ-14, EQ-15 and EQ-16 rejected; EQ-17, EQ-23 and EQ-26 accepted.
3. No repeat instruction is ever issued for a cause whose p_resolve is 0 under the declared capabilities: tool
   prints no time; fixed channel with a repeat of the same mode.
4. Reported quantities are labelled as planning weights or measured rates, **never as probabilities of correctness**
   (0c3a311 §3.4). Beta parameters stay defaults until replaced by rates measured on held-out sessions.

## Reference test index (`math_continuation_reference/test_math_continuation.py`, 33 tests, all emulator/simulated)

| tests | area |
|---|---|
| 01-05 | I1.2 generator likelihood: affine (matches 0c3a311 §2.6), contradiction, modular shrinkage, prediction set, LFSR family |
| 06-09 | I1.4 transitions: STRONG, interleaving = NONE, ORDER_ONLY, per-phase statistics |
| 10-14 | I2: 033809 inflation, monotonicity over 200 random mixtures, total variance, robust minimum, period lattice |
| 15-22b | I3 byte roles (9 tests, including the switch-with-holds guard and the one-way-ramp limit) |
| 23-25 | S1 realised gain: control, channels (attributed vs pooled), period (miss law, no time) |
| 26-32 | S2-S3: no-time tool, pathway-dependent correction, wrong mode, failure-bounded requests, operator vs environment, move-on rule, end-to-end decide |

Run: `python3 math_continuation_reference/run_tests.py`. It runs the suite in two separate interpreter processes and
checks that per-test outcomes and probe values are byte-identical (digest recorded in the results file).

## Limits

- Generator families must be enumerable from a source audit. For an unknown family only the 0c3a311 §2.6 classes apply.
- The partition-byte and lattice tests can split a legitimate transmitter whose bytes depend on hop slot, or which uses
  two interleaved periods. Robust minimum plus the one-request cap bounds the cost, but does not remove it.
- Every probability-like number here is a planning weight under stated defaults, not a calibrated probability.
- Nothing here has been run on hardware or live RF.
