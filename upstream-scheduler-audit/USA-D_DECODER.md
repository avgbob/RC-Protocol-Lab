# USA-D: XN297 enhanced-payload decoder

**Verdict: CONFIRMED UPSTREAM DEFECT.** Independent of USA-A, USA-B and USA-C. Not sent upstream. No firmware in this repository was edited.

Upstream: `pascallanger/DIY-Multiprotocol-TX-Module` `bcf063c45aa8204437ae3fbd6a1633e03b2aaad1`, `Multiprotocol/XN297_EMU.ino` `XN297_ReadEnhancedPayload` (lines 422–452 at that commit).

The earlier note `USA-D_XN297_BOUNDED_RX.md` compared indexes with the HOPDIAG reader. This file is the decoder investigation: every caller, the contract of `len`, both CRC modes, both transceivers, the introduction commit, and a candidate that is not the HOPDIAG one-byte limit.

## Contract of `len`

`len` is the payload width the pipe was opened for, not the only size the call will accept.

`XN297_SetRXAddr(addr, len)` does `len += 2` when CRC is on, then `len += 2` for the PCF, and clamps the NRF pipe at 32. The comment on the reader says the same thing: "+2 and if using CRC add +4". Callers that accept a shorter body were written against that:

| Caller | Asked | Accepts |
|---|---|---|
| SGF22 | 12 | 3 |
| REALACC | 6 | 3 |
| XERALL | 10 | 10 or 0 |
| the other six | N | N, and only N |

So a correct reader returns `pcf_size` when `pcf_size <= len` and the CRC (if enabled) matches, and 255 otherwise. It must not require `pcf_size == len`. It must not use a fixed limit of 1.

That contract starts at `9356e765` (2021-08-25, Pascal Langer, "XN297EMU: allows to send and receive 0 payload length in enhanced mode"). Before it, the loop was `for (i = 0; i < len; i++)` and the CRC indexes were `buffer[len + 1..3]`. A shorter on-air packet could not pass CRC, because the CRC covered the requested width. The same commit changed the CRC-failure return from 0 to 255, which is what lets XN297Dump tell an empty success from a failure (`res++` wraps 255 to 0). XERALL's empty packet and SGF22's 3-byte telemetry depend on the post-`9356e76` shape.

## What the function actually does

```c
uint8_t buffer[32];                          /* not initialized */
XN297_ReceivePayload(buffer, len + 2);       /* CRC on: copies len+4; CRC off: len+2 */
pcf_size = XN297_unscramble_crc(buffer[0]) >> 1;
if (pcf_size > 32)
    return 255;
for (i = 0; i < pcf_size; i++)               /* stores msg[i] before CRC is decided */
    msg[i] = bit_reverse(((buffer[i+1] << 2) | (buffer[i+2] >> 6)) ^ (xn297_lfsr >> 22));
crc16_update((buffer[pcf_size+1] ^ (xn297_lfsr >> 24)) & 0xc0, 2);
if (!xn297_crc)
    return pcf_size;
/* CRC compares buffer[pcf_size+1], [pcf_size+2], [pcf_size+3] */
```

`pcf_size` is one decoded byte shifted right, so it is 0..127. Only `> 32` returns early. 29, 30, 31 and 32 enter the loop.

Highest index read, when the PCF is not rejected:

| CRC | Highest index | Copied indexes | Uncopied when |
|---|---|---|---|
| on | `pcf_size + 3` | `0 .. len+3` | `pcf_size > len` |
| off | `pcf_size + 1` | `0 .. len+1` | `pcf_size > len` |

Past the object, not merely uncopied:

| Condition | What happens |
|---|---|
| CRC on, `pcf_size >= 29` | read of `buffer[pcf_size+3]` is index ≥ 32 |
| either mode, `pcf_size >= 31` | the payload loop reads `buffer[pcf_size+1]` ≥ 32 |
| CRC on, `len > 28` | `ReceivePayload` writes `len+4` bytes into `buffer[32]` |
| CRC off, `len > 30` | the same write, `len+2` bytes |

