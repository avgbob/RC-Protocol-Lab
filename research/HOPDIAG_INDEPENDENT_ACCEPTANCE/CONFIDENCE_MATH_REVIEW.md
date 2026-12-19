# Mathematical review of the identification confidence rules

Scope: `hopdiag-ng/host/hypotheses/hyp.py` at commit `20e68fc0ba94b8341d7b742ab75d2f61815cceeb` with the bundled fingerprint database `host/third_party/hopdiag_fingerprints_db/protocol_fingerprints.json` (N = 107 protocols, upstream pascallanger/DIY-Multiprotocol-TX-Module at `85810ab2`). Line numbers refer to that file. Database statistics were computed by the author from the database file, without changing it. Empirical cases come from this suite's frozen predictions (`results/PREDICTIONS.json`). Earlier audits are not repeated here.

## 1. The rule as implemented

* Only `CONFIRMED_CONSTANT` database values become predictions (`predictions()`, L75-119).
* `_compare()` (L211-264) gives *support*, *contradiction* or nothing per feature. Bit rate uses exact set intersection; channels match within 0.6 MHz; packet period within ±3 %; `CHECK_MAP` (L57-) maps an observed check to database check names; observed "no whitening" supports `XN297_UNSCRAMBLED` (L246-249).
* Any single contradiction eliminates a protocol. A protocol is **named** if it is uncontradicted and supported on ≥ 2 features, at least one *distinctive* (not in `COARSE` = bitrate, framing_family, rf_chip, frame_bytes, L64) and at least one *structural* (`STRUCTURAL` = check, whitening, fec, sync_word, packet_period_us, bind_channels, L69). A structural support that comes only from a tool-measured interval also needs a channel corroboration whose chance (n/84)^k ≤ `CHANCE_MAX` = 0.02 (L299-320).
* UNKNOWN (outside the database) is always listed as open, but it has no likelihood and never competes numerically. No probabilities are reported.

The rule is a **survivor-count rule**: eliminate by any mismatch, then name whoever is left with enough support. The findings below show why a survivor-count rule is not a valid confidence rule under dependent observations and many competing hypotheses.

## 2. Findings

### M1 — Dependent observations are counted as independent supports (most serious)

`observation()` (L125-204) derives **check, whitening, fec, framing_family and rf_chip from one `framing` finding**. They are not separate measurements: one CRC/de-whitening decode that validates produces all of them at once. The naming rule's "≥ 2 supports, one structural" can therefore be met by **one** measurement event, e.g. check + whitening.

