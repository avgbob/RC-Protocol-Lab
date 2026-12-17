# HOPDIAG3.4.1 bench campaign: results (2026-12-17, 16:04-16:42)

**Raw log:** `hopdiag341\host_r2\lab\bench-1217-v341\raw_20261217_160400.log`, SHA-256
4d7d66b08a6072397dcba1932fac997dc44f240eebbcb1e0abc0a590341a3cea. A compressed copy is here. Per-request results are
in `hdbridge\results\`, and every run's JSON is kept here.

**Conditions:** one aircraft, motors physically disconnected, radio fixed, throttle at minimum. The evidence concerns
receiver acceptance only: no factory transmitter was observed for these identities.

## Hardware verification of 3.4.1

| Test | Result |
|---|---|
| A smoke | PASS. Version reported, ROW refusals work, F/J fields present. After the one fallback rebind of 08 00 92: 947 replies in 20 s on row 4, SEND deviation <= 4 us. |
| E1 wake | **PASS: frozen-gap TX timeout fixed on hardware.** 3/3 40 ms gaps: first resumed packet TX-complete at 520 us, gap 40000 +-1 us, resume deviation <= 2 us, sequence frozen, 6/6 trials valid (3.4: 9/12 invalid). |

## E2 receiver timing (declared; 08 00 92, cycle 24-39-55-71)

- All 27 trials were valid, and every one resumed at slot 0.
- **E2a duration dependence:** Kendall tau 0.57, one-sided p 0.00025, Holm 0.0005. **Supported.**
- **E2b frozen vs advancing at matched durations:** T 0.33 steps, p 1, Holm 1. **No detectable difference** (not
  equivalence).
- Steps: 24-32 ms gave 1; 48 ms gave 1-2; 64-80 ms gave 2; 95 ms gave 2-3.
- The receiver advances on its own clock, roughly one step per 40-50 ms of silence. The transmitter's sequence and PID
  state make no difference that we can detect.

## Identity arithmetic (preregistered row tests, A-B-A-B in one bound state, telemetry before and after the throttle step)

| Identity | Row: module rule (id0+id2)%5 | Row: three-byte sum | Outcome | Classification |
|---|---|---|---|---|
| 08 02 92 | 4 | 1 | run 1 (4,1,4,1): NEITHER (operator timing reported). Run 2 (1,4,1,4): ONLY row 1. Run 3 (4,1,4,1, declared 16:26): ONLY row 1 | **row 1**; start-row independence shown by run 3 |
| 08 01 92 | 4 | 0 | ONLY row 0 | **row 0** |
| 08 01 91 | 3 | 4 | ONLY row 4 | **row 4** (same row as 08 00 92 and 09 00 91, all sum 154) |
| 88 00 92 | 1 (8-bit wrap; the full-width sum 282 would give 2) | 1 | ONLY row 1 | **8-bit wrapped (or equivalent mod-5 carry-corrected) arithmetic**; full-width rejected |

- In every responding block, telemetry was present **before** the throttle step (297-330 replies in 6 s).
- Every silent row had 0 valid and 0 corrupt packets in every block.
- Every bind was acknowledged. The responding rows were confirmed by switching away and back within one bound state.

**Execution audit (B, C1; D checked the same way): PASS.**
- Intended identity bytes and CRC were constant throughout every run.
- Transmitted channels matched the requested row.
- There was no rebind after the last ACK.
- Replies are CRC-validated over the flight address.
- Order, timing and sequence were controlled.

See `AUDIT_B_C1_execution_integrity_20261217.md`.

**The Dec 9 08 01 92 failure.** Today, that firmware's exact configuration (same address 55 08 01 92 01, the same bind
packet, row 4, table order) gave an ACKed bind and no telemetry. Row 0 on the same binding worked. The wrong hop row is
a sufficient explanation, reproduced on the same receiver. That it was the actual cause on Dec 9 is inferred: that run
has no RF trace.

**C2 traversal-selector check** (08 01 91, row 4, TABLE, 3 rounds, declared): **INCONCLUSIVE.**
- 10 usable cuts. Ascending was best of six, but the selection-corrected p is 0.81. Ascending vs descending 1:0 rounds
  with 2 ties, p 1.
- The three-byte selector rests on its earlier support (09 00 91 and 08 05 92, declared, p <= 0.008).

## Candidate implementation (receiver recovery / acceptance, qualified)

```cpp
// Supported for the receiver tested (one aircraft): 6 identities on rows, 10+ identities on recovery order.
uint8_t sum = (uint8_t)(id0 + id1 + id2);          // 8-bit wrap: shown for id0+id2 overflow (88 00 92), id1 = 0
uint8_t row = sum % 5;                              // id1 participation: 08 01 92, 08 02 92, 08 01 91 (3/3)
uint8_t sel = sum & 3;                              // three-byte selector: 09 00 91, 08 05 92 (declared); 08 01 91 inconclusive
static const uint8_t order[4][4] = { {0,2,1,3}, {0,3,2,1}, {0,1,2,3}, {0,3,1,2} };   // ranks of the row's sorted channels
```

**Limits:**
- Overflow with a nonzero id1 has not been tested. Neither has wrap of the full three-byte sum where it differs from
  wrapping id0+id2.
- One receiver only.
- The receiver's order matches the factory traversal only on the two captured identities (08 00 92, 08 00 B1).
- Control acceptance per channel is not measured.
- No claim is made about flight performance or about the factory purpose of id1.
