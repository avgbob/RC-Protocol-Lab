# Unverified finding: XN297Dump AUTO with zero Phase 2 channels

**Status: unverified.** Found by reading the source while preparing the fixes for #1233. It has not been reproduced in the harness, on hardware, or in any archived capture. It is **not** part of the #1233 pull request, which contains only the two requested fixes.

Line numbers refer to `Multiprotocol/XN297Dump_nrf24l01.ino` at upstream master `de509f77bb917ed1dbe90b272a9a8b06748c3079`.

## Path

1. Phase 1 → 2 sets `rf_ch_num=0` (line 373). Phase 2 adds a channel only when a valid packet is received (lines 485–490).
2. If no valid packet is received on any of channels 0–84 during the Phase 2 scan (for example, the transmitter is switched off or moves out of range after Phase 1), `rf_ch_num` stays 0. The filter at lines 405–428 then leaves `rf_ch_num = 0` and `compare_channel = 0`.
3. Line 430: `time_rf=(uint32_t*)malloc(rf_ch_num*sizeof(time));` becomes `malloc(0)`. The `NULL` check at 431 only catches a `NULL` return.
4. If `malloc(0)` returns a non-`NULL` pointer, line 444 writes `time_rf[0]`, which is outside a zero-length allocation. Phase 3 can also write `time_rf[0]` again from the receive path, and the summary loop (lines 523–541) reads `time_rf[0]` once (the `do`/`while` body runs before the `i<rf_ch_num` test).
5. Lines 443, 445 and 521 use `hopping_frequency[0]` as the reference channel, although no channel was stored in Phase 2. That value is left over from earlier use of the array.

## What is not known

- Whether this happens in practice. Phase 1 has already received packets from the transmitter, so Phase 2 finding none requires the transmitter to disappear during the scan.
- What `malloc(0)` returns with the newlib build used by the STM32 core, and whether a 4-byte write there corrupts anything. Many allocators return a minimum-size chunk for `malloc(0)`, which would make the write harmless in practice, but this has not been checked for this toolchain.
- The visible effect, if any. The expected symptom would be a Phase 3 that times out once and prints a `Channel order:` header with a meaningless reference channel.

## Possible follow-up (not proposed yet)

A guard that stops AUTO with a message when Phase 2 finds no channel, before line 430. This would be a separate change, after confirming the path on hardware or in the harness.
