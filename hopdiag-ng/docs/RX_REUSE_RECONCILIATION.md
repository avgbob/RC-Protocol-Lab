# Reconciliation of Grok's four-chip receive audit with the roadmap and the implementation (19 Dec 2026)

Source: `research/hopdiag-independent-audit` @ `7ebdc49`, `HOPDIAG_IRX4_FOUR_CHIP_RX_DISCOVERY_AUDIT.md` and
`irx4_rx_reuse_matrix.json` (23 rows RX-01 to RX-23, audited at `23af1fe`). The research is not repeated. Each row is
placed in one class below, with what it changes, how it is tested and what must be shown on hardware.

**Sequencing rule.** The firmware stays frozen at the reproducible 0.2.1 image (`05b46c39…`) until checkpoint H1 (USB
communication and recovery) has passed on a real IRX4. No firmware change is made before that. After H1, firmware
changes are made in small batches, each one rebuilt reproducibly (Codex's builder) and re-run through H1 before the next.
Host-only changes (no new image) can proceed now.

**Priority** (as you set it): accurate receive metadata, capture integrity and loss reporting first; then reliable
reception of known protocols; experimental discovery modes last.

## A. Confirmed implementation defects

Each was confirmed by reading our source at the cited lines; magnitudes come from Grok's upstream citations.

| Row | Defect (our code) | Instrument | Expected improvement | Regression test | Physical validation | Depends on |
|---|---|---|---|---|---|---|
| RX-03 | CYRF6936 runs with `RX_CFG 0x4A` (`hdrx.c:337`, `:371`), which receives about 1.2 MHz above the label, but `ch` and `@rssi` print 2400 + ch (`hdrx.c:502`, `:566`) | IRX4 CYRF6936; host joins with the Sonoff | channel labels correct across chips and instruments; hop maps no longer shifted by one channel | host: every capture carries `freq_khz` from a per-chip map; sim test that a CYRF survey of a known emitter lands on its true frequency | known transmitter on one channel, surveyed with the CYRF and the CC2500 (and the Sonoff): same frequency after correction | **host-only first** (label from a per-chip map, marked upstream-reported until measured); firmware `freq=` field after H1 |
| RX-04 | `a71_poll` reads MODE right after its own RX strobe (`hdrx.c` a71_poll, re-arm `strobe(A71, 0xC0)`), with no ~100 µs settle guard; the CRC flag (MODE bit 5) is not reported | IRX4 A7105 | no spurious stale-FIFO frames; a CRC verdict per A7105 frame | C simulator: model MODE as "done" for 100 µs after the strobe; assert no `@raw` without a new packet; `crc=` on every A7105 line | A7105 transmitter (FlySky class) with a known ID: frame count equals the transmitter's packet count within loss; no frames with the transmitter off | firmware batch R1 (after H1) |
| RX-05 | `n_drop` counts below-threshold frames and timeouts together (`cc_poll`), and CYRF receive errors too (`cyr_poll`); counters appear only on `info` / `stop`; `usbdrop` counts bytes | IRX4 all chips; host classification | loss attributable to its cause and to a time window; "failed" and "insufficient" decided on facts, not inference | firmware sim: separate counters (`below_thr`, `timeout`, `crc_err`, `ovf`, `usbdrop_lines`); periodic `@stat` with a device time and a line sequence number; host test that a capture with injected gaps is classified insufficient with the right reason | long capture at full rate on hardware: counters add up to the transmitter's packet count; `usbdrop` under deliberate host stall | firmware batch R1; host parser and `capture_check.acquisition` use the counters |
| RX-15 | timestamp reference differs per chip and is not declared: CC2500 at sync detect or back-dated by FIFO bytes, nRF24 and A7105 back-dated by payload airtime only, CYRF at end of packet (`t=end`) | IRX4 all chips; timing inference | packet period vs channel-revisit inference and cross-chip alignment on one declared reference | host: every capture states its time reference; engine timing uses a per-chip correction to the start of the frame (full airtime: preamble + address + payload + CRC) | jitter checks H4–H9 (roadmap): one transmitter, two chips, same period after correction | **host-only declaration first**; firmware heartbeat for 32-bit wrap after H1 |

## B. Improvements backed by upstream hardware evidence

Upstream evidence is mostly from an IRX4 Lite running mpm-bench. It needs our own measurement before any claim.

| Row | Change | Instrument | Expected improvement | Regression test | Physical validation | Depends on |
|---|---|---|---|---|---|---|
| RX-01 | per-packet FREQEST, LQI and status byte on CC2500 `@raw` lines | IRX4 CC2500 | crystal-offset feature to tell co-channel transmitters apart (the 033809 class); LQI for rate hypotheses | sim: lines carry `foff=` and `lqi=`; capture check uses `foff` clusters as an identity term (spec bump, new golden vectors) | two transmitters on one channel separated by offset | R1 (one extra SPI read) |
| RX-02 | CC2500 FSCTRL0 offset search and FREQEST tracking (reuse `FrSky_Rx_cc2500.ino` L428–495 search, mpm-bench FREQEST follow; GPL-3.0, attributed) | IRX4 CC2500 | narrow PHYs received reliably (upstream: FrSky D8 90–100% → 99.6–100%) | sim with an offset world: yield with and without the search | FrSky-class transmitter: yield before/after trim | R2, after RX-01 |
| RX-08 | A7105 known-family ID list (0x5475C52A family, Hubsan, Height, Pelikan, WFLY2 bind, Kyosho bind) × family rates, ETH 1–3, LO trim sweep | IRX4 A7105 | FlySky/AFHDS2A and the listed families received without supplying the ID | sim worlds per family; probe order and stop rule; no frame accepted without CRC (needs RX-04) | one FlySky-class transmitter: found by the list, CRC-valid frames | R2, after RX-04 |
| RX-11 | CC2500 PHY grid for IRX4 (rates, deviations, filters, bases, spacings) as planner data | host planner (+ CC2500 settings) | many more CC2500 families reach framing discovery | host: planner proposes the grid in order; sim worlds at off-grid rates | per family when available | **host data now**; firmware `phy` already accepts rate/dev/bw |
| RX-19 | fractional channel plans (`chplan base spacing`) | IRX4 CC2500 | follow FrSky/Futaba-style hops | sim: plan and labels; refused plans stay refused | FrSky-class transmitter followed across hops | R3 |
| RX-06 (reception part) | CYRF6936 data capture with **known** DSM SOP/data codes (generic receive-only `cyrf` loader; reuse `DSM.ino` tables, as for `dsmbind`) | IRX4 CYRF6936 | DSM data frames received once the code is known (from bind or the probe in C) | sim with DSSS-model frames per code; guard and PA checks as for `dsmbind` | DSM transmitter: data frames after a bind capture | R2 |
| RX-07 (reception part) | Devo/J6Pro SOP tables and other CYRF framings | IRX4 CYRF6936 | Walkera and other CYRF families | as RX-06 | per family | after RX-06 |
| RX-18 | known-family signatures as likelihood terms with an open-set null | host hypotheses | positive identification beyond XN297 without F35 assumptions | corpus and sim; sealed sets not used for tuning | none (analysis); results checked on hardware captures | host now; statistical model per Grok's specification |
| RX-23 | the Sonoff/CC2652 as concurrent second receiver (2M via BLE PHY, software despread, foff) | MPM-v2 | an independent receiver beside the IRX4; also the zero-emission check | adapter tests (pty, emulator) | M2: zero-emission check, cross-check on one transmitter | H1 for the IRX4 side; bench steps per `SONOFF_FIRST_SESSION.md` |
| RX-20 | MARCSTATE before RXBYTES, variable-length (length byte) capture | IRX4 CC2500 | CC2500 families with a length byte | sim with variable-length frames | per family | R3. **Not a defect today:** in fixed-length mode completion needs `RXBYTES ≥ len + 2` (both status bytes), so the race only matters once variable length is added |

## C. Experimental capabilities requiring independent physical validation

Each is source-derived only, or a probe schedule no examined code runs blind. Nothing here is claimed until measured
on our module.

| Row | Change | Instrument | Expected improvement | Regression test | Physical validation | Depends on |
|---|---|---|---|---|---|---|
| RX-09 | nRF24 blind capture with a 2-byte preamble address (`SETUP_AW=0`, `AA 00`), XN297 variant with `0x710F55`; host CRC/length/scrambling search with 1-bit shift retry (reuse XN297Dump / Bastille logic, attributed) | IRX4 nRF24 | the only IRX4 route to blind 1M/2M discovery | sim worlds at 1M/2M (esb1m, esb2m, xn297_1m become discoverable); the loop then stops abstaining there | ESB and XN297 transmitters at 1M/2M: frames found blind, cross-checked with the Sonoff (2M via BLE PHY) | R3; host `experimental` gate stays until measured |
| RX-06 (probe part) | DSM2/DSMX code probing without bind (≤ 16 hypotheses per channel) | IRX4 CYRF6936 | DSM data capture without catching a bind | sim: probe finds the right column, no false lock on wrong codes | DSM transmitter, receiver never re-bound | after RX-06 reception |
| RX-10 | in-firmware channel-set and hop-order primitives (XN297Dump AUTO style) | IRX4 nRF24, host | hop order without host round-trip latency | sim worlds with known hop orders | known hop-order transmitter | R3 |
| RX-12 | CC2500 carrier-sense threshold from the request; lowball ladder | IRX4 CC2500 | fewer noise-triggered captures | sim with noise | noisy band vs quiet band | R3 |
| RX-13 | pre-calibrated fast retune (CC2500 FSCAL table; CYRF settle) | IRX4 CC2500, CYRF | survey throughput, hop following | timing in the C simulator | survey duration and missed bursts | R3 |
| RX-14 | RSSI survey max-hold and busy fraction; CYRF gain ladder | IRX4 all | fewer missed short bursts, comparable busy statistics | sim | against the Sonoff survey | R3 |
| RX-16 | `rxalt` (two configurations alternating) and arm-on-match for bind → link | IRX4 all | bind and startup captures without host latency | sim worlds with bind/link sync change (dualsync_dev now fails here) | bind captures on two families | R3 |
| RX-17 (alternation part) | time-multiplexed chip alternation | IRX4, host | two chips' views of one session | sim | — | R3 |

## D. Fundamental hardware limitations

Planned around, not fixed.

| Row / item | Limit | Consequence for planning |
|---|---|---|
| RX-17 | one RF switch: one chip has the antenna at a time | no parallel IRX4 scans; the Sonoff is the concurrent receiver |
| RX-21 | CYRF6936 GFSK 1 Mbit/s receive not demonstrated anywhere | 1 Mbit/s GFSK goes to the nRF24 (RX-09) and the CC2652 |
| RX-22 | A7105 direct mode and on-chip AFC unusable as wired (GIO pins drive the RF switch) | use the RX-08 trim sweep |
| nRF24 | no correlator shorter than 2 bytes; 32-byte payload window; 1-bit RPD | blind nRF capture only through RX-09; long frames truncated |
| CC2500 | ≤ 500 kbit/s; 64-byte FIFO; one sync word | 1M/2M via nRF24 or CC2652 |
| CYRF6936 | DSSS correlator needs SOP/data codes | code tables and probes (RX-06/07), never "promiscuous" |
| board | radio pins polled, no capture interrupt in irx4_rx | timestamp resolution bounded (RX-15) |

## Implementation batches

| Batch | When | Contents |
|---|---|---|
| H0 (host only, no new image) | now | RX-03 per-chip frequency map; RX-15 time-reference declaration and per-chip correction; RX-11 PHY grid as planner data; RX-17 planner constraint; RX-18 groundwork (no confidence model before Grok's specification) |
| R1 (firmware) | after H1 passes | RX-04 settle guard and CRC flag; RX-05 counters and `@stat`; RX-01 metadata; RX-03 `freq=` field; RX-15 heartbeat. Then rebuild (two identical builds) and re-run H1 |
| R2 (firmware) | after R1 is validated | known-protocol reception: RX-02, RX-08, RX-06/07 with known codes |
| R3 (firmware) | after R2 | experimental discovery: RX-09, RX-10, RX-12–14, RX-16, RX-17 alternation, RX-19, RX-20, the RX-06 probe |

All upstream code reused keeps its GPL-3.0 notices and is listed in `THIRD_PARTY.md` (as for `dsmbind`).
