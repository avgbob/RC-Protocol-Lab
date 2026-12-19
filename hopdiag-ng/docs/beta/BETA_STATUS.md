# HOPDIAG-NG Collections 0.2.1-candidate: status (2026-12-19)

**This is a reviewable pre-hardware candidate, not a beta.** Nothing on the IRX4 path has run on a module. No
firmware was flashed and nothing was transmitted. It becomes a beta when the hardware checklist passes.

Levels: **sim** simulation · **hist** historical captures · **build** compiled · **hw** hardware (none).

## Pre-hardware criteria

| Criterion | Status | Evidence |
|---|---|---|
| Launches and completes the collection/simulation workflow on Windows | **open** for 0.2.0. 0.1.0 launched and completed a simulated session on the operator's Windows PC (Python 3.12), then its page stalled on a defect fixed in 0.2.0 | operator run 19 Dec; fix reproduced and tested with the server on Python 3.12 |
| Accurate per-chip capability matrix | met, source- and simulation-backed, not hw | `CAPABILITIES_AND_LIMITS.md` |
| Every implemented live-capture path is used by planner and analysis | met for nRF24L01, CC2500, A7105; CYRF6936 energy survey is used only when the CC2500 is absent | `test_irx4_families.py`, `test_irx4_link.py` |
| Replay, simulation and receive-only tests pass | met | `results/irx4_candidate_20261219/` |
| Raw evidence preserved, no false protocol claims | met in the tests below; one open oddity listed | `test_collections.py`, held-out and adversarial cases |
| Shows which radio families it can and cannot discover | met | capability page in the application; `CAPABILITIES_AND_LIMITS.md` §3 |

## Changes since 0.1.0

1. **Fixed: page stalled when a session finished on Python 3.12 and older.** The session thread overwrote an internal
   attribute of Python's `Thread`. Found on the operator's PC. A test now guards it; tested on 3.11, 3.12, 3.13.
2. **Fixed: hidden dependency on numpy.** Now optional.
3. **Fixed:** a stray file in the collections folder broke the collection list; two exports in one second collided.
4. **A7105 connected to the engine:** second-chip check of a derived 32-bit sync against a CC2500 control capture,
   and 62 to 64 byte captures.
5. **1 Mbit/s:** capture after the XN297 chip-family preamble, validated with the XN297 frame check; also run at
   250 kbit/s when the blind engine finds a rate but no framing. Address/payload split reported as candidates.
6. **Application:** import of an export (checksums verified, never overwrites), byte-by-byte comparison of two
   captures, radio-family coverage table.

## Changes in 0.2.1 (defects found in the operator's simulated report S02)

1. **Steering byte lost, counter byte taken for a control.** Frames of another length mixed into a guided step cut
   the comparison short; a counter byte differs between any two captures. Now: the frame type that closes most
   captures is tried first, the field comparison uses the most common length and says what it left out, and a byte
   is only assigned to a control when the two held positions sit at clearly different values (medians apart by at
   least half of the wider spread). A first version of this rule required one steady value per position; it passed
   every simulated case and failed on the real 18 Dec corpus, where a hand on a stick jitters. The real corpus
   decided the rule.
2. **A hop channel beside another was never tested.** Channels next to a candidate and about as strong are now
   tested; every channel that rose with the link and was not tested is listed.
3. **"Period" was the revisit time of one channel.** Now three separate values: revisit time (measured), packet
   period (burst repetition from the energy trace), hop tour slots and channels found, with unaccounted slots stated.
4. **Provenance.** Every finding of a simulated session is labelled SIMULATED, a replay RECORDED, a module session
   LIVE-UNVALIDATED; the evidence label stays underneath. Applies to the report, inventory and page.
5. The application runs with a fixed hash seed: two runs on the same captures choose the same channel.

Regression: `test_report_defects.py` (41 checks). The operator's own stored captures are untouched; a corrected
analysis is obtained with "Re-analyse from stored captures" (it can only use what was captured: the sixth hop channel
of session S02 was never captured and stays unknown there).

## Requested on 19 Dec: where each stands

| Request | Status |
|---|---|
| Real captures as a first-class corpus | **started**: `corpus/REAL_CAPTURE_MANIFEST.json` (532 files, hashes, content-detected formats, unverified labels kept apart, development/held-out split) and a check test. Not done: parsers for the 21 text dumps, simulator scenarios and impairment variants built from real packets |
| Label-agnostic import of capture dumps | **not started** |
| Hypothesis layer with discriminating experiment selection | **not started** |
| CYRF6936 start-code search | **not started** |
| A7105 direct mode | **investigated: blocked** (below) |

What the inventory shows, plainly: the MultiProtocol repository (pinned a4c78ca) contains no capture logs, only the
XN297Dump source and its document. This repository holds 69 real capture files. The 48 that have a parser all come
from ONE link (the two-motor toy aircraft, 18 Dec), which is also the link the engine was developed on. The other 21
are text dumps recovered from the upstream project's history, with no parser yet. The F35 folders hold transmit
diagnostics and logic-analyzer records, not passive captures. So today there is **no held-out real capture with a
parser**; every held-out claim in this candidate rests on simulation.

**A7105 direct mode: blocked by board routing (from the driver source, schematic not inspected).** `Pins.h` defines
only a chip-select for the A7105 on the STM32 board, and `A7105_SetTxRxMode` drives both of the chip's GIO pins as
the transmit/receive switch of the RF front end, so neither can carry demodulated data to the MCU.

## Test results that include misses

**Held-out worlds, first and only run (0.1.0 engine, unchanged since):** rate and check correct in 4 of 4 worlds
inside the blind envelope; abstained in the 2 outside it. Misses: one steering byte not attributed; 5 of 8 hop
channels; a link whose bind and link sync words differ was not decoded. No wrong rate, check or channel.

**Chip-family and adversarial cases (0.2.0, `test_irx4_families.py`, 13 checks):** XN297 at 1 Mbit/s and at
250 kbit/s decoded; preamble followed by random bytes → no family asserted; non-XN297 1 Mbit/s link → abstains;
nRF24L01 absent → captures listed as refused, not as empty; A7105 check confirmed on a decoded 250 kbit/s link and
neutral when the chip is absent.

**Historical corpus (18 Dec):** 250 kbit/s, FEC framing 30/15 bytes, throttle byte 5, steering byte 8; replay tally
unchanged at 12 reproduced, 2 partial.

## Open issues

- **Unexplained:** in one simulated world, link frames captured after the receiver-alone step no longer passed the
  engine's validated check (2 of 167), on both chips. The cause is not found. The A7105 check was therefore built on a
  header comparison with a control capture rather than on that check.
- XN297 at 1 Mbit/s: hop order, timing and control bytes are not derived yet (address, lengths and payloads are).
- 2 Mbit/s and nRF24-native framing at 1 Mbit/s: energy only.
- CYRF6936: energy only; start-of-packet code detection not implemented.
- Findings use the engine's raw wording.
- Five earlier F35-engine tests need production-driver host binaries and were not run.
