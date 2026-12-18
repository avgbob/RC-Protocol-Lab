# Adversarial Audit of Claude's Engineering Handoff (`e442fa7`)

- **Audited Commit:** `e442fa7dacd02446063ee68e8c602d460652f30d` on `research/hopdiag-ng-auto-discover`
- **Audited Path:** `hopdiag-ng/handoff/two_motor_toy_aircraft_20261218/`
- **Reference Baseline:** `research/hopdiag-protocol-fingerprint-db` at `ff96ed7f22a054e85844ae5efa4e57f60cfa0324`

## 1. Summary Scorecard

| Category | Count | Details |
|---|---|---|
| **Confirmed Agreements** | 11 | PHY (250 kbps), sync `AA E6 E7 E7 E7 E7`, `cfcfcfcf` 1-bit alias, TI DN504 FEC + 4x4 interleaver + bit-reversed PN9, outer CCITT, inner MODBUS, RX `pt[6]` additive check, 3 TX / 3 RX IDs, `OP_ID` bytewise mod-256 on 2 pairings, `[+0,+3,+25,+29]` hop offsets, blind `RX3` pass. |
| **Valuable New Catch by Claude** | 1 | Operational tail `pt[9:12]` is **not invariant**: `00 20 A0` (299 frames, 36 distinct) and `00 1F 60` (98 frames, 1 distinct) in `AUTO_SCAN_01` #46-#47. |
| **Mathematical / Code Bugs Found in `e442fa7`** | 2 | (1) Active-window + silent-gap double-counting of `T0` in `emitters.py:window_structure` (`116.0 ms` vs `109.7 ms`); (2) Conflation of start-to-start interarrival gap (`38.8 ms`) with actual radio receive window (`~36.6-37.3 ms`). |
| **Under-Claimed / Unreconciled Items in `e442fa7`** | 5 | (1) Duplicate spacing (`+1,312/+1,316 us`) marked `INFERRED` despite 100% 40-byte tail confirmation; (2) `~97 ms` vs `102.4 ms` left `UNRESOLVED` despite `timing.json` proving `102.40 ms`; (3) `CH63` called "unexplained" despite proven 100 TU Wi-Fi un-squelched leakage; (4) `TX2` `ch0=51` vs RX bind `CH51` collision omitted; (5) `RX3` `+0.4%` oscillator offset across all 3 timing metrics attributed solely to startup confounding. |

---

## 2. Exact Diagnosis of the Active-Window / Silent-Gap Bug

In `e442fa7:hopdiag-ng/host/passive/emitters.py` (`window_structure`):
```python
act  = [b - a + T0 for a, b, _ in w]
gaps = [w[i + 1][0] - w[i][1] for i in range(len(w) - 1) if w[i + 1][0] > w[i][1]]
```
Because `w[i] = (a, b, k)` holds the start timestamp `a` of the first frame and start timestamp `b` of the last frame in window `i`:
- `b - a` is the span across `k - 1` inter-beacon intervals (`11 * 6.388 ms = 70.27 ms` for 12 frames).
- `gaps[i] = w[i+1][0] - b` is the **interarrival gap** from the start of the last beacon `b` to the start of the next burst `w[i+1][0]`. It **already includes** the full `T0` slot following `b`.
- Therefore `(b - a) + gaps[i] = w[i+1][0] - a = period`. Adding `+ T0` to `act` double-counts `T0` in EVERY steady-state CH51 segment of `timing.json`:

| Segment in Claude's `timing.json` | Measured `period_us` | Claude `act_us` | Claude `sil_us` | `act + sil` | Error `(act+sil) - period` | `T0_us` |
|---|---|---|---|---|---|---|
| `RX_BEACON_04_CH51#0` | 109,663.8 | 77,259.5 | 38,765.0 | 116,024.5 | **+6,360.7** | 6,367.0 |
| `RX_BEACON_144641_04_CH51#0` | 109,698.4 | 77,299.5 | 38,776.0 | 116,075.5 | **+6,377.1** | 6,370.0 |
| `RX_BEACON_145955_04_CH51#0` | 109,733.1 | 77,334.0 | 38,788.5 | 116,122.5 | **+6,389.4** | 6,373.0 |
| `RX_ID_ISOLATION_02_A#0` | 109,705.8 | 77,264.0 | 38,815.0 | 116,079.0 | **+6,373.2** | 6,374.0 |
| `RX_ID_ISOLATION_03_B#0` | 109,588.7 | 77,189.0 | 38,779.0 | 115,968.0 | **+6,379.3** | 6,366.0 |
| `RX_ID_ISOLATION_05_A_RESTART#0` | 109,744.8 | 77,295.5 | 38,802.0 | 116,097.5 | **+6,352.7** | 6,377.0 |
| `RX_ID_ISOLATION_06_B_RESTART#0` | 109,632.5 | 77,208.5 | 38,767.0 | 115,975.5 | **+6,343.0** | 6,367.0 |
| `RX3_SOLO#0` | 110,253.8 | 77,425.5 | 39,005.0 | 116,430.5 | **+6,176.7** | 6,389.5 |

