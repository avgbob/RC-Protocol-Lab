# Independent RF hardware audit

See [PAN2025 and XN297 timing reconciliation](RECONCILIATION.md) for source attribution, timing uncertainty and predictive tests.

## Access and reproduction

Both repositories were readable. The .heads files pin the initial 17 RC-Protocol-Lab and 45 DIY-Multiprotocol-TX-Module tips. The TSVs index selected model, capture, archive and implementation paths by Git blob and branch, including 23 distinct SGF22 source versions. The snapshot predates the preservation PR. No aircraft source, radio register dump, calibrated RF edge trace or named 303.5 µs reference revision was identified.

Use sibling checkouts with those objects fetched. From independent-audit on Python 3.12 run

    python3 inventory.py
    python3 audit.py | diff -u results.txt -
    d=$(mktemp -d)
    for id in 871 1836 875; do curl -fLsS "https://wiki.panchip.com/download/$id/" -o "$d/$id"; done
    python3 sources.py "$d" | diff -u sources.txt -

Use Bash with pipefail. The last step verifies previously downloaded vendor documents against their recorded hashes. The vendor may replace downloads. No code from the SDK is executed.

* Lab beta 63c8ff0, hopdiag-ng/tests/fixtures/c1_hw_20261219 supplies five contribution sessions. P050/P051/P052 are F35 by SOURCE.md and operational address 550800b1fd despite export labels. R1/R2 are P51 at 550800148f. A047 standalone is bind only. Earlier S03, historical dump archives and calibration/recovery sets are indexed, outside the five-session timing sample. The separately supplied recorder and R1/R2 exports overlap these fixtures and do not count as replications.
* Lab main 547b668, research/F35_SGF22_FINAL_20261217/raw supplies the controlled F35 serial log. HOPDIAG 3.4.1 Multiprotocol/F35_hopdiag_core.h lines 984–986 define S as suppressed. The script checks the archive hash, record XOR and sequence, and reads W directly. No HOPDIAG analyzer is imported.
* Existing alternatives include packet-driven hop-on-detect versus hop-after-acceptance in source-derived-rx-models/rx_models.py, timed dwell and recovery in F35_V11_V13_RECOVERY_REANALYSIS_20261217/scripts/rxmodel.py and identity prediction in beta host/hypotheses/family_models.py. Identity prediction does not expose internal receive state. TX 0030585 Multiprotocol/XN297_EMU.ino supplies framing conventions and SGF22_nrf24l01.ino supplies transmitter behavior. Neither is receiver firmware.

## 1. Turnaround is numerically compatible, configuration unknown

**Direct evidence.** Decode raw fixed-sync records with independent bit whitening and CRC. Pair adjacent valid 9-byte and 0/1-byte frames with identical address and channel within one file, 350–650 µs start separation. Device timestamps approximate the same fixed-length capture point (beta firmware/irx4_rx/hdrx.c nrf_poll). At 1 Mbit/s subtract 24 preamble + 40 address + 10 control + 72 data + 16 CRC = 162 µs. Do not subtract reply duration. This estimates end-to-start, subject to polling, clock and framing biases.

| Session | Pairs | Median gap µs | Empirical 5–95% µs |
|---|---:|---:|---:|
| F35 P051 |16|329.5|315–335|
| F35 P052 |209|330|319–335|
| P51 R1 |27|331|320–333|
| P51 R2 |1532|327|319–335|

P050 had no pairs. Widening to 0–1,500 µs yields the same counts. Removing queued records and captures reporting USB loss leaves medians unchanged, including 1,014 R2 pairs. R2 empty/status medians are 327/328. These are clustered samples dominated by one session. Direction is inferred. The direct R2 bind interval of 480 µs minus 154 µs for eight bytes gives 326 µs independently.

