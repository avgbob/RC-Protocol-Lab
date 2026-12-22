# Final verdict

Upstream `bcf063c45aa8204437ae3fbd6a1633e03b2aaad1`, `Multiprotocol/Multiprotocol.ino` `loop()`.

**USA-A, missed compare. CONFIRMED CONDITIONAL DEFECT.**

The module adds the callback period to `CCR1` and then clears `CC1IF`. If the counter is already on that compare, or reaches it in the single `movw` before the clear, an edge-triggered flag is gone and `diff == 0` is not treated as due. The wait is the next match, 65536 ticks later, 32.768 ms. That is the behaviour of `repro/scheduler_host.c` under the edge model, and it is the instruction order in 14 firmware images including images that predate the aircraft work. The reference manual does not say the flag is edge-triggered. A level model of the same binary does not lose the compare. No STM32F103 was measured. The verdict is conditional on the edge reading, which is the one supported by the manual's "when the counter matches" wording and by ST forum answers, and contradicted by nothing we measured because we measured nothing on the pin.

**USA-B, long periods. CONFIRMED CONDITIONAL DEFECT.**

`!(next_callback & 0x8000)` is protection against a false "already late" on a wait above 16.384 ms. It has been there since 31 October 2019 and it is correct for a deadline that is still ahead. The cost is that a callback which overruns such a period is indistinguishable from one that has not, and the wait becomes almost a full revolution. That result does not depend on the flag model, and TFIX1 does not change it. Several stock protocols return 18–30 ms (FrSky RX, MLink, SLT, LOLI, ASSAN, Height, Corona, Hubsan, ESky150, J6 Pro). None of them was shown to overrun the return. The defect is conditional on that overrun. The guard should not be removed.

**USA-C, interval encoding. CONFIRMED UPSTREAM DEFECT.**

A return of 32768 µs or more does not survive `uint16_t next = remote_callback() << 1`. That full-value shift dates from `9b499ab7` (2019-10-31, tag `1.3.0.43`). Before it, long returns were waited out in 0.5 ms chunks. FrSky V bind 53460 µs schedules 20.692 ms (Deviation and MULTI before that commit used ~53.46 ms). IKEA Ansluta 65535 µs schedules 32.767 ms. NanoRF 40000 µs schedules 7.232 ms; NanoRF and Ansluta were both added after the truncating scheduler, so MULTI never sent their written intervals. Whether a receiver notices is not shown. A narrow note for Pascal is `USA-C_UPSTREAM_REPORT.md`. It has not been sent. Widening the conversion without an opt-in would move all three.

**USA-D, enhanced-payload read. CONFIRMED UPSTREAM DEFECT.**

`XN297_ReadEnhancedPayload` decodes the PCF length and then uses it as a bound, including for the CRC bytes at `buffer[pcf_size+3]` and for stores into `msg[]`, which happen before the CRC result. The radio copy is only `len+4` bytes (CRC on). `pcf_size > len` therefore reads a byte the copy did not write, and `pcf_size` 29..32 reads off the end of `uint8_t buffer[32]`. AddressSanitizer aborts those sizes on the upstream body. A valid 9-byte frame read with a request of 8 accepts for one value of the missing CRC bits and rejects for the other three.

`len` is a maximum, not an exact size. SGF22 (3 of 12), REALACC (3 of 6) and XERALL (0 of 10) require a shorter success. That behavior was added by `9356e765` (2021-08-25), which is also the commit that stopped bounding the loop by `len`. The 2017 GW008 reader (`548390b`) was bounded by `len`. HOPDIAG `F35_hd_read` rejects `pcf_size > 1` and fully protects that one call. It is not the shared-function fix: the same 3-byte frame must still return 3 when the request is 12.

> **Superseded fix (2026-12-21):** the candidate described here, which rejects `pcf_size > len` before the payload loop, is replaced by `repro/usa_d_patch/xn297-enhanced-rx-length.patch`. The old one left the previous packet's bytes in `packet_in`, so OMP's voltage salvage could read a stale value when only the length field was corrupted. The new patch stores the first `len` bytes, then returns 255. See `USA-D_UPSTREAM_REPORT.md`.

The earlier candidate (`pcf_size > len` before any store, and never read more than 32 bytes into `buffer`) keeps every fitting packet, including empty and the three short ones, and keeps the write-before-CRC behavior OMP uses on a full-size CRC failure. It is not applied. No stock capture shows a longer PCF than the module requested. Caller table: `USA-D_CALLERS.md`. Draft note, not sent: `USA-D_UPSTREAM_REPORT.md`.

USA-C's provenance is unchanged. The pre-2019 chunked wait also called `Update_All` every 0.5 ms and aborted the gap on a protocol change. HEAD polls `Update_All` during the wait but does not abort. Restoring the chunk loop is not recommended: it moves the three air intervals, multiplies the USA-A window, and changes protocol-switch latency for every long callback. `USA-C_CHUNKED_INTERACTION.md`.

Our protocol modifications exposed USA-A more often when they made a callback end on its own deadline. They did not put the sequence in the tree. Pascal's source has it at HEAD.

Nothing in this directory was sent upstream.
