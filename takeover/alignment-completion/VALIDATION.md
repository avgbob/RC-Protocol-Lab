# Historical and synthetic validation (software ground truth; no physical validation)

## Historical

| Evidence | Result on the candidate | Basis |
|---|---|---|
| **A048 repeated A0 replay**: the historical negative control (identical / independent tails / missed first, from Codex's `iv_align_check.py`) | `ambiguous`; no retune; offset unavailable | `test_bind_alignment.py::test_A048_A0_only_never_aligns`; `test_experiment_dual.py::test_two_verified_receivers_retune_after_shared_a0`. Codex's original 900/900/870 replay is preserved byte-identical (`results/iv_align_check_483d9e2.json`) |
| **Frozen counterexamples from `483d9e2`** (26 probes, 21 FAIL) | Each has a v2 regression test that passes (`test_alignment_regressions.py`, 33 tests). The 60 ms false-valid case is a mandatory control | `CORRECTIONS.md` |
| **Codex's old full-buffer engine** (fail-first, from Codex's own `historical_negative_test.log.gz`) | Still fails on `df0ceca`, unchanged; preserved | `takeover/alignment-repair/` |
| **Physical two-receiver positive control** | **None exists.** The repository holds no simultaneous two-receiver capture | `INVESTIGATIONS.md` item 11 |

**[OBS] A048 is a single-receiver capture with degraded integrity** (`usbdrop_bytes=1170`). Every two-receiver statement below is a simulation built from it.

## Synthetic (`synthetic_validation.py` → `results/synthetic_validation.json`)

Each trial re-samples A048 into two receivers:
- independent loss on each receiver;
- ±5 µs white noise;
- optionally, receiver-side wander of ±90 µs (H-RX);
- a random true offset up to ±2 s.

300 trials per row.

| Receiver wander | Loss | `conditional` | `ambiguous` | Accepted intervals missing the truth | Median ± uncertainty |
|---|---|---|---|---|---|
| none | 0% | 300 | 0 | **0** | 197.7 µs |
| none | 10% | 207 | 93 | **0** | 200.0 µs |
| none | 29% (A048's loss) | 72 | 228 | **0** | 199.6 µs |
| none | 50% | 29 | 271 | **0** | 202.8 µs |
| ±90 µs | 0% | 300 | 0 | **0** | 197.2 µs |
| ±90 µs | 10% | 195 | 105 | **0** | 199.2 µs |
| ±90 µs | 29% | 82 | 218 | **0** | 199.4 µs |
| ±90 µs | 50% | 17 | 283 | **0** | 200.9 µs |

**Reading.**
- No row produces `valid`, because no bound is validated.
- The `ambiguous` share is the probability that a boundary frame was lost on one receiver. The engine refuses those cases rather than guessing.
- The ± uncertainty of about 200 µs follows from the declared e = 100 µs. It is not a measured accuracy.

**Other property tests (all pass):**
- Random mixed unique and repeated streams with exclusion evidence (1,500 trials): accepted ⇒ the interval contains the truth. Without exclusion evidence, never accepted.
- Bounded-error coverage (1,500 trials): 0 misses.
- Bound-violation detection (1,500 trials at three times the declared error): every case that is impossible under the bounds is refused.

## What is not validated

- The 100 µs timestamp error, the 200 ppm drift bound and the phase-order exclusion: all are declared assumptions with provenance.
- Any physical accuracy. The phase-order method assumes both receivers observe the same bind session on one slot grid.
- The aircraft reply events: not used.
