# HOPDIAG 3.4.1: what the plan can and cannot ask of the existing firmware (revision 2)

I checked the source against every request in the plan. Source: `hopdiag/3.4.1/Multiprotocol/F35_hopdiag_core.h` in RC-Protocol-Lab (commit `ef1e713`). The binary in use was `HOPDIAG341_USB.bin` (SHA-256 `b543dba4…1a19`; the log reports "hopdiag 3.4.1-usb"). The 17 Dec bench log (`raw_20261217_160400.log`, run E2) is the timing source. No new firmware is needed or proposed.

## 1. Anchor-only suppression (single-channel loss): NOT SUPPORTED

The request was to suppress only the receiver's current anchor and leave the other three channels available. The suppression mask is set in `stage_cond()` (lines 808–826), and none of its paths produces a mask containing only the anchor:

| Path | Mask `s_supp` | Meaning |
|---|---|---|
| Mode S, comp 1 / comp 2 (retain-one) | `0xF & ~(1 << kept)` | Every rank **except** one kept rank is suppressed |
| Mode S, comp 1 / comp 2 with kept = 8 | `0xF` | Everything is suppressed (blackout) |
| Mode S, comp 1 / comp 2 with kept = 9 or control | `0` | Nothing is suppressed |
| Mode S, comp 0, cond 1 | `0xF & ~(1 << anchor)` | Every rank except the anchor (the anchor is kept) |
| Mode S, comp 0, cond 2 / 3 | `1 << ((anchor ± 1) & 3)` | One **neighbour** of the anchor is suppressed, never the anchor |

The other modes cannot help either:
- Mode X suppresses single packets.
- Mode P changes the payload.
- Mode M is the context recorder.

Consequences, written into every document of revision 2:
- **Single-channel (anchor-only) interference cannot be measured with HOPDIAG 3.4.1.**
- The V13-vs-V11 anchor-loss latency stays a **model-derived prediction**: 67.5 vs 51.6 ms mean for selectors 1–3, identical for selector 0. It is not a measurement.
- Retain-one means *three channels suppressed, one kept*. It is a probe of the receiver's step timing, **not** realistic single-channel interference, and no document calls it that.
- Measuring anchor-only loss needs a firmware change. That is outside this campaign, which builds no new firmware.

## 2. Features the Stage 2 schedule relies on

| Need | Firmware fact | Where | Consequence for the schedule |
|---|---|---|---|
| Full blackout | TMAP 8 with comp 2: kept = 8 gives `s_supp = 0xF`. SR `cutlen 0, gapms G` sets the frozen gap: the transmitter is silent and the schedule is frozen for G ms | 819, 928–929, SR verb 1220–1230 | `tmap 8 8 8 8` + `sr 0 0 0 G` |
| Gap value | SR accepts gapms 0..5000 when cutlen = 0 | 37, 1225 | 8, 40, 96, 164 ms are all legal |
| Gap end | Last 5 ms of every gap is a wake chunk; the L record logs gap µs, wake lead, resume deviation and tx_complete | 41, 930–947 | The trial validity rule is the same as in E2 (reason 0, L tx_complete = 1) |
| Where the gap starts | SETTLE→MEAS only at pos 7, and the gap is applied at `slot_in_state >= phase && pos == 0` | 1362, 928 | Gap starts at TX index 0, so L = (7 − 2·ai)·3.97 + G ms after the last anchor packet |
| No-cut control | cond 0 → kept 0xFF → `s_supp = 0`, no gap (`s_kept != 0xFF` required) | 816–819, 928 | Every round has exactly 1 control and 1 blackout; the control **cannot be turned off** |
| Conditions per round | `mode_K` = 2 for mode S comp 2. `build_round` permutes the two conditions per round (seeded, logged) | 318, 827–830 | Per-session counts are exact: rounds × 1 control + rounds × 1 blackout |
| Rounds | `C_ROUNDS` needs 2 ≤ r ≤ MAX_ROUNDS = 16. START needs r ≥ min_rounds (1 for S comp 2) | 49, 1099, 1083, 1105 | r = 2 is the smallest legal session |
| Order (traversal) | `C_ORDER` takes 0..5 and is refused while busy | 1097 | ASC = 0, TABLE = 2. Order changes **only between sessions** |
| Gap / TMAP changes | SR and TMAP are refused while busy | 1221, 1232 | Gap changes **only between sessions** |
| Session boundary | Each START runs ACQ (512 slots). Pass: ≥ 30 replies and ≥ 200 ‰ share for retain modes; up to 3 tries, then the identity is skipped (two skips = pause) | 33, 1328–1349 | Each session re-checks the link. A skipped session is visible in the log and is handled by the pre-registered rule |
| Chaining | Trials in a session follow each other without re-acquisition; the receiver's anchor after a blackout is whatever channel it caught | 861 | Anchor is not controlled. It is recorded, balance is reported, and the unit of inference is the session |

## 3. Timing measured from the 17 Dec log (E2, 9 sessions, r = 3)

| Quantity | Measured | Use |
|---|---|---|
| `runcfg` session, r = 3 (6 trials) | 35.7–35.8 s for every gap from 0 to 95 ms (bridge result `r32`) | |
| Trial (SETTLE 256 + MEAS 1008 slots) | 5.04 s | |
| Fixed per-session overhead (ACQ about 2.0 s, scoring and DONE about 3 s, host) | 35.8 − 6 × 5.04 ≈ **5.6 s** | |
| Session with r = 2 (Stage 2) | 5.6 + 4 × 5.04 ≈ **25.8 s** | Budget |
| Host verb (`sr`, `tmap`, `status`) | 0.1 s each | Budget |
| Proven bind `bindid 92` (operator power cycle included) | 36.8 s; LIVE check 20 s (bridge result `r30c`) | Budget |

The 164 ms gap has not been run. Gaps up to 95 ms added no measurable session time. The budget allows +0.5 s per session at 164 ms.

## 4. Identity check (used by S1.0)

HOPDIAG and the production V13 generate the F35 identity with the same function, `F35_initialize_identity()`:
- `rx_tx_addr[1] = rx_tx_addr[2]` (from the module ID and the radio's RX number), middle byte 0x00, CRC.
- V13 changes only the hop step that follows it (`V13_SOURCE_DIFF_vs_V11.patch`).

HOPDIAG passes `rx_tx_addr[1]` and `rx_tx_addr[3]` to `hd::init` (`SGF22_nrf24l01.ino` line 595) and logs them as `own0`/`own2` in the **H record** every 30 s (`F35_hopdiag_core.h` line 1312).
- On 17 Dec the H record read `2F`,`3D` at the RX number then set.
- That RX number was not logged, so the baseline is measured again in S1.0 rather than assumed.
