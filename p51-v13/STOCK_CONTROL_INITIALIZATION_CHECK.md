# Stock P51 control initialization: coverage check

Primary source: checksummed original recorder fixtures at `63c8ff0a5a84cc9e3244033c80766387421e1546`, indexed without altering raw words by Duet at `dc56677c30e2347521e3fee79bf53c3c4a317fd1`. These are received records, not an exhaustive transmitter log.

| Stock session | Last indexed A1 | First later indexed control | Blind interval |
|---|---|---|---:|
| R1 | A047, tick 2,295,983,875, payload `a100000000080014` | A049, tick 2,343,173,248, payload `b00180808118001042` | 47,189,373 µs |
| R2 | A048, tick 1,351,979,207, payload `a100000000080014` | A050, tick 1,433,059,821, payload `ac0180808018001042` | 81,080,614 µs |

R2 A048 monitored nRF channel 28 with bind sync `710f55` and reports 1,170 dropped USB bytes. A049 switched to a CC2500 RSSI scan. A050 returned to nRF on channel 21 with the same sync and a separate receive window. Thus the recorder was neither continuously covering the bind address/channel nor simultaneously covering all operational channels during handover. The first observed control packet is **not demonstrably the first transmitted control packet**. R1 also changes capture IDs across its 47-second gap. The captured control payloads begin with `b0`/`ac`, not evidence of an initial counter value.

Stock control traffic later establishes channel membership, traversal tendency, payload fields and about 3,980 µs cadence (device clock uncalibrated), as described in `C1_P51_HANDOFF.md` and `P51_CAPTURE_DATAMINING_20261220.md`. The intervening first packet, initial hop, any transient payload/repetition, first 500 ms and difference between fresh binding and stored-identity reconnect remain unobserved. V13/R2 source can predict their own first operational packet, but cannot prove stock equivalence in this blind interval. A failed fresh bind followed by no replies must keep control initialization, identity commitment, operational address and hopping as competing explanations. RX01/RX04 contrast useful variables but neither isolates an unknown stock initialization sequence.
