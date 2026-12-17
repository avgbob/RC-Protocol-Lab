# Execution-integrity audit: experiments B (runs 1-3) and C1, HOPDIAG3.4.1

**Raw log:** `hopdiag341\host_r2\lab\bench-1217-v341\raw_20261217_160400.log`, snapshot SHA-256
50ad9c4f4bace6771b2efb76b7f3e3e1a95700f89ec021b2031619b6eaa5fd58.

**Sources checked:** firmware commit 13a04269; old identity firmware f192b162 (branch `proposal/capture-analysis`);
request files r33_B_080292_r2, r33_B_080292_r2rev, r33c_B_080292_run3 and r34_C1_080192_r2.

**Result: PASS.** No execution fault was found that could explain the outcomes. Outcome classifications are unchanged.

| # | Check | Directly verified (log / source) | Inferred |
|---|---|---|---|
| 1 | Intended 3-byte identity throughout | Every F record from the bind request on shows ident 13 with the intended bytes (08 02 92 in B, 08 01 92 in C1). Every W tour has identity index 13. B records carry the same id0/id1/id2 on every req/ack. (B run 1: one F for preset 92 at 21:18:15.402 *before* its bind request, when ROW was acknowledged with CUST inactive.) | - |
| 2 | Bind payload, flight address, CRC unchanged across row switches | CRC constant in every F record of a run: 3E for 08 02 92, 01 for 08 01 92. No B record and no BIND state after the last ACK of any run. Source: ROW only re-sorts the core's channel list; the address is written only in F35_hd_set_identity (bind) and F35_start_flight. | The bind payload itself is not logged; it is built from the same rx_tx_addr bytes (code). |
| 3 | Transmitted frequencies = requested row | Every W tour in every block has exactly the requested row's channels: row 4 24/55/39/71, row 1 15/45/30/61, row 0 12/42/27/57. | - |
| 4 | No hidden rebind, identity reset or state restoration during row switching | 0 B records, 0 BIND-state entries and no identity-index change between the last ACK and the end of each run. Each row switch is ROW ack → F record → START. | - |
| 5 | Replies validated against the flight address | A reply is counted (e/s) only when F35_hd_read's XN297 CRC-16 matches. That CRC is computed over the flight RX address plus the payload, so a packet with another address fails it and is coded x. Silent-row blocks had 0 e/s and 0 x. Responding blocks had x in only 0-10 of ~4000 windows. | The radio's address check is the emulation CRC over the address (the hardware matches only the fixed preamble). The chance that a packet with another address passes the CRC is ~2^-16 per packet. |
| 6 | Traversal, sequence, PID, timing controlled across rows | Order TABLE (2) in every tour on both rows. Max per-tour SEND deviation 1-5 us. No O records in any run. LIVE tours had 0 sequence breaks and a constant control-PID pattern. | Silent blocks ran in acquisition/pause states, because acquisition needs replies to reach LIVE. The transmitted schedule and neutral payload are the same in these states (code). |
| 7 | Stale-ACK handling | In every run an ACK arrived before YES: B run 1 after 215 cycles (3.6 s), B run 2 after 9, B run 3 after 85, C1 after 1. The procedure stopped and rebound with the same identity index and bytes (B records identical); the second ACK came after 7/49/37/11 cycles. No identity or row change came from it. | The "stale" label is set by any ACK before YES, so it cannot say whether that ACK came before or after the power cycle. C1's 1-cycle ACK (21:28:43.171) suggests the aircraft was already listening for a bind when the request started, after run 3's link ended. Run 1's no-response outcome is not explained by any recorded execution difference: same identity, rows, channels and timing as run 3. |
| 8 | Original failed 08 01 92 (Dec 9, f192b162, receiver slot 03) | Source: identity 08 01 92, flight address 55 08 01 92 01 (the same CRC 01 as today's F records). The bind packet is byte-identical in construction (A0 09 0B 81 00 / A1 00…, then id0 id1 id2; diff shows whitespace and variable name only). Row from SGF22_set_hops(08, 92) = ((0x0892) − 0) % 5 = 4. Flight hopping in table order 24, 55, 39, 71. **Today, that exact configuration (same address and bind payload, row 4, table order) gave an ACKed bind and 0 telemetry in 4/4 blocks. The same binding switched to row 0 gave 318-540 replies per block.** | That the Dec 9 failure *had* this cause: that run has no RF trace, only an operator-reported "bind FAIL" and untested controls. The row is a sufficient explanation, reproduced on the same receiver. Address, CRC, middle-byte rejection and bind-payload explanations are ruled out by today's row-0 success with identical bytes. |

## Clarification for C2 (written before C2 data)

- For 08 01 92 and 08 01 91 the module's derived row and H2 use (id0+id2) % 5. The traversal selector tested so far
  is the three-byte one.
- For 08 01 91, the three-byte selector (08+01+91) & 3 = 154 & 3 = 2 predicts **ascending**. A two-byte selector
  (id0+id2) & 3 = 153 & 3 = 1 would predict **descending**.
- The C2 selector check on the responding row therefore also discriminates three-byte from two-byte traversal
  selection.
- The C2 row test and its classification rules are unchanged.
