# SAYZON P-51 contributor captures — independent data mining
Date: 2026-12-20. Offline analysis only; no firmware modification, flash or RF transmission.

## Executive conclusions
The contributor's stock P-51 is exceptionally close to the SAYZON F35 protocol implemented in V13. The captures establish the same enhanced scrambled 1M XN297 framing, bind address and payload structure, CRC8-derived flight address, identity-dependent four-channel table, nine-byte flight payload, primary control fields, counter and mode flags. New analysis of RF timestamps strongly supports the actual table-order traversal for this identity in both recordings. The reported failure to bind with V13 is therefore not explained by an obvious payload format or hop-order mismatch. Stock bind timing differs from the V13 state machine; the exact reason for the reported failure is still unknown without a failed-MULTI trace. The captures also reveal a USB collection defect, not a shortage of usable radio data.

## Source and integrity
Two actual contributor exports, not the earlier local F35 captures:
| Session | ZIP SHA-256 | Indexed members verified | Raw records | CRC-valid records with the expected bind/flight addresses | 9-byte control records |
|---|---|---:|---:|---:|---:|
| 100101 | d6853c2ce8de7d8169a551e946f90b2730ab3dc07770bf095ce0a9c33e44de78 | 303 | 51,734 | 44,352 | 42,966 |
| 105630 | 09d2b51f6ef0cdf6cbaf2a176bc5d99e897e1a1fc5cf1864efc70635355ac163 | 245 | 26,583 | 26,093 | 23,373 |
| Total | | 548 | 78,317 | 70,445 | 66,339 |

All listed SHA-256 values and all individual capture-line hashes passed. EXPORT.json and SHA256SUMS.txt themselves are not listed in those inventories. These are recordings reported by IRX4 firmware 0.3.1-candidate, app 0.5.2-candidate; the path is still marked LIVE-UNVALIDATED by the app. Counts are received records, not necessarily every emitted frame. No identity or protocol names inferred from filenames were used as RF proof. For this targeted second-pass analysis, the expected two addresses and framing from the prior raw decode were used intentionally; this is not an independent blind-discovery evaluation. Each line was decoded directly from the post-sync bytes using the pinned Python XN297 frame recovery in the user's 0.3.0 package (mpm-v2-derived), restricted to enhanced scrambled 5-byte addressing, with CRC verified before using payload or PID. Timing uses the recorded device microsecond timestamps, respecting 32-bit wrap.

Reference implementation reviewed: avgbob/DIY-Multiprotocol-TX-Module, commit 0030585a9302fcad39c986c70af89b88bbd3eb58, Multiprotocol/SGF22_nrf24l01.ino (V13). Source: https://github.com/avgbob/DIY-Multiprotocol-TX-Module/blob/0030585a9302fcad39c986c70af89b88bbd3eb58/Multiprotocol/SGF22_nrf24l01.ino

## 1. Hop order — new result
Bind address c7953cbba5; channel 28; A0 a0090b8100080014; A1 a100000000080014; identity 08 00 14; flight address 550800148f. V13's three-byte wrapped sum = 28, row=3, selector=0; table-order prediction 21 → 52 → 36 → 68. Membership was already corroborated; the following analysis addresses traversal.

Method: use the counter in byte 0, with 15 cycles of eight slots (two per channel), to align timestamped frames. Anchor on ch21, independently fit linear slot duration and offset using early and late ch21 captures, withholding the middle ch21 measurement. Sequence position q=8*((byte0 & 0x3c)/4)+(byte0&1). Resolve 120-slot wrap by nearest nominal 3982-us elapsed slot count; fit measured timestamp against that integer slot. For other records round the measured timestamp to slot k and compare (k+q_anchor-q) modulo 120. Candidate channel offsets relative to ch21: 0,2,4,6. Score all six permutations of the remaining channels, independent of V13's order prediction. Session 1 uses A049/A056 anchors, A050 withheld, sweep A049-A057; session 2 uses A050/A056 anchors, A051 withheld, sweep A050-A058. No timestamp rollover inside these intervals. The assumed 8-slot/120-slot structure is independently checked below. Clock is instrument-relative, not calibrated against an external clock.

| Channel | Expected offset in winning order | Session 1 matching / total | Session 2 matching / total |
|---|---:|---:|---:|
| 21 | 0 | 442/443 | 449/449 |
| 52 | 2 | 161/176 | 141/171 |
| 36 | 4 | 193/234 | 190/219 |
| 68 | 6 | 81/195 | 118/171 |
| Total | | 877/1048 | 898/1010 |

