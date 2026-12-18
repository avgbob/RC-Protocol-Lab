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

- **Receiver IDs:** aircraft A is 63E1E7 and aircraft B is 7825AB. Each is fixed across a restart.
- **Transmitter bind ID changes between power-ups:** 22E456 (15:58), 43446B (14:46), 1AFD28 (live run, 15:29). The
  advertised channel bytes changed too.
- **Bytewise-sum ID relation:** it held for one pairing (22E456 + 63E1E7 = 85C53D). It fails for the live run with
  either aircraft: with A the sum is 7DDE0F, with B 9222D3, but the operational ID was 17B179. XOR and difference do not
  match either. Unless the live run used a third receiver, the relation is **contradicted**. The live run did not
  capture which aircraft it used.
- **Still open:** the live run's aircraft and its bind handshake. Capture N1 in `LIVE_BLIND1_FOLLOWUP_CAPTURES.txt`
  (bind armed before powering the receiver) records the paired-bind frame, which carries the receiver ID. With it, the
  ID relation can be tested on a new pairing with a known receiver.
