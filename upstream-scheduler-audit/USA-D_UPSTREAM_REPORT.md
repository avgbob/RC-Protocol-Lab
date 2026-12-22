# Draft note: XN297_ReadEnhancedPayload when the PCF is longer than requested

Status: draft for a possible note to Pascal. Not sent. No issue and no pull request.

Upstream `bcf063c`, `Multiprotocol/XN297_EMU.ino`, `XN297_ReadEnhancedPayload`.

## What it does

The function reads `len + 4` bytes when CRC is on (`len + 2` from the caller, plus 2 inside `XN297_ReceivePayload`) into `uint8_t buffer[32]`. It then takes the length from the PCF (`buffer[0]`, unscrambled, `>> 1`) and, unless that length is greater than 32, stores `pcf_size` bytes into `msg` and assembles the CRC from `buffer[pcf_size + 1]`, `[pcf_size + 2]` and `[pcf_size + 3]`.

Those indexes are inside the copied bytes only when `pcf_size <= len`. `pcf_size > 32` is rejected. `pcf_size > len` is not. For `pcf_size` 29..32 the CRC index is past the end of `buffer[32]`, which AddressSanitizer aborts on the otherwise unchanged function. For `pcf_size == len + 1` the index is still inside the array but it was not written by the radio read, and the accept/reject result follows that byte. A valid 9-byte frame read back with `len == 8` and the two missing CRC bits swept accepted once and rejected three times.

The payload is stored before the CRC is tested. `msg[len]` is written whenever `pcf_size > len`.

## Where `len` comes from

`len` is the width passed to `XN297_SetRXAddr`, which programs the pipe to `len + 4` with CRC on. It is a maximum. Three callers rely on a shorter success, and they should keep doing so:

- SGF22 requests 12 and accepts 3
- REALACC WLV8TX requests 6 and accepts 3
- XERALL requests 10 and accepts 10 or 0

The other callers (OMP, Kamtom, UDIRC, GW008, SHENQI2, XN297Dump) are listed in `USA-D_CALLERS.md`. UDIRC treats every return other than 255 as a hit. Dump does the same after `res++`, which is why a failure has to stay 255 and a real empty payload has to stay 0.

## When it started

`9356e765` (2021-08-25, "XN297EMU: allows to send and receive 0 payload length in enhanced mode") switched the loop and the CRC indexes from `len` to `pcf_size`. Before that, including the GW008 reader from `548390b` (2017), the loop was bounded by `len` and did not read past the copy. The switch is what made a shorter packet checkable. The bound against `len` was not kept.

## What I would not change

I would not clamp every caller to 1 byte. That is a local diagnostic reader in another tree (`F35_hd_read`) for a pipe that was opened at 1 byte. It rejects a 3-byte SGF22 frame, which the shared function must still return.

I would not require `pcf_size == len`.

I would not change `XN297_WriteEnhancedPayload` in the same patch. With CRC disabled it passes the last index rather than the count to `XN297_SendPayload` and drops one byte. Nothing calls `XN297_ReadEnhancedPayload` with CRC off (`XN297_CRCDIS` has no use). Mixing that in would make the review about a path that is not on the air.

## Smallest change that keeps current packets

After the PCF length is decoded and before the payload loop:

```c
if (pcf_size > 32 || pcf_size > len)
    return 255;
```

And, before the read, do not ask `XN297_ReceivePayload` for more than 32 bytes. No caller requests that today (`len` tops out at 26 in the dump and 16 in a protocol). The stock function writes off `buffer[32]` if one ever does.

A frame with `pcf_size <= len` runs the existing loop, including a CRC failure, which still fills `msg[]` and returns 255. OMP reads those bytes on failure when the prefix looks like telemetry. That stays.

I have not seen a stock capture where a receiver sends a longer PCF than the module asked for. This is a bounds bug in the decoder, not a report that a protocol link is down. Happy to leave the patch until you want it, or to keep it local.
