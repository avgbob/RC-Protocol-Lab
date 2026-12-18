# Blind discovery of an unfamiliar transmitter (`host/hdng_blind.py`)

Receive-only. It uses the unmodified mpm-v2 bench firmware on a ZBDongle-P (`sniffer` ≥ 13). The operator supplies
nothing about the transmitter. A free-text `--note` is stored, but the engine never reads it.

This is separate from `hdng_auto.py`, which is the XN297-first AUTO flow. In the blind flow, XN297 is just one family
hypothesis among others. It is tested only when the bit rate allows it, and it is judged by its own CRC.

## Stages

| Stage | Acquisition (bench commands) | Result label |
|---|---|---|
| S1 survey | `rssiscan 0 83 150 85`, transmitter off, then on | FREQUENCY DETECTION (energy, not packets). A signal wider than the 1 MHz grid is merged to its centre, and the plateau channels are listed |
| S1b resurvey | `rssiscan` again with a dwell of 1.5 × the energy repeat period, if that period exceeds the first dwell | Catches channels that a short dwell missed |
| S2 traces | `rssitrace 1300 70` per candidate | MEASURED bursts: length, level, repeat period and order from energy. A weaker second burst population (e.g. replies) is reported with its delay. Candidates with fewer than 3 bursts are listed as energy only |
| S3 bandwidth | `phy 250000 60000 85`, `chplan <f-3 MHz> 250000`, `rssiscan 0 24 …` | MEASURED, coarse: -10 dB width and centre |
| S4 PHY search | Raw capture after a preamble-type sync (`sync aaaa 5555` or `sync aa 55`) at 2M / 1M / 500k / 250k / 125k / 50k / 31.25k, or after the XN297 preamble (1M, 250k) | One test at a time, chosen by the planner. Positive = bit-synchronous structure |
| S5 framing | Host only | Constant bits after the preamble, a repeating-chip-code test, and a CRC search with false-positive control. After a generic decode at 1M/250k, the XN297 family test is run as an interpretation |
| S6 membership | The working configuration on every energy channel and its plateau neighbours, in parallel on several dongles | CRC-valid frames per channel (or pattern matches if there is no CRC) |
| S7 timing | Host only | Repeat period between dwell starts. Order from phases (see below) |
| S8 fields | Host only | Per-byte behaviour of CRC-valid frames. Meaning is not inferred |
| S9 next | Planner | The next acquisition (`--extend`), or the capability that is missing |

## Planner

The planner is deterministic. Hypotheses are the bit rates above plus "outside the tested PHYs".

- **Prior:** from the burst airtime, using a log-normal weight centred on 20 bytes on air, and the measured bandwidth
  (≈1.5 × rate + 0.4 MHz).
- **Likelihoods** (stated in `session.py`):

  | Test | Positive if at that rate | Positive otherwise |
  |---|---|---|
  | `pre16` | 0.80 | 0.02 |
  | `pre8` | 0.90 | 0.03 |
  | `xn297` | 0.30 | 0.005 |

- **Choice:** each step picks the largest expected information gain per unit of cost.
- **Stops when:** a test is positive, no test is worth more than 0.02 bits, or the time budget runs out.
- **Refusals:** a test the device refuses is recorded as not executed. It is never counted as negative evidence.
- **Approximation:** tests are treated as independent.

## Controlling false CRC matches

The search tries every combination of:

- polynomial: CRC-16 0x1021 with init FFFF / 0000 / 1D0F; CRC-16 0x8005 with init FFFF / 0000; CRC-8 0x07 with init
  FF / 00;
- transform: plain, PN9 de-whitening, or inverted bits;
- coverage start: -3…+64 bits from the end of the preamble;
- coverage length.

That is roughly 4×10⁵ configurations per capture.

1. Identical captures count once. A coincidence on one copy would otherwise repeat on every copy.
2. For a w-bit CRC, a configuration passes by chance with p = 2⁻ʷ per distinct frame.
3. A configuration is accepted only if it closes in at least 3 distinct frames and
   P(Binomial(n, 2⁻ʷ) ≥ hits) × configurations tried < 10⁻³ (Bonferroni over everything tried).
