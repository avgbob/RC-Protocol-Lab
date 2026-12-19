# HOPDIAG-NG receive-side mathematical specification for implementation

**Audience:** the implementation engineer (Claude) on HOPDIAG-NG.
**Status:** implementation-ready specification, pseudocode and reference tests. This audit branch changes no
RX or TX implementation.
**Interface baseline:** `origin/research/hopdiag-ng-irx4-beta` @ `6913c56c24d93110540922cc16300bbd1fb4f509`
(2026-12-19 16:24 EST). Every `file Lx-Ly` citation below refers to that commit under `hopdiag-ng/host/`.
**Protocol database:** the bundled `third_party/hopdiag_fingerprints_db/protocol_fingerprints.json` (107 protocols,
SHA-256 `085886bc…a8fd69`), extracted from upstream `pascallanger/DIY-Multiprotocol-TX-Module` @ `85810ab2`.
**Evidence base:** Set 1 (`research/hopdiag-independent-acceptance` @ `cfa5d7d`, failure modes only), the prior
audit documents on this branch, the upstream source at `85810ab2`, and synthetic examples built for this document.
No other acceptance material was used.
**Provenance of every number here:** **emulator/simulated**. The reference tests generate their own records and frames.
Set 1 failure modes appear only as synthetic rebuilds from their published parameters. No hardware validation is
claimed, and no number in this document is a probability.

Reference implementation and tests: [`math_spec_reference/`](math_spec_reference/). There are 42 stdlib-only
`unittest` cases, run twice with identical SHA-256 digests (`results/reference_test_results.json`).

---

## 0. Summary of the design

| area | current behaviour at 6913c56 | specified replacement |
|---|---|---|
| 1 period | `flow.py` L145-L168 takes the shortest frequent 50 µs interval class. L148 masks `(b-a) & 0xFFFFFFFF`. Duplicates are removed only by `dt > 0` (L149). `blindrf/session.py` `Unwrap` L57-L59 treats any step back of more than 2^31 as a wrap. `blindrf/analysis.py` `period_estimate` L393-L432 uses a median start interval with ±3 % multiples. | Raw de-duplication, then a wrap guard that accepts a wrap only in [2^32-W, 2^32) → [0, W), with run splitting. Then an approximate-GCD lattice estimator with a binomial significance test, a Bonferroni correction over candidates, the largest admissible lattice, a least-squares refit and an explicit interval. The revisit factor L is reported as a **set**, and period compatibility is EXACT / HARMONIC_RESOLVED / AMBIGUOUS_COMPATIBLE / INCOMPATIBLE, with a null coverage p0 that counts every cited period and every admissible L. |
| 2 identification | `hyp.py` `rank()` L290-L385 eliminates on any contradiction and names on counts of supports. Missing values are neutral, so sparse entries survive elimination. Sync tails are neutral (L280-L282). Rate is compared exactly (L223-L224). Channels must be a subset (L229-L230). | Stage 1 is a family gate on the **exact check identity** (width, poly, init, xorout, reflection, coverage) and the whitening / FEC state. Stage 2 is open-set scoring against H_0: missing value → 0 bans, matched value → −log10 p0, preamble/repeat-aware sync, rate tolerance max(0.15 %, 150 bit/s), table classes FIXED_CONSTANT / TX_ID_DERIVED / PARTIAL_EXAMPLE. |
| 3 evidence | Supports are counted per feature, coupled features count twice, and `m·(n/84)^k ≤ 0.02` with a clamp (L329-L345). `RatePlanner` treats repeats as independent (`session.py` L72, L95-L98). | One value per physically coupled block (Fréchet bound or a capped joint). Blocks add under a stated independence assumption. Repeats are de-duplicated per block. Name iff e_top ≥ τ0 = log10(K_eff·M/α) **and** margin ≥ Δ = 2 bans; otherwise TIE_GROUP or ABSTAIN. Report bans, never a probability without a calibration certificate. |
| 4 experiments | `next_experiment()` L400+ minimises expected survivors among at most 12 candidates. `RatePlanner.candidates()` L100-L112 computes EIG on a posterior inflated by repeats. | EIG / cost over capability-filtered actions, with belief q(h) ∝ π(h)·10^{e_h} over {H_0} ∪ candidates. Repeated block keys have EIG 0 and never update q. The planner stops on NAMED, NO_INFORMATIVE_ACTION, INSTRUMENT_LIMITED, CORPUS_GAP or BUDGET. |
| 5 epistemic state | `flow.import_dump` L234-L247 still labels undeclared imports RECORDED (L235-L237). | Three orthogonal enums (measurement uncertainty, instrument limitation, corpus limitation) plus provenance. Imports default to IMPORTED_UNVERIFIED_PROVENANCE. Validator invariants E0 to E9. |

Results of the reference model on the 107-entry database (emulator/simulated, best-case observations, `ideal_observation()`):

| operating point | named, closed set (true entry present) | **false names, open set** (true entry removed) |
|---|---|---|
| α = 0.01, M = 10 (strict family-wise 1 %, default) | 2 / 107 (HoTT, JOYSWAY) | **0 / 107** (Clopper-Pearson 95 % upper 3.4 %) |
| α = 0.01, M = 1 (nominal per-pattern 1 %) | 8 / 107 | 0 / 107 |
| α = 0.05, M = 1 | 22 / 107 | 1 / 107 |
| α = 0.10, M = 1 | 31 / 107 | 1 / 107 |

The current rule named a wrong protocol in 72 of 106 leave-one-out cases
(`HOPDIAG_STATISTICAL_CONFIDENCE_ASSESSMENT.md` `4). The low closed-set naming rate is **the real information
content of the CONFIRMED database fields**, not a defect of the rule. More names require more discriminating
measurements (Area 4) or source-audited database fields (`6.3), never a lower threshold.

---

## 1. General packet-period inference

### 1.1 Observation model

The transmitter sends packet j at τ_j = τ_0 + j·T_pkt + η_j (η_j: transmitter scheduling jitter) on channel
c(j). Within a hop tour of L_tour slots the schedule is periodic: c(j + L_tour) = c(j). A receiver dwelling on
channel c can only see slots S_c = { j : c(j) = c }. Let g_c = gcd{ j' − j : j, j' ∈ S_c }. The packets the receiver
can see then lie on the lattice

    τ ∈ τ_c + g_c · T_pkt · ℤ,        T_obs := g_c · T_pkt          (the single-channel revisit period)

For a channel used once per tour g_c = L_tour. For a channel used r times at even spacing, g_c = L_tour / r.
The instrument reports device times t = (1 + δ)·τ + ε + q, where δ ∈ [−δ_max, δ_max] is the relative clock error
(ppm), ε ~ (0, σ²) is timestamp jitter and q is quantisation. Packets are missed independently or in bursts. The
observed intervals on one channel are

    Δt_i = m_i · T_obs · (1 + δ) + e_i,     m_i ∈ {1, 2, …, m_max},    |e_i| ≤ tol_i

    tol_i = 3·sqrt(2σ² + q²) + δ_max · Δt_i            (two timestamps per interval; drift grows with the interval)

Throughout, **L** denotes the unknown factor g_c (the "revisit factor"), so T_obs = L · T_pkt.

### 1.2 Input hygiene (mandatory, in this order)

1. **Raw de-duplication**: drop exact repeats of `(segment, channel, payload_hash, raw_device_t)` in log order.
   This must happen *before* unwrapping. A tool that prints a block twice produces a backward jump, and without this
   step the copy becomes a second run and is counted again (reference: `dedupe_raw`; test 01 has 4 packets printed
   twice, giving n_distinct = 4 < MIN_FRAMES and UNRESOLVED).
