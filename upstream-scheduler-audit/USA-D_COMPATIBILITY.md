# USA-D compatibility of a reader change

> **Superseded fix (2026-12-21):** the candidate described here, which rejects `pcf_size > len` before the payload loop, is replaced by `repro/usa_d_patch/xn297-enhanced-rx-length.patch`. The old one left the previous packet's bytes in `packet_in`, so OMP's voltage salvage could read a stale value when only the length field was corrupted. The new patch stores the first `len` bytes, then returns 255. See `USA-D_UPSTREAM_REPORT.md`.

The candidate is in `repro/usa_d_xn297.c` only. It is not in `XN297_EMU.ino`.

## Unchanged

- Any frame whose PCF length is ≤ the requested `len`, including the three shorter-than-pipe protocols.
- Empty enhanced payload (`XERALL`, and XN297Dump's `res++` of a real 0).
- CRC failure of a frame that fits: payload bytes are stored, return is 255. OMP's `01 00` salvage of a full-size telemetry frame still sees those bytes.
- NRF24L01 and CC2500. Both copies are the same length. The round trip covers both.
- Scramble on and off. Dump can run unscrambled; the protocols do not.
- Return values 0..32 for success and 255 for failure. No caller compares against 0 to mean "CRC bad" anymore; that was the pre-`9356e76` return and dump's `res++` depends on 255.

Measured: 0 failures across the round trip (address length 3, 4 and 5), the three short-packet call patterns, and the flipped-CRC 16-byte frame. A 9-byte frame read with request 9 returns 9 on both functions.

## Changed, and only on a PCF longer than requested

| Caller | What changes |
|---|---|
| OMP, Kamtom, GW008, SHENQI2 | They already require `== len`. A longer PCF does not pass that test today unless the uninitialized CRC bits happen to match and the function returns exactly `len`. It cannot: the return is `pcf_size`, which is greater than `len`, or 255. Their accept path does not move. OMP's salvage stops seeing a decode of the oversized frame and sees the previous `packet_in` instead |
| SGF22, REALACC | Accept only length 3. An oversized return is already ignored. The write of `msg[3 .. pcf_size)` into `packet_in` stops |
| XERALL | Accepts 10 or 0. An oversized return is neither, so the pause-on-empty path does not move. The extra stores stop |
| UDIRC | `!= 255` is success for every size. A stack CRC match today can set `rf_ch_num` and shorten bind. The candidate returns 255 for `pcf_size > 15`, so that match goes away. A real 15-byte frame, and a real shorter frame, still return their PCF size |
| XN297Dump | `res++` treats every return except 255 as a hit. A spurious `pcf_size` stops being printed. A real frame of the discovered length does not |

No current caller passes `len > 28`. The candidate's cap (read at most 32, then 255) does not change them. It is there because `buffer[32]` cannot hold `len + 4` above that, and the stock function writes off the array instead.

## What not to ship as the fix

- `if (pcf_size > 1) return 255`. That is `F35_hd_read`. It is correct for a 1-byte flight reply and it rejects SGF22's 3-byte telemetry. The suite records both.
- Rejecting `pcf_size != len`. Same three protocols.
- Moving the CRC check above the payload store without a size test. OMP's salvage wants the store on a CRC failure of a frame that fits. The size test has to come first; the store of a fitting frame stays where it is.
- Raising a caller's `len`, or the pipe width, to "see" a longer reply. That is a protocol change. This defect is a read of bytes the pipe was not programmed to deliver.

## Writer

The CRC-off send length is short by one byte (`USA-D_DECODER.md`). Leaving it alone does not affect any enhanced caller. Fixing it would change a path nothing calls. It is not part of the reader patch.
