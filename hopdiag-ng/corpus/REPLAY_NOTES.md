# Real capture replay inventory

Baseline: 6d128e8 (0.3.0 candidate). The earlier inventory counted 21 files
(17 unique). Content-based detection finds two additional upstream excerpts:
`1057_body_pascallanger.txt` and `1120_3124470371_Pencilvestr.txt`.
The follow-up search of `C:\Users\yofac\F35-Investigation\repos` also recovered
one additional 60-line physical capture excerpt from
`RC-Protocol-Lab-hop-direction` commit a7dd31e, stored byte-exact in
`recovered_dec13/`. Its original SHA-256 matches the accompanying source manifest.
The full capture and the preservation archive parts referenced by that manifest
were absent from the inspected checkout. The two Sigrok excerpts are synthetic
SPI experiments, as documented in that repository.

The MultiProtocol fork's history at e2c109f contains six published October logs.
All six have exact SHA-256 matches in the already-preserved issue #1196 recovery
ZIP (members 20261002-025214, 030108, 034930, 035844, 152421, and
20261003-141518). No duplicate copies were added. The ZIP contains 35 original
uploads, all verified against its internal ledger. Of these, 32 parse, with
112,173 decoded packet records, one malformed record and 617 tool-reported CRC
failures. The remaining three are two notes/embedded-analysis files and one
unsupported scan/config log. One member duplicates an existing standalone dump;
other captures may overlap. These counts describe records present in files.

The Enhanced-mode parser now handles normal and Enhanced scanner RX lines,
including zero-length payloads and Bad CRC notices. A negative declared payload
length is malformed. An interval after a CRC failure, a file start, channel change,
or discontinuity is unknown. The parser does not reconstruct the firmware timer.
The 19 unique upstream originals now yield 31,351 parsed records and one malformed
record. The recovered Dec 13 excerpt contributes 56 parsed records and four CRC
failure notices. The manifest records source URLs from the existing provenance
ledger, and hashes repository bytes (LF-index text may be checked out as CRLF on
Windows).

The inventory covers 560 top-level items: 24 decoded-payload files, 49 bench files
with post-sync demodulated bytes, 21 energy/event-only bench files, and 466
unclassified items (including source code, metadata, bridge records and simulation
logs). The issue #1196 ZIP is inventoried separately at member level in the replay
fixture. The bench files contain 135,678 parseable @raw lines. All three acceptance
corpus manifests independently verify sealed decompressed transcript hashes: 36
sources, 138 acquisition segments. One is a stop-only transcript.

`PAYLOAD_REPLAY.json` freezes record and blind-analysis hashes before any label
comparison. It contains 149 observed arrival scenarios and deterministic simulated
loss variants for standalone files, plus 32 bounded archive-member scenarios and
loss variants (every fourth arrival dropped, remaining times preserved). Large
captures use bounded 64-event excerpts; full normalised records are covered by
hashes. Timing is relative within each captured segment. Short or untimed
segments are excluded. Control mapping is unverified. The capture tool's scanning
and acceptance filter may omit packets. These scenarios cannot establish
transmitter timing, actual hop order, RF sync, whitening, FEC, hardware reception,
or control assignments. The lab post-sync bytes also lack pre-sync bits and
rejected frames.

The existing manifest's split tags describe historical grouping. These files and
their labels have previously been examined in the project, so regression results
cannot establish independent held-out performance.

Run `python hopdiag-ng/host/tests/test_payload_replay.py` for fixture and lab
transcript verification, and `python hopdiag-ng/host/tests/test_import_real_dumps.py`
for label-independent import regression and post-freeze comparison.