2. **Wrap guard and run splitting** per segment, in log order:

       if t < t_prev:
           if t_prev > 2^32 − W and t < W:  base += 2^32           # genuine wrap
           else:                             new run, record a backward-jump event, form NO interval
       elif t − t_prev > G:                  new run (another recording / long gap)

   Defaults: W = 6·10^7 µs (60 s), G = 10^6 µs. W must exceed the largest plausible gap at the wrap and stay far
   below 2^31. A step back from 1,006,000 to 1,002,000 µs therefore never becomes `(b − a) & 0xFFFFFFFF =
   4,294,963,296 µs` (test 04 reproduces the legacy value from `flow.py` L148 and shows it is not formed). A device
   reset in mid-range (3·10^9 → 10^3) is a new run, not a wrap. `session.py` `Unwrap` L57-L59 would accept it as a
   wrap because its only test is a step back of more than 2^31.
3. **dt = 0 de-duplication** within (run, segment, channel). One radio cannot receive two frames in the same
   microsecond, so the second is a duplicate (test 02).
4. **Frame-count gates use n_distinct** (after steps 1 to 3), never raw lines: `MIN_FRAMES` (`flow.py` L29) and the
   interval count (L150).
5. **Intervals** are formed only within one (run, segment, channel), never across channels: an interval between two
   channels is a phase, not a period.

### 1.3 Approximate-GCD lattice estimator

Input: intervals {d_i}, i = 1..n, after hygiene. Parameters: [T_min, T_max] = [300, 120 000] µs, σ, q, δ_max, m_max
= 16, α_T = 0.01, ε_f = 0.05, z = 3.

    CANDIDATES  C = { d/k : d among the 32 smallest distinct d_i, k = 1..m_max, T_min ≤ d/k ≤ T_max }
    for T in C:
        I(T)   = { i : m_i = max(1, round(d_i/T)) ≤ m_max and |d_i − m_i T| ≤ tol_i }
        p_c(T) = min(1, 2·mean(tol)/T)                     # chance that a random interval lands within tol of the lattice
        S(T)   = −log10 P( Bin(n, p_c(T)) ≥ |I(T)| )        # significance in bans
    SIGNIFICANT = { T : S(T) ≥ log10(|C| / α_T) }           # Bonferroni over every candidate tried
    if SIGNIFICANT empty: UNRESOLVED ("no lattice better than chance")
    f* = max_T |I(T)|/n over SIGNIFICANT
    T0 = max { T ∈ SIGNIFICANT : |I(T)|/n ≥ f* − ε_f }      # LARGEST admissible lattice = approximate GCD
    repeat 3×:  I ← I(T);  T ← Σ m_i d_i / Σ m_i²             # least squares through the origin
    s² = Σ r_i² / (|I| − 1),  SE = s / sqrt(Σ m_i²)
    interval [T − h, T + h],  h = z·SE + δ_max·T + q / Σ m_i
    report T_obs, interval, SE, n_inliers, n_cycles = Σ m_i, missed = Σ (m_i − 1), multiplier histogram,
           rms residual, S(T0), Bonferroni bar, subharmonic risk (`1.4)

Why the largest admissible T: every divisor T/j explains the same inliers, so a smallest-residual criterion always
drifts to sub-harmonics. Among lattices that explain the data as well (within ε_f) and beat chance after correction,
the largest is the GCD. Very small T are rejected automatically because p_c(T) → 1 makes S(T) ≈ 0.

Reference behaviour (test 05): T = 6000 µs, 40 % missed, σ = 8 µs, +80 ppm, 300 tours. The estimate is
6000.33 µs with interval [5998.41, 6002.24], which contains both 6000 and 6000·(1 + 80 ppm); n_cycles = 297,
121 missed slots, S = 323.6 bans. Poisson intervals are UNRESOLVED (test 07).

### 1.4 Sub-harmonic risk and why it does not resolve L

If misses are independent with per-slot reception probability p, an interval between received slots is an odd
multiple of T/2 with probability 1/(2 − p). If the true lattice were T/2, with p' = |I| / (2·n_cycles), the
probability of seeing no odd multiple among |I| intervals is

    risk = ((1 − p') / (2 − p'))^|I|

This is reported, and it is tiny for |I| ≥ 10 (test 06: < 10^-6). **It is not evidence about L.** Under a
deterministic hop schedule the misses of the intermediate slots are not independent: the receiver is on another
channel by construction. That is exactly why T_obs = L·T_pkt is a separate, irreducible ambiguity (test 08 builds a
4-channel hop and gets T_obs = 24 000.3 µs with risk ≈ 0, while T_pkt = 6000 µs).

### 1.5 Revisit factor L: distinguishing T_revisit from T_packet

The honest set of factors:

    known hop length L*            → 𝓛 = {L*}
    T_pkt measured directly as [B_lo, B_hi]
      (energy trace of the transmitter alone across the band, or ≥ 2 channels on ONE clock / fast sweep)
                                   → 𝓛 = { L ≥ 1 : L·[B_lo, B_hi] ∩ [T_lo, T_hi] ≠ ∅ }
    single-channel dwell only      → 𝓛 = { L : L_lb ≤ L ≤ min(L_max, ⌊T_hi / T_pkt,min⌋) },
                                     L_lb = number of distinct hop channels found in one tour (each is used at least once)

The status is RESOLVED iff |𝓛| = 1. Per-L packet-period intervals are [T_lo/L, T_hi/L]. Rules:

- A finding `packet_period_us` may be **MEASURED** only when T_pkt was measured directly, and **DERIVED** only when
  |𝓛| = 1. Otherwise only `revisit_us` is MEASURED and `packet_period_us` is UNRESOLVED, carrying the set 𝓛
  (validator E8). `engine.py` `hop_timing` L1113-L1154 already separates these quantities. The specification adds
  the explicit set 𝓛 and its use in scoring.
- Set 1 ACC-10 (24 000 = 4 × 6000) is rebuilt in test 08: |𝓛| = 61 under a single-channel dwell with 4 channels
  found. A burst-repetition measurement of [5995, 6005] µs resolves 𝓛 = {4}.
- Set 1 ACC-11 (6000 = 2 × 3000) is rebuilt in test 09: KF606's 3000 µs is AMBIGUOUS_COMPATIBLE, and becomes
  HARMONIC_RESOLVED with more evidence once L = 2 is known.

### 1.6 Scoring a protocol's cited periods

For an entry h with cited periods P_h (CONFIRMED_CONSTANT list), a measured revisit interval [T_lo, T_hi]
(half-width w = (T_hi − T_lo)/2) and the set 𝓛:

    window(p, L) = [ L·p·(1 − r) − a ,  L·p·(1 + r) + a ]          r = 0.005, a = 20 µs (DB / implementation tolerance)
    MATCHED      = { (L, p) : window(p, L) ∩ [T_lo, T_hi] ≠ ∅ }
    status       = INCOMPATIBLE            if MATCHED = ∅            → hard contradiction (𝓛 is complete by construction)
                   EXACT                   if 𝓛 = {1}
                   HARMONIC_RESOLVED       if 𝓛 = {L}, L > 1
                   AMBIGUOUS_COMPATIBLE    if |𝓛| > 1                → weak support, never a contradiction
    null coverage  p0_h = max( p_floor,  | ⋃_{p,L} log(window(p,L) ± w) ∩ log[N_lo, N_hi] |  /  log(N_hi/N_lo) )
                   [N_lo, N_hi] = [300, 120 000] µs,  p_floor = 10^-3
    evidence       e = −log10 p0_h   (only when compatible), then floored by the population share (`2.5)