`len > 28` is not reachable from a current caller (largest request is XN297Dump at 26, then OMP/Kamtom at 16). `pcf_size >= 29` is reachable from every caller: the check that was supposed to bound the decode stops at 32, one past the array, and it does not look at `len`.

Bytes actually stored in `msg[]` are tainted later than the CRC byte. With CRC on, `msg[i]` uses `buffer[i+1]` and `buffer[i+2]`, which are still inside the copy for `i <= len+1`. The first tainted payload byte is `msg[len+2]`. At `pcf_size == len+1` the return value is the uninitialized one (255 or `len+1`), while `msg[0..len]` has already been written from bytes the radio did supply. `msg[len]` is one past the requested length.

With CRC off the return does not use the tail, so it is stably `pcf_size`, and `msg[len]` itself is already a function of the uncopied byte. No caller turns CRC off. The path is still in the function and the suite covers it.

## Introduction

| Commit | Date | What the reader did |
|---|---|---|
| `548390b` | 2017-02-24 | First `XN297_ReadEnhancedPayload`, in `NRF24l01_SPI.ino`, for GW008. Loop `i < len`. Read of `len+2` bytes. No CRC. Indexes stay inside the copy. Return is `pcf_size` even when it is not `len` |
| `0844ec2` | 2021-02-16 | Moved to `XN297_EMU.ino` with the CC2500 path. CRC added, indexed by `len`, not by `pcf_size`. Loop still `i < len`. Failure returns 0 |
| `4a626ea` | 2021-03-17 | `XN297_ReceivePayload` inserted. Same bounds |
| `9356e765` | 2021-08-25 | **Defect enters.** Loop and CRC indexes switch from `len` to `pcf_size`. `pcf_size > 32` added. Failure returns 255. Author: Pascal Langer |
| `246e808` | 2021-09-01 | XERALL. Loop index type becomes `uint8_t`. Still bounded by `pcf_size` |
| `91199e1`, `b250752` | 2026-10/11 | Whitening and CRC xorout rewritten. The indexes were not |

`9356e765` is the right change for a shorter packet. The hole is the missing `pcf_size > len` test on the way into that loop. `> 32` does not close it: 32 does not fit in `buffer[32]`, and 17 does not fit in a 16-byte read.

## Reproduction

`repro/usa_d_xn297.c`, built with `gcc -fsanitize=address,undefined`. The stock function is the upstream body plus one `memset` of the stack buffer, so two poison values can be compared. A shadow copy counts every index. Children that should die under ASan are forked. Log: `logs/usa_d_xn297.txt`. Raw ASan transcripts from the first run: `logs/usa_d_xn297_asan_raw.txt`. `failures 0`.

| Case | Stock | Candidate |
|---|---|---|
| Round trip, payload 0,1,3,6,8,10,12,15,16, address 3/4/5, NRF and CC2500, scramble on and off, CRC on, and CRC off against a complete frame | payload matches, nothing past `pcf_size` written | same |
| SGF22 3-in-12, REALACC 3-in-6, XERALL 0-in-10 | returns 3, 3, 0 | same |
| 16-byte frame, last CRC byte flipped | 255, and the 16 payload bytes were stored | same |
| Valid 9-byte frame, request 8, copy truncated to 12 bytes. Top two bits of the missing CRC byte swept | 1 accept of length 9, 3 rejects. `msg[8]` written in every case | 255, `msg[]` untouched |
| Same 9-byte frame requested as 9 | returns 9 | returns 9 |
| CRC off, PCF 5, request 2, poison `0xA5` vs `0x5A` | returns 5 both times; `msg[2]` is `0x40` then `0x80` | 255, no store |
| PCF 0..63 × lengths 0,1,3,6,8,10,12,15,16,28,29,32 × both CRC modes (1536 candidate cells, 609 in-bounds stock cells) | uncopied read iff `pcf_size > len` | 0 violations |
| ASan, PCF 29, 31, 32 at request 16 | child aborts, stack-buffer-overflow in the reader | child returns 255 |
| ASan, request 29 | child aborts in the receive copy (`len+4 = 33`) | child returns 255 |
| ASan, PCF 40 | returns 255, no abort (`> 32` before the loop) | same |

