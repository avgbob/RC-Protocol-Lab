# HOPDIAG-NG Collections 0.2.0-candidate: status (2026-12-19)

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