The union over (p, L) **is** the per-entry multiple-comparison correction. Every cited period and every admissible
factor is one more chance for a coincidental match. The 107-way correction is applied once, at the decision (`3.4).
Reference values (test 10): FX's 10 periods under legacy ±3 % windows with L unresolved give p0 = 0.69 (0.16
bans, i.e. no evidence). One period with a measured ±4 µs window and L = 1 gives p0 = 0.0023. For context, the legacy
±3 % windows around all 189 distinct database periods cover 85.1 % of log[300, 30 000] µs.

### 1.7 Pseudocode (drop-in for `flow.blind()` L145-L168 and `engine.period_runs()` L566-L583)

```text
def infer_period(records, caps, hop_info):
    raw, ndup = dedupe_raw(records)
    runs      = unwrap_runs(raw, W=60e6, G=1e6)            # backward jumps → new run + event
    distinct  = dedupe_zero_dt(runs)
    if len(distinct) < MIN_FRAMES: return UNRESOLVED("fewer than MIN_FRAMES distinct frames")
    ivs       = intervals_per(run, segment, channel)
    est       = estimate_lattice_period(ivs, sigma=caps.clock_domain.jitter_bound_us or 10,
                                        q=caps.clock_domain.unit_us, ppm=caps.clock_ppm or 100)
    if est.status != ESTIMATED: return est
    L_set     = resolve_harmonic_factor(est.interval, known_L=hop_info.L, burst_repetition=hop_info.T_burst,
                                        hop_channels_found=len(hop_info.channels))
    findings: revisit_us = MEASURED(est, capture_ids)
              packet_period_us = MEASURED if T_burst measured, DERIVED if |L_set| == 1, else UNRESOLVED(L_set)
```

Data structure (JSON) emitted beside the existing `timing` finding (the values are illustrative):

```json
{"revisit_us": {"value": 24000.31, "interval": [23996.9, 24003.7], "se_us": 0.62, "n_inliers": 47, "n_cycles": 58,
  "missed_slots": 11, "multipliers": {"1": 38, "2": 7, "3": 2}, "significance_bans": 61.2, "bonferroni_bans": 4.49,
  "subharmonic_risk": 1e-17},
 "harmonic": {"status": "AMBIGUOUS", "factors": [4, 5, 6, "…", 64], "basis": "single-channel dwell only"},
 "packet_period_us": {"label": "UNRESOLVED", "per_factor_interval_us": {"4": [5999.2, 6000.9], "5": [4799.4, 4800.7]}}}
```

---

## 2. Family-hierarchical open-set identification

### 2.1 Hypotheses

H_1 … H_K are the database entries (K = 107). **H_0 = "not in the database"** is the transmitter being any other
protocol, firmware variant or version. H_0 is a real competing hypothesis with a generative model. Its predictive
distribution for a feature is the population marginal: what a transmitter drawn from the population of RC links would
show. The database entries are our only sample of that population, so the marginal is estimated from them with
smoothing and analytic floors (`2.5). Every score is a bound on log10 P(x | H_k) / P(x | H_0).

### 2.2 Stage 1: framing family from exact check identity

A check identity is the tuple **(width, poly, init, xorout, refin, refout, coverage)**, evaluated on the decoded
on-air bytes. Two checks with the same polynomial but a different init, xorout or coverage are *different checks*.
The catalogue (all MSB-first, non-reflected):

| family | identity | source |
|---|---|---|
| `plain_nrf24_shockburst` | (16, 0x1021, 0xFFFF, 0x0000, address+payload) or address+pcf+payload (ESB); (8, 0x07, 0xFF, 0x00, address+payload) | nRF24L01 hardware CRC |
| `xn297_unscrambled` | (16, 0x1021, 0xFFFF, **0xFFFF**, address+payload) | `XN297_EMU.ino` L274-L300 @ 85810ab2 (CRC from 0xFFFF, `~crc`, no scramble) |
| `xn297_scrambled` | (16, 0x1021, **0xB5D2**, **XN297_crc_xorout(true, 8·len)**, address+payload) | `XN297_EMU.ino` L48-L67, `XN297Dump_nrf24l01.ino` L83-L119 @ 85810ab2 |
| `cc2500_packet` | (16, 0x8005, 0xFFFF, 0x0000, length+payload), optional PN9 whitening, optional TI FEC | CC2500 packet engine |
| `other_ssv7241` | (16, 0x1021, 0x3C18, 0x0000, address+payload) | DB mechanism `SSV7241_CRC16_CCITT_INIT_0x3C18` |

The reference ports `XN297_crc_xorout` and builds frames exactly as `XN297_WritePayload()` does. Test 12 confirms
that emulated scrambled XN297 frames verify **only** under (0xB5D2, length table), unscrambled ones **only** under
(0xFFFF, 0xFFFF), and plain nRF24 frames **only** under (0xFFFF, 0x0000). The scramble stream starts
`e3 b1 4b ea 85`, matching the upstream comment. Decision rules:

```text
def classify_family(check, whitening, fec, rate):
    F = all families
    F ← families whose rate set admits rate ± tol      (nRF24/XN297: 250k/1M/2M; CC2500 ≤ 500k)
    if fec == TI_CONV_FEC or whitening == PN9:  F ← F ∩ {cc2500_packet}
    if whitening == XN297_LFSR (descrambling validated): F ← F ∩ {xn297_scrambled}
    # whitening == NONE is NOT used: plain nRF24, unscrambled XN297 and CC2500 without PN9 all send unwhitened bytes
    if check resolved (init and xorout known):
        hits = { f ∈ F : check ∈ catalogue[f] }
        if hits: allowed = {f: "exact" for f in hits}
        else:    allowed = {unknown_family: "exact"} ∪ {f: "software_check_only" for f in F}
    elif check polynomial only:
        allowed = {f: "ambiguous" for f sharing (width, poly)} ∪ {unknown_family: "ambiguous"}
                  ∪ {f: "software_check_only" for the rest of F}
    else: allowed = {f: "ambiguous" for f in F} ∪ {unknown_family: "ambiguous"}
```

An entry is admitted to Stage 2 if one of its families is allowed, or if its family is unknown in the database
(family-ambiguous entry: no family evidence, but not excluded). Under `software_check_only`, entries whose CONFIRMED
check is a hardware identity are excluded, and only `SOFTWARE_CRC` / application-checksum entries remain. Families
come from `emulated_chipset` (CONFIRMED): XN297 / XN297L_ENHANCED map to xn297_scrambled and/or xn297_unscrambled
according to the CONFIRMED whitening modes. NRF24_SB / NRF24_ESB / NRF250K_EMU map to plain_nrf24_shockburst, and so on
(`build_db_extract.py`).

Consequences for current code:
- `CHECK_MAP` (`hyp.py` L57-L59) maps `crc16_0x1021` to {XN297, NRF24_HW, SSV7241}. Replace it with identity
  equality. `observation()` already records `crc@init` (L179-L182); it must also record xorout and coverage.
- `_compare("whitening")` L262-L264 counts observed NONE as *support* for `XN297_UNSCRAMBLED`. It must give no
  support (test 14).