The database shows the features are strongly associated (Cramér's V over protocols with both values confirmed):

| pair | n | Cramér's V | MI / min H |
|---|---|---|---|
| framing_family ~ whitening | 28 | 0.899 | 0.668 |
| rf_chip ~ framing_family | 54 | 0.898 | 0.803 |
| rf_chip ~ whitening | 51 | 0.843 | 0.533 |
| check ~ whitening | 47 | 0.742 | 0.662 |
| framing_family ~ check | 33 | 0.710 | 0.585 |
| bitrate ~ check | 58 | 0.670 | 0.400 |

Information is double-counted. For the observation {250 kbit/s, crc16_0x1021, no whitening} the per-feature surprisal against the 107 protocols is bitrate 1.883 bits (29 supported), check 1.282 bits (44), whitening 4.420 bits (5), a naive sum of **7.585 bits**. The joint set supported on all three has **5** members (MT99XX, MT99XX2, Q303, WL91x, XN297DP), i.e. **4.420 bits**. The rule therefore acts as if it had ~3.2 bits (≈ 9×) more evidence than it does. Given check support, whitening support follows only P = 0.114 of the time; the rest of the joint "evidence" is just the same decode seen twice.

`predictions()` also sets `payload_bytes` and `frame_bytes` from the same packet-length source; they are identical in 81/81 protocols that have either. `frame_bytes` is `COARSE` but `payload_bytes` is not, so the same number can be one coarse and one distinctive support.

**Empirical case (ACC-10, emulator/simulated, plain nRF24 ShockBurst, out of database):** the engine named **Q303** on supports {bitrate, check, whitening}. Two of the three come from the one framing decode, and bitrate is coarse. Scored as a **false identification**.

### M2 — Number of competing hypotheses and naming by survivorship

The rule names a protocol when it is the uncontradicted leader. It does not account for **how many hypotheses were eliminated, on what evidence, or how many survived only because the database has no value to compare.** Missing database values are treated as compatible (likelihood 1), while any mismatch has likelihood 0. Database coverage is very uneven:

| feature | protocols with a confirmed value (of 107) |
|---|---|
| rf_chip | 105 |
| packet_period_us | 96 |
| bitrate | 83 |
| payload_bytes / frame_bytes | 81 |
| check | 62 |
| framing_family | 54 |
| whitening | 51 |
| bind_channels | 50 |
| channels | 17 |
| fec | 13 |
| sync_word | 3 |

Sparsely described protocols are therefore *systematically favoured* by elimination. In ACC-10, **104 of 107** protocols were contradicted. **95** were contradicted on packet period, and for 17 the period was the *only* contradiction. But the observed period was **24,000 µs**, the per-channel revisit time (4 channels × 6,000 µs), not the 6,000 µs packet period. Q303 survived because its database entry has no period, payload, frame length or channel values: only bitrate, bind channel, framing family, check, whitening and RF chip. **K = 1 is an artefact of missing values plus a mis-measured period, not evidence for Q303.** Even if the measurements had been ideal, the three supports would still leave 5 jointly supported candidates (M1).

A valid rule must compare likelihoods. For a missing value, P(observation | H) should be the population marginal of that feature, not 1. UNKNOWN must also carry a likelihood. With N = 107 and many near-duplicate XN297 entries, "the only survivor" is not evidence of identity.

### M3 — The check mapping ignores the CRC variant (init / bit order / framing)

`CHECK_MAP` maps an observed `crc16_0x1021` to {XN297 CRC16, nRF24 CRC16-CCITT, SSV7241 CRC} and **ignores the init value and which bytes are covered.** The upstream XN297 emulation's CRC16 (non-standard init and an address-length-dependent output XOR, computed over the on-air bytes) and the plain nRF24 CRC16-CCITT (init 0xFFFF over address+payload) are different checks that share a polynomial. `XN297_CRC16_CCITT_0x1021` alone occurs in 24 protocols, and the XN297 LFSR whitening in 37. ACC-10 used plain nRF24 CRC16 with init 0xFFFF, which the engine itself recovered correctly (`crc16_0x1021 init 0xFFFF`). The comparator still accepted it as support for an XN297 protocol. Likewise, "no whitening" supports `XN297_UNSCRAMBLED` (L246-249), although absence of whitening is also exactly what every plain nRF24/CC2500 link shows. A *generic* property is scored as a *distinctive structural* support.

### M4 — Tolerances that are too loose (period) or too tight (bit rate)

* **Period ±3 %** is not distinctive. The database has 189 distinct period values, and their ±3 % windows cover **87.6 %** of the 300–30,000 µs range. The mean per-protocol chance that an arbitrary period matches is **0.046** (max **0.171**). Yet a capture-observed period counts as a full structural support. The CHANCE_MAX = 0.02 gate is applied only to *tool-interval* periods and only via the channel term (n/84)^k, which also assumes independent, uniform channel draws.
* **No harmonic awareness.** Measured periods are often integer multiples of the packet period: ACC-10 measured 24,000 µs against a true 6,000 µs, and ACC-11 measured 6,000 µs against 3,000 µs. A multiple becomes a *contradiction* (L227) instead of an ambiguity, which drives the survivorship effect of M2.
* **Bit rate is an exact set intersection.** Redpine and Scanner are listed at 249,940 bit/s. An instrument that reports 250,000 bit/s contradicts Redpine by 60 bit/s (0.024 %), far below what a receive-side rate estimate can resolve. In ACC-04 (an emulated Redpine look-alike that differs by its CRC) Redpine was eliminated *on bit rate*, the right outcome for the wrong reason. The real discriminator (the CRC) was never recovered.
* Channels within 0.6 MHz are appropriate for integer-MHz grids.

### M5 — Without probabilities there is no calibrated error rate

The confidence statement honestly says no probability is given. But naming is still a decision, and its error rates are uncontrolled. In this suite: false identifications **1 / 10** non-identifiable fixtures (95 % Clopper–Pearson interval 0.003–0.445), correct identifications **0 / 2** (interval 0–0.842). The sample is small, so these are existence proofs of failure modes, not rate estimates.

## 3. Criteria a replacement rule should meet

1. **Family-level hierarchy.** Decide the PHY/framing family first (plain nRF24 vs XN297 scrambled/unscrambled vs CC2500-style vs other), then the protocol within the family. Score a protocol only against an observation of its own family.
2. **One measurement = one evidence block.** Check, whitening, fec, framing family and RF chip from one framing decode enter as **one** joint likelihood term. payload_bytes and frame_bytes count once.
3. **Exact check identity.** Polynomial **and** init, reflection, coverage and scrambling state must match. A polynomial-only match is at most coarse.
4. **Missing ≠ consistent.** For a missing database value, use the population marginal P(value) (e.g. a Laplace-smoothed frequency over the database), not 1.
5. **Explicit UNKNOWN likelihood**, calibrated on out-of-database fixtures such as ACC-01/-03/-05/-06/-10. Name a protocol only when its Bayes factor against the best rival and against UNKNOWN both exceed a threshold chosen so that the false-identification rate on held-out data stays below a declared target.
6. **Instrument-aware tolerances.** Bit-rate tolerance at the instrument's resolution (≥ 0.1 %), a period comparison that treats integer multiples or fractions as *ambiguous*, and a period support weighted by its population chance (≈ 0.046 on average here) instead of counting as a full structural support.
7. **No naming by survivorship.** Report the jointly supported set. Name only when it has exactly one member among protocols whose database entries cover the observed features.
