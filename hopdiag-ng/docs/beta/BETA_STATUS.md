# HOPDIAG-NG 0.4.0-candidate: status (2026-12-19)

**A reviewable, integrated pre-hardware candidate. Not a beta.** Nothing has run on an IRX4 module or on the Sonoff
dongle in this product's 0.3/0.4 line; no port was opened, nothing was flashed or transmitted. It becomes a beta only
when the hardware sequence (`docs/hardware/`) and the Windows acceptance tests pass on the operator's equipment.

This document has two parts. **Part A** is the current state: what the product does now and what limits it.
**Part B** is history: findings and limitations of earlier candidates, kept for traceability. A statement in Part B
may be superseded; where Part A and Part B differ, Part A is current.

Evidence levels: **sim** simulation · **rec** recorded captures · **build** compiled · **hw** hardware (none).

# Part A: current state

## A1. What the integrated product is

One Windows application (`Start-HOPDIAG-NG.cmd`) over one collection store:

| Function | Owner | Level |
|---|---|---|
| Hardware check (ports, USB IDs, drivers; opens nothing) and approved firmware identification (UNIDENTIFIED / TRANSMIT-CAPABLE / RECEIVE-ONLY) | RX (Claude) | offline tests; no port opened |
| Guided receive-only collection on IRX4 (hdng-rx), MPM-v2 bench, simulator, recorded corpus, imported dumps | RX | sim, rec |
| Blind discovery: rate, sync, framing, channels, timing, bind/link transition, control attribution below the byte | RX | sim, rec |
| Protocol identification (hypotheses/4) | RX | rec (corpus evaluation, not held-out) |
| Protocol assessment, review and offline simulation (`hdng-tx-service/1`) | TX (Codex); the GUI only calls it | sim, rec |
| Missing evidence -> passive follow-up -> reassessment | TX states what is missing; RX plans and observes | sim |
| Real-capture corpus and frozen payload replay | Corpus (Codex) | rec |
| IRX4 receive firmware build: compile-only, unsigned inspection image | Codex's tool, RX source | build (Windows reproduced; Linux/macOS not run) |

Baseline: `research/hopdiag-ng-irx4-beta`, merging `codex/hopdiag-corpus` @ `3ad89dc` and `codex/hopdiag-tx` @ `79f46c4`
with both agents' history and tests.

## A2. Current results

| Area | Result | Level |
|---|---|---|
| Follow-up improves an assessment (`test_followup_improvement.py`) | demo250k: missing properties 5 -> 2. `check_coverage` (from the validated framing, no capture), `inner_check` (INFERRED: no tested form holds on 128 distinct frames) and `bind_transition` (guided re-bind capture) gain frozen findings that **still require review**; `duplicates` and `failsafe` stay missing with explicit RX abstentions. A 1 Mbit/s link without trustworthy rate/sync: abstains, no guessed setting. `resolution_confirmed` is never set by a follow-up | sim |
| Identification over the expanded corpus (52 items) | **4 correct** (SGF22, named on its packet period corroborated by its channel table), **0 incorrect**, **48 abstained**. The F35 recovery archive (31 members) and the operator's F35 dumps: not named. Without the corroboration rule the same evidence gave 33 incorrect names (XK2/V761); the rule was set after seeing that, so this is **not** held-out evidence | rec |
| 18 Dec recorded link | rate 250 kbit/s, FEC 30/15, link ch 52, no false transition; steering byte 8 (8-bit, FOLLOWS); throttle byte 5 found but its encoding unexplained; CRC bytes 1 and 12 treated as a check; the replayed "repeat" is recognised as the same recording | rec |
| Held-out worlds H1-H6 (re-run) | H3, H4 now correct, no wrong assertion, H5/H6 abstain. **No longer held out**: their earlier failures were examined | sim |
| Combined test suites | see `results/integrated_20261219/` (run on a clean checkout; MPM-v2 and TX groups included) | sim, rec |

## A2b. Independent-audit items (Grok roadmap delta audit `8ddbc95`)

