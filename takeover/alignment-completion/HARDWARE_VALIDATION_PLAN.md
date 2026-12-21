# Minimal future hardware validation: not executed here

This plan replaces nothing in Codex's `takeover/alignment-repair/HARDWARE_VALIDATION_PLAN.md`; it narrows it to the one session that resolves what existing evidence cannot. It is **receive-only**: the lab sends no RF and changes no firmware. The operator binds their own transmitter and aircraft as usual.

## Session

| Item | Specification |
|---|---|
| Instruments | Two verified receive-only IRX4 instruments with the same `hdrx` firmware, both on **channel 28** for the whole session (step D without retune: today's fail-closed behaviour) |
| Host | One host with a µs-resolution monotonic clock (Linux or macOS, not the 15.6 ms Windows tick seen in P050–P052); the reader records `host_t` for every line |
| Capture span | From before transmitter power-on, through A0 → ACK → A1 → flight, plus 10 s |
| Repetitions | ≥ 5, including: USB ports swapped; one receiver restarted between runs; both power-on orders |
| Preservation | Raw lines, both transcripts, capture hashes, clock-epoch markers, loss counters, host OS and clock source |

## Decisions it enables (each from captured data alone)

| Question | Analysis | Outcome |
|---|---|---|
| Slot shift (transmission identity) | `bind_alignment.resolve` in sessions with no boundary loss; cross-check against the ACK/0x51 reply frames seen by both | Confirms or refutes the phase-order exclusion |
| Inter-receiver timestamp error | Pair residuals at the confirmed shift | A measured bound to replace the assumed 100 µs (record provenance) |
| Source of the A0 wander | Correlation of the two receivers' grid residuals | H-TX (common) vs H-RX (receiver-side); decides whether sequence context can ever be used |
| Differential host latency and correlated stalls | Both envelopes at the confirmed offset; swapped-port runs | Whether host time can serve as a coarse reference, and with what bound |
| Receiver-vs-receiver drift | Segment intervals over ≥ 20 s; across a restart | A measured drift bound |

Only after this, with the measured values recorded as `validated: true` with their provenance, can a result be `valid` and step D retune automatically. A low residual alone never counts.
