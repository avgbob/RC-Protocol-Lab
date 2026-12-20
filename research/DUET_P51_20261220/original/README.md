# P-51 bind forensics package (2026-12-20)

Start with `P51_DIAGNOSTIC_FORENSIC_REPORT.md`.

- `data/timelines/<session>.events.jsonl`: every decoded frame (instrument time, channel, address, class, payload, PID).
- `data/integrity/`: per-capture integrity (USB loss, device drops, spans) and the session inventory.
- `data/bind/`: per-episode bind timelines (`*.bind_timeline.csv`), `bind_state_table.csv`, `episodes.json`,
  `cadence.json`, `pid_coverage.json`.
- `data/flight/`: operational byte statistics per session.
- `data/firmware/`: SGF22 variant inventory across the fork and the V13 source file that was read.
- `data/comparison/`: stock vs V13 state table, V13 source timeline, ranked hypotheses, and the table of which
  diagnostic-log lines would confirm or reject each hypothesis.
- `scripts/`: reproducible Python (stdlib only) plus `run_all.sh WORK_DIR OUT_DIR`.
- `P51_CLOSING_ADDENDUM.md`: closing answers (stock timing vs requirement, F-35 50/51 evidence, exact V13 ACK-to-A1 timing, events per hypothesis, decision table for contributor logs).
- `supplied/`: the two contribution exports supplied on 2026-12-20, unchanged (identical to the R1 and R2 fixtures).
- `logs/`: full output of every script run (a/b suffixes are reruns after a script fix; the later one is current).

Analysis only: nothing was built, flashed or transmitted. Timestamps are the receiver's uncalibrated microsecond
counter; host/USB times are not used for RF timing.
