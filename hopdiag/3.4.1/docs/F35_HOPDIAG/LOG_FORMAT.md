# F35 hop-order diagnostic: machine-readable log (HOPDIAG_USB builds, hopdiag 3 and 3.1)

The USB build writes one ASCII line per record to the module's native USB serial port:

```
<type>,<seq>,<fields...>*<XX>\n
```

- `seq` counts 0..65535 across all lines. A gap means lines were lost: the analyzer reports the gap and the number of lines missing.
- `XX` is the XOR of every character before `*`, in hexadecimal.
- A line that would not fit the 320-byte buffer is replaced by `X,<seq>,overlong <type>`. No line is ever truncated.

The recorder (`tools/hopdiag_host/f35hd_logger.py`) adds the host's UTC receive time in the `.raw` file. The `.lines` file holds the firmware lines unchanged.

**How logging stays out of the RF path**
- The SEND path only stores numbers into per-slot arrays. Formatting happens in `service()`, after LISTEN, with the radio powered down.
- The USB ring holds 2 KB. One 64-byte packet goes to the non-blocking CDC buffer per service call, the same path the calibration console used.
- When no host is attached, or the ring is full, lines are dropped and counted. The count appears in the next `H` line. Lines are never blocked or waited on.
- The radio UART (telemetry to the Q X7) is separate. The firmware sends nothing over it beyond the hub records the standalone build already sends.
- Every SEND-to-SEND deviation over 50 µs is counted, logged as an `O` line and invalidates the trial or probe. If formatting ever delayed a SEND, the log would show it.

## Record types

| Type | When | Fields after `seq` |
|---|---|---|
| `H` | every 30 s | ms since boot, firmware version, build id, own id0, own id2, USB drops (bytes), scheduler overruns, TX timeouts |
| `C` | session start | session, mode, ident (12 = both stock identities), order, timing, rounds, comp, passes, gap, seed (hex), plan (id2 of each identity, `/`-separated), settle slots, measure slots, overrun threshold µs, min pairs, equivalence margin ‰ |
| `S` | state change | tour, new state, identity, staged order, staged rotation, staged timing |
| `B` | bind | tour, identity, id0, id2, `req` / `ack` / `cancel`, A0 cycles until the answer |
| `A` | acquisition check (every 512 slots) | tour, identity, slots to the first reply (65535 = none), anchor channel, anchor share ‰, anchor replies, anchor windows, `ok` / `retry` / `pause` / `skip` |
| `K` | radio command | tour, command, argument, accepted (1/0) |
| `W` | every tour (8 slots, ≈ 31.8 ms) | see below |
| `O` | scheduler anomaly | absolute slot number, SEND-to-SEND deviation in µs (signed) |
| `T` | trial end | see below |
| `M` | anchor migration | tour, trial index, previous anchor channel, new anchor channel |
| `G` | reacquisition probe after a steady trial (modes A–E with gap) | trial index, slots to the first reply |
| `P` | mode M probe | see below; also `rebase` (baseline not re-established, re-acquired) and `noarm` (no anchor reply to arm on) |
| `R` | contrast | identity, `main` / `pair`, index, condition a, condition b, n pairs, class (0 invalid, 1 SIG+, 2 SIG−, 3 EQUIV, 4 inconclusive), mean ‰, CI95 ‰, CI90 ‰, p × 10,000 |
| `Q` | cell summary | `X,ident,tx_rank,rx_rank,probes,replies,bad`: rx_rank 4 = anchor control (3); rx_rank + 4 = matched control (3.1) · `XV,ident,verdict,flags,n_anchor_retune,k,n_anchor_normal,k,max_rate‰` · `M,ident,context,offset,rank,probes,replies,bad,drop_sum‰,migrations` |
| `V` | verdict | part (`A`, `B`, `S`, `X`, `M`, or a mode number for C/D/E), verdict code, flags, combined mean ‰ (or a z × 100 for M), CI90, p × 10,000, generic mean, generic p. M lines add the neighbour counts. |
| `Y` | mode T tag block | tour, cycle, block, target channel, offset, anchor, success ‰, valid |

Ranks in X, S and M records are relative to the anchor. 0 is the anchor, 1 its ascending neighbour, 2 the opposite channel, 3 its descending neighbour.

### `W`: one tour

`tour, trial, state, ident, order, rot, timing, seq0, t0, tx, rx, int, code, rpid, lat, cont, cpid, dev, tdev`

