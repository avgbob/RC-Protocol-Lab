# HOPDIAG-NG — Simulation-to-Hardware Fidelity Audit

**Repository:** avgbob/RC-Protocol-Lab · **Branch:** `research/hopdiag-ng-irx4-beta`
**Audited commit:** `56f2b5cae09cd3f99470af8f248977223683db8e` (2026-12-19 18:19 −0500; previous audited head 23af1fe)
**Method:** read-only inspection of a `git archive` extract, recorded-data replay of the repository's hardware corpora, and simulator probes driven from outside the checkout. No firmware was flashed, no serial port opened, nothing transmitted, no branch modified, no held-back acceptance material read.
**Reuses:** four-chip receive-only discovery audit `7ebdc49` (RX-01..RX-23), cited by ID and not repeated.

Epistemic labels used throughout (never mixed in one claim):
- **hardware-validated** — measured on a physical instrument (recorded in the repository or upstream).
- **recorded-data replay** — repository code run on recorded hardware data in this audit.
- **emulator/simulated** — repository simulators (pysim, hdrx_sim, bench emulator, DemoWorld), possibly with hardware-derived parameters.
- **source-derived** — read from source code or documentation; not executed against hardware.

## 1. Executive summary

Simulator tests at 56f2b5c do not predict hardware success in five places that matter:

1. **P0 — SIM-01:** on a real (non-virtual) serial transport, `Irx4Instrument` energy surveys (`rssiscan`) and airtime traces (`rssitrace`) return `outcome=completed` with **zero lines**. `Link.events(0, until_end=True)` exits at once when `virtual=False`; the lines arrive later, are parked by `cmd("stop")` and discarded by the next `drain()`. Every IRX4 test transport is virtual, so no test sees it. Reproduced in this audit: the virtual control returns 4 `@rssi` + `@end`; the same simulator with only the virtual flag off returns 0 lines.
2. **The simulated air is far cleaner than the bench.** Hardware tx_off survey: 61/84 channels ≥5 % busy, median max −47.5 dBm; pysim: 0/84 and −96 dBm (SIM-04). Hardware noise captures: up to 43 % of `@raw` frames below the configured minimum and 795/798 random captures in one live acquisition; pysim produces none. **P0 — SIM-03:** at the hardware-observed 95 % noise level the passive engine resolves nothing (no rate, no check, 0 link channels on both probe worlds), and no simulator test can show this.
3. **Lossless, offset-free, jitter-free links** (SIM-09/SIM-10): pysim delivers 125/125 frames with 0 µs jitter and 0 dB RSSI spread; hardware shows 0.8 % missed frames, 2.05 % CRC-bad, 5–7 µs jitter (Sonoff), and upstream measured 25–45 % loss on an A7105 at ~90 kHz offset.
4. **Timing:** simulators charge 0.5 ms per command; hardware round trips are 61.6 ms median on the IRX4 USB path (HOPDIAG 3.4.1) and 80–108 ms on the Sonoff (SIM-06). Operator phases are aligned to capture start in simulation, while the live run lost a bind capture to exactly this (SIM-05).
5. **Capture-quality rules reject useful hardware captures** (SIM-12, recorded-data replay): the 9,022-frame Sonoff framed capture is `not_capture` for every step, and single-channel bench `@raw` captures get `link_rest` "insufficient, repeat" although no repeat can help.

Under hardware-parameterised perturbations (section 4) the engine tolerates poll-time timestamps, USB burst loss and 25 % false syncs without changing a finding. It fails on 95 % false syncs (SIM-03), loses link channels under the replayed ambient floor (W1: 4 of 6), and leaves one more item unresolved when the operator acts early.

**Minimal physical set:** PHY-01..PHY-04, about 60 min of bench time, all receive-only; PHY-01 and PHY-02 need no transmitter at all (section 6).

## 2. Corpora

All paths are relative to the repository root at 56f2b5c. SHA-256 values are in `sim_fidelity_fixtures/fixtures/corpus_manifest.json` and are re-checked by the verifier.

| Corpus | Path | Label |
|---|---|---|
| HOPDIAG 3.4.1 USB log on IRX4 (hardware) | `research/F35_V11_V13_CONFIRMATION_RUN_20261217/raw/hdagent_lab/raw_20261217_230707.log` | hardware-validated |
| HOPDIAG 3.x simulator log M_cont | `hopdiag/sim_logs_3.1_to_3.4.1/M_cont.log` | emulator/simulated |
| HOPDIAG 3.x simulator log M_iso | `hopdiag/sim_logs_3.1_to_3.4.1/M_iso.log` | emulator/simulated |
| HOPDIAG 3.x simulator log X_10_0 | `hopdiag/sim_logs_3.1_to_3.4.1/X_10_0.log` | emulator/simulated |
| HOPDIAG 3.x simulator log X_11_0 | `hopdiag/sim_logs_3.1_to_3.4.1/X_11_0.log` | emulator/simulated |
| Sonoff AUTO_SCAN_01 transcript | `hopdiag-ng/tests/acceptance_corpus/20261218/sources/AUTO_SCAN_01.log.gz` | hardware-validated |
| Sonoff F35 flight capture, framed @rx (mpm-v2 bench) | `hopdiag-ng/tests/fixtures/sonoff_f35_stock_flight_ch27_20261218/capture_sanitized.txt` | hardware-validated |
| Sonoff HOP_CHANNEL_VALIDATION transcript | `hopdiag-ng/tests/acceptance_corpus/20261218/sources/HOP_CHANNEL_VALIDATION.log.gz` | hardware-validated |
| Sonoff live blind run transcript (corpus copy) | `hopdiag-ng/tests/acceptance_corpus/20261218_live_blind1/sources/LIVE_BLIND1_transcript.log.gz` | hardware-validated |
| Sonoff live passive run transcript (incl. tx_off survey) | `hopdiag-ng/results/live_blind1_20261218/frozen_PASSIVE_LIVE_20261218_152948/transcript_dongle0.log` | hardware-validated |
| Sonoff rx-identity BOTH transcript | `hopdiag-ng/tests/acceptance_corpus/20261218_rx_identity/sources/RX_ID_ISOLATION_150504_04_BOTH_AIRCRAFT.log.gz` | hardware-validated |
| XN297Dump recording J20 | `hopdiag-ng/tests/fixtures/historical_xn297dump/801_10367910_J20.log` | hardware-validated |
| XN297Dump AUTO recording | `hopdiag-ng/tests/fixtures/historical_xn297dump/542_hexwell_GiornoMessed_AUTO_dump.txt` | hardware-validated |
| XN297Dump recording su35 | `hopdiag-ng/tests/fixtures/historical_xn297dump/1103_19653584_su35_planeoff.txt` | hardware-validated |
| XN297Dump community recordings (others) | `hopdiag-ng/tests/fixtures/historical_xn297dump/`, `research/UPSTREAM_MOD4_CENSUS/NEWLY_RECOVERED_PRIMARY_CAPTURES/out_of_family_stock/` | hardware-validated |
| Upstream mpm-v2 bench interop measurements | mpm-v2 bench `374a1d4` `docs/interop-results.md`, `docs/bench.md` | hardware-validated (upstream, IRX4 Lite + CC26X2R1) |
| Maple USB core | DIY-Multiprotocol-TX-Module-Boards `b757405` `source/stm32/cores/maple/usb_serial.cpp` | source-derived |
| Previously found sim-vs-hardware failures | `hopdiag-ng/results/live_blind1_20261218/AUDIT.md` L17-L28, L129-L137 | hardware-validated |