Winning order 21,52,36,68 in each session; next best 21,68,36,52: 712 and 670 matching respectively. Ascending 21,36,52,68: 543 and 592. Withheld ch21 maximum timing residuals 778 and 241 us, comfortably below half a packet slot. Ch68 has less clean phase evidence than ch21; the order conclusion comes from the joint assignment. This supports the actual stock traversal for this identity, not the general correctness of V13's selector for every identity.

There are genuine CRC-valid records at phases that do not match the tuned channel. For example, in session 2 later sweep, ch20 has all 39 operating records at phase 2 (same as ch52); ch53 all 38 at phase 0 (same as ch21). The 16/32 MHz spacing seen in sweep discrepancies is worth investigating as an instrument/image/overload effect; exact RF cause not established. Do not infer real extra hop channels solely from CRC-valid capture counts. Use phase agreement, address, frame class, and repeat captures. Do not hard-code F35 channel values.

## 2. Timing, sequence and PID
| Quantity | Session 1 | Session 2 |
|---|---:|---:|
| Linear fit slot duration | 3979.367 us | 3981.111 us |
| ch21 adjacent packet gap median | 3972 us (216) | 3974 us (11,204) |
| ch21 gap of seven slots median | 27,862 us (211) | 27,880 us (11,189) |
| ch21 eight-slot interval median | 31,836.5 us (10) | 31,854 us (284) |
| A0 adjacent interval median | 15,915 us (742) | 15,919 us (810) |

V13 = 3970 us operating, 15910 us bind. Differences are small (about 0.24–0.28% for the fitted operating slot), and the capture clock is not calibrated; do not change timing based on this alone. On ch21, selected consecutive within-capture 1–100-slot intervals, with timing within 100 us of multiples of 3980 us and same-channel residue 0,1,7, matched the sequence rule in 438/438 and 22,680/22,680 cases. PID delta also matched slot delta modulo 4 in all 23,118 selected cases. This is a restricted same-channel test excluding phase-inconsistent receptions, not an all-frame claim. Byte0 uses (counter & 0x3c), parity bit0 and latching bit7; bits 1 and 6 are absent. The counter traverses 0..14 per tour, and two packets per channel. Exact phase of PID on ch21 differs between sessions (even/odd 0/1 vs 3/0), so absolute PID is not a fixed address property.

## 3. Bind handshake and possible V13 discrepancy
Session 2 A048 shows one empty bind-address reply 480 us after an A0. Relative to first observed A1:
| Time (us) | Valid payload |
|---:|---|
| -47752 | a0090b8100080014 |
| -47272 | empty |
| -31830 | a0090b8100080014 |
| -15878 | a0090b8100080014 |
| 0 | a100000000080014 |
| 15919 / 31843 / 47760 / 63679 / 79604 | a100000000080014 |
| 96000 | 510000080014 |
| 111434 / 127361 / 143310 | a100000000080014 |

The 51 record is ~476 us after the expected missing A1 transmission at ~95524 us. It is consistent with a short aircraft reply during the confirmation phase, matching earlier F35 50/51 observations. Direction is inferred from timing and frame size, not independently proven; missing A1 is not proof it was never transmitted. In session 1 only two A1 records were observed. Session 2 captured nine A1s; its A048 integrity reported 1170 dropped USB output bytes, therefore exact transmitted A1 count is unknown.

V13 transitions to A1 immediately after detecting the zero-byte ACK (100-us callback), sends fourteen A1s at bind cadence and does not listen between them for a 50/51 response. Stock P-51 in this trace continued A0 for two further observed slots after the first captured empty reply, then sent A1 on its regular ~15.9-ms cadence. This is the most interesting concrete handshake discrepancy. There may be missing replies or an internal ACK policy; do NOT simply assume the observed empty reply was the one that triggered stock transition. Compare a failed V13 bind with this trace before changing the production state machine. If the user reports no bind after the normal startup throttle blip, distinguish no A0/ACK from A1 without acceptance, then from an established but unarmed link. Keep motors/propellers safely disconnected during bench work.

## 4. Control map and additional fields
Zero-based indexes. Counts drawn from decoded wire data, not app's action labels alone.

| Byte | Evidence | Confidence |
|---|---|---|
| 0 | 15-cycle counter, parity, bit7 latch | strong |
| 1 | throttle 01 (rest), 7f (half in session 2, A079 372), ff (full session 2 A106 256/256) | strong |
| 2 | rudder 01/80/ff; both endpoints and intermediates | strong |
| 3 | elevator 01/80/ff; forward ff, back 01 in the guided recording | strong |
| 4 | aileron 01/80–81/ff; session 2 A111 253/253 ff | strong |
| 5 | switch positions 10/14/18; also transient 08 during A118 trimthr_back (299 frames) | strong for mode; extra bit function unknown |
| 6 | 00→20 when shoulder long held; persists across subsequent steps | strong latch evidence, physical function not established |
| 7 | elevator trim +1 steps: 10→11→12→13→14 and back; aileron trim +0x20 steps: 10→30→50→70→90 and back | strong field-change attribution, width/sign uncertain |
| 8 | trimthr_away 42→c6→ca→ce→d2; trimrud_away d2→3e→3a→36→32; trimrud_back reverse to 42 | strong observed transitions; packing, axis separation and meaning unresolved |