| Field | Meaning |
|---|---|
| `trial` | index of the trial in progress (the next trial to be stored) |
| `seq0` | `packet_count` of the tour's first packet. The payload sequence of slot *p* is `seq0 + p`. |
| `t0` | `micros()` at the tour's first SEND (scheduled = previous SEND + period) |
| `tx`, `rx` | the 8 TX channels and the 8 listening channels (`/`-separated). TX 0 = suppressed. |
| `int` | per slot: `n` normal, `S` suppressed (mode S; mode M isolated: intervening slots), `C` control (TX suppressed; mode X: 3 on the anchor, 3.1 on the cell's own frequency), `P` probe (X: listened on another channel; M: TX and RX on the probe channel), `D` anchor retune-path control (mode X) |
| `code` | per slot: `e` empty reply, `s` status reply, `x` corrupt or unexpected length, `.` nothing, `t` TX-complete timeout. For suppressed windows: `R` a reply was heard anyway, `X` corrupt, `-` nothing. |
| `rpid` | reply PID (0–3) or `-`. 2 bits, so only steps between replies one or two resident windows apart are interpretable. |
| `lat` | `a` reply already present at the 350 µs check, `b` only at 700 µs, `-` none. This is a 2-bin latency: replies are not timestamped more finely. |
| `cont` | status byte of each 1-byte reply (hex pairs, `00` otherwise) |
| `cpid` | control PID carried by each packet (suppressed packets advance it as if sent) |
| `dev` | SEND-to-SEND deviation of each slot from its scheduled period, µs |
| `tdev` | the largest absolute deviation in the tour |

### `T`: one trial

`idx, ident, kind (0 steady, 1 reacquisition), cond, round, pass, attempt, order, rot, timing, ch0, anchor, succ‰, lock%, phase_changes, longest_outage, gaps≥4, pid_excess, pid_evaluated, latency_slots, channel_changes, overruns, tx_timeouts, max_resid_us, reason (0 ok, 1 OVR, 2 TXTO, 3 OBS, 4 SHARE, 5 ABORT, 6 MIGR), migrated, ref_anchor, win[8], nE[8], nS[8], nbad[8], supp_mask, x_tx_rank, x_rx_rank, x_probes, x_replies, x_bad, x_anchor_odd_windows, x_anchor_odd_replies, suppressed_windows, suppressed_replies, mode[, x_matched_control (3.1)]`

In 3.1, X conditions 0–15 are cell (t = cond >> 2, r = cond & 3); 16–31 are the matched control of cell cond − 16. In 3, conditions 16–19 were the anchor-listening controls for t = cond − 16.

`win`, `nE`, `nS` and `nbad` are per slot position 0–7 and count normal windows only. The analyzer rebuilds every trial from its `W` lines and requires an exact match.

### `P`: one mode M probe

`tour, ident, context (0 steady, 1 after a 32 ms gap), offset k (slots after the arming reply), rank (relative), probe channel, anchor, arming reply position, probe position, scheduled channel of that slot, attempt, reply length (−1 none, 0, 1, 2 bad, −2 TX timeout), reply PID, latency bin, status byte, anchor rate before ‰, anchor rate after ‰ (next 64 slots), migrated, valid, order[, isolated (3.1: 1 = intervening slots suppressed)]`

### 3.4 additions
| `D` | retain-one trial (3.4) | trial index, comp (1 per-frequency, 2 targeted), condition, anchor rank at staging, kept rank (0..3, 8 none, 255 no cut), cut length (slots), cut phase (slots), probe interval (0 = own slots), frozen gap (ms) |

`B` (3.4): a last field holds id1 (middle identity byte). `W` int code `K` (3.4): a probe packet on the kept channel in a
slot position it does not normally occupy.

### 3.4.1 additions
| `F` | identity / row in force (3.4.1) | tour, identity index, id0, id1, id2, flight-address CRC, derived row ((id0+id2)%5, 8-bit), row override (255 none), row transmitted, its channels (table order, `/`-separated) |
| `L` | first transmission after a frozen gap (3.4.1) | tour of that W line, gap us, wake lead us, resumed SEND deviation us, channel, TX complete (1/0), TX-complete time us (65535 timeout) |

`J` (3.4.1): adds `id`, `row_derived`, `row_ovr`, `row`.
