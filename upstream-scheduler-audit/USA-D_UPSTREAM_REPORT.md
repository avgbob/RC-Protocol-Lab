# XN297_ReadEnhancedPayload: received length is not checked against the requested length

**File:** `Multiprotocol/XN297_EMU.ino`, `XN297_ReadEnhancedPayload()`
**Checked at:** `bcf063c` (master, 2026-12-21)
**Present since:** `9356e765` (2021-08-25)
**Severity:** low. Found by code review and host tests. I have no capture of a protocol failing because of it.

## Problem

The function reads `len + 4` bytes (CRC on) into `buffer[32]`, then uses the length field of the received frame, `pcf_size`, to decode the payload and locate the CRC. That field is only checked against 32, never against `len`:

```c
pcf_size = XN297_unscramble_crc(buffer[0]) >> 1;
if(pcf_size>32)
	return 255;
```

The CRC uses `buffer[pcf_size+3]`, which was received only if `pcf_size <= len`. When a frame's length field is larger than `len`, for example because of noise:

- **The CRC check uses uninitialized stack bytes**, so the result can depend on what was on the stack.
- **`msg[]` is written past `len`**, before the CRC is checked. Current callers use buffers of at least 32 bytes, so this does not overflow them.
- **With `pcf_size` 29 to 32, the read goes past the end of `buffer[32]`.** No current caller requests more than 26 bytes, so all of them are exposed to this.

`9356e765` changed the loop and CRC indexes from `len` to `pcf_size`. That is needed for frames shorter than `len`; only the upper bound is missing.

## Proposed fix

```diff
-	for(uint8_t i=0; i< pcf_size; i++)
+	for(uint8_t i=0; i< pcf_size && i<len; i++)
 	{	// payload is shifted by 2 bits: unscramble with bits 29..22 of the next scramble bits
 		msg[i] = bit_reverse(((buffer[i+1] << 2) | (buffer[i+2] >> 6)) ^ (xn297_lfsr >> 22));
 		XN297_unscramble_crc(buffer[i+1]);
 	}
+	if(pcf_size>len)
+		return 255;								// Longer than requested: rest of payload and CRC not received
 	crc16_update( (buffer[pcf_size+1] ^ (xn297_lfsr >> 24)) & 0xc0, 2);
```

Two simpler checks would change existing protocols:

- **Requiring `pcf_size == len`** rejects valid short frames: SGF22 (3 bytes, `len` 12), REALACC WLV8TX (3, `len` 6) and XERALL (0, `len` 10).
- **Returning 255 before the loop** affects OMP, which still reads the voltage from `packet_in` when the CRC fails. If only the length field is corrupted, it would find the previous packet's voltage there. The fix above still decodes the first `len` bytes.

## Tests

Run on a PC, using the functions extracted unmodified from `bcf063c`, with the NRF24L01 read replaced by a stub, CRC and scrambling on, and a 5-byte address.

| Test | Current | With fix |
|---|---|---|
| Length field 29, 31, 32 with `len` 16 (AddressSanitizer) | stack-buffer-overflow read | returns 255 |
| Valid 9-byte frame read with `len` 8 (Valgrind) | return value depends on uninitialized memory | returns 255, no errors |
| OMP frame with length field changed from 16 to 17 | returns 255, voltage bytes decoded | same |
| 75,600 frames with length <= `len`, half with one bit flipped | reference | identical returns and `msg[]` |
| Every length field above `len`, for `len` 0 to 26 | writes past `len` in 513 of 3,078 cases | none, all return 255 |

Not tested: a build for the module, real hardware, and the CC2500 read path, which requests the same number of bytes.
