# P050-20261220-042747: physical contributor-recorder session (app 0.5.0-candidate)

Source: contribution export `20261220-042747-contribution-sayzon-p-51-2026-12-19-2327-export-20261220-044131.zip`
(SHA-256 a4004e4929fb314d10cb943a5cfc6ece4d1c1474de47167f85e06fe81f8ac164), recorded 19 Dec 2026 23:27-23:41 local on
the bench: Q X7 / EdgeTX 2.11.4, iRangeX IRX4 Plus with hdng-rx 0.3.1 (d852e201...0790), SAYZON F-35 stock transmitter
and aircraft (the page's aircraft field was left at its default "SAYZON P-51").

Kept as exported: session.json, operator.jsonl, transcript.log, contributor.json, analysis/, captures/ (86 acquisitions,
hashes in captures/index.jsonl and SHA256SUMS.txt), EXPORT.json, collection.json.
Changed: progress.jsonl, the local Windows user-folder name replaced by USER (privacy). Original SHA-256 473e132168ac5ffa00523cb44f4710d09f99afe5a46b4e1c95266025b05e7670,
now 6276a04823448c5d0eac61f0571da54b2147bcc5ef5b48d00e25c5768833e80f; it is not part of the capture evidence.

Regression reference only: no value from this session is used by the discovery code.
What it shows: transmitter-alone XN297 discovery tried only the energy-ranked channels 79/34/8/37 (the bind channel was
busy in the baseline too: ambient 2.4 GHz traffic removed it from the on-minus-off ranking); the evidence-only steps
ran on ch 39; nine CRC-valid frames of the operational identity 550800b1fd are in A073 (3), A074 (3), A075 (2), A084 (1).
