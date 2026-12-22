# USA-D: XN297_ReadEnhancedPayload reads past the copied prefix

> **Superseded fix (2026-12-21):** the candidate described here, which rejects `pcf_size > len` before the payload loop, is replaced by `repro/usa_d_patch/xn297-enhanced-rx-length.patch`. The old one left the previous packet's bytes in `packet_in`, so OMP's voltage salvage could read a stale value when only the length field was corrupted. The new patch stores the first `len` bytes, then returns 255. See `USA-D_UPSTREAM_REPORT.md`.

**Verdict: CONFIRMED UPSTREAM DEFECT**, conditional on the decoded PCF payload length exceeding the length the caller requested. Not a demonstrated stock-protocol failure. Not sent upstream.

The HOPDIAG `F35_hd_read` bound is the same defect, closed only on that call. It is not a fix of the shared function. No identifier "D5" exists in this repository; the bounded reader recovered below is the only one.

## The upstream function

`Multiprotocol/XN297_EMU.ino` at `bcf063c`, `XN297_ReadEnhancedPayload`. CRC is on for the F35/SGF22 configure call (`XN297_Configure(XN297_CRCEN, ...)`).

```c
XN297_ReceivePayload(buffer, len + 2);   /* ReceivePayload adds another +2 if xn297_crc */
pcf_size = XN297_unscramble_crc(buffer[0]) >> 1;
if (pcf_size > 32)
    return 255;
for (i = 0; i < pcf_size; i++)
    msg[i] = ... buffer[i + 1], buffer[i + 2] ...
crc16_update(buffer[pcf_size + 1] ...);
crcxored = buffer[pcf_size + 1] | buffer[pcf_size + 2] | buffer[pcf_size + 3];
```

`buffer` is `uint8_t buffer[32]` with no initializer. Bytes past the copied prefix are stack contents.

With CRC enabled, `ReceivePayload` copies `len + 4` bytes (indexes `0 .. len + 3`). The CRC expression reads index `pcf_size + 3`. That index is inside the copy if and only if `pcf_size <= len`. The payload loop's highest index is `pcf_size + 1`, which is a weaker condition. The `pcf_size > 32` test does not compare against `len`.

So a frame whose PCF length equals the requested length does not touch an uncopied byte. A frame whose PCF length is greater does. The CRC then either matches the stack byte and the function returns `pcf_size` (a length the caller did not ask to receive, and a payload byte `msg[len]` that was not requested) or it fails and returns 255. Which one happens is not a property of the frame.

`HARNESS_UB_FINDING.md` (lab commit `3c617d0`, `takeover/codex-hosted-integration/HARNESS_UB_FINDING.md`, not on this branch) is this defect. The harness calls `XN297_ReadEnhancedPayload(packet_in, 1)` while the simulated aircraft sends a 2-byte reply. Same source, same scenario, `-O0`/`-O1` logged length 2 × 504 and `-O2` logged 255 × 504. That split is what an uninitialized CRC byte does.

One correction to that note: it says the function reads only `len + 2` bytes and then CRC-checks `buffer[3..5]`. The call passes `len + 2`, and `XN297_ReceivePayload` adds 2 more when `xn297_crc` is set. For `len == 1` and CRC on, five bytes are copied (indexes 0..4). With `pcf_size == 2` the uninitialized index is `buffer[5]` (`pcf_size + 3`). Indexes 3 and 4 were copied. The observed 2-versus-255 split still only requires that one byte. The note's conclusion is right; the byte count is short by the CRC add.

## The earlier bounded reader

Present in every HOPDIAG tree checked out here (`hopdiag/3.0` through `hopdiag/3.4.1`, and `hopdiag-usb-audit/third_party/hopdiag341`), `SGF22_nrf24l01.ino`, `F35_hd_read()`, compiled only under `F35_HOPDIAG`. It is a second copy of the decoder, not a change to `XN297_EMU.ino`. The HOPDIAG-versus-V11 diff of `XN297_EMU.ino` is the diagnostic PID export on the TX path (9 lines). The RX function is untouched. Every `XN297_ReadEnhancedPayload` body in this checkout hashes the same as upstream.

```c
XN297_ReceivePayload(buffer, 1 + 2);
pcf_size = pcf >> 1;
*pid = ... buffer[1] ...          /* index 1 is inside the copy */
if (pcf_size > 1)
    return 255;                   /* before the payload loop and before CRC assembly */
```

`F35_process_status()` uses `F35_hd_read` when `F35_HOPDIAG` is set, and the upstream call `XN297_ReadEnhancedPayload(packet_in, 1)` otherwise. The reference firmware the harness built (`p51-v13/buildsrc`) is the upstream call. The bound is not on that path.

`repro/usa_d_bound.c` follows the indexes, not the scramble:

| Case | Reads an uncopied index? |
|---|---|
| Upstream, CRC on, `len == 1`, `pcf_size == 2` | yes (index 5; copy length 5) |
| Upstream, CRC on, `len == 1`, `pcf_size == 1` | no |
| Upstream, CRC on, `len == pcf_size` (8) | no |
| Upstream, CRC on, `pcf_size == len + 1` | yes |
| `F35_hd_read` rule, `pcf_size` 0, 1, or 2, CRC on | no |
| Reject `pcf_size > len` before the loop, then the upstream body | no, including `len == 8`, `pcf_size == 9` |

Host result: `failures 0` (`logs/usa_d_bound.txt`).

## Did that correction fully address the defect?

On the HOPDIAG flight-status path, yes. For a requested length of 1 and CRC on, accepted sizes 0 and 1 stay inside the 5 copied bytes, and a longer PCF returns 255 before the bad index. It cannot return 2, and it should not: the nRF pipe width is programmed from the requested length (`XN297_SetRXAddr` adds 2 for the PCF and 2 for CRC). A payload longer than `len` does not fit that pipe. Returning 255 is the defined result. Returning 2 means the CRC comparison used a byte the radio read never supplied.

It does not address the defect in general:

- `XN297_ReadEnhancedPayload` at upstream HEAD is unchanged.
- The non-HOPDIAG `F35_process_status` still calls it with 1.
- Every other caller (GW008, UDIRC, Kamtom, OMP, REALACC, SHENQI2, XERALL, SGF22 data, XN297 dump) still calls it. They are exposed only when a received PCF length exceeds the length they passed. A frame of the length they asked for does not take the bad index. No stock capture in this audit shows that mismatch.
- Rejecting oversize does not decode a longer reply. Observing a longer reply means raising `len` and the pipe width together, which is a protocol change, not a repair of this read.

A complete fix of the shared function is the same test the HOPDIAG reader already uses, written once, against the caller's `len`:

```c
pcf_size = XN297_unscramble_crc(buffer[0]) >> 1;
if (pcf_size > 32 || pcf_size > len)
    return 255;
```

That returns 255 for the harness's 2-byte reply to a 1-byte request, on every optimisation level. It does not change a call whose PCF length equals `len`. It was not applied here.

## Same defect, or not

Same defect as `HARNESS_UB_FINDING.md`: CRC of `XN297_ReadEnhancedPayload` consumes bytes that were not copied when the decoded payload is longer than requested, so the accept/reject result is stack contents.

Not the same patch as `F35_hd_read`. That function is a HOPDIAG-only twin with the bound hardcoded to 1, and it also returns the PID bits the shared function does not. It closes the hole for the diagnostic flight reader. The reference firmware and upstream do not contain it.
