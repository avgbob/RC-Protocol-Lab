# P052-20261220-071813: physical contributor-recorder session (app 0.5.2-candidate)

Source: contribution export `20261220-071813-contribution-sayzon-p-51-2026-12-20-0218-export-20261220-073131.zip`
(SHA-256 7d12f1f6acb84cec591ae9170ac94df371f128a16b0e85a59ff84e5008c3d01d), recorded 20 Dec 2026 02:18-02:31 local on
the bench: Q X7, iRangeX IRX4 Plus with hdng-rx 0.3.1, SAYZON F-35 stock transmitter and aircraft (the aircraft field
was left at its default "SAYZON P-51"; the transmitter identity c7953cbba5 is the F-35 transmitter's, as in P051 and
A047). Byte-exact copy of the session (all export-manifest entries verify; no user-folder name in any file, nothing
redacted).

Regression reference only: no value from this session is used by the discovery code.
What it shows: the scan found the transmitter alone on ch 28 (c7953cbba5); bind seen; link identity 550800b1fd; the
sgf22-v13-identity family prediction from the measured address (channels 12, 42, 27, 57) CONFIRMED on the air
({12: 51, 42: 8, 27: 23, 57: 0} control frames in 1 s each); guided steps on ch 12 (9-byte class, about 400 frames per
step); short 0/1-byte frames on ch 27 (16 per second) and far fewer on ch 12 (about 1 per second). Held positions: aileron byte 4, elevator byte 3, rudder byte 2 (all
MEASURED, both endpoints), throttle byte 1 (full = ff); byte 1 also moved during the rudder steps (left stick shared
with the throttle on a mode-2 transmitter is one possibility, not established).