Critical shoulder observation: all 42,966 operational frames in session 1 have either (byte0 bit7=1, byte6=00) 26,318 records OR (bit7=0, byte6=20) 16,648 records. Zero disagreements. Transition occurs in A114: 343 frames old state, 348 new state; subsequent captures through end remain in new state. Session 2, following a new recording, all 23,373 flight records have old state. Short press A112 produced no captured change. This corroborates F35 bit7 coupling and suggests stock byte6 is latched after a long press. V13 presently latches bit7 low but byte6 follows live CH6_SW; behavior differs if CH6 is momentary. Do not name a function without aircraft observation. The trim cases show repeatable transitions and plausible packing but do not establish complete bitfield layout, or actual throttle-vs-rudder meaning; operator may have used a different trim than labelled.

## 5. Aircraft reply data
Session 1 operational replies: 23 one-byte e0 and 11 empty. Session 2: 902 one-byte (603 d0, 299 e0), 674 empty. The latter are 668 empty + 891 status records seen on ch21 and 17 short records elsewhere. Across both sessions: 1610 short flight-address receptions, 925 one-byte and 685 empty. Most on ch21; direction inferred, but frames repeatedly follow operating frames at plausible reply intervals.

Within the same capture/channel where a short record immediately follows a decoded control record less than 3000 us later:
- S1 ch21: 27 matches, median 493 us, range 482–495; 9 empty, 18 e0.
- S2 ch21: 1532 matches, median 489 us, range 472–510; 655 empty, 595 d0, 282 e0. Empty median 489, d0 490, e0 489.
Both parity slots answered; no fixed one-to-one rule between received PID and sent PID established. E0/D0 consistent with F35 status encoding (high nibble 14/13; low bit 0), but no measured battery voltage or verified low-battery event, so not a voltage calibration. No inference of RF reply-start time from these raw timestamp differences alone: capture timestamp semantics and 32-byte FIFO padding must be considered before comparing to the 520-us flight polling constant.

## 6. Recorder defect — urgent host action
Every action-segment capture with decoded evidence suffered USB output loss and had on-device RF timestamp span much longer than requested:
| | Session 1 | Session 2 |
|---|---:|---:|
| Action captures | 30 | 14 |
| Requested durations | 6/8/10 seconds | 6 seconds |
| Timestamp span median | 18.69 s | 15.51 s |
| Largest span | 45.06 s (A076) | 73.26 s (A083) |
| USB output bytes lost across all captures | 2,531,430 | 1,452,420 |

This is a severe discrepancy between requested action window and captured RF span. It suggests a boundary/backpressure or continuous-capture bookkeeping issue (exact cause not established). Captures often contain long runs of neutral data preceding clear held motion. Thus earlier UI attribution failures do not mean the contributor failed to move a control. Short follow-up captures without continuous recording were clean and directly recovered held control values. No firmware changes are necessary to begin investigating: use stored transcripts and operator timestamps, correct boundaries, drain/backpressure and logging, and add a deterministic USB-loss regression. Do not automatically infer action length from line count or classify movement by majority over the whole mislabeled segment.

## 7. Recommendations
1. Codex: use both sessions as recorded, identity-disjoint validation data for the existing F35/SGF22 model: confirm traversal and byte0/PID; keep the P51 fixture's phase evidence distinct from the mathematical rule. Do not change the general selector based on one new identity.
2. TX investigation: compare a short failed V13 bind to the stock A048 sequence first. Check whether the user means successful link but unarmed surfaces vs no handshake. Verify actual V13 binary/subprotocol and identity configuration; no blind changes. The stock 51 reply and A0 persistence are specific hypotheses, not a proved cause.
3. Claude: fix action-boundary/USB-loss reporting and use phase-consistent operational frames to choose channels, with short replies kept separate. Re-evaluate the recorded sessions without another lengthy contributor run.
4. Optional future focused capture: a single narrowly targeted trim/button session if mapping all extras is desired. The existing two contributions are sufficient to characterize basic P51 framing, four controls, channel membership and strong traversal evidence. Do not demand a third full collection simply because the initial GUI missed fields.
5. Evidence limitations: no record of the unsuccessful MultiProtocol bind, no verified receiver model equivalence, no flight test, no independently calibrated timer or confirmed trim/button function. No repository changes made.
