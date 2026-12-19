# Real capture replay inventory

Baseline: 6d128e8 (0.3.0 candidate). The earlier inventory counted 21 files
(17 unique). Content-based detection finds two additional upstream excerpts:
`1057_body_pascallanger.txt` and `1120_3124470371_Pencilvestr.txt`.
The follow-up search of `C:\Users\<user>\F35-Investigation\repos` also recovered
one additional 60-line physical capture excerpt from
`RC-Protocol-Lab-hop-direction` commit a7dd31e, stored byte-exact in
`recovered_dec13/`. Its original SHA-256 matches the accompanying source manifest.
The full capture and the preservation archive parts referenced by that manifest
were absent from the inspected checkout. The two Sigrok excerpts are synthetic
SPI experiments, as documented in that repository.

## Recovery archive reconciliation

The MultiProtocol fork's history at e2c109f contains six published October logs.
All six have exact SHA-256 matches in the issue #1196 recovery ZIP. The original
ZIP was opened read-only in place. All 38 member
bytes were hashed. The 35 original uploads match both `SHA256SUMS.txt` and
`capture_inventory.csv`. The three supporting metadata members have independently
recorded hashes. The manifest identifies members as `archive-path::member-path`
and records the parent archive hash, attachment URL, member hash and source
classification. Protocol names inherited from the archive filename are unverified.

One member is an exact duplicate of the previously parsed standalone corpus:
`original_uploads/Pasted text(20261002-023406).txt`, SHA-256
`ad513d4f3d6cfb2c1a52537a004b840e68ae23d70731f249b08fbfd899f3c2a8`,
matching the exact Git blob of `1231_36495742_TX1_080092_XN297Dump_AUTO_2026-10-02.1.txt` (273 records). The Windows working copy has a CRLF conversion.
It is recorded as an alias of the existing replay fixture. All 37 other member
hashes are new relative to the standalone parsed payload corpus.

31 new parseable uploads contribute 111,900 decoded records and one malformed
record. The complete list follows. Each shorthand date below identifies
`original_uploads/Pasted text(<date>).txt`; full member names and SHA-256 values
are recorded in `REAL_CAPTURE_MANIFEST.json`.

| Member date | Parsed records | Malformed |
| --- | ---: | ---: |
| 20261002-024638 | 1010 | 0 |
| 20261002-025214 | 1012 | 0 |
| 20261002-025351 | 1042 | 0 |
| 20261002-025723 | 474 | 0 |
| 20261002-030108 | 951 | 0 |
| 20261002-031200 | 1022 | 0 |
| 20261002-031635 | 6337 | 0 |
| 20261002-031720 | 9283 | 0 |
| 20261002-032019 | 3810 | 0 |
| 20261002-032319 | 4298 | 0 |
| 20261002-032529 | 2075 | 0 |
| 20261002-032825 | 5143 | 0 |
| 20261002-032949 | 2685 | 0 |
| 20261002-033809 | 997 | 0 |
| 20261002-034930 | 971 | 0 |
| 20261002-035508 | 1900 | 0 |
| 20261002-035844 | 1011 | 0 |
| 20261002-040544 | 995 | 0 |
| 20261002-040813 | 8866 | 0 |
| 20261002-144955 | 2962 | 0 |
| 20261002-145444 | 3352 | 0 |
| 20261002-150133 | 3799 | 0 |
| 20261002-150643 | 5348 | 1 |
| 20261002-151336 | 5464 | 0 |
| 20261002-152421 | 8681 | 0 |
| 20261002-153710 | 7098 | 0 |
| 20261002-154150 | 3786 | 0 |
| 20261003-135525 | 5224 | 0 |
| 20261003-141227 | 3463 | 0 |
| 20261003-141518 | 4042 | 0 |
| 20261003-143145 | 4799 | 0 |

The six remaining new member hashes are non-payload evidence:

- `original_uploads/Pasted markdown(20261003-142209).md` (analysis/embedded notes)
- `original_uploads/Pasted text(20261002-023650).txt` (analysis/embedded notes)
- `original_uploads/Pasted text(20261003-140813).txt` (ledger says scan/config. The inspected content is discussion text and the packet parser does not recognize it)
- `README_CAPTURE_INDEX.md`, `SHA256SUMS.txt`, `capture_inventory.csv` (metadata)

