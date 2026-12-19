# HOPDIAG-NG statistical and mathematical assessment of the identification / confidence rules

**Scope:** independent review of Antigravity QA commit `f92af56` (`origin/antigravity/hopdiag-qa`), defects **DEF-02, DEF-21 and DEF-22**, plus the statistical model behind protocol identification and rate confidence in the RX beta. The architecture and firmware audits are not repeated here.
**Implementation reviewed (read-only):** `origin/research/hopdiag-ng-irx4-beta` @ `a45ef7d9c6798b776b680a35e312ed5fb4d1114a`. Antigravity tested `ab02b47`, the parent of `f92af56`. At both commits `host/hypotheses/hyp.py`, `host/imports/flow.py` and `host/blindrf/session.py` are byte-identical (SHA-256 in `statistical_verification/README.md`). All line numbers below refer to those files under `hopdiag-ng/`.
**Fingerprint DB:** `host/third_party/hopdiag_fingerprints_db/protocol_fingerprints.json`, 107 protocols, upstream DIY-Multiprotocol-TX-Module @ `85810ab2a5cf90950368b2d89505864676cbc62d`.
**Evidence class of every number in this document: emulator/simulated.** None of it is hardware-validated, recorded-data replay or live. All numbers come from `statistical_verification/verify_confidence_defects.py`, whose output is in `statistical_verification/results/verification_results.json` (results SHA-256 `585166daba538bbe501fecbdfde4b966fd9d05e2ad4debe7e1a4c0995d839a15`, reproduced byte-identically on two runs).

---

## 1. Verdicts

