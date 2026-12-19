# Real capture replay inventory

Baseline: 6d128e8 (0.3.0 candidate). The earlier inventory counted 21 files
(17 unique). Content-based detection finds two additional upstream excerpts:
`1057_body_pascallanger.txt` and `1120_3124470371_Pencilvestr.txt`.
There are now 19 upstream originals and four fixture copies, 1,808 decoded
packet records across the unique originals, zero malformed according to the parser.
The manifest records source URLs from the existing provenance ledger, and hashes
repository bytes (LF-index text may be checked out as CRLF on Windows).

The inventory covers 558 items: 23 decoded-payload files, 49 bench files with
post-sync demodulated bytes, 21 energy/event-only bench files, and 465 unclassified
items (including source code, archives, metadata, bridge records and simulation
logs). Unclassified items are inventoried but have no packet replay parser here.
The bench files contain 135,678 parseable @raw lines. All three acceptance corpus
manifests independently verify sealed decompressed transcript hashes: 36 sources,
138 acquisition segments. One is a stop-only transcript.

`PAYLOAD_REPLAY.json` freezes record and blind-analysis hashes before any label
comparison. It contains eight observed arrival scenarios and deterministic
simulated loss variants (every fourth arrival dropped, original remaining times
preserved). Timing is relative within the captured segment. Short or untimed
segments are excluded from scenarios. No control mapping is inferred from names
or free-text labels. The capture tool's scanning and acceptance filter may omit
packets. These scenarios cannot establish transmitter timing, actual hop order,
RF sync, whitening, FEC, hardware reception, or control assignments. The lab
post-sync bytes also lack pre-sync bits and rejected frames.

The existing manifest's split tags describe historical grouping. They do not
make this regression exercise an independent held-out evaluation: these files
and their labels have previously been examined in the project.

Run `python hopdiag-ng/host/tests/test_payload_replay.py` for fixture and lab
transcript verification, and `python hopdiag-ng/host/tests/test_import_real_dumps.py`
for label-independent import regression and post-freeze comparison.