All parseable archive members collectively contain 112,173 decoded records, one
malformed record and 617 tool-reported CRC failure notices. These counts include
the exact duplicate. Captures may overlap even when their file hashes differ.

## Parser coverage and inventory

The Enhanced-mode parser now handles normal and Enhanced scanner RX lines,
including zero-length payloads and Bad CRC notices. A negative declared payload
length is malformed. An interval after a CRC failure, a file start, channel change,
or discontinuity is unknown. The parser does not reconstruct the firmware timer.
The 19 unique upstream originals now yield 31,351 parsed records and one malformed
record. The recovered Dec 13 excerpt contributes 56 parsed records and four CRC
failure notices. The manifest records source URLs from the existing provenance
ledger, and hashes repository bytes (LF-index text may be checked out as CRLF on
Windows).

The consolidated manifest contains 598 entries (560 top-level items and 38 ZIP
members). It includes 56 decoded-payload entries representing 51 unique hashes,
49 bench files with post-sync demodulated bytes, 21 energy/event-only bench files,
one instrument-control-only transcript and 471 unclassified entries. The 70
bench files contain 135,678 parseable @raw lines. All three acceptance corpus
manifests independently verify sealed decompressed transcript hashes: 36 sources,
138 acquisition segments.

| Metric | Before reconciliation | After reconciliation |
| --- | ---: | ---: |
| Manifest entries | 560 | 598 |
| Manifest payload entries | 24 | 56 |
| Unique payload fixture hashes in primary fixture map | 20 | 51 |
| Parsed records in primary fixture map | 31,407 | 143,307 |
| Malformed packet lines in primary fixture map | 1 | 2 |
| Arrival scenarios in primary fixture map | 149 | 180 |
| Loss variants in primary fixture map | 149 | 180 |

Previously, the archive had 32 scenarios in a separate fixture section, including
one duplicate. The unified fixture map retains the 31 new scenarios, references
the existing duplicate fixture and accounts for all sources by SHA-256.

## RX_BEACON_FINAL_STOP.log.gz

The original compressed transcript is 230 bytes, SHA-256
`1dd3128b3bbfb796654339bbe118b50bc1bab97c747b3f26ff61aea723465226`.
Its four decompressed lines occupy 332 bytes, SHA-256
`73b92fa53887278a1006f0b0584245541311e390c19f602f0b9879a41439dff9`,
matching the sealed acceptance manifest. The two session markers enclose a single
`stop` command at 2026-12-18T19:00:31.931575Z and acknowledgement
`@ok stop tx=0 rx=0 err=0` at 19:00:32.038592Z. There are zero acquisition segments,
packet records, RSSI or burst records. The manifest explicitly classifies it as
instrument-control-only and the replay parser returns no segments. The counters
are instrument-reported stop status and cannot establish whether any RF traffic
was present before or during that interval. No capture or simulator fixture is
created from this transcript.

## Replay evidence limits

`PAYLOAD_REPLAY.json` freezes record and blind-analysis hashes before any label
comparison. It contains 180 observed arrival scenarios and deterministic simulated
loss variants (every fourth arrival dropped, remaining times preserved). Large
standalone captures and new archive members use bounded 64-event excerpts. Hashes
cover full normalised records. Timing is relative within each captured
segment. Short or untimed segments are excluded. Control mapping is unverified.
The capture tool's scanning and acceptance filter may omit packets. Decoded-only
scenarios cannot establish transmitter timing, actual hop order, RF sync,
whitening, FEC, hardware reception or control assignments. The lab post-sync bytes
also lack pre-sync bits and rejected frames.

The existing manifest's split tags describe historical grouping. These files and
their labels have previously been examined in the project, so regression results
cannot establish independent held-out performance.

Run `python hopdiag-ng/host/tests/test_payload_replay.py` for fixture and lab
transcript verification, and `python hopdiag-ng/host/tests/test_import_real_dumps.py`
for label-independent import regression and post-freeze comparison.