| Defect | Antigravity's claim | Verdict | What the suggested fix misses |
|---|---|---|---|
| **DEF-02 (1) sync suffix** | `_compare("sync_word")` accepts a suffix match, so `dead7d7d` counts as STRUCTURAL support for Skyartc `7d7d` and, with the coarse `rf_chip`, names it. | **Confirmed** (fixture S1: current rule names Skyartc). | "Exact-length match required" also removes the legitimate case. `hyp.observation()` re-anchors CC2500 syncs to 32 bits (L196-L203), so a real HoTT link (`aaaa2c6e`) loses its sync support and is no longer named (S4: current CORRECT, patch ABSTAIN). The flaw is not the length. The flaw is that the 16 unmatched observed bits are thrown away instead of being checked against what the source predicts there (preamble or repeated sync). Under the current rule, a 16-bit word that is periodic with an 8-bit period (`7d7d`) carries the same naming weight as any other "structural" feature. |
| **DEF-02 (2) tool interval x m periods** | `(n/84)^k <= 0.02` ignores the m candidate periods; FX is named from a 6-byte dump on 2414/2424 with any of its 10 periods. | **Confirmed** (P1 at 3250 µs, P1b at 10000 µs: FX named). | **The m-adjusted bound does not make its own probe abstain:** m x chance = 10 x 0.000567 = 0.0057 <= 0.02, so FX is still named (P1, P1b; Antigravity-patch column). The gate measures only the chance of the channel match, and measures it under a uniform-channel null. In a dump import the channels are chosen by the tool or operator, so a channel "match" carries no evidence and may only echo the operator's own hypothesis. The period's own null probability (0.123 for FX's 10 periods) never enters the gate. The 107-hypothesis multiplicity is not corrected either. |
| **DEF-21 dt == 0** | `flow.blind()` keeps `dt == 0` intervals in the t_us branch, unlike the dt_us branch. | **Confirmed.** L145 drops falsy `dt_us`; L147-L148 keeps zero differences. | Filtering `dt > 0` fixes the interval list (D2b: the 4000 µs period hidden by zeros is recovered) but leaves the duplicate **records**. Four real packets printed twice make 8 frames and pass `MIN_FRAMES = 8` (L29) as a MEASURED family (D2c). Twelve identical records are a MEASURED family (D2a). Also, the `& 0xFFFFFFFF` wrap (L148) turns any out-of-order timestamp into a 4,294,963,296 µs interval (D2d). Recommended fix: de-duplicate records on (seg, ch, t_us, data) before analysis, and accept a wrap only when the previous value is near 2^32. |
| **DEF-22 clamp** | `(n/84)^k` is not clamped with `min(1.0, ...)` (latent). | **Confirmed as text, no effect on decisions.** Every value above 1 is already above `CHANCE_MAX = 0.02` (L314), so the clamp cannot change any decision. Measured: 0 of 16 decisions changed. The DB's channel tables are whole MHz in 2400-2483 (largest n = 31, Bugs), so n > 84 cannot occur. | The QA check `QA-HYP-CHANCE-BOUND` (test_qa_acceptance.py L485) only greps the source for `min(1.0`, so it tests text, not behaviour. The real defect is that the quantity is not the probability of the event that matters (section 3). |

**Overall:** each finding is correct as an observation, but the suggested fixes are local patches to a model that is not quantitatively valid. On the open-set leave-one-out fixture (section 5), the current rule falsely names another protocol for **72 of 106** unlisted transmitters (68 %, 95 % Clopper-Pearson [58.2 %, 76.7 %]). The DEF-22 clamp leaves this at 72/106, and so does the full Antigravity DEF-02 + DEF-22 patch.

---

## 2. What the code actually computes

### 2.1 Protocol naming (`hyp.py`)

- `predictions(p)` (L75-L119) uses only `CONFIRMED_CONSTANT` DB values. `payload_bytes` **and** `frame_bytes` both come from the same field, `packet_timing.packet_lengths_bytes` (L85-L87).
- `observation(result)` (L125-L204) turns the frozen blind findings into value sets (L133 `sorted(set(vals))`). Channels from a dump import are tagged `from: "capture"` (L140), while the tool's packet interval is tagged `tool-interval` (L151).
- `_compare(feature, obs, pred)` (L211-L264) returns support / contradiction / neutral per feature. Period: within 3 % of **any** listed period (L224-L227). Channels: every observed channel within 0.6 MHz of the table (L221). Sync: the first DB word no longer than the observation decides: suffix equal means support, otherwise contradiction (L257-L263).
- `rank(obs)` (L270-L370): an entry is CONTRADICTED if any feature contradicts. Among the rest, it is **named** if it has >= 2 supports, at least one distinctive (non-COARSE) and at least one STRUCTURAL (L319). Ties on the sort key (L299-L300) are named together (L320). A structural support seen only as a tool interval counts only if `(n/84)^k <= CHANCE_MAX = 0.02` (L303-L318).
- The module explicitly gives **no probabilities** (L10-L12, L353). Evidence is categorical counting, so magnitude never enters.

### 2.2 Rate posterior (`blindrf/session.py`, `passive/engine.py`)

- `RatePlanner` (session.py L66-L130) does a Bayesian update over 7 rates plus `OTHER = "outside_tested_phys"` (L45, prior 0.15), using stated likelihoods `LIK` (L74): pre16 0.80/0.02, pre8 0.90/0.03, xn297 0.30/0.005. *"Repeated or related tests are treated as independent (an approximation, stated in the report)"* (L72).
- `Engine.q_rate` (engine.py L280-L325) stops when the top posterior reaches >= 0.95 on the rate already found (L310). It then reports `rate` as **MEASURED** whenever any rate had structured yield >= 5, choosing the largest yield (L312-L322). The posterior goes into the finding's value but never decides which rate is reported.

---

## 3. Mathematical assessment

Notation: K is the number of DB entries (107); H_k means entry k is the transmitter; H_0 means the transmitter is not in the DB (open set); p0 is the probability, under H_0, that an observation matches an entry's prediction by chance. A "ban" is one decimal unit of evidence: log10 of a likelihood ratio.

### (A) Sync-match specificity and evidential significance

Exact comparison (no Hamming tolerance) of an L-bit DB word q with the last L bits of an observed word o:

- Uniform null: P(match | H_0) = 2^-L. With Hamming tolerance d and T searched alignments: P <= T · V(L,d) · 2^-L, where V(L,d) = sum_{i<=d} C(L,i).
- Over the DB's sync words (only **3 of 107** entries: HoTT `2c6e` 16 bits, Skyartc `7d7d` 16 bits, JOYSWAY `5475c52a` 32 bits; multiplicity 1 each), the union bound for a random 32-bit observation is 2·2^-16 + 2^-32 = 3.05·10^-5.
- **Measured (S7, 400,000 uniform random 32-bit syncs with chip CC2500):** 8 tail matches (expected 12.2), and every one was named by the current rule: 2.0·10^-5, CP 95 % [9·10^-6, 3.9·10^-5]. The Antigravity patch and the recommended rule named 0 (CP upper 9·10^-6).
- The Bayes factor of a match is BF = P(match | H_q) / P(match | H_0) <= 1/p0. Under the uniform null a 16-bit word is worth at most 4.8 bans. But the alternative that matters is not uniform noise; it is *another transmitter*, and sync words are design choices that get reused (vendor defaults, copied code). The bound is then BF <= 1/f_reuse(q), where f_reuse is the share of unlisted transmitters using q. That share is unknown and much larger than 2^-L. A periodic word such as `7d7d` = (0x7D)^2 has 8 effective bits under a repetition alternative.
- Current semantics discard information in two directions. (i) In S1, the 16 observed bits in front of the matched suffix (`dead`) are ignored, although a CC2500 with a 16-bit sync predicts preamble (`aaaa` / `5555`) or a repeated sync there. (ii) A sync that is shorter in the observation than in the DB is neutral (S6, JOYSWAY), which is asymmetric with (i).
- The categorical STRUCTURAL label gives a 16-bit sync match (BF <= 6.6·10^4 uniform, ~10^3 under reuse) the same naming power as FX's tool-interval period match (BF ~ 1/0.123 ~ 8). This loss of evidence magnitude is the root defect.

### (B) Multiple candidate periods and multiple-comparison effects

- The tolerance is ±3 % relative (L225). Under a log-uniform null on [300, 30000] µs (the range `flow.blind()` accepts, L160), one period covers w = ln(1.03/0.97)/ln(100) = **0.01303** of the range. For an entry with m periods, P(support | H_0) = 1-(1-w)^m ≈ m·w (Šidák; overlapping windows such as FX's 3250 and 3285 µs lower M_eff below m). For **FX (m = 10): 0.123**.
- Across entries: E[number of entries with period support | H_0] = sum_k 1-(1-w)^{m_k} = **3.99** (analytic), against **3.835** measured on a 600-point log grid (P3). **85.7 %** of the range gives at least one entry period support, 53.3 % at least three, 28.2 % at least five; the maximum is 25. The m distribution over the 96 entries with periods runs up to m = 13.
- Period alone does not discriminate: the first period of **85 of 96** entries is within 3 % of another entry's period (on average 7.26 others; P2, x1).
- Aliases: missed packets make tool intervals k·T (flow.py L157-L159). At 2T, 94 of 96 entries give another entry support; at 3T, 91 of 96; at T/2, 67 of 96. The 50 µs binning (L152) adds up to ±25 µs of quantisation, which exceeds the ±3 % tolerance for T < 833 µs (for example FX's 500 µs).
- Look-elsewhere effect: the naming rule is applied to all K entries, and naming any entry under H_0 is a false identification. FWER = P(∪_k R_k | H_0) <= sum_k P(R_k | H_0). CHANCE_MAX = 0.02 is a per-entry threshold on **one component** (the channel term), with no K correction and no period term.
- **Why the m-adjustment fails:** the gate's quantity is the chance of the channel match, so m·(2/84)^2 = 0.0057 still passes. The right quantity is the joint null probability of (period ∧ channel ∧ length ∧ PHY) for the entry, corrected for K_eff. With tool-chosen channels the channel factor is 1 and the joint probability is bounded by the other blocks: for P1, p0 = 0.0494 (LEN) × 0.614 (PHY) × 0.123 (TC) = 3.7·10^-3, giving K_eff·p0 = 98 × 3.7·10^-3 = **0.37**. That is nowhere near significance, yet the current rule names FX.
- Random dump noise (P5, 1,500 draws) named nothing under any variant (CP upper 0.25 %). The realistic failure is a structured null, not random noise. When the operator tunes the dump to channels from a DB table (P5b), the current rule names an entry in 2/1500 draws (FX, Realacc), and the channel corroboration is satisfied **by construction**. A label-like belief has leaked into the "independent" corroboration.

### (C) Dependence between channel and timing observations

**Physical coupling.** A hopping transmitter emits c_i = π(⌊i/d⌋ mod N) at t_i = t_0 + iT + ε_i, where π is the hop table (N channels), d the packets per dwell and T the packet period. Channel and time are functions of the same index i and the same schedule (π, d, T). They are therefore not conditionally independent given a protocol family H, because H fixes the schedule only up to its TX-ID-dependent parameters. The receiver adds a second coupling: `flow.blind()` measures intervals only between consecutive packets **on the same channel** (L147-L148). The measured interval set is then g(d, T, tool dwell, tool channel order), and the channel set comes from the same tool dwell. Both "independent" features are functions of one tool configuration, yet hyp.py L305-L308 calls the channel match an *independent* corroboration of the tool interval.

**Repetition.** Given H and one full cycle (N·d packets), the rest of the stream is determined up to noise:
P(C_{>N d}, T_{>N d} | C_{<=N d}, T_{<=N d}, H) = P(noise), the same for every H that matches the first cycle. Each further cycle has likelihood ratio 1. The effective sample size is n_eff = n / (1 + 2 sum_k ρ_k). For a periodic deterministic sequence ρ_k = 1 at every multiple of the cycle length, so n_eff saturates at one cycle. The naive product sum_i log Λ_i grows linearly in n, giving (n/(N d)) · log Λ_cycle instead of log Λ_cycle. Analytic (the same positive with LR 30 read n times, prior 1/8): naive posterior **0.811, 0.992, 1.000, 1.000** for n = 1, 2, 5, 20 (log10 odds 0.63, 2.11, 6.54, 28.70); n_eff = 1 keeps 0.811.

**Where this hits the code:**
- `hyp.rank()` uses value sets, so it has no log-odds accumulation and its output does not change with repetition. Repetition still enters through **count thresholds on raw n**: MIN_FRAMES = 8 (flow.py L29), at least 8 intervals forming at least 15 % (L160). In D1 an unlisted transmitter's single hop cycle (8 records, 6 same-channel intervals) abstains. **The same cycle repeated 2x, 5x or 20x yields a 3250 µs period candidate and FX is named**, although cycles 2..20 carry no new information. The DEF-02 / DEF-22 patches do not change this; the recommended rule abstains at every repeat count.
- **Double counting:** `payload_bytes` and `frame_bytes` are one DB fact (same citation, `SKYARTEC_send_data_packet`; the same holds for 82 entries). In D3, Skyartc is named on supports [payload_bytes, frame_bytes, packet_period_us], where the ">= 2 supports" condition is met by one fact counted twice.
- **RatePlanner:** pre16 and pre8 at one rate both read the same constant-run structure (engine.py L304-L306: positive means structured and yield >= 5). Treating them as independent multiplies LRs 40 × 30 = 1200. Under the comonotone model that matches the shared-structure mechanism, P(both | r) ≈ min(0.80, 0.90) and P(both | ¬r) ≈ min(0.02, 0.03), so the joint LR is about 0.80/0.02 = 40. Fréchet bounds alone do not cap the joint LR, because its denominator can approach 0, so the dependence has to be modelled explicitly. The block rule (one LR per rate) does that. In R2 (out-of-set source with structure at 500k), the naive posterior on the **wrong** rate is **0.9973**, higher than the **0.9953** reached on the **correct** rate in R1. With max_tries = 1 (2 with a prior state, session.py L762) exact repeats are limited, and the 14-step cap left no room for them in R3, which equals R2. The related-test dependence remains.

### (D) False-positive control and abstention calibration

**Closed-set normalisation.** Any rule that, in effect, picks the best-supported listed entry satisfies sum_{k=1}^{K} P̂(H_k | D) = 1 even when H_0 is true. hyp.py keeps `UNKNOWN (not in the database)` as a statement (L267, L336-L341), but it never competes: naming never asks how well H_0 explains D, through P(D | H_0). The measured consequence (leave-one-out, section 5): an entry's own observation, with the entry removed from the DB, leads to **another entry being named in 72 of 106 cases**. Examples include ARES → FrSky L, Assan → SLT, Bayang → Q303, CX10 → Q2x2, and DSM → {Bayang, MouldKg, Xerall}. An unlisted XN297 device sharing a few features (O1) is named WPL.

**Why a probability multiplier or clamp cannot make the model valid.** Let s_k(D) be any per-entry score and g any transform that is monotone in s (clamp min(s, c), multiplier a·s, temperature s^{1/τ} followed by renormalisation).

1. *Ranking is invariant:* argmax_k g(s_k) = argmax_k s_k. Every rank error and every open-set false identification (top-1 = some listed entry) is preserved. In R2 every transform keeps 500k on top: clamp 0.95, ×0.9 → 0.899, τ = 2 → 0.941.
2. *Thresholding only relabels the operating point:* {g(s) >= τ'} = {s >= g^{-1}(τ')}. FPR can fall only by moving along the same ROC curve and giving up TPR; the curve itself does not change. A clamp at the decision threshold does not even move it: min(p, 0.95) >= 0.95 still stops. A multiplier 0.9 just disables the stop rule (R1 runs 10 tests instead of 4), and the engine still reports the same MEASURED rate, because the decision comes from yield (engine.py L312-L322).
3. *Calibration is not restored:* calibration requires P(correct | g(s) = v) = v. A clamp maps every s >= c to c, and the true accuracy in that bin is whatever the data give. Here R1 (correct) and R2 (wrong) both become 0.95, so the reported 0.95 means 50 % correct over these two cases. In the Brier decomposition a monotone transform cannot increase **resolution**; it only shifts reliability.
4. *Under dependence the score saturates:* if log-odds grow linearly in n, then s → 1 for any hypothesis that fits the first cycle. g(s) → g(1), a constant (c, a or 1), whatever the truth: resolution goes to zero.
5. *Under H_0 a constant residual is a prior, not evidence:* a·p leaves 1 - a for "unknown" whatever D is, while the posterior of H_0 must depend on D through P(D | H_0). Without H_0's likelihood, no transform of closed-set scores can tell "listed entry" from "unlisted transmitter that resembles it".
6. *K-hypothesis competition and runner-up margin* are invisible to per-entry transforms. A twin (two entries with identical predictions on the observed features) remains a tie whatever g is. The current rule names twins together (4 twin groups, never a single member named: correct behaviour, kept).

**DEF-22 specifically:** (n/84)^k > 1 implies > 0.02, so min(1, ·) never changes `chance > CHANCE_MAX`. Measured: 0 of 16 decisions changed, and every leave-one-out row is identical for current and clamp.

### (E) Empirical acceptance results vs probability claims

- **Empirical acceptance metrics** are frequencies on a fixed fixture set: correct identifications, false identifications, abstentions, ties. Each must be reported with an exact binomial interval. Clopper-Pearson: [B(α/2; x, n-x+1), B(1-α/2; x+1, n-x)]. With zero failures in n trials the one-sided 95 % upper bound is 1-0.05^{1/n} ≈ 3/n. To claim FPR <= p at 95 % confidence with zero failures, n >= ln 0.05 / ln(1-p) is needed: **299 independent out-of-DB sessions for 1 %**, 59 for 5 %. The leave-one-out fixtures give n = 106 (upper 3.42 % with 0 false IDs) and n = 60 (5.96 %). Sessions from the same transmitter, the same recording or the same hop cycle are not independent trials.
- **A probability claim** "P(H_k | D) = v" means that among deployment cases with score v, a fraction v are H_k. That requires (1) a prior, the population of transmitters actually met, which hyp.py rightly says the DB is not (L10-L12); (2) likelihoods, including P(D | H_0), estimated on data with the deployment's noise and receiver; (3) calibration verified on held-out labelled sessions.
- Passing synthetic or replayed acceptance tests validates **decisions on those fixtures**, not probabilities on live RF. Emulated observations are generated from the DB's own predictions (circular). Emulator noise is not RF. A replayed corpus is a few transmitters with heavy within-session dependence. The base rates of the fixtures are chosen by the test author.
- **Current state:** hyp.py reports no probability; that is correct, and it should stay so. Its one quantitative claim, "chance of channel match" <= 0.02, is a probability under an unstated and, for dump imports, false null. The RatePlanner posterior is written into a MEASURED `rate` finding (engine.py L318-L322) with no calibration. session.py L844 already says *"rate posterior is a model output"*, and engine.py should carry the same label.

---

## 4. Empirical reproduction (emulator/simulated, a45ef7d)

| Area | Fixture | current | DEF-22 clamp | Antigravity patch | recommended |
|---|---|---|---|---|---|
| A | S1 `dead7d7d` + CC2500 (unlisted) | **FALSE_ID Skyartc** | FALSE_ID | ABSTAIN | ABSTAIN |
| A | S2 `aaaa7d7d` + chip + 12 B + 3000 µs (Skyartc) | CORRECT | CORRECT | CORRECT | CORRECT (5.32 bans, K_eff·p0 = 5.1·10^-4) |
| A | S3 `7d7d7d7d` (30/32 mode) | CORRECT | CORRECT | CORRECT | CORRECT |
| A | S4 `aaaa2c6e` + chip only (HoTT) | CORRECT | CORRECT | **ABSTAIN (TPR loss)** | ABSTAIN (K_eff·p0 = 0.018 > 0.01) |
| A | S5 `7d7d` exact + chip (Skyartc) | CORRECT | CORRECT | CORRECT | ABSTAIN (0.070) |
| A | S7 random 32-bit sync, n = 400,000 | 8 named, 2.0·10^-5 [9·10^-6, 3.9·10^-5] | 8 | 0 | 0 |
| B | P1 FX probe, tool interval 3250 µs | **FALSE_ID FX** | FALSE_ID | **FALSE_ID** | ABSTAIN (0.37) |
| B | P1b FX probe, 10000 µs | **FALSE_ID FX** | FALSE_ID | **FALSE_ID** | ABSTAIN (0.75) |
| B | P5 random dump noise, n = 1,500 | 0 [0, 0.25 %] | 0 | 0 | 0 |
| B | P5b operator-tuned dump, n = 1,500 | 2 (FX, Realacc) [0.016 %, 0.48 %] | 2 | 1 | 0 |
| C | D1 one hop cycle x1 / x2 / x5 / x20 | ABSTAIN / **FX / FX / FX** | same | same | ABSTAIN x4 |
| C | D2a 12 identical records | family MEASURED (12 frames, 1 distinct), interval class 0 µs x11 | – | dt>0: no interval finding; family still MEASURED | dedup: UNRESOLVED |
| C | D2b 12 packets x8 duplicates | period hidden (11 of 95 intervals < 15 %) | – | 4000 µs recovered | 4000 µs |
| C | D2c 4 packets x2 duplicates | family MEASURED (8 frames) | – | still MEASURED | UNRESOLVED (4 frames) |
| C | D2d one out-of-order timestamp | interval 4,294,963,296 µs reported | – | unchanged | (wrap rule; see 6.4) |
| C | D3 payload+frame+period | Skyartc named on 3 "supports" from 2 facts | – | – | ABSTAIN (LEN·TC = 7.2·10^-3) |
| C/D | R1 true 250k | 250k, p = 0.9953 | min(p, 0.95): 0.95 | 0.9p: 0.899 (temperature 2: 0.928) | one LR per rate block: 0.876 |
| C/D | R2 out-of-set, structure at 500k | **500k MEASURED, p = 0.9973** | 0.95 | 0.899 (0.941) | 0.925, still wrong: H_0 likelihood misspecified |
| C/D | R4 noise only | UNRESOLVED, P(OTHER) = 0.894 | 0.894 | 0.804 (0.523) | 0.631 |
| D | O1 unlisted XN297 device | **FALSE_ID WPL** | FALSE_ID | FALSE_ID | ABSTAIN |
| D | O2 empty / O3 coarse only | ABSTAIN | ABSTAIN | ABSTAIN | ABSTAIN |
| E | decisions changed by DEF-22 clamp | 0 / 16 | | | |

For the planner rows (R1, R2, R4) the column headings do not apply: the "DEF-22 clamp" column holds the min(p, 0.95) transform, the "Antigravity patch" column holds 0.9·p (temperature 2 in brackets), and the "recommended" column holds the one-LR-per-rate-block posterior.

**Leave-one-out (all applicable DB entries; emulated observations from each entry's own predictions):**

| profile | n | variant | closed-set correct unique | closed-set ties / abstain | closed-set wrong | **open-set false ID** (95 % CP) |
|---|---|---|---|---|---|---|
| full capture | 106 | current | 73 | 23 / 10 | 0 | **72 (67.9 %) [58.2 %, 76.7 %]** |
| full capture | 106 | DEF-22 clamp | 73 | 23 / 10 | 0 | 72 [58.2 %, 76.7 %] |
| full capture | 106 | Antigravity patch | 73 | 23 / 10 | 0 | 72 [58.2 %, 76.7 %] |
| full capture | 106 | recommended, α = 0.01 | 6 | 0 / 100 | 0 | **0 [0, 3.42 %]** |
| dump tool | 60 | current | 7 | 0 / 53 | 0 | 0 [0, 5.96 %] |
| dump tool | 60 | Antigravity patch | 6 | 0 / 54 | 0 | 0 [0, 5.96 %] |
| dump tool | 60 | recommended, α = 0.01 | 0 | 0 / 60 | 0 | 0 [0, 5.96 %] |

Recommended rule, operating curve (full capture): α = 1: 36 correct, 43 tie, 3 open-set false IDs; 0.2: 28 / 12 / 3; 0.1: 22 / 4 / 3; **0.05: 15 / 1 / 0**; 0.01: 6 / 0 / 0; 0.001: 3 / 0 / 0. Closed-set wrong names: 0 at every α.

**Interpretation.** The current rule's 73 closed-set "correct" names are mostly elimination artefacts: remove the true entry and another is named 72 times. The emulated observations, which are a best case, hold enough evidence to single out an entry at a 1 % family-wise false-ID level for only 6 entries (15 at 5 %). That is an information limit of the DB features, not a tuning problem: picking one of K = 107 alone needs log10 107 ≈ 2.0 bans, before any α. The current naming rate on these fixtures cannot be reached without giving up false-positive control.

---

## 5. Antigravity QA checks re-read

- `QA-HYP-SYNC-SUFFIX-MATCH` (test_qa_acceptance.py L468-L476): correct, but its pass condition (`!= "support"` for `deadbeef1234` vs `1234`) would also pass the over-strict exact-length fix that breaks HoTT (S4). A paired positive control is needed (S2/S3/S4 here).
- `QA-HYP-CHANCE-BOUND` (L478-L490): a source-text grep (`"min(1.0" in hyp_src`). It tests nothing behavioural, and DEF-22 has no behavioural effect (section 3D).
- `QA-FLOW-DT-ZERO` (L492-L510): passes after a `dt > 0` filter while the 12 identical records remain a MEASURED family (D2a). The duplicate-record problem is not covered.
- Line citations in the report are off by a few lines: the sync logic is hyp.py L257-L263 (cited L255-L261), the chance formula L312 (cited L305), the interval list flow.py L145-L148 (cited L155). This does not change any finding.

---

## 6. Recommended model (prototype in `verify_confidence_defects.py:recommended()`)

### 6.1 Evidence per entry: an open-set null with explicit dependence blocks

For each uncontradicted entry k and each supported feature f, define a **conservative null match probability** p0_{k,f} ≥ P(match_f | H_0):

| feature | p0 |
|---|---|
| sync word | max(2^-L_eff, f_reuse). L_eff is the smallest bit period of the word (16 for `2c6e`, 8 for `7d7d`); f_reuse = 10^-3 is an assumed population reuse floor. The bits in front of a shorter DB word must be the predicted preamble or the repeated word, otherwise the match is not a support. |
| packet period | max(1-(1-w)^m, ê), with w = 0.01303 and m the number of listed periods (add aliases when the comparison accepts kT). |
| channels | hypergeometric C(n_cov, k)/C(N_scan, k) when the instrument scanned N_scan channels independently of any hypothesis; **1** when the channels were chosen by the tool or operator (dump imports). |
| all other features | ê = (1 + #{j ≠ k : j matches}) / (1 + #{j ≠ k : j predicts f}), the smoothed share of other entries that would also match. |

Features are grouped into blocks that are dependent through one physical cause: **PHY** {bitrate, rf_chip, framing, check, whitening, fec}, **LEN** {payload_bytes, frame_bytes}, **SYNC**, **TC** {packet period, channels}, **BIND**. Within a block, the Fréchet bound P(A ∩ B) <= min(P(A), P(B)) gives p0_{k,b} = min_{f∈b} p0_{k,f}, which holds whatever the dependence. Across blocks, p0_k = prod_b p0_{k,b}; this is an assumption of independence under H_0, stated and testable. Evidence is e_k = -log10 p0_k in bans: **an evidence score, not a probability.**

### 6.2 Decision with family-wise false-identification control

Let K_eff be the number of entries with at least one comparable feature (the look-elsewhere set). Rank entries by e_k.
- **NAMED** if K_eff · p0_top <= α (Bonferroni) **and** e_top - e_second >= 2 bans.
- **TIE_GROUP** (no single name) if the α test passes but the margin does not.
- **ABSTAIN** otherwise. The unlisted alternative always stays open.

**Guarantee (and its exact size).** Let p_{k,b} = P_{H_0}(block b matches entry k's prediction). Assume each p0 above is conservative, so p0_{k,b} >= p_{k,b}, and that blocks are independent under H_0. Then for any **fixed** set S of blocks, P_{H_0}(every block in S matches k) = prod_{b∈S} p_{k,b} <= prod_{b∈S} p0_{k,b}.
The rule names k only if the matched set contains some S with prod_S p0 <= α/K_eff. It is enough to consider the minimal such sets. With B = 5 blocks there are at most C(5,2) = 10 of them (Sperner's bound on an antichain), so P(name k | H_0) <= 10 α / K_eff, and by the union bound over k, **P(name any entry | H_0) <= 10 α**.
Two ways to get a strict family-wise level α:
- use the threshold α/10, i.e. α = 0.001 for a 1 % guarantee. The operating curve in section 4 shows what that costs: 3 of 106 closed-set entries named.
- or compute each entry's exact count M_k of minimal qualifying sets and require K_eff · M_k · p0 <= α. M_k is usually 1-3.
The margin rule only removes names, so it cannot raise the false-ID rate; it also limits confusion between listed entries. The prototype's default α = 0.01 is therefore a **nominal per-pattern** level, with a worst-case family-wise level of 0.1. α is an explicit operating point and must be reported with every result.

### 6.3 Repetition and de-duplication

- De-duplicate records on (seg, ch, t_us, data) before `flow.blind()` analysis.
- Count frames and intervals per **distinct cycle**. Gates (MIN_FRAMES, interval count) use n_eff (distinct frames and, where known, cycles), not raw lines.
- Evidence accumulates per block, never per packet. A second hop cycle adds nothing unless it differs.

### 6.4 Timing hygiene (DEF-21 and the wrap)

Accept dt > 0 only. Treat (b - a) & 0xFFFFFFFF as a wrap only if a > 2^32 - 2^31 and b < 2^31; otherwise flag the pair as non-monotonic and leave it out.

### 6.5 Rate planner

- Keep the posterior as a planning weight for experiment selection. Label it "uncalibrated model weight" in the `rate` finding.
- Combine pre8 and pre16 at one rate as one block (largest LR, not the product).
- Report a rate as MEASURED only if it replicates on an **independent** block (a second channel or a second capture window). Otherwise report it as CANDIDATE.
- The 0.95 stop rule is a stopping heuristic, not a confidence statement.
- R2 shows that a dependence fix alone is not enough: the OTHER likelihood of a structured false positive (0.02-0.03) is assumed and has to be measured on out-of-set recordings.

### 6.6 What to report

Report the decision tier (NAMED / TIE_GROUP / ABSTAIN), e_top and the margin in bans, K_eff, α, and the per-block p0 values with their citations. **Never report a probability** until section 7.3 is met.

---

## 7. Explicit acceptance criteria

All criteria are evaluated and reported **separately per provenance class** (emulator/simulated, recorded-data replay, hardware-validated, live-unvalidated). A pass in one class does not carry over to another. Rates carry exact Clopper-Pearson 95 % intervals. Trials from the same transmitter / recording / hop cycle count as one.

### 7.1 Gate on the provided fixtures (emulator/simulated; `verify_confidence_defects.py`)

| ID | Criterion | current | recommended prototype |
|---|---|---|---|
| AC-S1 | S1 (`dead7d7d`) not named; S2 and S3 named Skyartc | fail | pass |
| AC-S2 | Random-sync false-name rate <= 1·10^-4 with CP upper <= 1·10^-4 (n = 400,000) | pass (2.0·10^-5, upper 3.9·10^-5) | pass (0) |
| AC-P1 | P1 and P1b (FX probe) do not name FX | fail | pass |
| AC-P2 | Period null uses m (and aliases if accepted): p0 >= 1-(1-w)^m for every entry | fail | pass |
| AC-D1 | Decision identical for 1, 2, 5 and 20 repeats of one cycle (D1) | fail | pass |
| AC-D2 | After de-duplication D2a and D2c are not MEASURED families; D2b yields 4000 µs; no reported interval >= 2^31 µs from a non-wrapping pair (D2d) | fail | dedup part passes (wrap rule to be implemented) |
| AC-D3 | One DB fact never counts as two supports (D3) | fail | pass |
| AC-O1 | Leave-one-out open-set false IDs = 0 at nominal α = 0.01 (n = 106 full capture: CP upper 3.42 %; n = 60 dump: 5.96 %) | **fail (72/106)** | pass |
| AC-O2 | Closed-set wrong names = 0; twin groups never named singly | pass | pass |
| AC-O3 | O1 (unlisted XN297 device) not named | fail | pass |
| AC-E1 | No decision depends on a clamp / multiplier of a score; such transforms change 0 decisions (proof in 3D) | n/a (0/16 changed) | n/a |

### 7.2 Gate before any identification claim on live RF (recorded-data replay and hardware-validated)

- **AC-L1 (false identification):** >= 300 independent sessions of transmitters **not** in the DB, recorded with the shipped instrument and import paths (dump tool and engine). False names <= 1 %, with CP 95 % upper <= 2 %.
- **AC-L2 (correct identification and abstention):** >= 100 independent sessions per listed family claimed as identifiable. Report correct-unique, tie, abstain and wrong with CPs. Wrong names <= 1 % (CP upper <= 3 %).
- **AC-L3 (null-model validation):** on the out-of-DB sessions, the empirical distribution of p0_k for the top entry must be super-uniform: P(p0 <= t) <= t at t ∈ {0.001, 0.01, 0.05}, within CP bounds. f_reuse and the period and channel nulls are re-estimated from these data and frozen before AC-L1 and AC-L2 are scored.
- **AC-L4 (dependence):** on recordings, decisions must not change when a recording is truncated to its first full hop cycle or concatenated with itself.

### 7.3 Gate before any number is called a probability

- **AC-P1:** a stated population prior (deployment base rates) and P(D | H_0) estimated on out-of-DB data.
- **AC-P2:** >= 500 labelled held-out sessions (>= 100 out-of-DB), with equal-mass reliability bins (10 bins, >= 50 per bin). Expected calibration error <= 0.05, with a bootstrap 95 % CI upper bound <= 0.08. Report Brier score and NLL against a base-rate-only predictor; the model must beat it with a paired-bootstrap CI excluding 0.
- **AC-P3:** calibration re-verified after any DB, feature or threshold change.

Until AC-P1 to AC-P3 pass, outputs are **evidence scores and decision tiers**, and the RatePlanner value is an **uncalibrated planning weight**.

---

## 8. Limits of this assessment

- Every number is emulator/simulated. The leave-one-out observations are built from DB predictions (first listed value), which is an optimistic, circular best case.
- The recommended rule's guarantee depends on null models that are assumed, not measured: log-uniform periods, f_reuse = 10^-3, smoothed DB frequencies as a population proxy, and block independence under H_0. It is a prototype to be validated under 7.2, not a drop-in implementation.
- The RatePlanner scenarios are scripted outcome tables, not instrument captures.
- No production or beta implementation file was changed. Patched variants exist only in memory inside the verifier.

## 9. Reproduction

See `statistical_verification/README.md`:
`python3 statistical_verification/verify_confidence_defects.py --hopdiag-dir <checkout>/hopdiag-ng --commit a45ef7d9c6798b776b680a35e312ed5fb4d1114a` (stdlib only, about 20 s, deterministic).