- Set 1 ACC-10 (plain nRF24 CRC init 0xFFFF): Q303 (XN297) is excluded at Stage 1 (test 17), together with 83 other
  entries. 20 more are contradicted at Stage 2, and the single remaining candidate (SLT, 0.91 bans) is far below τ0 =
  5.02, so the result is ABSTAIN.

### 2.3 Stage 2: per-feature comparison

For every admitted entry k and observed feature f, the comparison gives **support** with p0_{k,f},
**contradiction**, or **not comparable** (0 bans, never a contradiction). Hard contradictions remove k from naming.

| feature | support | contradiction | not comparable |
|---|---|---|---|
| bitrate | observed interval within cited rate ± max(0.15 %, 150 bit/s) | measured interval outside every cited rate ± tol | no CONFIRMED rate |
| check | exact identity equality | resolved identity ≠ every CONFIRMED hardware identity, and no software check cited | polynomial-only match; software / application check |
| whitening | XN297 LFSR validated vs cited LFSR | observed NONE vs only scrambling modes; PN9 vs any cited scrambler; LFSR vs no LFSR | observed NONE vs a cited unscrambled mode (no support) |
| fec | – | cited DSSS / RF2500 coding, demodulated without it | other |
| payload_bytes | value ∈ cited set | value ∉ cited set (same counting convention) | no CONFIRMED length |
| frame_bytes | within 1 byte of a cited length (same DB field as payload: same block) | – | – |
| sync_word | `2.4` | `2.4` | `2.4` |
| packet_period_us | `1.6` compatible | `1.6` INCOMPATIBLE | no CONFIRMED period, or 𝓛 unknown |
| channels | `2.6` | FIXED_CONSTANT table and an observed channel outside it | TX_ID_DERIVED / PARTIAL_EXAMPLE outside |
| bind_channels | observed bind channel ∈ cited set (bind phase only) | never (a transmitter need not be binding) | – |
| inner_check | sum8 / xor8 found in payload vs cited APP checksum | – | – |

**Rate tolerance.** max(0.0015·r, 150 bit/s) is the resolution of a rate measured through a demodulator. Redpine's
cited 249 940 bit/s is supported by an observed [249 990, 250 010] (test 19). Set 1 ACC-04 was eliminated in the
current code for a 60 bit/s (0.024 %) offset. In the reference it is excluded **for the right reason**: its CRC
(0x1021, init 0xFFFF, length+payload) is no hardware identity, so the hardware-check entry Redpine is excluded at
Stage 1 (test 20).

### 2.4 Sync-word specificity and re-anchoring

Let o be the observed sync bits (aligned, alignment uncertainty u bits) and q the cited word (|q| ≤ |o|).

```text
def compare_sync(o, q, u):
    p0 = max(2^-L_eff(q), f_reuse)          # L_eff = shortest unit q is an exact repetition of; f_reuse = 1e-3
    for shift s in [-u, u]:
        if tail_at(o, s) == q:
            prefix = bits of o before q
            if prefix == "":                    MATCH_EXACT
            elif prefix alternates (preamble): MATCH_PREAMBLE_REANCHOR     # HoTT: aaaa|2c6e
            elif prefix is a suffix of q·q·…:  MATCH_REPEATED_SYNC         # CC2500 30/32 mode: d391|d391
            else:                               SUFFIX_COLLISION → contradiction if u == 0 else not comparable
            evidence = max(0, −log10 p0 − log10(2u + 1))                   # alignment search is a multiple comparison
    no tail match: MISMATCH → contradiction
```

- `aaaa2c6e` vs HoTT `2c6e`: MATCH_PREAMBLE_REANCHOR, L_eff = 16, p0 = max(2^-16, 10^-3), 3.0 bans. With the rest of
  the observation (exact CC2500 identity, 22 bytes, 10 000 µs with L = 1) HoTT is **NAMED** at 6.14 bans ≥ τ0 = 5.02
  (test 21).
- `dead7d7d` vs Skyartc `7d7d`: SUFFIX_COLLISION. A CC2500 link with a 16-bit sync sends preamble in front of it, so
  `dead` contradicts the entry when the alignment is certain (test 22). This replaces the neutral rule at `hyp.py`
  L280-L282, which never contradicts a collision and never supports a genuine re-anchor.
- L_eff(`7d7d`) = 8: a repeated byte carries 8 bits, not 16. L_eff(`aaaa`) = 2 (test 23).
- f_reuse = 10^-3 is an assumed population reuse floor. It caps every sync match at 3 bans until it is measured on
  out-of-database recordings.

### 2.5 Null probabilities p0 and the "missing ≠ likelihood 1" rule