## 3. Antigravity defects: excluded unchanged vs updated

Source: `hopdiag-ng/docs/beta/DEFECT_REGISTER.md` (DEF-01..DEF-27) and `qa/qa_defect_report.md`. The Antigravity statistical-confidence items are not repeated.

| DEF | State in register | This audit |
|---|---|---|
| DEF-05 | fixed (malformed-only capture no longer evidence) | **Updated:** the same principle is broken one layer down. A zero-line acquisition reported as `completed` (SIM-01) and lines dropped by USB (SIM-02) still reach the engine as evidence of absence. |
| DEF-13 | fixed (explicit skip where `os.openpty` is missing) | **Updated:** the skip means the bench-emulator transport never runs on the operator's Windows host, and SIM-01 shows the non-virtual IRX4 path is exercised by no test on any OS. |
| DEF-15 | fixed (emulated captures named as emulator) | **Updated:** naming is correct, but the emulator's carrier-sense drop rule (`sim/bench_emulator.py` L266-L295) does not exist on hardware (SIM-03). |
| DEF-21 | fixed (`dt > 0` only) | **Updated:** on hardware, frames read from one FIFO poll share one timestamp (`hdrx.c` L157-L175), so zero intervals are real, and bench-lines captures carry no `dt` at all (SIM-12). |
| DEF-01..04, 06..12, 14, 16..20, 22..27 | as in register | Excluded unchanged: no new hardware evidence bears on them. |

## 4. Empirical comparison (hardware vs simulator)

| Quantity | Hardware | Simulator (pysim / emulator) | SIM |
|---|---|---|---|
| Ambient: channels >= 5 % busy (tx_off, 84 ch) | 61 | 0 | SIM-04 |
| Ambient: mean busy fraction | 0.1612 | 0.0 | SIM-04 |
| Ambient: median per-channel max dBm | -47.5 | -96.0 | SIM-04 |
| Ambient: channels with max >= -70 dBm | None | None | SIM-04 |
| Noise: share of @raw below configured minimum (AUTO_SCAN_01, 71,743 frames) | 43.3 % | 0 % (no noise frames) | SIM-03 |
| Noise: captures on a wrong / absent sync | 795 of 798 random (live A022) | 0 frames | SIM-03 |
| Framed capture CRC-bad | 185 of 9022 (2.05 %) | 0 | SIM-09 |
| Missed control frames (doubled intervals) | 37 (~0.77 %) | 0 (125/125) | SIM-09 |
| Device timestamp jitter SD | 5.2-6.7 us | 0 us | SIM-08 |
| Control RSSI SD | 3.4 dB | 0 dB | SIM-09 |
| Command -> reply latency | IRX4 USB 61.6 ms median (p95 63.4, n=206); Sonoff 80-108 ms | 0.5 ms | SIM-06 |
| Host lines sharing a receive timestamp | 36-72 % (max 34 per timestamp); 3.4.1: 71.9 % | n/a (virtual clock) | SIM-18 |
| USB records lost (3.4.1, 1,168 s at 9.27 KB/s) | 0 gaps, 0 checksum failures | 0 (not modelled) | SIM-02 |
| usbdrop after cold boot without host | source-derived: banner dropped (>0) | always 0 | SIM-02 |

Ambient and framed-capture figures: hardware-validated (Sonoff) vs emulator/simulated (pysim via Link + Irx4Instrument, DemoWorld). Latency figures for the IRX4 come from the HOPDIAG 3.4.1 hardware log (`PING/STATUS/START/STOP` -> `Z` record).

### Hardware-parameterised perturbation probe (emulator/simulated)

`perturbation_probe.py` runs the passive engine through `Link` + `Irx4Instrument` + pysim on two DemoWorld transmitters (W1: seed 11, 6 hops; W2: seed 77, 4 hops, different bind word, 9 ms period). Each condition wraps the simulator from outside with one measured hardware effect. Results are sensitivity indicators, not hardware yield predictions.

**W1 250k 6 hops (DemoWorld default)**