4. Configurations that differ only because an init value absorbs constant leading bits are reported together, as
   equivalents.
5. A "shadow" one bit later can also pass. This happens when the bit after the frame is 0, because the CRC register
   shifts. Such shadows are listed under the best configuration.

Consequence: a scrambled or final-XORed CRC over fixed-length frames with a constant prefix is still found, because
the constant terms fold into the init. The XN297 links in simulation were decoded this way before the family test ran.

The XN297 family test has its own chance-level filter (`xn297_discovery.py`).

## Hop order

- No instrument observes two channels at once, so an order is never reported as discovered.
- With one dongle, each channel's dwell phase is taken modulo the measured repeat period on that dongle's clock.
- The uncertainty is (tours elapsed × the period's standard error) + the phase scatter.
- The order is INFERRED only if every adjacent phase gap exceeds 3σ. Otherwise it is UNRESOLVED.
- Channels measured on different dongles are UNRESOLVED, because no clock alignment is implemented.

## Freezing

At the end of a run:

1. Every file in the run folder is hashed into `FREEZE.txt`.
2. The files are set read-only.

No known-protocol matching happens in the blind run. Comparison with any known system is a later, separate step. It
must cite these hashes and must not rewrite the files.

## Simulation results (emulated bench, unfamiliar synthetic transmitters)

Ground truth was read only after freezing.

| World | Result | Recovered |
|---|---|---|
| `gfsk250k`: 250k, 32-bit sync, length byte, PN9, CRC-16 0x8005, 12 hops | DECODED | Rate; all 12 channels; CRC 0x8005 with PN9; period 108000 µs (exact); order cyclically correct (INFERRED) |
| `esb2m`: 2M, 1-byte preamble, 5-byte address, 9-bit PCF, CRC-16 CCITT, 4 hops × 2 packets | DECODED | Rate (via `pre8`, after `pre16` would fail); 4 channels; CRC 0x1021 FFFF over 129 bits (address + PCF + payload); period 20000 µs; order correct |
| `dsss1m`: 64-chip spreading, no preamble, 8 hops | SPREAD SPECTRUM SUSPECTED | Not decoded (correct: no false decode). All 8 channels by energy; period 184000 µs; repeating code with a 64-bit period at 1M; energy order correct. Despreading named as the missing capability |
| `xn297f35` (production SGF22 frames) | DECODED | Generic CRC-validated framing at 1M; the XN297 family test gives address `550800b1fd`; 4 channels; period 31760 µs (the emulated driver's); order correct |

Defects found and fixed by these tests:

- Plateaus from wide signals, which made the tool test 1 MHz off-centre.
- Periods measured end-to-start instead of start-to-start.
- Dwell grouping broken by rare short intervals.
- Survey dwells shorter than the revisit period.
- An outcome that claimed "not demodulated" when the time budget ran out.
- `--extend` losing integer channel keys.

## Known limits

- **PHY coverage:** 2-GFSK/2-FSK only, at the rates listed. Deviation is assumed at modulation index 0.5 for custom
  rates. OOK/ASK, DSSS despreading, Manchester, FEC, non-standard CRCs or final XORs on variable-length frames, and
  rates not listed are not decoded. In those cases the RF observations are kept and the gap is named.
- **Preamble sync:** structure requires at least 1 byte of alternating preamble. Preamble-less systems need Raphael's
  carrier-sense method plus a code search, which is not implemented here.
- **Rate tolerance:** the bench PHY's tolerance to a rate or deviation mismatch on real hardware is unmeasured.
- **Survey resolution:** 1 MHz, with a 150 ms dwell (longer after S1b). Bandwidth is coarse.
- **Real hardware:** nothing here has run on real hardware yet.

## Staged validation (`--staged`)

A staged run is one session with an operator step between states. Only this engine's own earlier results feed
later states; no manual finding is used. The transcript, acquisition numbering and clock are shared across states.

| State | Operator | Engine |
|---|---|---|
| B0 baseline | Transmitter OFF, receiver OFF | Band survey: the noise reference for every later state |
| B1 transmitter only | Transmitter ON, receiver OFF, controls untouched | Full blind discovery (S1–S9). Times are logged relative to the power-on |
| B2 receiver power-up / binding | Enter, then receiver ON within 3 s | Watches B1's working channel and configuration for 25 s. Each capture is classified as "as before" (B1's full constant prefix), "same start, new content" (same sync, different frame), or "other". Changes are reported as time segments; new structure goes through the CRC search. A survey follows |
| B3 established link | Link light on, controls at rest | Full blind discovery. B1's rate posterior is mixed 50/50 into the prior |
| B4 guided controls | One control at a time, as the prompts say; `s` skips a step; typed text labels it | Only if B3 decoded. Each step gets a 5 s capture on B3's busiest channel. Bytes are compared with rest AND with the previous step, so a switch left in its new position is marked as carried over, not as a new change |

Each acquisition records:

- the device's reply to every command;
- an `info` readback of the applied configuration, taken after setup and before capture;
- a classification of the result.

Classifications:

| Class | Meaning |
|---|---|
| `INSTRUMENT LIMITATION` | The device refused a setting |
| `INSTRUMENT LINK` | No answer from the device, or a port error |
| `NO SYNC` | Nothing matched the sync word |
| `CAPTURES WITHOUT STRUCTURE` | Captures came in, but share no bit pattern |
| `STRUCTURE` | Bit-synchronous frames were demodulated |
| `identical frames` | Every frame is identical, so no frame check can be validated. This is reported as such, not as a decoding failure |

Simulation (`tests/test_blind_staged_sim.py`, a synthetic 250 kbit/s transmitter with power states):

- **B1:** beacon channel found. Frames identical, so not validated, and said so.
- **B2:** receiver replies seen as "same start, new content"; the beacons stop when the link starts.
- **B3:** 12 link channels, CRC, period and order.
- **B4:** every control mapped to its byte. The carry-over of a switch is separated out.

Defects found by this test and fixed:

- B2 classified only by the first 24 bits, so replies that share the sync word were invisible.
- B4 attributed a switch left in its new position to the next step.
- Identical beacons were reported as a decoding failure.

## Revision before hardware validation (11:30 requirements)

- **Guided eligibility.** B4 runs whenever the link state produced a repeatable structured packet family, even when
  framing, the check, scrambling or payload are unresolved.
  - Per step, it reports bit ranges that changed against rest and against the previous step (carry-over separated),
    counted from the family's reference alignment. Bytes are added when a frame check is known.
  - The pooled guided frames, whose contents now differ, are run through the CRC search again. That decides the check
    hypotheses, and an additive checksum is not mistaken for a CRC.
  - Bits that change in ≥ 75 % of the steps that changed anything are reported as an integrity-field (or spreading
    scrambler) candidate.
- **Transient startup (B1r).** Startup or binding packets can end before the survey and PHY search finish. Once B1 has
  a working channel and configuration (or at least an energy channel), the planner requests one targeted restart.
  - The request records why, including how long after power-on the first working-channel capture started.
  - The dongle is parked there before power-on and classifies captures as "as before", "same start, new content" or
    "other".
  - Without a configuration, it records a 10 s energy trace from power-on.
- **Sync candidates compared by structured yield.** After a positive test, the other sync type at the same rate is
  tried. The one with more packets of the family per second is kept; the raw capture count is not used.
- **Alternate bit alignments.** A cluster whose bits contain the main key shifted by up to 32 bits is the same packet.
  - Earlier-starting alignments become the reference, keeping the leading bits that a frame check may cover.
  - The others are re-aligned and merged. Clusters that start inside the packet are counted and kept, but are not
    used for bit statistics.
  - Every alignment is listed.
- **RSSI check.** For each capture test, the RSSI the device reported for structured vs other captures is compared
  with the survey (-85 dBm) and trace (-70 dBm) thresholds. It is flagged when packets are weaker than a threshold, or
  when RSSI cannot separate structured captures from noise.

Simulation: `test_blind_staged_sim.py crc` and `test_blind_staged_sim.py sum8`. The sum8 world uses an additive
checksum and no whitening, so it is structured but not CRC-decodable.