**Manufacturer evidence.** [XN297L v5.2](https://wiki.panchip.com/download/871/) Fig 5-2, §6.4 and BB_CAL 1F, [FAQ §3.11](https://wiki.panchip.com/download/1836/) pp. 10–11 and [SDK v1.0.6](https://wiki.panchip.com/download/875/) enhanced RX example (exact file and lines in sources.txt) give

    gap_us = 10 + 30 + 16 EX_PA + 16 TX_SETUP + 8 TRX + 7.5

The SDK bytes 12 ED 67 9C 46 give fields 7,29,3 and **647.5 µs**, agreeing with the FAQ. The reported 303.5 is representable (7,8,2), yet only 2/1,784 pairs fall within ±10 µs of it. Fields 7,9,3 yield 327.5 (1,736/1,784 within ±10). These are arithmetic examples, not validated operating settings. Fig 5-2 separately requires compatible PTX receive setup and timeout. Keeping 320 µs RX setup would violate condition 1 for the short example. The grid is fine enough that a close fit alone carries little identifying power. A scheduled MCU reply could reproduce the same gap. No literal 303.5 was found in SDK C/headers. Other silicon or SDK versions remain possible.

## 2. A refillable queue can produce the sequences, but does not predict phase by itself

**Documented capability.** The XN297L W_ACK_PAYLOAD command permits two pending payloads, FIFO per pipe. FAQ §3.11 explains the automatic empty ACK if data misses the transmit deadline. The SDK enables auto ACK on pipe 0 and conditionally enables ACK payloads. Aircraft use of either feature is unverified.

**Contradictions.** In adjacent observed stock replies separated by 3.8–4.15 ms on one channel and file, P052 has 7 status/status out of 43 and R2 has 13/40. In the F35 single-channel trials 475 completely observed pairs include 324 SE, 103 ES, 41 SS, 7 EE. Strict alternation fails. A two-entry FIFO with no write between services permits SS, SE, EE but excludes all 103 ES. Allow writes before each service and all four become possible. Backlog can explain SS and a changed write deadline can reverse phase. An MCU choosing empty/status directly has the same freedom. A universal echoed PID also fails (1,099 mismatches in R2).

**Predictive test.** Train on the first two runs per retained channel, evaluate the third on consecutive fully observed pairs. Lower log loss is better. Independent Bernoulli refill costs 1.995 bits/pair, unconditional pair frequencies 1.137 and a first-order pair transition model 0.592 on 103 held-out transitions. The latter two use add-one smoothing. Phase persistence matters. This retrospective split conditions on successful observation, has overlapping transitions and cannot distinguish a periodic producer from firmware state. It is not prospective validation.

## 3. Replies are unreliable evidence of other-channel reception

**Controlled counterexample.** Twelve 63-cycle runs retain two slots on one channel and suppress the other six. Count a cycle only if at least one normal window reports e or s. Channels 24, 39, 55 and 71 give 104, 164, 169 and 168 responding cycles respectively out of 189 each. Even after ten suppressed cycles every run has at least 26 more responding cycles. In ten runs the retained channel went from zero responding cycles in the preceding ten full cycles to at least one in the first ten restricted cycles. This association is consistent with reacquisition or reply selection, not a measurement of the previous channel.

A receiver requiring successful traversal of the three other channels before another reply predicts no sustained responses. A local responder that stays or returns on timeout can keep replying. Conversely missing ACKs can reflect selection, loss, listening windows or receiver state. The W trace records transmitter intent and observed replies, not independent RF power or receiver acceptance. It supports neither a sensitivity estimate nor an inference of zero correlation. This intervention is F35 only. No equivalent P51 intervention was established.

## 4. What the reply packet ID measures

Run `python3 -B pid.py | diff -u pid.txt -` with pipefail. This extends the same stock decoder and reads the R2 and R3 raw serial recordings from the checksummed archive. At 547b668, hopdiag/3.4.1/Multiprotocol/SGF22_nrf24l01.ino lines 333 and 408–410 extract the two reply PID bits from the received packet. F35_hopdiag_core.h lines 1040–1046 and 1279–1288 distinguish the received PID from the control PID, including on empty replies. All differences below are modulo four.

**Direct observations.** For consecutive stock pairs with 3.8–4.15 ms reply spacing, both TX PID and reply PID advanced by one in 43/43 P052 and 40/40 R2 P51 comparisons. These include 20 SS observations. Equal increments do not imply equal values. No eligible comparisons occurred in the other sessions. On HOPDIAG the two replies within each complete normal pair differed by one in all 30,799 R2 and 1,304 R3 pairs. The 475 complete retained pairs include seven EE with the same increment. A counter driven only by one-byte status emissions cannot explain EE without additional unseen events.

**Discriminating contrast.** Compare the second reply of one complete pair with the first reply at the same channel position in the next eight-slot cycle. Require four distinct doubled channels, unchanged TX and listen schedule, normal windows, consecutive tour numbers and 31,760 ±100 µs between cycle starts. Selection does not depend on PID or intermediate replies. The six intervening slots carried zero observed empty/status replies in every qualifying comparison.

| Condition | Comparisons | One step per scheduled slot predicts | One step per visible reply predicts | Observed |
|---|---:|---:|---:|---:|
| R2 full | 21,888 | 3 | 1 | all 1 |
| R3 full | 952 | 3 | 1 | all 1 |
| R2 retained, six slots suppressed | 328 | 3 | 1 | all 1 |

The retained comparison uses the original 12 runs. Suppression advances the transmitter PID (SGF22 line 261). Seven scheduled steps yield 3 modulo four. Thus neither a fixed TX offset nor advancing once per scheduled slot fits. Counting every emitted control frame would predict 1 under suppression but 3 in full cycles and also fails. A receiver-side counter associated with reply opportunities fits these complete comparisons, as would a separate counter per channel. Observations overlap and condition on successful replies. The earlier ten-cycle comparison is a subset, not additional replication.

**Counterexample to a visible-only counter.** Across all retained transmissions with exactly one intervening unobserved reply, 85/90 PID differences were two and five were one. All ten intervening invalid/other records (x) and 75 of 80 no-packet records (.) gave two. Thus a missing log reply can coincide with a counter advance. Under a single continuous counter with at most one step per transmitted frame and one step per observed reply, these 85 gaps imply an intermediate step. Neither the reason for the step nor successful decoding on another channel is established.

**Inference limit.** With six intervening transmissions a difference of one permits zero or four hidden steps under that model. A per-channel counter need not count the other channels at all. These records reject specific deterministic models while leaving aircraft FIFO implementation, cross-channel acceptance and the cause of missed replies unresolved. No P51 suppression run is inferred from the F35 logs.