The 9-byte result is the one that matters for "does uninitialized memory change a return value", not a forged PCF with a CRC that fails for every poison. One of the four possible top-bit patterns matches. The other three return 255. Which pattern matches is whatever was on the stack.

## HOPDIAG `F35_hd_read`

`hopdiag/3.4.1` `SGF22_nrf24l01.ino`. It is a second copy of the decoder, fixed at a 1-byte pipe: read 5 bytes (CRC on), take the PID from `buffer[1]`, return 255 if `pcf_size > 1` before the payload loop and before the CRC assembly. The suite feeds it packets of 0, 1, 2 and 3 bytes. It returns 0, 1, 255, 255, stable across both poisons, and the shadow flags no uncopied read. PCF 32 does not trip ASan.

That fully closes the HOPDIAG flight-status path, whose pipe really is one byte (`XN297_SetRXAddr(..., 1)` in `F35_start_flight`). It is the wrong general patch. The same 3-byte frame is a legal SGF22 telemetry packet and must keep returning 3 when the request is 12. Hardcoding 1 would also reject REALACC and the XERALL empty packet only if the limit were applied blindly; the point is the constant, not the idea of rejecting `pcf_size > requested`.

## Candidate (not applied)

> **Superseded fix (2026-12-21):** the candidate described here, which rejects `pcf_size > len` before the payload loop, is replaced by `repro/usa_d_patch/xn297-enhanced-rx-length.patch`. The old one left the previous packet's bytes in `packet_in`, so OMP's voltage salvage could read a stale value when only the length field was corrupted. The new patch stores the first `len` bytes, then returns 255. See `USA-D_UPSTREAM_REPORT.md`.

In the repro as `XN297_ReadEnhancedPayload_cand`. Two guards, then the existing body:

1. If CRC is on and `len > 28`, or CRC is off and `len > 30`, read at most 32 bytes and return 255. No current caller hits this. The stock path is a stack write. Returning 255 is defined. The FIFO is still popped, because the read happens before the return.
2. After the PCF byte is decoded, `if (pcf_size > 32 || pcf_size > len) return 255` before any `msg[]` store and before any later index.

A PCF that fits, including a shorter one and a 0-length one, executes the same stores and the same CRC as today. An equal-length CRC failure still stores the payload and then returns 255, which is the OMP salvage path. An oversized PCF does not store, so OMP's salvage would see the previous contents of `packet_in` instead of a decode of a frame that did not fit the pipe. That is a change only on a frame the protocol does not define. UDIRC would stop treating a stack-dependent CRC match as a bind hit. XN297Dump would stop printing one as a packet. Neither of those is a behavior any receiver test in this tree has pinned down.

## Related, not filed separately

`XN297_WriteEnhancedPayload` calls `XN297_SendPayload(buf, last)`. With CRC on, the three `last++` in the CRC tail make `last` a count. With CRC off, `last` is still the index of the last byte, so the send drops it. A 4-byte payload whose top bits are set (`11 80 01 C0`) does not round-trip until that byte is put back; then it does. `XN297_CRCDIS` has no caller. The RX fix does not depend on changing the writer. The suite's CRC-off round trip restores the byte on purpose and says so in the log, so a green CRC-off line is a test of the reader, not a claim that the writer length is right.

## What this is not

Not a demonstrated stock-protocol failure on a captured airframe. No caller in normal operation is shown receiving a PCF longer than it asked for. The defect is that when that happens the accept/reject result and, past `len+1`, the payload bytes are not a function of the frame, and for PCF 29..32 the read is outside `buffer[32]`. ASan aborts those four sizes on the pristine function. The candidate does not, and it does not move any packet whose PCF already fits.
