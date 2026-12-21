# Final verdict

Upstream `bcf063c45aa8204437ae3fbd6a1633e03b2aaad1`, `Multiprotocol/Multiprotocol.ino` `loop()`.

**USA-A, missed compare. CONFIRMED CONDITIONAL DEFECT.**

The module adds the callback period to `CCR1` and then clears `CC1IF`. If the counter is already on that compare, or reaches it in the single `movw` before the clear, an edge-triggered flag is gone and `diff == 0` is not treated as due. The wait is the next match, 65536 ticks later, 32.768 ms. That is the behaviour of `repro/scheduler_host.c` under the edge model, and it is the instruction order in 14 firmware images including images that predate the aircraft work. The reference manual does not say the flag is edge-triggered. A level model of the same binary does not lose the compare. No STM32F103 was measured. The verdict is conditional on the edge reading, which is the one supported by the manual's "when the counter matches" wording and by ST forum answers, and contradicted by nothing we measured because we measured nothing on the pin.

**USA-B, long periods. CONFIRMED CONDITIONAL DEFECT.**

`!(next_callback & 0x8000)` is protection against a false "already late" on a wait above 16.384 ms. It has been there since 31 October 2019 and it is correct for a deadline that is still ahead. The cost is that a callback which overruns such a period is indistinguishable from one that has not, and the wait becomes almost a full revolution. That result does not depend on the flag model, and TFIX1 does not change it. Several stock protocols return 18–30 ms (FrSky RX, MLink, SLT, LOLI, ASSAN, Height, Corona, Hubsan, ESky150, J6 Pro). None of them was shown to overrun the return. The defect is conditional on that overrun. The guard should not be removed.

**USA-C, interval encoding. CONFIRMED UPSTREAM DEFECT.**

A return of 32768 µs or more does not survive `uint16_t next = remote_callback() << 1`. That full-value shift dates from `9b499ab7` (2019-10-31, tag `1.3.0.43`). Before it, long returns were waited out in 0.5 ms chunks. FrSky V bind 53460 µs schedules 20.692 ms (Deviation and MULTI before that commit used ~53.46 ms). IKEA Ansluta 65535 µs schedules 32.767 ms. NanoRF 40000 µs schedules 7.232 ms; NanoRF and Ansluta were both added after the truncating scheduler, so MULTI never sent their written intervals. Whether a receiver notices is not shown. A narrow note for Pascal is `USA-C_UPSTREAM_REPORT.md`. It has not been sent. Widening the conversion without an opt-in would move all three.

**USA-D, enhanced-payload read. CONFIRMED UPSTREAM DEFECT.**

`XN297_ReadEnhancedPayload` assembles its CRC from `buffer[pcf_size+3]` of an uninitialised 32-byte stack buffer. With CRC on, only `len+4` bytes were copied, so `pcf_size > len` reads a byte the radio copy never wrote. That is the harness split in `HARNESS_UB_FINDING.md` (length 2 at `-O0`/`-O1`, 255 at `-O2`) for a 1-byte request and a 2-byte reply. HOPDIAG `F35_hd_read` returns 255 when `pcf_size > 1` before that index and fully closes this path only. It does not modify the upstream function. A matching PCF length does not take the bad index. No stock protocol was shown receiving a longer PCF than it requested. Detail: `USA-D_XN297_BOUNDED_RX.md`.

Our protocol modifications exposed USA-A more often when they made a callback end on its own deadline. They did not put the sequence in the tree. Pascal's source has it at HEAD.

Nothing in this directory was sent upstream.