| Condition | rate ok | check ok | link ch found / true | false ch | control findings | unresolved | acquisitions | close-range survey |
|---|---|---|---|---|---|---|---|---|
| ambient_replay | True | True | 4 / 6 | 0 | 2 | 4 | 37 | True |
| clean | True | True | 6 / 6 | 0 | 2 | 4 | 37 | True |
| false_sync_25pct | True | True | 6 / 6 | 0 | 2 | 4 | 41 | True |
| false_sync_heavy | False | False | 0 / 6 | 0 | 0 | 1 | 45 | False |
| operator_late_capture | True | True | 6 / 6 | 0 | 2 | 4 | 36 | True |
| poll_timestamps | True | True | 6 / 6 | 0 | 2 | 4 | 41 | True |
| usb_burst_loss | True | True | 6 / 6 | 0 | 2 | 4 | 41 | True |

**W2 250k 4 hops, different bind word**

| Condition | rate ok | check ok | link ch found / true | false ch | control findings | unresolved | acquisitions | close-range survey |
|---|---|---|---|---|---|---|---|---|
| ambient_replay | True | True | 4 / 4 | 0 | 2 | 2 | 44 | True |
| clean | True | True | 4 / 4 | 0 | 2 | 2 | 50 | True |
| false_sync_25pct | True | True | 4 / 4 | 0 | 2 | 2 | 40 | True |
| false_sync_heavy | False | False | 0 / 4 | 0 | 0 | 1 | 45 | False |
| operator_late_capture | True | True | 4 / 4 | 0 | 2 | 3 | 43 | True |
| poll_timestamps | True | True | 4 / 4 | 0 | 2 | 2 | 44 | True |
| usb_burst_loss | True | True | 4 / 4 | 0 | 2 | 2 | 47 | True |

Condition parameters (each from a recorded hardware measurement):

- `ambient_replay`: per-channel ambient energy replayed from the recorded tx_off survey (busy fraction and max level per channel)
- `clean`: the repository's own simulator configuration
- `false_sync_25pct`: random-content captures added so that 25% of captured lines are noise (AUTO_SCAN_01: 25.0% of 71,743 @raw at <= -90 dBm; live run A022: 795 of 798 random)
- `false_sync_heavy`: random-content captures added so that 95% of captured lines are noise (live run A022: 795 of 798 captures random, 99.6%)
- `operator_late_capture`: the operator acts 5 s before the capture starts (the 20261218 live run, A018: 0 captures, bind already over)
- `poll_timestamps`: timestamps of poll time, not air time: +0..400 us poll latency, FIFO-queued frames share one timestamp (hdrx.c nrf_poll)
- `usb_burst_loss`: bursts of 20 consecutive lost lines (one 2 KB ring of ~100-byte lines) at 1% of lines (irx4_rx.ino hal_write drop rule)

### Where the simulators are faithful (no defect)

- Bench emulator CRC-bad rate ~2 % i.i.d. vs hardware 2.05 % with lag-1 autocorrelation +0.067 (hardware-validated vs emulator/simulated).
- Bench emulator frequency offset −110 ± 5 vs hardware control frames −110 ± 5.5.
- USB line integrity: no truncated packet lines in the XN297Dump recordings, and 0 checksum failures / 0 sequence gaps in 73,238 HOPDIAG 3.4.1 records on the IRX4 USB path, at 9.27 KB/s.
- Ground-truth leakage (area 7): none found. World `.truth` is read only in test assertions; the engine's inputs are instrument lines. The held-out structure problem is SIM-11.
- Multi-chip scheduling (area 8): `Irx4Instrument` serialises chips, consistent with the single RF switch (RX-17).

## 5. Prioritised SIM defect register

`file:L` citations are at 56f2b5c unless an upstream repository and SHA are named. All acceptance tests are receive-only or offline.

Area coverage: 1 serial / buffering / startup: SIM-01, SIM-02, SIM-14, SIM-15, SIM-16, SIM-18; 2 phase & command timing: SIM-01, SIM-05, SIM-06, SIM-15, SIM-18; 3 retune / settle / acquisition latency: SIM-06, SIM-09, SIM-10, SIM-07; 4 truncation / missed packets / sampling: SIM-03, SIM-02, SIM-09, SIM-10, SIM-07, SIM-08, SIM-17; 5 multiple transmitters / interference: SIM-03, SIM-04; 6 unrealistically clean evidence: SIM-03, SIM-04, SIM-09, SIM-11; 7 ground-truth leakage: SIM-11; 8 infeasible planner requests: SIM-01, SIM-06, SIM-13; 9 capture-quality rules: SIM-12

### P0 (2)

#### SIM-01 — rssiscan / rssitrace through Irx4Instrument on a real (non-virtual) serial transport return outcome=completed with zero lines

