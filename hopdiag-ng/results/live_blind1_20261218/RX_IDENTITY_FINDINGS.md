# Receiver-alone and receiver-identity captures (2026-12-18, 14:46-15:05 EST)

The sources are `tests/acceptance_corpus/20261218_rx_identity`: RX_ID_ISOLATION_150504, RX_BEACON_144641 and RX_BEACON_145955. The regression test is
`host/tests/test_rx_identity.py`. All decoding uses the configuration the engine validated: rate-1/2 FEC, CRC-16 with
effective init 0x130F.

## Each aircraft separately (ch 51, sync cfcfcfcf, 40-byte captures)

| Capture | Valid frames | Receiver frame | Receiver ID | Window period / silence (derived) |
|---|---|---|---|---|
| Aircraft A | 1331 of 1331 | `20CADE63E1E7D30000000000003EA0` | **63E1E7** | 109.7 ms / 38.8 ms |
| A after restart | 1341 of 1341 | same | 63E1E7 | 109.7 / 38.8 |
| Aircraft B | 1386 of 1386 | `20CADE7825ABF00000000000007C25` | **7825AB** | 109.6 / 38.8 |
| B after restart | 1417 of 1417 | same | 7825AB | 109.6 / 38.8 |
| Both aircraft | 2299 of 2299 | both frames | 63E1E7 and 7825AB | see below |

## Both aircraft on ch 51 at once

The engine separates them as two independent devices:

- **Same frame interval:** both repeat every 6.37 ms.
- **No phase locking:** R = 0.06 and 0.05.
- **Two devices:** separate clocks.

The window structure of one emitter changes while the other occupies the single receiver. With both aircraft present,
B's windows appear every 54.8 ms. This is an instrument contention artifact; each aircraft alone shows 109.6–109.7 ms.

## Receiver-alone channel sweeps

| Sweep | Receivers present | Strongest channel | Copies (relative level) | Nothing received |
|---|---|---|---|---|
| 14:59 | A and B | ch 51 for both | B also on ch 50 (−33 dB, gated at 102.4 ms) | ch 48, 49, 52, 53 |
| 14:46 | A only | ch 51 (−29 dBm) | ch 48 (−27 dB), ch 50 and 52 (−32 dB) | — |

The 14:46 sweep also caught transmitter bind frames on ch 50 (−34 dBm), with copies on ch 49 and 51 (−31 dB) and ch 53
(−27 dB). Those bind frames were `205F43446B33364C5063E1E7E57296`:

- TX bind ID **43446B**;
- channel bytes **51, 54, 76, 80**, one lower than in the other sessions;
- aircraft A's ID **63E1E7** in bytes 9..11, so this is the paired bind with A.

## Consequences

*Corrected 2026-12-18 16:12. The operator states that the live blind run (15:29) used a **third** aircraft and
transmitter, not A or B. An earlier version of this section claimed two things that the data does not support; both
are retracted below.*

- **Receiver IDs:** aircraft A is 63E1E7 and aircraft B is 7825AB. Each is fixed across a restart (MEASURED).
- **Transmitter bind IDs observed:** 22E456 (15:58), 43446B (14:46, paired with A) and 1AFD28 (live run, third
  transmitter). **Retracted:** the claim that a transmitter's bind ID changes between power-ups. The captures do not
  record which physical transmitter produced 22E456 and 43446B. Whether one transmitter keeps its ID across restarts is
  **UNTESTED**; testing it needs the same transmitter captured across power cycles.
- **Advertised channel bytes** were 52, 55, 77, 81 at 15:58 and in the live run, and 51, 54, 76, 80 at 14:46 (MEASURED).
  Whether this depends on the transmitter or on the session is untested.
- **Bytewise-sum ID relation (TX bind ID + RX ID = operational ID):** **Retracted:** the "contradicted"
  classification. The live run's receiver ID was never captured, so that run neither supports nor contradicts the
  relation. It held on one pairing (22E456 + 63E1E7 = 85C53D) and remains **UNTESTED** beyond it.
- **What would test it:** one pairing where the TX bind ID, the RX ID and the operational ID are all observed. For the
  third aircraft, that means a receiver-alone capture on ch 51, or the bind capture N1 (the paired-bind frame carries the
  RX ID), plus the live run's own link frames (operational ID 17B179).

## Third aircraft alone (RX3_SOLO, 2026-12-18 16:15 EST)

The source is `sources/RX3_SOLO.log.gz`, SHA-256 `f7dfb3f3…5dd8e9d7`. It holds the live blind run's aircraft alone, with
the transmitter off, on ch 51 with sync cfcfcfcf and 40-byte captures.

- **Frames:** 322 of 323 captures are valid. All are one frame, `20CADEFDB451AA0000000000009826`; 321 decoded with 0 path
  errors.
- **Receiver ID: FDB451.** Byte 6 is AA here, against D3 for aircraft A and F0 for aircraft B.
- **Timing:** a frame every 6.39 ms. Windows repeat at about 110.3 ms with about 39.0 ms of silence. The window period
  has R 0.83 from only 35 windows in 3.5 s, so it is less precise than the A/B values.

**Identity relation, second pairing.** This run's TX bind ID 1AFD28 plus RX ID FDB451 gives 17B179 bytewise, which is
exactly the operational ID observed in the live run. The audit had stated that FDB451 was the required receiver ID
before this capture existed. A chance match of a pre-stated 24-bit value has probability 2^-24 ≈ 6·10⁻⁸.

The relation is now **DERIVED on two independent pairings**:

| TX bind ID | RX ID | Operational ID |
|---|---|---|
| 22E456 | 63E1E7 | 85C53D |
| 1AFD28 | FDB451 | 17B179 |

It remains a derivation from observations, not a specification. The profile keeps using configured values.

**Note on the RX3_SOLO capture (operator, 16:18): the aircraft was switched on after the capture started.**

- The first valid frame arrives 11.5 s after the capture started. That bounds the power-on time; without a marker it
  cannot be placed more precisely.
- The level rose from about −63 to −28 dBm over roughly 2 s, consistent with the aircraft being moved after it was
  switched on. It is not a measure of transmit power.
- The frame interval is the same from the first frame (6.39 ms).
- Window structure:

  | Seconds after the first frame | Window period | Silence |
  |---|---|---|
  | 0–1.2 | irregular (best fit 55 ms) | 39 ms |
  | 1.2–3.6 | 111.2–111.8 ms | 39–45 ms |

  The 110.3 ms whole-capture figure mixes this start-up second with steady state. A steady-state value needs a longer
  capture started well after power-on.
- **Unaffected:** the receiver ID FDB451, the frame content and the identity pairing.