Every single row has `(act + sil) - period ~ +1 * T0`. Correcting `act_true = b - a` restores exact closure (`70.89 + 38.77 = 109.66 ms`), and subtracting `t_air = 1.152 ms` plus TX<->RX PLL/PA turnaround (`~0.3-1.0 ms`) gives the true radio receive window `~36.6-37.3 ms`.

---

## 3. Reconciliation of `~97 ms` vs `102.4 ms` Off-Channel Gating

Claude's `HANDOFF.md` Section 6 states that off-channel CH50/52 receiver copies show `~97 ms` in short captures and calls the discrepancy with `102.4 ms` `UNRESOLVED`. Yet Claude's own `evidence/timing.json` records:
- `RX_BEACON_01_CH48#0`: `window_period = 102,382.2 us` (`R = 0.9842`), `silent_us_median = 96,978 us`
- `RX_BEACON_03_CH50#0`: `window_period = 102,393.3 us` (`R = 0.9548`)
- `RX_BEACON_05_CH52#0`: `window_period = 102,410.7 us` (`R = 0.9740`)
- `RX_BEACON_07_CH50#0`: `window_period = 102,382.6 us` (`R = 0.9836`)
- `V0_rxraw40_run1#0` (CH52): `window_period = 102,392.0 us` (`R = 0.9793`)
- `RX_BEACON_144641_01_CH48#0`: `window_period = 102,418.9 us` (`R = 0.9528`), `silent_us_median = 96,991.5 us`

Thus `97.0 ms` is simply `102.4 ms - 1*T0` (one beacon slot shorter than the 100 TU = `102.400 ms` 802.11 Wi-Fi beacon interval when a 2-frame leakage burst or jittered single copy is un-squelched). There is no second gating mechanism.

---

## 4. Historical Protocol & FCC Comparison Matrix

| Protocol / Filing | Source Checked | Rate / PHY | Sync / Address | Coding / Whitening | Plaintext / Payload | Checksums | Bind / Hop | Verdict vs KF8XX |
|---|---|---|---|---|---|---|---|---|
| **KF8XX (this link)** | Verified captures (`ff96ed7f`) | 250 kbps 2-FSK/GFSK | `AA` + `E6E7E7E7E7` | TI DN504 `K=3 (7,5)` FEC + 4x4 interleave + bit-rev CC2500 PN9 | 15 B -> 30 B coded | Outer CCITT + Inner MODBUS (TX) / `sum(pt[1:6])` (RX) | Split CH50/CH51; `[+0,+3,+25,+29]` | **Target** |
| **KF606** | `MPM/KF606_ccnrf.ino` | 250 kbps XN297 | `E7E7E7E7E7` | XN297 scramble (no FEC) | 4 B | XN297 CRC-16 | CH7; 2 ch; 3.0 ms | **No match** |
| **FX816 / FX620 / FX9630 / FX8820** | `MPM/FX_nrf24l01.ino` | XN297 | XN297 bind/data | XN297 scramble (no FEC) | 6-8 B | XN297 CRC-16 | CH40/18/51/77; 3-4 ch | **No match** |
| **V761** | `MPM/V761_nrf24l01.ino` | XN297 | XN297 | XN297 scramble (no FEC) | 8 B | XN297 CRC-16 | CH40; 3 ch; 7.06 ms | **No match** |
| **XK / XK2** | `MPM/XK_ccnrf.ino`, `XK2_ccnrf.ino` | 250 kbps XN297 | `6894A6D5C3` / `CCCCCCCCCC` | XN297 scramble (no FEC) | 16 B / 9 B | XN297 CRC-16 | 8 bind / 4 op ch | **No match** |
| **E016Hv2** | `MPM/E016HV2_cc2500.ino` | 250 kbps CC2500 | CC2500 | CC2500 (no FEC) | 11 B (`pt[0]=0A`) | CC2500 CRC | CH5; 10.0 ms | **No match** |
| **All other 29 MPM 250 kbps protocols** | `database/protocol_fingerprints.json` & `auto_scan_01_results.json` | nRF24/XN297/CC2500 | Various (none `E6E7E7E7E7`) | None use DN504 FEC + bit-rev PN9 | 4-40 B | None dual CCITT+MODBUS | Various | **No match** |
| **LT8900 / LT8920** | Datasheet V1.1 | 250 kbps-1 Mbps | 16-64 bit | FEC13 / FEC23 block code | Variable | 16-bit CRC | Any | **No match** |
| **FCC `2AROIZ61` (`2ARPMZ60`)** | `fccid.io/2AROI`, `fccid.io/2AROIZ61` | 2407-2475 MHz | N/A | N/A | N/A | N/A | Max 2475 MHz (< CH81 2481 MHz) | **No match / no KF800/801/804 FCC ID** |

**Final Historical Verdict:** Genuinely previously undocumented 2.4 GHz RC protocol using a TI DN504 / CC2500-class FEC + 4x4 interleaving + bit-reversed PN9 coding chain.