For a supported feature:

    p0_{k,f} = analytic null (sync `2.4`, period `1.6`, channels `2.6`)  floored by
               share_{k,f} = (1 + #{j ≠ k : j matches the observation on f}) / (1 + #{j ≠ k : j predicts f})
    (share is used alone for features without an analytic null; the floor applies when ≥ 10 other entries predict f)
    e_{k,f} = −log10 p0_{k,f}  bans

The share is the leave-one-out, add-one estimate of how often an unrelated transmitter would match k's prediction.
The floor covers what a uniform analytic null ignores: copied channel tables and common periods. It removes the only
false names the reference had without it. XK and MoFly cite the identical 28-channel table, so either one was named
for the other's transmitter at 7.14 bans. With the share floor, p0 = 2/17 and neither is named.

**Missing database value → likelihood ratio 1 against H_0 (0 bans).** P(x_f | H_k) := P(x_f | H_0) for every f the
entry does not CONFIRM.
*Why this removes survivorship.* In a closed-set posterior π_k ∝ Π_f P(x_f | H_k), the current neutral treatment
amounts to P(x_f | H_k) = 1 for missing f, while specified entries pay P ≤ 1 or are eliminated. The sparsest entry
therefore maximises the likelihood. In the open-set score e_k = Σ log10 BF_{k,f}, a missing feature contributes
exactly 0, and eliminating other entries changes nothing in e_k. Naming requires e_k ≥ τ0 against H_0, which does not
depend on how many competitors were contradicted. Test 17 builds the trap: Q303 is the **sole** uncontradicted entry,
with 0.85 bans ≪ τ0, so the result is ABSTAIN.

### 2.6 Channels: table classes and TX-ID derivation

Each listed table gets a class:
- **FIXED_CONSTANT**: only after a source audit shows the channels do not depend on the TX ID (allowlist; empty by default).
- **TX_ID_DERIVED**: `frequency_hopping.status == RUNTIME_GENERATED` / `PER_ID_DERIVED_TABLE`, or a source audit.
  KF606 is one: `KF606_ccnrf.ino` L87-L89 @ 85810ab2, `hopping_frequency[0]=(rx_tx_addr[0]&0x3F)+9; [1]=[0]+3`. Its
  listed 8 channels are `FORCE_KF606_ORIGINAL_ID` examples.
- **PARTIAL_EXAMPLE**: every other CONFIRMED list (16 entries in the extract).

Comparison: a subset of the table → support, with p0 = C(n_table, k) / C(N_scan, k) if the k channels came from a
hypothesis-independent scan of N_scan channels, or p0 = 1 if a tool or operator chose them (dump imports). Outside
the table: a contradiction only for FIXED_CONSTANT. A TX_ID_DERIVED entry with a **derivation predicate** is
supported when the observed set satisfies it. For KF606 the predicate is {c, c+3} with 9 ≤ c ≤ 72 (64 admissible
pairs), giving p0 = 64 / C(84, 2) = 0.018 when scanned, then floored by the share 1/17 = 0.059 (test 24). The
current rule (`hyp.py` L229-L230, all observed channels inside the cited table) hard-contradicted genuine KF606
per-device channels in Set 1 ACC-11. In the reference, the same synthetic observation leaves KF606 as an
uncontradicted CANDIDATE, while a FIXED_CONSTANT twin with the same table is contradicted.

---

## 3. Evidence dependence and confidence calibration

### 3.1 Blocks: one physical measurement, one value

| block | features | common cause |
|---|---|---|
| `PHY_FRAMING_BLOCK` | bitrate, rf_chip, framing_family, check, whitening, fec | one chip / one framing decode |
| `LENGTH_BLOCK` | payload_bytes, frame_bytes | one DB field (`packet_timing.packet_lengths_bytes` feeds both) |
| `SYNC_BLOCK` | sync_word | – |
| `TIMING_CHANNEL_BLOCK` | packet_period_us, channels, bind_channels | one hop schedule |
| `CONTROL_BLOCK` | inner_check, control layout | one payload encoder |

**Within a block (default, valid under arbitrary dependence).** By the Fréchet bound
P(A ∩ B | H_0) ≤ min(P(A | H_0), P(B | H_0)), so

    p0_{k,b} = min_{f ∈ b} p0_{k,f}       ⇔       e_{k,b} = max_{f ∈ b} e_{k,f}

**Optional joint estimate.** e_joint = −log10[(1 + #others matching all matched f in b) / (1 + #others predicting
all of them)], used only when ≥ 20 others predict all of them. Use e_{k,b} = max(e_frechet, min(e_joint, Σ_f e_f)):
never more than independence would give. Test 26 checks that a Bayang-like observation with check + whitening +
family + rate has PHY = max of the four, not their sum, and that payload + frame bytes count once.

**Across blocks.** e_k = Σ_b e_{k,b}. This assumes the blocks are independent under H_0. The assumption is stated,
reported with every result, and testable: estimate pairwise association between block match indicators on
out-of-database recordings. If a pair exceeds Cramér's V = 0.3, merge the two blocks. Within-block association in the
database reaches V = 0.899 (Set 1 `CONFIDENCE_MATH_REVIEW.md` M1), which is why those features are blocked together.

### 3.2 Repetition and effective sample size

A block value is a deterministic function y = φ_b(θ) of the transmitter's configuration θ. For m repeated
observations of the same deterministic quantity,

    P(y_1, …, y_m | H) = P(y_1 | H) · Π_{i ≥ 2} 1[y_i = y_1]      ⇒      BF(y_1..y_m) = BF(y_1)

so **n_eff = 1 per block** for identity evidence, whatever m is. Repetition improves only the *precision* of
continuous parameters (T_obs, rate): SE ∝ 1/sqrt(n). That narrows windows and lowers p0 down to its floor (p_floor,
the share, or f_reuse). The total is therefore bounded:

    e_k ≤ Σ_b max_{f ∈ b} (−log10 floor_{k,f})            (finite; e.g. SYNC ≤ 3 bans)

Implementation: evidence is keyed by (block, feature, value, capture-independence key). A second identical key is
recorded as "confirmed" and adds 0. A conflicting value marks the block CONFLICT (measurement uncertainty) and
withdraws its evidence. Test 27 shows that one cycle and the same cycle 20 times give identical intervals and
estimates. Test 37 shows that 10 identical probes never move the planner belief, whereas the independent update
(`session.py` L95-L122) drives the H_0 weight below 10^-3.

### 3.3 Decision rule with 107-way control

    K_eff  = # entries with ≥ 1 comparable feature, counted BEFORE the Stage-1 gate
             (the gate is data-dependent; counting after it would understate the look-elsewhere set)
    τ0     = log10( K_eff · M / α )               default α = 0.01, M = 10  →  τ0 = 5.03 bans at K_eff = 107
    rank admitted, uncontradicted entries by e_k (ties by name)
    NAMED      iff e_1 ≥ τ0 and e_1 − e_2 ≥ Δ (Δ = 2 bans; e_2 = 0 if there is no runner-up)
    TIE_GROUP  iff e_1 ≥ τ0 and e_1 − e_2 < Δ: list { k : e_k ≥ e_1 − Δ }
    ABSTAIN    otherwise. H_0 always stays open and is reported.

**Guarantee.** Suppose each p0 is conservative, p0_{k,b} ≥ P_{H_0}(block b matches k), and the blocks are
independent under H_0. Naming k requires the matched set to contain a set S of blocks with Π_S p0 ≤ α/(K_eff·M).
The minimal such sets form an antichain in the lattice of B = 5 blocks, so there are at most C(5, 2) = 10 of them
(Sperner). Hence P(name k | H_0) ≤ 10·α/(K_eff·M) ≤ α/K_eff for M = 10, and by the union bound
**P(name any entry | H_0) ≤ α**. With M = 1 the level is nominal per pattern (worst case 10α). The margin rule only
removes names, so it cannot raise the false-name rate, and it bounds confusion between listed entries. α and M are
operating points and must be reported with every result. Test 28 checks the τ0 formula and produces a TIE_GROUP for
two entries with identical predictions.

### 3.4 What may be reported: the non-probability contract

| tier | quantity | allowed when | report as |
|---|---|---|---|
| 1 | e_k, block e_{k,b}, τ0, margin, K_eff, α, M, per-block p0 with citations | always | "evidence score, bans (log10 Bayes-factor bound vs not-in-database); not a probability" |
| 2 | empirical rates (false-name rate, correct-name rate, abstention) | on a labelled set, **per provenance class**, trials clustered by transmitter / recording / hop cycle count as one | k/n with exact Clopper-Pearson 95 % interval (Wilson acceptable as a secondary display) |
| 3 | posterior probability P(H_k \| x) | only with a calibration certificate: stated prior π(H_0); ≥ 500 held-out live sessions; ECE ≤ 0.05 (10 bins); re-certified after any DB, feature or threshold change | probability with certificate id |

The validator enforces tier 3 (`epistemic_state.validate` code E9, test 31). Reference values (test 30):
Clopper-Pearson(0/106) upper = 0.0342. Wilson(72/106) = [0.585, 0.760].

**Why a clamp or a multiplier cannot repair the model.**
1. For any strictly increasing g, {g(s) ≥ g(t)} = {s ≥ t}. A monotone transform before a threshold reproduces the
   same decisions, so the ROC curve is unchanged and only the operating point moves (test 29). `min(1.0, ·)` on
   `m·(n/84)^k` (`hyp.py` L335) never binds at a 0.02 threshold. A multiplier m is a threshold shift of log10 m.
2. A clamp that saturates below the threshold is worse: it merges distinct scores into the accepted class (test 29
   shows it strictly adds names).
3. Neither repairs the model errors: (a) the wrong null (the channel chance is 1 when a tool chose the channels;
   the period chance is ignored), (b) dependence (repeated or coupled observations still count again), (c) the
   closed-set normalisation (sparse entries win by survival). Those need the open-set H_0, blocks and n_eff = 1 above.
4. Even a correct evidence score is not a posterior: P(H_k | x) = π_k BF_k / (π_0 + Σ_j π_j BF_j) depends on the
   prior π_0 of out-of-database transmitters, which is unknown until it is measured. This is the reason for tier 3.

---

## 4. Experiment selection by expected information gain

### 4.1 Problem

The loop runs: state → choose capture a → observe y → update → stop?

- **Action space 𝒜**: tuples `(mode, rf_chip, bitrate, channel_or_sweep, dwell_ms, sync_or_promiscuous, phase_tag)`.
  The feasible set 𝒜_feasible keeps only actions the declared capability descriptor permits: `caps3.rx_paths()`
  / `can_receive()` L102-L113 for rate and chip, `caps3.has(op_id)` L120-L121 for operations, sync widths
  (`sync_bits_supported`), `max_capture_bytes`, and simultaneous channels. Offline, an action is feasible only if
  the corpus holds the state it needs (`corpus_state`). Otherwise it is CORPUS_GAP.
- **Belief** over {H_0} ∪ C_active: q(h) ∝ π(h)·10^{e_h}, with e_{H_0} = 0, π(H_0) = π_0 (default 0.5) and the
  candidates uniform. e_h is the bounded block evidence of `3, so q cannot collapse through repetition. **q is a
  planning weight, not a probability** (it inherits the unmeasured π_0).
- **Outcome models** P(y | h, a). A hypothesis that does not CONFIRM the measured quantity uses the population
  marginal, exactly as H_0 does. That marginal is Laplace-smoothed over the outcome space from the predictions that exist.

| action | outcomes 𝒴(a) | P(y \| h) when h predicts | when h does not predict, and for H_0 |
|---|---|---|---|
| rate probe (rate r, channel c, block key = (r, c)) | seen / not_seen | 1 − ε if r ∈ rates_h ± tol, else ε | marginal share of entries citing r |
| channel-activity probe (channel c) | seen / not_seen | FIXED/PARTIAL table: c ∈ table → 1 − ε; FIXED and c ∉ table → ε | TX_ID_DERIVED, PARTIAL with c ∉ table, or no table: marginal |
| revisit-factor probe (burst repetition / multi-channel on one clock, given T_obs) | L ∈ {admissible L of active hypotheses} ∪ {other} | (1 − ε) spread over L = T_obs/p for p ∈ P_h, plus ε/\|𝒴\| | marginal over all entries' periods |
| bind-phase probe (bind channel b, operator puts the TX in bind) | seen / not_seen | b ∈ bind_h → 1 − ε, else ε | marginal |

ε = 0.02 is the model / measurement error floor. It keeps every log-likelihood ratio bounded by log10((1 − ε)/ε) =
1.69 bans per block.

### 4.2 Expected information gain and cost

    EIG(a)   = H(q) − Σ_{y ∈ 𝒴(a)} P(y | a, q) · H(q(· | a, y)),    P(y | a, q) = Σ_h q(h) P(y | h, a)
    score(a) = EIG(a) / c(a)          c(a) = capture seconds + operator seconds (bind / power cycling weigh more)
    choose   argmax score over 𝒜_feasible, with ties broken by label

**Anti-repeat.** If the block key of a was already observed with outcome y_0, then P(y_0 | h, a) = 1 for every h
(conditioning on history), so EIG(a) = 0 *exactly*. A second observation of it never updates q (`Planner.observe`
returns `repeat_ignored`, or `conflict` if the outcome differs, which is a measurement-uncertainty event). This
replaces `RatePlanner`'s "repeated or related tests are treated as independent" (`session.py` L72) and its
`max_tries` guard (L105). That guard limits tries but still multiplies the posterior each time.

### 4.3 Stopping

```text
def select(actions, caps, decision):
    if decision.tier == NAMED:                               stop NAMED
    F = feasible(actions, caps);  best = argmax EIG/cost over F
    if best.EIG ≥ ε_stop (0.05 bit):                         run best
    B = { a infeasible : EIG(a) ≥ ε_stop }
    if B and some a ∈ B fails the instrument gate:           stop INSTRUMENT_LIMITED (list B)
    if B (all fail the corpus gate):                         stop CORPUS_GAP (list B)
    if informative actions exist but exceed the budget:      stop BUDGET
    otherwise:                                               stop NO_INFORMATIVE_ACTION → TIE_GROUP (≥ 2 active) or ABSTAIN
```

The stop reason is reported with the decision. NO_INFORMATIVE_ACTION with two candidates of identical predictions
gives an honest TIE_GROUP (test 36). A 2 Mbit/s probe on a 250k/1M instrument gives INSTRUMENT_LIMITED (test 33). A
bind-phase probe on a corpus without a bind recording gives CORPUS_GAP (test 34). When the hypotheses differ only in
period (6000 / 4000 / 3000 µs at T_obs = 24 000 µs), the revisit-factor probe is chosen over a rate probe they all
pass (test 35).

### 4.4 Worked example (test 32, emulator/simulated)

Hypotheses: A (250 kbit/s, FIXED table {10, 20, 30}), B (250 kbit/s, TX_ID_DERIVED), C (1 Mbit/s). Evidence e = (1, 1, 0)
bans, π_0 = 0.5, so the prior weights are q = (A 0.417, B 0.417, C 0.042, H_0 0.125).

1. A 250 kbit/s rate probe on channel 10 is **seen**. The H_0 marginal for "seen at 250k" is (1 + 2)/(2 + 3) = 0.6
   (two of three population entries cite 250k). Posterior q = (A 0.4575, B 0.4575, C 0.0009, H_0 0.0840),
   H(q) = 1.342 bits.
2. Candidate actions (2 s each):

| action | EIG (bits) | why |
|---|---|---|
| repeat 250 kbit/s probe, channel 10 | **0.000** | block key already observed: outcome known under every h |
| 1 Mbit/s probe | 0.087 | separates only C (≈ 0) and part of H_0 |
| channel-activity probe, channel 10 | **0.139** | A predicts seen (0.98); B, C, H_0 predict the marginal 2/3. P(seen) = 0.810 |

The planner chooses the channel-activity probe. The current `next_experiment()` skips any feature "already observed"
(L419-L421) and minimises expected survivors, which ignores H_0's predictive distribution. `RatePlanner` would
rescore the repeat as new evidence.

---

## 5. Measurement uncertainty, instrument limits and corpus limits as separate axes

### 5.1 State model (`epistemic_state.py`, format `hdng-epistemic-state/1`)

```text
Capture   { capture_id, outcome ∈ {COMPLETED, REFUSED, CORPUS_GAP, NO_RESPONSE, DEVICE_ERROR},
            provenance ∈ {RECORDED_HARDWARE, EMULATED_SIMULATED, IMPORTED_UNVERIFIED_PROVENANCE},
            frames: int | null   (int only when COMPLETED),
            instrument_limitations: [CAPABILITY_REFUSED | OUT_OF_ENVELOPE_RATE | OUT_OF_ENVELOPE_MODULATION |
                                     EMPTY_AIR_NO_SIGNAL | SINGLE_CHANNEL_DWELL_ONLY],
            corpus_limitations:     [CORPUS_GAP_MISSING_STATE | PARTIAL_TRUNCATED_CAPTURE | PROVENANCE_UNDECLARED],
            statement }
Finding   { finding_id, label ∈ {MEASURED, DERIVED, INFERRED, UNRESOLVED}, quantity, value, capture_ids,
            measurement_uncertainty: { rate_interval_bps | period_revisit_us | harmonic_factor_set |
                                       sync_alignment_uncertainty_bits | crc_unresolved_varying_payload |
                                       check_poly_only | bit_error_rate_est | channel_set_lower_bound : value } }
Identification { tier, named, primary_limitation ∈ {NONE, MEASUREMENT_UNCERTAIN, INSTRUMENT_LIMITED, CORPUS_GAP,
                 EMPTY_AIR, UNDERDETERMINED}, evidence: [{entry, block, polarity, capture_ids}],
                 decisive_blocks_from_present_states, probability: null, calibration_certificate: null }
```

Each axis is its own enum and its own field. A value of one axis cannot be stored in another (E6).

Mapping to existing vocabularies:

| this model | `hdng-session/1` capture outcome | `hdng-observation-envelope-v1` |
|---|---|---|
| COMPLETED | completed | outcome ok / empty_quiet |
| REFUSED + CAPABILITY_REFUSED | refused, host_refused | guard_refused / instrument_limit |
| CORPUS_GAP + CORPUS_GAP_MISSING_STATE | corpus_gap | (no envelope: nothing ran) |
| NO_RESPONSE / DEVICE_ERROR | no_response / device_error | no_response / device_reset |
| RECORDED_HARDWARE | provenance RECORDED with verified attestation | RECORDED / HARDWARE-VALIDATED |
| EMULATED_SIMULATED | SIMULATED | SIMULATED |
| IMPORTED_UNVERIFIED_PROVENANCE | – (new) | RECORDED is **not** permitted without attestation |

### 5.2 Invariants (validator codes; tests 38 to 42)

| code | invariant |
|---|---|
| E0 | enums, labels and primary limitation are from the declared vocabularies |
| E1 | CORPUS_GAP: `frames is null`, labelled CORPUS_GAP_MISSING_STATE, and never stated as "experiment run" / "frames: 0". REFUSED / NO_RESPONSE / DEVICE_ERROR: frames null. COMPLETED: frames is an integer |
| E2 | every MEASURED / DERIVED finding cites ≥ 1 capture, and every cited capture is COMPLETED (never CORPUS_GAP or REFUSED) |
| E3 | every identification evidence item (support **or** contradiction) cites only COMPLETED captures: a corpus gap never supports or contradicts a hypothesis |
| E5 | primary EMPTY_AIR → tier ABSTAIN, nothing named. Primary INSTRUMENT_LIMITED or CORPUS_GAP → NAMED is allowed only if the decisive blocks (those reaching τ0 and the margin) all come from present, completed, in-envelope captures, and the limitation is still reported |
| E6 | axes are not conflated (an instrument code in corpus_limitations etc. is rejected) |
| E7 | EMPTY_AIR_NO_SIGNAL only on a COMPLETED capture with 0 frames (the instrument worked; the air was empty) |
| E8 | `packet_period_us` MEASURED requires a singleton harmonic_factor_set (otherwise only `revisit_us` is MEASURED) |
| E9 | `probability` non-null requires a certificate (prior stated, ≥ 500 held-out live sessions, ECE ≤ 0.05) |

**Importer default.** `import_provenance(declared, attestation)` returns RECORDED_HARDWARE only with a verified
attestation (instrument id, raw-artifact SHA-256, signature checked by the caller). A SIMULATED declaration is
honoured. Anything else is IMPORTED_UNVERIFIED_PROVENANCE, plus PROVENANCE_UNDECLARED when nothing was declared
(test 40). At 6913c56, `flow.import_dump` L234-L247 / `_declared` L225-L231 still keep an undeclared import as
RECORDED ("the record says it was not declared"). That is the Set 1 ACC-09 / ACC-11 over-claim in a milder form, and
it must change.

**Partial data.** A CORPUS_GAP or INSTRUMENT_LIMITED primary state does not by itself forbid naming. Naming is
forbidden when the decision **depends on** the missing observation: recompute the decision with only present
blocks, and require NAMED there too (`decisive_blocks_from_present_states`). EMPTY_AIR always forbids naming.

---

## 6. Integration plan (mapping to hopdiag-ng)

Each step is a separable change. Port the listed reference tests into `hopdiag-ng/host/tests/` with the same
expected outcomes. The numeric reference vectors in `results/reference_test_results.json` are the tolerance targets.

| step | change | files / lines at 6913c56 | tests |
|---|---|---|---|
| 1 | timing hygiene: `dedupe_raw` → `unwrap_runs` (W = 60 s) → dt = 0 dedupe; gates on n_distinct; remove the `& 0xFFFFFFFF` interval | `imports/flow.py` L145-L150; `blindrf/session.py` `Unwrap` L51-L62; `passive/engine.py` `period_runs` L566-L583 | 01-04 |
| 2 | lattice estimator + `revisit_us` interval + harmonic set; `packet_period_candidate` becomes `revisit_us` (DERIVED / UNRESOLVED packet period) | `flow.py` L150-L168; `blindrf/analysis.py` `period_estimate` L393-L432; `instruments/capture_analysis.py` `period_estimate` L87-L119; `engine.py` `q_timing` L1087-L1111, `hop_timing` L1113-L1154 | 05-11 |
| 3 | exact check identity in observations (init, xorout, coverage); Stage-1 family gate; replace `CHECK_MAP` / `CHECK_INIT`; whitening NONE no support | `hypotheses/hyp.py` L57-L66, `observation()` L131-L213 (L174-L198), `_compare()` L244-L268 | 12-16 |
| 4 | open-set Stage 2 + blocks + decision (new `hypotheses/openset.py`; `rank()` returns `hdng-hypotheses/5` with tier, e_k, blocks, τ0, margin, K_eff, α, M); delete the corroboration clamp; sync rule; rate tolerance; table classes | `hyp.py` `_compare()` L220-L284, `rank()` L290-L385 (L329-L347); `predictions()` L81-L125 | 17-31 |
| 5 | EIG planner with capability and corpus gates and anti-repeat; RatePlanner block dedupe | `hyp.py` `next_experiment()` L400+; `blindrf/session.py` `RatePlanner` L66-L141; `instruments/caps3.py` L102-L121 | 32-37 |
| 6 | epistemic state + validator in CI; importer default | `flow.py` `_declared` L225-L231, `import_dump` L234-L247; session writers | 38-42 |
| 7 | DB table classes and source-audited overrides (KF606 TX_ID_DERIVED; FIXED_CONSTANT allowlist) | `build_db_extract.py` logic beside `predictions()` | 24 |

Steps 4 and 6 are the **substantive milestones** for independent acceptance evaluation. The implementation side does
not run or tune against held-out acceptance material. Thresholds (α, M, Δ, f_reuse, tolerances) are fixed in advance
and changed only with a written reason. Every change is re-checked against the reference tests and Set 1.

### 6.1 Acceptance criteria for the implementation (emulator/simulated unless stated)

- **AC-M1** All 42 ported reference tests pass in hopdiag-ng with the same outcomes. Numeric vectors are within 1 %
  (period estimates within the stated interval).
- **AC-M2** No interval is ever formed across a backward jump. No finding contains an interval ≥ 2^31 µs. Duplicates
  never count toward MIN_FRAMES.
- **AC-M3** `packet_period_us` is MEASURED only from a direct measurement, and DERIVED only with |𝓛| = 1 (E8 clean).
- **AC-M4** A plain nRF24 identity never admits an XN297 entry. Observed "no whitening" is never a support.
- **AC-M5** Leave-one-out over all 107 entries (best-case observations): **0 false names** at α = 0.01, M = 10.
  The closed-set naming count is reported, never optimised.
- **AC-M6** Set 1 rerun (published fixtures): 0 false identifications. ACC-10 not Q303. ACC-11 KF606 not
  contradicted. ACC-04 Redpine excluded on the check, not the rate. Undeclared imports are IMPORTED_UNVERIFIED.
- **AC-M7** Repeating any capture or cycle changes no e_k and no planner weight.
- **AC-M8** No probability field without a certificate (E9). Every result reports α, M, K_eff, τ0, the margin and
  block evidence.
- **AC-M9** The planner never proposes an infeasible action, and stops with INSTRUMENT_LIMITED / CORPUS_GAP /
  NO_INFORMATIVE_ACTION as specified.
- **AC-M10** The validator (E0 to E9) is clean on every session output in the test suite and on the Set 1 rerun.
- **AC-M11 (live, before any identification claim on hardware)** The gates of
  `HOPDIAG_STATISTICAL_CONFIDENCE_ASSESSMENT.md` `7.2 apply: ≥ 300 independent out-of-database sessions with
  false-name rate ≤ 1 % and Clopper-Pearson upper ≤ 2 %, and ≥ 100 sessions per listed family with wrong-name ≤ 1 %.
  Results are reported per provenance class.
- **AC-M12 (probability)** The `7.3 / tier-3 certificate is required before any number is called a probability.

### 6.2 Defaults (fixed in advance)

α = 0.01, M = 10, Δ = 2 bans, f_reuse = 10^-3, p_floor = 10^-3, share floor when ≥ 10 others predict, joint block
estimate only with ≥ 20 supporters, rate tolerance max(0.15 %, 150 bit/s), DB period tolerance (0.5 %, 20 µs), null
period range [300, 120 000] µs, W = 60 s, G = 1 s, lattice α_T = 0.01, ε_f = 0.05, m_max = 16, z = 3, planner
π_0 = 0.5, ε = 0.02, ε_stop = 0.05 bit.

### 6.3 Database work that raises the honest naming rate

The reference names only 2 of 107 entries with best-case observations at the strict level. More names need
**more information**, not lower bars: (a) source-audit channel tables (FIXED_CONSTANT vs TX_ID_DERIVED, plus
derivation predicates like KF606's); (b) promote CONFIRMED check identities (init, xorout, coverage) and sync words
from the upstream source; (c) measure f_reuse and the period population on out-of-database recordings; (d) add
control-layout predictions (CONTROL_BLOCK). Each is a database change with provenance, reviewed and fixed before
any acceptance evaluation.

---

## 7. Reference test index (`math_spec_reference/test_math_spec_reference.py`, 42 tests, all emulator/simulated)

| # | area | case |
|---|---|---|
| 01 | 1 | 4 packets printed twice: n_distinct 4 < MIN_FRAMES → UNRESOLVED (raw dedupe before unwrap) |
| 02 | 1 | dt = 0 burst on one channel is a duplicate |
| 03 | 1 | genuine 32-bit wrap accepted, intervals 6000/6000 |
| 04 | 1 | backward step never becomes 4,294,963,296 µs; mid-range reset is a new run |
| 05 | 1 | lattice with 40 % misses, 8 µs jitter, +80 ppm: interval contains truth |
| 06 | 1 | largest lattice, not a sub-harmonic; sub-harmonic risk < 10^-6 |
| 07 | 1 | Poisson intervals → UNRESOLVED (Bonferroni over candidates) |
| 08 | 1 | Set 1 ACC-10 rebuilt: T_obs 24 000 = 4 × 6000; L ambiguous; burst repetition resolves L = 4 |
| 09 | 1 | Set 1 ACC-11 rebuilt: 6000 = 2 × 3000; KF606 AMBIGUOUS_COMPATIBLE → HARMONIC_RESOLVED |
| 10 | 1 | FX: 10 periods × legacy 3 % × L-set → p0 0.69; tight single window → 0.0023 |
| 11 | 1 | INCOMPATIBLE only within the honest L-set |
| 12 | 2 | emulated plain nRF24 / XN297 scrambled / unscrambled frames resolve to distinct exact identities |
| 13 | 2 | plain nRF24 CRC never admits XN297 families |
| 14 | 2 | "no whitening" is not XN297 evidence |
| 15 | 2 | polynomial-only check → family ambiguous |
| 16 | 2 | TI FEC / PN9 → CC2500; CC2500 excluded at 2 Mbit/s |
| 17 | 2 | Q303 survivorship: ACC-10-like → ABSTAIN; sole-survivor trap → ABSTAIN (0.85 bans) |
| 18 | 2 | missing DB value contributes 0 bans |
| 19 | 2 | Redpine 249 940 vs ~250 000 within tolerance; 0.3 % off contradicts |
| 20 | 2 | Set 1 ACC-04 rebuilt: Redpine excluded on the check identity, ABSTAIN |
| 21 | 2 | HoTT `aaaa2c6e` preamble re-anchor supports; HoTT NAMED (6.14 ≥ 5.02 bans) |
| 22 | 2 | `dead7d7d` suffix collision contradicts Skyartc; not named |
| 23 | 2 | L_eff(7d7d) = 8, L_eff(2c6e) = 16, L_eff(aaaa) = 2; repeated sync `d391d391` |
| 24 | 2 | KF606 per-TX-ID channels not contradicted; derivation predicate p0; FIXED twin contradicted |
| 25 | 2 | leave-one-out open set: 0/107 false names; operating curve recorded |
| 26 | 3 | coupled PHY / LENGTH features not double counted; joint never exceeds independence |
| 27 | 3 | one cycle vs the same cycle 20 times: identical evidence |
| 28 | 3 | τ0 formula; identical twins → TIE_GROUP |
| 29 | 3 | monotone transforms leave decisions unchanged; a saturating clamp only adds names |
| 30 | 3 | Clopper-Pearson(0/106) upper 0.0342; Wilson(72/106) [0.585, 0.760] |
| 31 | 3 | probability without certificate rejected (E9); ECE sanity |
| 32 | 4 | worked example: repeat EIG 0; channel-activity probe chosen |
| 33 | 4 | 2 Mbit/s action infeasible → INSTRUMENT_LIMITED |
| 34 | 4 | bind state missing from corpus → CORPUS_GAP |
| 35 | 4 | revisit-factor probe chosen to resolve L |
| 36 | 4 | indistinguishable candidates → NO_INFORMATIVE_ACTION, honest TIE_GROUP |
| 37 | 4 | repeated probes never move q; the independent update collapses H_0 |
| 38 | 5 | corpus gap with frames 0 / "experiment run" rejected (E1) |
| 39 | 5 | MEASURED without a capture, or citing a corpus gap / refusal, rejected (E2, E3) |
| 40 | 5 | importer default IMPORTED_UNVERIFIED (+ PROVENANCE_UNDECLARED); RECORDED_HARDWARE needs attestation |
| 41 | 5 | EMPTY_AIR forbids naming; limited states name only on present decisive blocks (E5) |
| 42 | 5 | axis conflation rejected (E6); packet period MEASURED with unresolved L rejected (E8) |

## 8. Limits of this specification

- All results are emulator/simulated. Best-case observations (`ideal_observation`) overstate what a real capture
  yields, so the live gates in AC-M11 remain mandatory.
- H_0's marginal is estimated from 107 entries of one firmware project. f_reuse = 10^-3 and block independence under
  H_0 are stated assumptions to be measured on out-of-database recordings.
- The identity catalogue covers nRF24, XN297, CC2500 and SSV7241. A7105, CYRF6936 and the other chips are gated by
  rate and chip only until their exact identities are added from source.
- Outcome models in the planner (ε, marginals) are stated, not learned. The planner weight q is not a probability.
- Database fields are used only where CONFIRMED_CONSTANT. The KF606 table class is the only source-audited override
  in this document.
