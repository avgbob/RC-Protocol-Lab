# Integration readiness

**FAIL as an evidence source. Tolerable as a fail-closed diagnostic.** No GUI work was done in this audit.

## Can the GUI tell the outcomes apart?

Checked by running the real `alignView` code on real engine results (`tests/gui_consumer.py`).

| Outcome | Distinguishable? | How |
|---|---|---|
| Valid | Yes | `valid`, the only green badge |
| Ambiguous | Yes | `ambiguous` |
| Insufficient evidence | Yes | `insufficient_evidence` |
| Uncalibrated timing | Yes | `conditional`, with unvalidated inputs listed; the same-session assumption is missing (IA-02) |
| Invalid input | **No** | Shares `invalid` with internal failure (IA-06) |
| Internal failure | **No** | As above. A live-monitor crash is separate and visible through `monitor_error` |

## Can downstream analysis mistake a weak result for evidence?

| Path | Assessment |
|---|---|
| Automatic retune | Safe: requires `valid`, which no current bound allows |
| Experiment planner | Safe: counts runs by `run.valid`, which requires a completed retune, so step D never counts |
| Reading `offset_us` from a `conditional` result | **Unsafe:** populated, looks like a measurement, may be wrong (IA-02, IA-03) |
| Reading `transmission_identity.established` | **Unsafe:** can be true on refused results (IA-09) |
| Reading the timeline | **Unsafe:** drawn 1.5 ms off in a 32 s example (IA-03) |
| `offset_at()` | Checks status correctly; understates uncertainty (IA-03). No production caller yet |

## Provenance and reproducibility

| Item | State |
|---|---|
| Determinism | Good: 20 identical runs, inputs unmodified |
| Capture hashes | In the run's evidence; not in the result or the per-capture copies (IA-07) |
| Bounds | In the run's evidence; absent from a `valid` result (IA-07) |
| Code version | Format and algorithm names only; no commit |
| Truncation | At most 32 anchors and competitors listed; `anchor_count` shows it for anchors, nothing does for competitors |
| Store integrity | `verify()` passes in all four live scenarios |
| Evidence after a retune | **Broken** (IA-05) |

## Conditions for integration

IA-01 to IA-03 closed, plus IA-05 to IA-07 and IA-09. IA-04 needs a design decision: align on something that precedes the ACK, or give up automatic retune.

`claude/gui-refinement` already carries the candidate. It should not be merged as "alignment accepted".
