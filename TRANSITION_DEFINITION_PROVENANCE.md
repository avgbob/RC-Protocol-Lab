# P51 transition experiment definition recovery

Recovered the original draft and study from `claude/p51-r2-a0-timer-research` commit `2aa1463b3f65b192222cbcc8b568cbad38449405`. Original definition SHA-256 `b5b875b5198ec5a773f09d761fd10be3a39e68d3feabb8b38ffa1174a5caee0a`; original study SHA-256 `5ae17e007dbbfd342c52d87028abe1f40bc46a9657f7e210aeac2497bdc1c8e7`. The study is preserved verbatim at `p51-v13/contributor-r2-run/P51_TRANSITION_STUDY.md`; its two-receiver blindness and clock claims remain historical draft statements, not accepted findings.

The working definition at `p51-v13/contributor-r2-run/p51_transition_capture.experiment.json` is revised as requested:

- Repetitions are **total runs across power-on orders**, with initial and maximum counts, never multiplied by each order. A starts with one per order. B21 starts with two per order; other channels are conditional.
- Two receivers on bind 28 and operational 21 leave **three of four operational channels, or 75% of operational slots, blind**. Unexpected channels are also blind.
- Affine clock alignment is a proposed calculation; achieved synchronization accuracy remains unvalidated and must be measured per run.
- Every displayed “first” frame is explicitly the **first observed on a monitored channel**; the actual first transmitted packet is unresolved.
- Repetition stops when valid captures show adequate coverage and repeatable first-observed counter/pair and early timing within each order. Unstable or incomplete evidence triggers only targeted repeats up to the limit.
- Unexpected-channel initialization remains an open competing hypothesis. No channel absence is inferred from a blind interval.
- Instrument commands remain exactly within `hopdiag-ng/host/irx4/link.py`'s receive-only allowlist; no allowlist edit is proposed.

Next implementation: load this definition through the generic Collections guided-capture interface and use its adaptive stopping rules against captured evidence. The definition is a plan, not a hardware result.