| Field | Value |
|---|---|
| Areas | 1, 2, 8 |
| Citations | `hopdiag-ng/host/irx4/instrument.py:L92-L105`<br>`hopdiag-ng/host/irx4/instrument.py:L142-L168`<br>`hopdiag-ng/host/irx4/link.py:L116-L150`<br>`hopdiag-ng/host/irx4/link.py:L98-L114` |
| Hardware evidence | Hardware command latency (Sonoff transcripts: command->reply median 80-108 ms; IRX4 USB under HOPDIAG 3.4.1: median 61.6 ms) and the firmware's blocking scan (hdrx.c scan_step) mean the @rssi lines always arrive after events(0) has already returned. The defect itself is reproduced on the simulator with only the virtual flag turned off. |
| Simulator | virtual transports (pysim, ProcTransport): events(0, until_end=True) waits up to 60 s for @end -> 84 @rssi lines |
| Hardware | SerialTransport (virtual=False): wall_end = now + 0 -> loop never entered; lines arrive later, are parked in pending by cmd('stop') and discarded by the next drain() |
| Likely hardware consequence | Every energy survey and airtime trace on the physical IRX4 is empty but labelled completed: q_energy sees no busy channels, q_airtime no bursts; the planner treats absence of energy as evidence. Not visible in any test because all IRX4 test transports are virtual. |
| Acceptance test | verify_sim_fidelity.py probe SIM01: run Irx4Instrument rssiscan (channels 0..3, 20 ms) and rssitrace (200 ms) over pysim wrapped as a non-virtual transport (no #tick, virtual=False). |
| Pass criterion | PASS when the rssiscan result holds 4 @rssi lines + @end and the rssitrace result holds its @end; at the audited SHA the probe reports 0 lines (defect reproduced). |
| Epistemic status | emulator/simulated (reproduced) + source-derived |
| Builds on (four-chip audit) | — |
| PHY | PHY-01 |

#### SIM-03 — No noise captures or sync false matches in any IRX4 simulator; the Sonoff emulator filters them with a carrier-sense rule the hardware does not apply

| Field | Value |
|---|---|
| Areas | 4, 5, 6 |
| Citations | `hopdiag-ng/host/irx4/pysim.py:L256-L298`<br>`hopdiag-ng/sim/bench_emulator.py:L266-L295`<br>`hopdiag-ng/host/passive/engine.py:L391-L401`<br>mpm-v2 bench (upstream) `374a1d4` `docs/bench.md:L639-L639` |
| Hardware evidence | Sonoff @raw: AUTO_SCAN_01 71,743 frames, 43.3% below the configured carrier-sense minimum and 25.0% at <= -90 dBm (RSSI SD 30.7 dB); live_blind1 25.7% / 11.1%; HOP_CHANNEL_VALIDATION 6.0% / 3.1%; live run A022: 795 of 798 captures random. |
| Simulator | pysim: a capture with a wrong sync word returns 0 frames; a carrier-sense capture with the transmitter off returns 0 bursts |
| Hardware | up to 99.6% of captures are noise on a 32-bit sync; RSSI of a capture stays at the sync value, so the emulator's drop rule (frames below threshold) does not exist on hardware |
| Likely hardware consequence | Probe false_sync_heavy (95% noise, the A022 level): the engine resolves nothing on either world (rate, check and link channels all lost; 0 control findings) while the 25% condition changes no finding. Engine robustness to noise is otherwise tested only by the family isolation added after the live run; with the IRX4 nRF (exact address match) noise is rare but CC2500 sync-none / 16-bit tails behave like the Sonoff. Capture counts and 'captures seen' evidence are inflated on hardware. |
| Acceptance test | perturbation_probe conditions false_sync_25pct and false_sync_heavy (recorded); PHY-02 silent-air captures. |
| Pass criterion | PASS when the engine's findings (rate, check, link channels) under false_sync_heavy equal the clean run, or the engine reports the capture as noise-dominated/instrument-limited instead of silently resolving nothing, and PHY-02 noise rates are entered as simulator parameters. |
| Epistemic status | hardware-validated (Sonoff) + emulator/simulated (probe) |
| Builds on (four-chip audit) | RX-09, RX-12 |
| PHY | PHY-02 |

### P1 (10)

#### SIM-02 — USB output loss and startup banner loss are never simulated; usbdrop/ovf counters are emitted but never read by the host

| Field | Value |
|---|---|
| Areas | 1, 4 |
| Citations | `hopdiag-ng/firmware/irx4_rx/irx4_rx.ino:L77-L99`<br>`hopdiag-ng/firmware/irx4_rx/sim/hdrx_sim.c:L335-L336`<br>`hopdiag-ng/host/irx4/pysim.py:L112-L118`<br>`hopdiag-ng/host/irx4/link.py:L152-L169`<br>`hopdiag-ng/docs/hardware/CHECKPOINT_H1_STOPGATE.md:L50-L50`<br>pascallanger/DIY-Multiprotocol-TX-Module-Boards `b757405` `source/stm32/cores/maple/usb_serial.cpp:L214-L216` |
| Hardware evidence | HOPDIAG 3.4.1 on the IRX4 USB path: 73,238 records over 1,168 s (9.27 KB/s, 62.7 lines/s), 0 checksum failures, 0 sequence gaps: the USB path is hardware-validated only up to ~9 KB/s with an attentive host. Maple Serial is false until DTR is asserted, so hal_write drops the boot banner whenever no host has the port open. |
| Simulator | hdrx_sim hal_out_drops()=0, no ring, no DTR gating; pysim always reports ovf=0 usbdrop=0 |
| Hardware | first info after a cold boot reports usbdrop>0 (banner dropped without DTR); a busy-channel rssitrace (Wi-Fi bursts) can exceed the validated ~9 KB/s |
| Likely hardware consequence | H1-7 (expects usbdrop=0) can fail on a healthy module; dropped lines inside a capture are indistinguishable from missed packets because the host never compares usbdrop/ovf before and after an acquisition (builds on RX-05). |
| Acceptance test | PHY-01 steps 2-3 and PHY-02 step 3; offline: verifier probe SIM02 checks that a simulator can report a non-zero drop counter. |
| Pass criterion | PASS when the host records usbdrop/ovf deltas per acquisition and marks the acquisition degraded when the delta is non-zero, and PHY-01 shows the banner-drop count is explained (H1-7 compares deltas, not absolute values). |
| Epistemic status | source-derived (firmware) + hardware-validated (USB throughput bound) |
| Builds on (four-chip audit) | RX-05 |
| PHY | PHY-01, PHY-02 |

#### SIM-04 — Simulated ambient floor is empty: pysim has one fixed Wi-Fi block; hardware tx_off survey is busy on most channels

| Field | Value |
|---|---|
| Areas | 5, 6 |
| Citations | `hopdiag-ng/host/irx4/pysim.py:L244-L254`<br>`hopdiag-ng/host/passive/engine.py:L201-L204` |
| Hardware evidence | Sonoff tx_off rssiscan, 84 channels: mean busy 16.1%, max 80.8%, 61/84 channels >= 5% busy, 79/84 with max >= -70 dBm, median max -47.5 dBm, peak -19 dBm. |
| Simulator | pysim tx_off survey: 0/84 busy, 6/84 max >= -70 dBm, median max -96 dBm |
| Hardware | 61/84 busy, median max -47.5 dBm |
| Likely hardware consequence | With the recorded per-channel ambient replayed, W1 finds 4 of 6 link channels (clean: 6 of 6); W2 is unaffected (4 of 4). Survey thresholds were tuned on an empty band, so channels in busy Wi-Fi spans are the ones lost. |
| Acceptance test | perturbation_probe condition ambient_replay (recorded); PHY-01 step 4 (tx_off survey through Irx4Instrument). |
| Pass criterion | PASS when the ambient_replay run finds every link channel found in the clean run, or the engine reports the missing channels as instrument-limited rather than absent. |
| Epistemic status | hardware-validated (survey) + emulator/simulated (probe) |
| Builds on (four-chip audit) | RX-14 |
| PHY | PHY-01 |

#### SIM-05 — Operator phase changes are aligned to capture start in simulation; the live arm-then-prompt path is untested

| Field | Value |
|---|---|
| Areas | 2 |
| Citations | `hopdiag-ng/host/irx4/pysim.py:L56-L73`<br>`hopdiag-ng/sim/demo_worlds.py:L120-L150`<br>`hopdiag-ng/host/passive/engine.py:L184-L198`<br>`hopdiag-ng/results/live_blind1_20261218/AUDIT.md:L17-L28`<br>`hopdiag-ng/results/live_blind1_20261218/AUDIT.md:L129-L137` |
| Hardware evidence | Live run 20261218: acquisition A018 (bind) got 0 captures because the operator acted before the capture was armed; the arm-then-prompt fix (R4) runs only on the live branch (thread + 1 s sleep). |
| Simulator | the world's phase starts at the next acquisition; the link starts exactly 1.5 s after the phase |
| Hardware | human reaction 1-10 s, bind windows of a few seconds, start relative to arm unknown |
| Likely hardware consequence | Bind captures and phase-dependent questions can be empty on hardware while passing in simulation; probe operator_late_capture raises unresolved items on W2 from 2 to 3. |
| Acceptance test | perturbation_probe operator_late_capture (recorded); PHY-04. |
| Pass criterion | PASS when PHY-04 shows the first bind frame >= 0.5 s after capture arm in 5/5 trials and the virtual test suite contains a case with the phase set before arm. |
| Epistemic status | hardware-validated (live run) + emulator/simulated |
| Builds on (four-chip audit) | RX-16 |
| PHY | PHY-04 |

#### SIM-06 — Command and retune cost: simulators charge 0.5 ms per command; hardware costs ~60-110 ms per command round trip plus chip settle

| Field | Value |
|---|---|
| Areas | 2, 3, 8 |
| Citations | `hopdiag-ng/host/irx4/pysim.py:L76-L84`<br>`hopdiag-ng/firmware/irx4_rx/hdrx.c:L124-L147`<br>`hopdiag-ng/firmware/irx4_rx/hdrx.c:L279-L306`<br>`hopdiag-ng/host/passive/engine.py:L121-L143` |
| Hardware evidence | IRX4 USB under HOPDIAG 3.4.1: command->reply median 61.6 ms, p95 63.4 ms (n=206); Sonoff: median 80-108 ms, p95 110-118 ms. Firmware config delays 0.3-1.7 ms plus A7105 calibration up to 3 x 20 ms. |
| Simulator | 500 us per command |
| Hardware | ~5 commands per acquisition -> 0.3-0.5 s overhead per acquisition |
| Likely hardware consequence | Effort accounting (instrument_seconds) counts requested capture time only; a 110-acquisition budget costs ~40-60 s extra on hardware, and capture windows start later than the virtual clock implies (interacts with SIM-05). |
| Acceptance test | PHY-01 step 5 (50 x info round trip); offline check that effort reports include command overhead. |
| Pass criterion | PASS when the simulator's per-command cost is a parameter set from PHY-01 and effort reports wall time; PHY-01 median round trip recorded. |
| Epistemic status | hardware-validated (latency) + source-derived |
| Builds on (four-chip audit) | RX-13 |
| PHY | PHY-01 |

#### SIM-09 — Lossless, offset-free simulated links; zero-line 'completed' acquisitions treated as negative evidence

| Field | Value |
|---|---|
| Areas | 3, 4, 6 |
| Citations | `hopdiag-ng/sim/demo_worlds.py:L26-L66`<br>`hopdiag-ng/host/irx4/pysim.py:L240-L242`<br>mpm-v2 bench (upstream) `374a1d4` `docs/interop-results.md:L26-L36`<br>mpm-v2 bench (upstream) `374a1d4` `docs/bench.md:L240-L243` |
| Hardware evidence | Upstream interop: A7105 at ~90 kHz offset loses 25-45% without trim; CC2500 D8 needed trim -80 on one day (0% at -35/-40); Sonoff F35 flight capture: 37 doubled intervals (~0.77% missing), CRC-bad 2.05%, control RSSI SD 3.4 dB, timestamp jitter SD 5-7 us. |
| Simulator | pysim: 125/125 frames, jitter 0, RSSI SD 0, integer-MHz carriers |
| Hardware | 0.8-45% loss depending on chip and offset; per-board drift between days |
| Likely hardware consequence | Rate, membership and period estimates are tuned on perfect captures; on A7105/CC2500 an offset can turn a link channel into 'no frames' which the engine counts as non-membership. |
| Acceptance test | PHY-03 (miss rate and jitter vs Sonoff reference). |
| Pass criterion | PASS when PHY-03 IRX4 miss rate and jitter are measured and the simulator loss/jitter parameters reproduce them within a factor of 2. |
| Epistemic status | hardware-validated (Sonoff, upstream) + source-derived |
| Builds on (four-chip audit) | RX-02, RX-03 |
| PHY | PHY-03 |

#### SIM-10 — Carrier-sense capture start modelled at 2-5 bits into the burst; hardware starts ~130 us in

| Field | Value |
|---|---|
| Areas | 3, 4 |
| Citations | `hopdiag-ng/host/irx4/pysim.py:L268-L282`<br>`hopdiag-ng/host/irx4/instrument.py:L210-L233`<br>mpm-v2 bench (upstream) `374a1d4` `docs/bench.md:L639-L639` |
| Hardware evidence | Upstream CC26xx carrier-sense rxraw: capture begins ~130 us into the burst (bench.md); CC2500 sync mode 4 timing on IRX4 not measured. |
| Simulator | capture starts 2-5 bits into the burst |
| Hardware | ~130 us (~32 bits at 250 kbit/s, 130 bits at 1 Mbit/s) on CC26xx |
| Likely hardware consequence | Host correlation window (8*61 - nb - 8n) assumes the preamble/sync lies in the capture; on hardware the header may be past, so framing never anchors. |
| Acceptance test | PHY-03 step 3 (CC2500 sync-none capture of a known transmitter: bit offset of the known sync). |
| Pass criterion | PASS when the measured sync offset distribution lies inside the host's correlation window for >= 90% of captures. |
| Epistemic status | hardware-validated (upstream CC26xx) + source-derived (IRX4) |
| Builds on (four-chip audit) | RX-12, RX-15 |
| PHY | PHY-03 |

#### SIM-11 — Held-out worlds come from the same DemoWorld generator as development worlds; the simulated operator always succeeds

| Field | Value |
|---|---|
| Areas | 6, 7 |
| Citations | `hopdiag-ng/host/tests/test_irx4_heldout.py:L24-L31` |
| Hardware evidence | Real transmitters in the corpora (F35 telemetry/control lengths 0/1/9, multiple emitters, bind/link sync differences) are structurally outside DemoWorld (fixed 4xAA preamble + sync + length + CRC16). |
| Simulator | held-out = new seeds of the same generator |
| Hardware | different framing families, emitters and ambient |
| Likely hardware consequence | 'Held-out' pass rates measure generator coverage, not generalisation. No direct ground-truth leakage was found: .truth is used only in assertions. |
| Acceptance test | Replay at least one recorded hardware capture set per chip through the engine as a held-out case. |
| Pass criterion | PASS when the held-out suite contains >= 1 recorded-data replay case with an expected outcome fixed before the run. |
| Epistemic status | source-derived |
| Builds on (four-chip audit) | — |
| PHY | offline only |

#### SIM-12 — capture_check rejects useful hardware captures: framed @rx is 'not_capture'; bench @raw has no intervals, so link_rest asks for a repeat that cannot help

| Field | Value |
|---|---|
| Areas | 9 |
| Citations | `hopdiag-ng/host/hdcoll/capture_check.py:L148-L155`<br>`hopdiag-ng/host/hdcoll/capture_check.py:L169-L293`<br>`hopdiag-ng/host/imports/formats.py:L181-L228` |
| Hardware evidence | Recorded-data replay at the audited SHA: the Sonoff F35 framed capture (9,022 @rx frames) is judged not_capture (insufficient, repeat) for every step; every bench @raw recording has 0 positive intervals -> link_rest = rest_few_channels / repeat on single-channel instruments; the 3-packet XN297Dump 1057 is correctly too_few_packets. |
| Simulator | tests use XN297Dump-format captures |
| Hardware | the operator's actual instrument output formats |
| Likely hardware consequence | The operator is asked to repeat captures that are already useful, or that no repeat can fix (instrument-limited). |
| Acceptance test | verifier probe SIM12 (recorded-data replay). |
| Pass criterion | PASS when the framed Sonoff capture is accepted for rx/tx-alone steps and single-channel @raw link_rest returns an instrument-limited verdict without repeat=True. |
| Epistemic status | recorded-data replay |
| Builds on (four-chip audit) | — |
| PHY | offline only |

#### SIM-13 — Planner can request things the physical path cannot deliver: host allowlist refuses 'preset dsmbind' that firmware and simulators accept

| Field | Value |
|---|---|
| Areas | 8 |
| Citations | `hopdiag-ng/host/irx4/link.py:L21-L33`<br>`hopdiag-ng/host/irx4/pysim.py:L129-L135`<br>`hopdiag-ng/host/instruments/caps3.py:L43-L45`<br>`hopdiag-ng/host/tests/test_irx4_cyrf_dsmbind.py:L56-L56` |
| Hardware evidence | source-derived; the firmware test drives the core directly, bypassing link.check_command. |
| Simulator | firmware-level test passes |
| Hardware | link.cmd('preset dsmbind') raises CommandRejected before reaching the module |
| Likely hardware consequence | The advertised CYRF DSM bind capability (caps3) is unreachable through the host on hardware. |
| Acceptance test | verifier probe SIM13. |
| Pass criterion | PASS when link.check_command accepts 'preset dsmbind'. |
| Epistemic status | source-derived |
| Builds on (four-chip audit) | RX-06 |
| PHY | offline only |

#### SIM-14 — Startup: the IRX4-family boot loader stays in DFU at power-up (upstream IRX4 Lite); simulators always present a ready port

| Field | Value |
|---|---|
| Areas | 1 |
| Citations | `hopdiag-ng/host/irx4/link.py:L250-L257`<br>mpm-v2 bench (upstream) `374a1d4` `docs/bench.md:L28-L36` |
| Hardware evidence | Upstream (IRX4 Lite): at every power-up the boot loader waits in DFU (1eaf:0003) until a start request; unknown for the operator's module. |
| Simulator | port ready at once |
| Hardware | possibly no 1eaf:0004 port after a cold plug |
| Likely hardware consequence | A cold-plugged module may never appear as a receive-only port; the host classifies 1eaf:0003 as do-not-open with no start step. |
| Acceptance test | PHY-01 step 1 (cold plug, observe USB IDs only). |
| Pass criterion | PASS when the observed post-power-up ID is documented and the host either finds 1eaf:0004 or tells the operator how to start the firmware. |
| Epistemic status | hardware-validated (upstream, different board) + unverified on the operator's module |
| Builds on (four-chip audit) | — |
| PHY | PHY-01 |

### P2 (6)

#### SIM-07 — Energy scan: firmware samples every ~80 us plus SPI; pysim integrates exact airtime

| Field | Value |
|---|---|
| Areas | 3, 4 |
| Citations | `hopdiag-ng/firmware/irx4_rx/hdrx.c:L554-L569`<br>`hopdiag-ng/host/irx4/pysim.py:L299-L321` |
| Hardware evidence | Sonoff rssiscan windows ~141 us; nRF RPD needs >= 170 us in RX. |
| Simulator | exact busy fraction |
| Hardware | sampled, biased for short bursts |
| Likely hardware consequence | Short RC bursts are under-counted on hardware. |
| Acceptance test | PHY-02 step 3 compare. |
| Pass criterion | PASS when sim busy fractions match PHY-02 within 30% relative. |
| Epistemic status | source-derived |
| Builds on (four-chip audit) | RX-14 |
| PHY | PHY-02 |

#### SIM-08 — Timestamps: firmware stamps poll time once per poll (queued frames share it); simulator stamps exact air time

| Field | Value |
|---|---|
| Areas | 4 |
| Citations | `hopdiag-ng/firmware/irx4_rx/hdrx.c:L157-L175`<br>`hopdiag-ng/host/irx4/pysim.py:L282-L282` |
| Hardware evidence | Sonoff device-timestamp jitter SD 5.2-6.7 us; IRX4 poll latency unmeasured. |
| Simulator | jitter 0 |
| Hardware | poll-time + shared timestamps |
| Likely hardware consequence | Probe poll_timestamps: period error 0.58 us, no finding changed (engine robust). |
| Acceptance test | PHY-03 step 2. |
| Pass criterion | PASS when PHY-03 interval SD <= 150 us and the engine period agrees with the Sonoff reference within 1 us. |
| Epistemic status | source-derived + emulator/simulated |
| Builds on (four-chip audit) | RX-15 |
| PHY | PHY-03 |

#### SIM-15 — Blocking scan delays 'stop' by up to ms per channel; 'line too long' remainder is parsed as a new command

| Field | Value |
|---|---|
| Areas | 1, 2 |
| Citations | `hopdiag-ng/firmware/irx4_rx/hdrx.c:L554-L569`<br>`hopdiag-ng/firmware/irx4_rx/hdrx.c:L599-L614` |
| Hardware evidence | source-derived |
| Simulator | stop is immediate |
| Hardware | stop answered after the current channel (<= 5000 ms if allowed) |
| Likely hardware consequence | cmd('stop', timeout=3 s) raises NoResponse for per-channel ms > ~2900. |
| Acceptance test | PHY-01 step 6. |
| Pass criterion | PASS when stop latency <= per-channel ms + 150 ms. |
| Epistemic status | source-derived |
| Builds on (four-chip audit) | — |
| PHY | PHY-01 |

#### SIM-16 — Reconnect fragments: with no host the flush discards 64-byte chunks regardless of line boundaries

| Field | Value |
|---|---|
| Areas | 1 |
| Citations | `hopdiag-ng/firmware/irx4_rx/irx4_rx.ino:L93-L99` |
| Hardware evidence | source-derived |
| Simulator | never fragments |
| Hardware | first line after reopen may be a tail fragment |
| Likely hardware consequence | Fragment ignored by the host (no '@'), but counts and digests of transcripts differ. |
| Acceptance test | PHY-01 step 2 (close/reopen during rssitrace). |
| Pass criterion | PASS when no line after reopen fails the line grammar, or the fragment is logged as such. |
| Epistemic status | source-derived |
| Builds on (four-chip audit) | — |
| PHY | PHY-01 |

#### SIM-17 — 32-bit device time never wraps in simulation; the passive parser does not unwrap

| Field | Value |
|---|---|
| Areas | 4 |
| Citations | `hopdiag-ng/host/blindrf/analysis.py:L35-L47`<br>`hopdiag-ng/host/passive/engine.py:L566-L583` |
| Hardware evidence | micros() wraps every 71.6 min of module uptime. |
| Simulator | starts at 1,000,000 us |
| Hardware | wrap possible mid-session |
| Likely hardware consequence | period_runs splits at the step back, losing the shorter run rather than corrupting it. |
| Acceptance test | Offline: feed a capture with a wrap through parse_raw + period_runs. |
| Pass criterion | PASS when the period estimate uses all frames across the wrap. |
| Epistemic status | source-derived |
| Builds on (four-chip audit) | RX-15 |
| PHY | offline only |

#### SIM-18 — Host receive times are quantised and batched on hardware (Windows): 15.625 ms grid, up to 34 lines per timestamp

| Field | Value |
|---|---|
| Areas | 1, 2 |
| Citations | `hopdiag-ng/host/instruments/clockmap.py:L2-L12` |
| Hardware evidence | Sonoff transcripts: 36-72% of received lines share the previous timestamp (max 34); monotonic deltas 100% on the 15.625 ms grid; HOPDIAG 3.4.1 log: 71.9% shared, max 15. |
| Simulator | no host-time effects |
| Hardware | +-15.6 ms marker uncertainty |
| Likely hardware consequence | Analysis uses host time only coarsely (clockmap), so impact is limited to operator markers vs device time. |
| Acceptance test | Recorded-data replay (measure_corpora). |
| Pass criterion | PASS when marker-to-device-time mapping carries a >= 16 ms uncertainty. |
| Epistemic status | hardware-validated |
| Builds on (four-chip audit) | — |
| PHY | offline only |


## 6. Minimal physical test set

Preconditions: the operator's own H1 flash checkpoint is complete for the IRX4 (no flashing in these tests), and the instruments only receive. PHY-01 and PHY-02 need no transmitter. PHY-03 and PHY-04 use the operator's own stock transmitter used normally; neither instrument transmits.

| PHY | Resolves | Setup | Receive-only | Pass / fail | Bench time |
|---|---|---|---|---|---|
| PHY-01 | SIM-01, SIM-02, SIM-04, SIM-06, SIM-14, SIM-15, SIM-16 | IRX4 only, no transmitter. (1) Cold plug and record USB IDs. (2) Open the port and send `info`, recording usbdrop; close and reopen during a 10 s `rssitrace`. (3) `info` again. (4) `rssiscan 0 83 150 70` through the raw link with a transcript, and through `Irx4Instrument`. (5) 50 × `info` round trips. (6) `stop` during a 1000 ms/channel scan. | yes | PASS when the raw transcript holds 84 `@rssi` + `@end` and `Irx4Instrument` returns the same 84 lines (FAIL confirms SIM-01 on hardware), usbdrop deltas are explained, the latency median is recorded, and stop latency is ≤ 1150 ms. | 15 min |
| PHY-02 | SIM-02, SIM-03, SIM-04, SIM-07 | IRX4 only, no transmitter. (1) nRF 1 Mbit/s `rxraw` with the preamble-like address 5555555555, 60 s on the busiest and the quietest tx_off channel. (2) CC2500 `sync none`, 60 s on the same two channels. (3) `rssitrace 3000` on the busiest channel, recording usbdrop before and after. | yes | PASS when frame and noise rates per channel are recorded and entered as simulator parameters, the usbdrop delta is 0 at the measured burst rate, and the sim/hardware busy ratio is within 30 %. Each run gives a measurement either way; FAIL only if a run produces no output. | 15 min |
| PHY-03 | SIM-08, SIM-09, SIM-10 | Operator's stock transmitter bound to its receiver and powered normally, plus the Sonoff (mpm-v2 bench) as reference on the same known channel. (1) IRX4 capture 60 s on one known hop channel at the transmitter's rate and sync, with the Sonoff running alongside. (2) Compare intervals against the Sonoff. (3) CC2500 `sync none` capture of the same transmitter: bit offset of the known sync. | yes | PASS when IRX4 miss rate ≤ 2× the Sonoff's, interval SD ≤ 150 µs, period within 1 µs of the Sonoff, and the sync offset lies inside the host correlation window in ≥ 90 % of captures. | 20 min |
| PHY-04 | SIM-05, SIM-06 | Operator's stock transmitter: the engine's live bind step (arm, then prompt), 5 trials. | yes | PASS when the first bind frame is ≥ 0.5 s after arm and captured in 5/5 trials. | 10 min |

Optional: PHY-05, an A7105 offset-loss check with a FlySky-family transmitter if one is on hand (SIM-09, RX-02/RX-03).

## 7. Fixtures and reproducibility

`sim_fidelity_fixtures/` is Python-3 standard-library only:

| File | Purpose |
|---|---|
| `verify_sim_fidelity.py` | the verifier (modes below); writes `results/sim_fidelity_probe_results.json` with a digest |
| `measure_corpora.py` | recorded-data replay metrics for every corpus, plus the pysim comparison runs |
| `perturbation_probe.py` | the hardware-parameterised engine perturbations (section 4) |
| `build_fixtures.py` | rebuilds `fixtures/` from a tree at the audited commit |
| `fixtures/citations.json` | every repository citation, with path, line range and a token that must appear in the range |
| `fixtures/corpus_manifest.json` | corpus paths, SHA-256 and byte counts |
| `fixtures/hardware_metrics_expected.json` | expected replay metrics |
| `fixtures/perturbation_probe_recorded.json` | recorded perturbation results |
| `fixtures/register_snapshot.json` | the SIM register used by the self-checks |
| `fixtures/sim01_requests.json` | the SIM-01 acquisition requests |

How to reproduce:

1. `git archive 56f2b5cae09cd3f99470af8f248977223683db8e | tar -x -C <dir>` (or use a checkout at that commit).
2. `python3 verify_sim_fidelity.py` runs the self-contained checks.
3. `python3 verify_sim_fidelity.py --rcpl <dir>` adds citations, corpus hashes, the replay and probes SIM01/SIM02/SIM12/SIM13. It takes about 15 s.
4. Add `--perturb` to re-run the perturbation probe, which takes several minutes.
5. Run step 3 twice in separate processes; the printed digests must be identical.

At the audited commit the probes are expected to **FAIL**. That reproduces the defects: SIM01 returns 0 lines, SIM02 shows no simulator drop and no host read, SIM12 shows the framed capture rejected, and SIM13 shows `preset dsmbind` rejected by the host. A fix is verified when the corresponding probe flips to PASS.

## 8. Verification performed for this report

- **Citations:** all 52 cited ranges (45 repository at 56f2b5c, 7 upstream at the named SHAs) were checked with `git show <sha>:<path>`: each file exists, has at least the cited end line, and contains the expected token inside the range. Result: 52/52. The verifier repeats the 45 repository checks against any tree passed with `--rcpl`.
- **Corpora:** the SHA-256 of all 15 corpus files matches `corpus_manifest.json`, and the recorded-data replay reproduces `hardware_metrics_expected.json` exactly.
- **Determinism:** `verify_sim_fidelity.py --rcpl` was run twice in separate processes. Both printed the digest `91991044bcbf6383bae1b240f8ad6ff958a9a1d7e2e42446c9479ffedb81e593`. The self-contained mode digest is `a584fd21f0bf1c5652dda4dc5adee0a8fe4eb085cb47695c8a754b40b8cf7051`.
- **Probes at 56f2b5c:** SIM01, SIM02, SIM12 and SIM13 all FAIL. That is the expected result and reproduces the defects.
- **Perturbation probe:** a full run (2 worlds × 7 conditions) is recorded in `fixtures/perturbation_probe_recorded.json`; `--perturb` re-runs it and compares.
- **Hygiene:** the whole staged tree was grepped for environment-specific paths, port names, personal identifiers and held-back set references. Result: 0 matches.