| Item | State |
|---|---|
| P0-1 corpus-gap capture cited as evidence of `fields` / `byte_roles` / `control_fields` | **fixed at the source** (`ecc2d40`): only completed acquisitions are evidence; unsuccessful steps are listed separately. Codex's strict bridge check passes on the 18 Dec replay with its exemption removed (verified in a scratch copy; the removal is Codex's) |
| P0-2 MPM-v2 serial port / transcript handle leak | **fixed** (`39f38ea`): closed on completion, exception, operator stop and failed identification; consecutive sessions on one port tested (emulator) |
| P0-3 no hardware validation | open: needs the operator-approved Sonoff and IRX4 sessions |
| P0-4 no independent held-out fixtures | open: needs fixtures never seen during development (new captures, or the unindexed bench logs named by Grok, sealed before any run) |
| P1-1 `DERIVED` meaning differs between `hdng-rx-tx/1` and `hdng-protocol-spec/1` | open, Codex's schemas; raised in `docs/contract/RX_TX_INTERFACE.md` |
| P1-2 corpus gap flattened to `no_response` | **fixed** (`a45ef7d`) |
| P1-3 capabilities duplicated | **fixed** (`a45ef7d`): `host/instruments/caps3.py` generates `hdng-instrument-caps/3` descriptors (validated against the proposed schema) read by the planner, the hypothesis feasibility and the application. It exposed and corrected a real inconsistency (the planner under-stated the MPM-v2 path) |
| P1-4 bridge limited to replay and one template | open, Codex's |
| P1-5 stale docs, git-coupled tests | `STATUS.md` and this file updated; `test_historical_tx_assessment.py` and `test_payload_replay.py` call `git show` (Codex's) and are not shipped in the package |

## A3. Current limitations

- **No hardware evidence.** IRX4 receive firmware, USB transport, bootloader re-entry and recovery are compiled in and
  inspected, not run. The Sonoff/MPM-v2 path has not run under this product version. All live paths are
  LIVE-UNVALIDATED.
- **No flashing package.** The unsigned inspection image is not a validated flashing package; the radio-menu route is
  correctly refused by EdgeTX and is not used (`docs/hardware/IRX4_VALIDATION_SEQUENCE.md` §5).
- **Windows workflow of 0.3/0.4 not run by the operator.** The 0.1.0 Windows run is the last operator evidence.
- **Follow-up limits:** `duplicates` (instrument re-arm window) and `failsafe` (a receiver behaviour) cannot be
  observed passively; properties that come from the full discovery (rate, sync, framing) are not re-run by a follow-up.
  An absent inner check is only INFERRED (untested forms are not excluded). The TX projection hides the value of a
  finding that has no capture, so a follow-up in which nothing could be captured shows its abstentions only in the RX
  result (requested from Codex).
- **Identification:** payload-level dumps carry no sync, scrambling or frame-check evidence; naming needs a structural
  support. The rule is evaluated only on data that shaped it; no independent held-out real corpus exists.
- **Control attribution:** an encoding that no tested form explains (18 Dec throttle) stays unresolved; held positions
  in a recording may mix stick positions.
- **Radio families:** 2 Mbit/s and nRF24-native framing at 1 Mbit/s: energy only. CYRF6936: energy only (start-code
  search not implemented). A7105 direct mode: blocked by board routing.
- **Offline TX simulation** needs a locally built `unit_host` (Codex's `tools/build_tx_offline.py`, MSVC); the
  application runs it only when started with `--unit-host`. The packaged candidate contains no executable.

## A4. Roadmap, reconciled (19 Dec) — superseded by `docs/ROADMAP.md` (host-controlled receive-only IRX4 first)

| Item | State now |
|---|---|
| One instrument contract (IRX4, Sonoff, replay, sim, import) | read-side projection to Grok's proposed envelope with documented deviations; no irreversible schema change (`docs/contract/`) |
| Read-only port enumeration, device states | done (offline) |
| Sonoff/MPM-v2 first hardware session | prepared (`docs/hardware/SONOFF_FIRST_SESSION.md`); **awaiting operator approval** |
| IRX4 validation sequence | prepared, build/recovery settled (§5); **awaiting operator approval** |
| Automatic capture selection | planner chooses channel, rate, framing, length, duration and operator action; follow-up resolves settings only from trusted findings |
| False identifications | done for the available corpus (0 incorrect); positive identification now possible with corroborated structural evidence |
| Codex corpus integration | done (`3ad89dc`), both parsers and tests kept |
| Post-bind reacquisition, control attribution | done (sim; 18 Dec checked) |
| RX-TX interface (`hdng-protocol-spec/1`, follow-up, dispositions) | integrated end to end (sim) |
| GUI for non-technical users | collection, hardware check, findings, identification, assessment, follow-up, reassessment; **not reviewed by the operator** |
| Raw-level real captures of a protocol other than the 18 Dec link | none exist; needs new captures (hardware) |
| Simulator scenarios built from real packets | not started |
| CYRF6936 start-code search | not started |
| Windows package | `0.4.0-candidate` built from a clean tree and privacy-audited (see A2 results folder) |

# Part B: history (superseded where Part A differs)

## B1. Pre-hardware criteria (0.2/0.3)

| Criterion | Status | Evidence |
|---|---|---|
| Launches and completes the collection/simulation workflow on Windows | **open** for 0.2.0. 0.1.0 launched and completed a simulated session on the operator's Windows PC (Python 3.12), then its page stalled on a defect fixed in 0.2.0 | operator run 19 Dec; fix reproduced and tested with the server on Python 3.12 |
| Accurate per-chip capability matrix | met, source- and simulation-backed, not hw | `CAPABILITIES_AND_LIMITS.md` |
| Every implemented live-capture path is used by planner and analysis | met for nRF24L01, CC2500, A7105; CYRF6936 energy survey is used only when the CC2500 is absent | `test_irx4_families.py`, `test_irx4_link.py` |
| Replay, simulation and receive-only tests pass | met | `results/irx4_candidate_20261219/` |
| Raw evidence preserved, no false protocol claims | met in the tests below; one open oddity listed | `test_collections.py`, held-out and adversarial cases |
| Shows which radio families it can and cannot discover | met | capability page in the application; `CAPABILITIES_AND_LIMITS.md` §3 |

## B2. 0.3.2-candidate

**Hardware evidence: none in this round.** No serial port was opened, nothing was flashed, nothing was transmitted.
Everything below is simulation, recorded captures, or offline code. The live Sonoff/MPM-v2 and IRX4 paths remain
LIVE-UNVALIDATED; the Windows workflow of 0.3.x has not been run by the operator.

| Area | What changed | Evidence level |
|---|---|---|
| Hardware check | `Check-Hardware.cmd` / GUI page "Hardware check": lists serial ports with USB VID:PID, descriptors and driver, without opening any port; saves `hardware-checks/hwdiag-*.json` in the Collections folder. Identification (listen, then one `info`) is a separate step behind a typed approval. States: UNIDENTIFIED, TRANSMIT-CAPABLE, RECEIVE-ONLY; unknown firmware is never treated as receive-only; HOPDIAG 3.4.1 is TRANSMIT-CAPABLE | offline tests; no port opened |
| MPM-v2 | the pinned mpm-v2 host files (cb6da60) and pyserial 3.5 are included; no checkout or `MPMV2_DIR` needed | byte-identical to the checkout (test) |
| Bind/link transition | general: after sync re-anchoring the link is re-captured, the transition tested, rate/sync/framing re-acquired on the link channel; bind-stage findings kept as `bind_*`; start-up frames decoded with the bind configuration (guided power-cycle capture when needed) | simulation (`dualsync_dev`); 18 Dec recording: no false transition |
| Control attribution | `control_fields`: packed bits, widths 1-16, LE/BE, signed, inverted, multi-byte, mixes, flags, counters, sum/xor checks; automatic follow-up experiments (intermediate positions, move away and back). Bytes of an established embedded check are never fields; a repeat served from the same recording is not independent; a control whose byte is known but whose encoding no rule explains is reported unresolved | simulation (`packed_dev`); 18 Dec recording: steering byte 8 (8-bit, FOLLOWS), throttle byte 5 encoding unresolved, CRC bytes 1 and 12 as check |
| Protocol identification | `hdng-hypotheses/3`: a protocol is named only with a structural support (check, whitening/coding, sync word, packet period, bind channels); payload length and channels never suffice; the not-in-database alternative is kept | whole available corpus: 0 named, 0 false (was 25+ false with /2); the 4 in-family SGF22 dumps list SGF22 first, not named (`tools/eval_identification.py`) |
| Follow-up for missing evidence | requests in the `hdng-acquisition-request/3` shape run in a new session (parent replayed read-only, own frozen result, refusals stated); GUI "Continue investigating" | simulation |
| Contradictions | `result.json` lists contradicted claims (bind configuration for the link; operator-declared states) | simulation |
| Instrument contract | read-side projection of every capture into Grok's proposed observation envelope with documented deviations; no irreversible schema change | tests over sim, replay, emulator, import |

**Held-out evaluation, re-run (H1-H6):** H3 (500 kbit/s single channel) and H4 (different bind and link sync) now
correct, no wrong assertions, H5/H6 abstain. **These worlds are no longer held out:** their earlier failures were
examined (H4 directly, while building the transition logic on a separate development world), so this re-run is a
regression check, not independent evidence.

## B3. Changes since 0.1.0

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

## B4. Changes in 0.2.1 (defects found in the operator's simulated report S02)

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

## B5. Changes in 0.3.1 (defects found in the operator's session S06, plus the optional MPM-v2 instrument)

**Hypothesis overclaim (S06).** In 0.3.0 the layer named Q303 as the only leading candidate of the simulated
demo250k transmitter on one shared feature, the 250 kbit/s rate. Cause: it compared only bit rate, channels and
packet period, and any candidate with more supports than the rest was "leading". Now (hypotheses/2):

- every reliably measured feature in the result is compared: bit rate, frame length, sync word, frame check,
  whitening, FEC, radio chip, framing family, channels (in MHz), packet period, bind channels;
- each feature is support, contradiction or unknown. Only CONFIRMED values in the database are predictions; a
  missing or assumed value is neutral. A single "constant" channel in the database is ignored (extractor artefact:
  Bayang and Q303 hop on ID-derived channels);
- a protocol is **named** only if nothing contradicts it and it is supported on two or more features including a
  distinctive one (bit rate, chip, framing family and frame length within one byte are coarse). Otherwise the layer
  says why it names none;
- the alternative "not in the database" is always present. Experiments are chosen by how well their outcomes
  separate the candidates from each other and from that alternative. The layer abstains with the reason when
  nothing the instrument can run would do that, and plans only with the instrument's own experiments.

Results (all reported, misses included):

| Case | Provenance | Before (0.3.0) | Now |
|---|---|---|---|
| S06, the operator's session, re-analysed from its 39 stored captures (hashes verified, originals untouched) | SIMULATED | Q303 sole leader | Q303 contradicted on check, whitening, framing family and chip; nothing named |
| demo250k run now | SIMULATED | Q303 sole leader | nothing named |
| 18 Dec link (not in the database) | RECORDED | not run | nothing named; nRF24 protocols contradicted on the chip |
| 4 SGF22-family dumps with 30+ packets | RECORDED | SGF22 | SGF22 named |
| SGF22-family dump `944_15003015_new.3.txt` | RECORDED | DM002, Q90C | DM002, Q90C named: **false positive** (SGF22 contradicted on channels) |
| the operator's two F35 dumps (F35 form not in the database) | RECORDED | MT99XX and others | MT99XX and others named: **false positives** the layer cannot detect |
| other upstream dumps | RECORDED | | candidates named; true protocol unknown, so not scored |
| a real Q303 capture | | | **none exists in the repository**; a SYNTHETIC Q303 case (values from its source) names Q303 with GD00x |

Open: on payload-level dumps, payload length plus a few channels is enough to name candidates. Three of the named
results above are known to be wrong. A stricter rule for channel support from short channel lists is the next step.

**Simulator firmware version.** The simulator reported `fw=0.2.0-candidate`, the same field a module reports. It now
reports `fw=none sim=hdrx-pysim model=0.3.1 models-fw=0.2.0-candidate`. The session records `instrument: simulator`,
the simulator version, the firmware source it models and `module_firmware: null`. A live IRX4 session records
`LIVE-UNVALIDATED` and the module firmware it reported. A simulator answering on a module port is refused. Sessions
recorded before this change keep their original record.

**MPM-v2 bench as an optional instrument.** Built on the existing adapter (`host/instruments/mpmv2_bench_adapter.py`,
over mpm-v2's unmodified `mpm_bench.py`) and the engine's existing `LiveInstrument`; nothing re-implemented. Chosen
per session in the wizard, which shows its capabilities first. Every capture record now carries `instrument_kind`,
`instrument_name` and `provenance` (documented in `CAPTURE_RECORD_FORMAT.md`). There is no fallback between
instruments in either direction. Tested only against the bench emulator (SIMULATED) and the 18 Dec recording.

**MultiProtocol tools.** XN297Dump and the CC2500 Scanner are selected and configured by the radio and report to the
debug port or the radio; neither can be driven by HOPDIAG-NG. Their log format and workflow are reused where
possible: `MULTIPROTOCOL_REUSE_AUDIT.md`.

## B6. Added in 0.3.0

**1. The historical replay regression at the 0.2.1 checkpoint.** What failed: `test_collections_replay`, check
"throttle at byte 5, steering at byte 8", on the real 18 Dec corpus; the engine assigned no control byte, then only
steering. Why: my first fix for the simulated counter-byte defect required a control byte to hold one value in at
least 60 % of the frames of each held position (then: separate 10th to 90th percentile ranges). Real stick data
jitters and a step includes the movement into position, so the real throttle failed both rules. Fix (in 0.2.1): the
medians of the two positions must differ by at least half of the wider interquartile range. Regression tests: the
replay check above (real data) and `test_report_defects.py` (simulated counter byte); both must pass together.

**2. Parser for the upstream text dumps.** All 21 files (17 distinct, 4 byte-identical copies) are XN297Dump debug
output. `host/imports/formats.py` parses 1,754 of 1,754 packet lines, 0 malformed. Originals untouched; hashes and
source URLs are in the manifest and in `research/UPSTREAM_MOD4_CENSUS/provenance`. Verified: the MultiProtocol
repository (a4c78ca) has no capture logs, only `XN297Dump_nrf24l01.ino` and `docs/Advanced_XN297Ldump.md`.
**Limit:** these are payload-level logs. The dump tool already removed sync, scrambling and frame check and printed
only frames it accepted, so they cannot test sync, whitening, FEC or frame-check discovery, and they say nothing
about the IRX4 capture path.

**3. Label-agnostic import** (`host/imports/flow.py`, collection page "Import a capture dump"). Original stored
read-only with its hash; labels from the file name or typed by the user stored apart as UNVERIFIED; blind analysis
of the bytes (families by length, byte roles, in-payload check search, channels, intervals) frozen and hashed;
only then hypotheses and the label comparison. Findings are labelled RECORDED.

**4. Hypothesis layer** (`host/hypotheses/hyp.py`). Every protocol of the fingerprint database (107, upstream commit
85810ab) is compared with the frozen observations; each support or contradiction cites file and line and says
whether the observation comes from the capture or from the capture tool, with the assumption needed. No
probabilities. The experiment that splits the leading candidates most evenly is proposed with each candidate's
prediction, feasibility on the module, and the inconclusive case; the layer abstains when nothing separates them.
It also runs after simulated and live sessions.

**Results on the 17 real dumps (first run, files never used in development; scored after the freeze):**

| Measure | Result |
|---|---|
| Packet lines parsed | 1,754 of 1,754 |
| In-family dumps with 30 or more packets (census says SGF22 family) | 5; SGF22 is the only leading candidate in 4 |
| Miss | `944_15003015_new.3.txt`: 14 channels, not a subset of the 24 the source lists, so SGF22 is contradicted; leading DM002, Q90C |
| Out-of-family dumps with SGF22 as only leader (false positive) | 0 |
| False leads | the operator's own two F35 dumps lead to MT99XX, XK2 and others: the F35 form is not in the database commit, and the layer cannot know that. It says "consistent", never confirmed |
| In-payload checks accepted | 0 in any dump |
| Abstentions | a 2-packet inline dump: families unresolved; a source-code file: nothing parsed, hypotheses abstain |
| Labels | correct label SGF22: consistent; wrong label Bayang (typed or in the file name): conflict on payload length with the cited source line; "J20": not a protocol name, cannot be checked |

## B7. Still open from the 19 Dec requests (as of 0.3.0; reconciled in A4)

| Request | Status |
|---|---|
| Simulator scenarios and impairment variants built from real packets | **not started** |
| Raw-level (air bits) real captures from a protocol other than the 18 Dec link | **none exist in the repository**; needs new captures |
| Hypothesis layer using the patterns across imported captures | **not started** (it uses the database and the current capture only) |
| Planner executing the proposed experiment automatically in a live session | **not started** (it is proposed and explained, not run) |
| CYRF6936 start-code search | **source inspected, not implemented.** See below |
| A7105 direct mode | **investigated: blocked** (below) |

**CYRF6936 start-code search: unimplemented software, hardware limit not established.** From the driver source
(a4c78ca, `CYRF6936_SPI.ino`): the chip receives a packet only after matching an 8-byte start code written to
register 0x22 (`CYRF_ConfigSOPCode`, line 192), with length and threshold in the framing register 0x10. The
firmware's protocols take those codes from fixed tables in the source. That makes a **catalogue search** plausible:
step through the codes in the source tables on each busy channel and report which one yields packets. That would be
"capture after a known start code", not blind discovery, and it is not written, simulated or tested. Whether the
chip can deliver raw chips without a start-code match was **not established**: I did not consult the data sheet, so
nothing is claimed either way. Today the CYRF6936 path remains energy survey only.

**A7105 direct mode: blocked by board routing (from the driver source, schematic not inspected).** `Pins.h` defines
only a chip-select for the A7105 on the STM32 board, and `A7105_SetTxRxMode` drives both of the chip's GIO pins as
the transmit/receive switch of the RF front end, so neither can carry demodulated data to the MCU.

## B8. Test results that include misses (earlier engines)

**Held-out worlds, first and only run (0.1.0 engine, unchanged since):** rate and check correct in 4 of 4 worlds
inside the blind envelope; abstained in the 2 outside it. Misses: one steering byte not attributed; 5 of 8 hop
channels; a link whose bind and link sync words differ was not decoded. No wrong rate, check or channel.

**Chip-family and adversarial cases (0.2.0, `test_irx4_families.py`, 13 checks):** XN297 at 1 Mbit/s and at
250 kbit/s decoded; preamble followed by random bytes → no family asserted; non-XN297 1 Mbit/s link → abstains;
nRF24L01 absent → captures listed as refused, not as empty; A7105 check confirmed on a decoded 250 kbit/s link and
neutral when the chip is absent.

**Historical corpus (18 Dec):** 250 kbit/s, FEC framing 30/15 bytes, throttle byte 5, steering byte 8; replay tally
unchanged at 12 reproduced, 2 partial.

## B9. Open issues (as of 0.3.0; current ones are in A3)

- **Unexplained:** in one simulated world, link frames captured after the receiver-alone step no longer passed the
  engine's validated check (2 of 167), on both chips. The cause is not found. The A7105 check was therefore built on a
  header comparison with a control capture rather than on that check.
- XN297 at 1 Mbit/s: hop order, timing and control bytes are not derived yet (address, lengths and payloads are).
- 2 Mbit/s and nRF24-native framing at 1 Mbit/s: energy only.
- CYRF6936: energy only; start-of-packet code detection not implemented.
- Findings use the engine's raw wording.
- Five earlier F35-engine tests need production-driver host binaries and were not run.
