# First C1 hardware session, 19 Dec 2026 (IRX4 Plus, hdng-rx 0.3.1-candidate, receive-only)

`A047_xn297_preamble_ch28.lines`: capture A047 of session S01-20261220-013533 (byte-exact copy).
- Settings: nRF24 at 1 Mbit/s, sync `710f55` (XN297 chip preamble), channel 28, 32 bytes.
- Source: the SAYZON F35 stock transmitter alone (bind phase).
- Content: 42 receptions. All close the XN297 frame check (scrambled, enhanced, one 5-byte address) and carry ONE
  constant payload.
- At 0.4.0 the chip-family stage rejected them: its rule required >= 3 distinct payloads.
- Regression reference only. No value from it is used by the engine.

`P052-20261220-071813/`: contributor-recorder session with app 0.5.2-candidate on the F-35 bench (see its SOURCE.md);
first physical session in which the family-model prediction was confirmed on the air. Test: host/tests/test_c1_hw_p052.py.

`P51-R1-20261220-100101/`, `P51-R2-20261220-105630/`: the two SAYZON P-51 contributor sessions (app 0.5.2-candidate);
physical protocol-family validation case, not held out. Test: host/tests/test_c1_hw_p51.py. Defects and timestamp
evidence: docs/hardware/C1_P51_HANDOFF.md.
