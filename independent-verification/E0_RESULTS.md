# E-0: the six original V13 P-51 runs (P51-Diagnostic-Export-20261221_093358.zip)

**Evidence:** `evidence/p51_diagnostic_export_20261221/`, SHA-256 866a73e7…88d5, byte-exact.

**Tools:**
- `tools/iv_e0.py`, output `results/iv_e0_p51_export.json`. It reads usb.raw only and verifies every line checksum.
- The operational-reply analysis is inline below.

| Run (UTC 20 Dec) | Logged variant / identity | Observation (contributor) | Record sequence | A1 intervals | Wrap signature |
|---|---|---|---|---|---|
| 19:54 | stock-handshake / 41000F | – | two binds: A0 with alternating A0_TX_TIMEOUT, ACK, A0_CONTINUE + 2 A0_POST_ACK, 14 A1, FLIGHT_START; repeated | 26, all 15,910 µs | **0** |
| 20:11 | confirm-listen / – | "no reactions, F22 selected" | empty usb.raw (0 bytes) | – | – (missing evidence) |
| 20:22 | stock-handshake / 41000F | "nothing happened, LED slow flash" | ACK at A0 #5, 2 post-ACK A0, 14 A1, FLIGHT_START | 13 × 15,910 | **0** |
| 20:29 | confirm-listen / 41000F | – | ACK at A0 #1, A1 #1 then A1_REPLY 255, A1 #2–14 each A1_TX_TIMEOUT | 12 × 15,910 + one 15,609 (listen offset) | **0** |
| 22:25 | **stock-handshake** label / 080014 | "bound, motor and surfaces work … STOCK_ID" | A0, timeout, ACK at A0 #3, **no** post-ACK A0, 14 A1, FLIGHT_START, 2,002 OP_REPLY | 13 × 15,910 | **0** |
| 22:31 | stock-handshake label / 41000F | "P51_V13_GENERATED, no bind" | ACK at A0 #7, **no** post-ACK A0, 14 A1, FLIGHT_START | 13 × 15,910 | **0** |

## Findings

1. **H-T (timer loss causes bind failure) is rejected for these runs.**
   - No 32.768 ms extra interval occurs in any A1 burst (91 intervals) or A0 sequence.
   - In the 22:25 flight session, all 2,001 OP_REPLY intervals lie on the 3,969–3,971 µs slot grid. **None** carries the wrap residual (32,768 mod 3,970 = 1,008 µs).
   - The failing and the successful runs share the same scheduler behaviour.
2. **The A0 alternation (H-W) is present in failing and successful runs alike:** A0_TX_TIMEOUT on alternate A0s in 19:54, 20:22, 22:25 and 22:31. It does not discriminate.
3. **The firmware label contradicts the behaviour in two runs.**
   - 22:25 and 22:31 are labelled stock-handshake (`ea2547ea`), but log no A0_POST_ACK/A0_CONTINUE. That matches STOCK_ID and GENERATED behaviour, as the contributor's notes say.
   - The logged variant and firmware hash are host-side labels, not measured from the module. Treat the contributor's filename and the event sequence as the stronger evidence.
   - This agrees with `DIAGNOSTIC_RESULTS.md` (takeover branch).
4. **CONFIRM_LISTEN 20:29:** the A1 #2–14 TX timeouts follow the listen-induced power-down (the R2 A0 mechanism, already explained). A1_REPLY 255 is a malformed response, not 50/51.
5. **Same ACK behaviour for 41000F and 080014.** The A1 count (14) and timing are identical between success and failure. The only differences:
   - the identity (and so the row and address);
   - in 19:54 and 20:22, the extra stock-handshake A0s.

   This supports H-S/H-R over H-I/H-D. RX01 (E-1) remains the separating test.
6. **The successful run's first operational reply came 525 ms after FLIGHT_START.** That is a quantitative anchor for the transition-capture design (E-2).
7. **Capture integrity:** 22:25 has one truncated record at the end (`P,2024,15533200`, no checksum; `trailing_fragment.bin` 15 bytes). Every other record is valid.
