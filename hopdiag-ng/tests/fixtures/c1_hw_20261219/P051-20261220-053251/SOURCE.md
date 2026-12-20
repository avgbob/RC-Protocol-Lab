# P051-20261220-053251: physical contributor-recorder session (app 0.5.1-candidate)

Source: contribution export `20261220-053251-contribution-sayzon-p-51-2026-12-20-0032-export-20261220-055729.zip`
(SHA-256 d0566440312b0f7313bfa2066bfe790067555f2ba012279c9929b8d45f3a797b), recorded 20 Dec 2026 00:32-00:57 local on
the bench: Q X7 / EdgeTX 2.11.4, iRangeX IRX4 Plus with hdng-rx 0.3.1 (d852e201...0790), SAYZON F-35 stock transmitter
and aircraft (aircraft field left at its default). Byte-exact copy of the session (all 341 manifest entries verify;
no user-folder name in any file, nothing redacted).

Regression reference only: no value from this session is used by the discovery code.
What it shows: the scan found the bind (ch 28, c7953cbba5) after 35 captures; bind seen at attempt 2 (aircraft first);
link identity 550800b1fd with three frame classes (9-byte control 518, 1-byte 2166, 0-byte 1801); the guided steps ran
on ch 57 (chosen on short-frame counts) and ch 28; channels 12, 27 and 42 were never captured in the link phases.
