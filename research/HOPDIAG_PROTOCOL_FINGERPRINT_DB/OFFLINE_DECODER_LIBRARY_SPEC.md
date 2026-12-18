# Offline RF Bitstream Decoder Library Specification

## 1. Overview

`hopdiag_fingerprints.decoders` provides a pure-Python, hardware-independent library of RF framing, scrambling, bit-alignment, and CRC decoders extracted directly from pinned upstream MultiProtocol (`85810ab2a5cf90950368b2d89505864676cbc62d`). Every decoder operates offline on arbitrary raw byte/bit streams across **all 8 bit alignments (`shift = 0..7`)** without requiring the original RF transceiver.

## 2. Implemented Modules & Verified Parameters

| Module | Framing / Algorithm | Exact Upstream Reference | Verified Across 8 Bit Shifts |
|---|---|---|---|
| `bitstream.py` | Arbitrary bit shift (`0..7`), `bit_reverse`, bit inversion, repeating-byte alignment finder | `Convert.ino` | Yes |
| `checksums.py` | `crc8`, `crc16` (arbitrary poly/init/xorout/refin/refout), `crc16_update_bits`, `sum8`, `neg_sum8`, `xor8`, `nibble_sum8`, `fletcher16` | `Multiprotocol.ino`, `SGF22_nrf24l01.ino`, `FQ777_nrf24l01.ino` | Yes |
| `nrf24.py` | Native NRF24 ShockBurst (SB) & Enhanced ShockBurst (ESB, 9-bit PCF: 6b len, 2b PID, 1b NO_ACK, CRC-8/16 over addr+PCF+payload) | `NRF24l01_SPI.ino`, `NRF250K_EMU.ino` | Yes (0..7) |
| `xn297.py` | XN297 normal & XN297L enhanced: preamble `71 0F 55`, LFSR `x^7+x^3+1` seed `0x71` (`E3 B1 4B EA 85...`), CRC-16 `0x1021` init `0xFFFF` xorout `0xFFFF`, `xn297_crc_xorout`, bit-reversal | `XN297_EMU.ino`, `iface_xn297.h` | Yes (0..7) |
| `ssv7241_bk2425.py` | SSV7241 (`ssv_pack_dpl` / `ssv_unpack_dpl`, 30-byte `ssv_xor[]`, CRC-16 init `0x3C18` over 7-byte bit-shifted header + payload, 9-bit PCF) & BK2425 ESB | `FQ777_nrf24l01.ino` | Yes (0..7) + CRC corruption rejection |
| `hs6200.py` | HS6200 (addr + 2 guard bytes + 9-bit PCF + `HS6200_scramble[]` + CRC-16 init `0xFFFF`) | `HS6200_EMU.ino` | Yes (0..7) |
| `lt8900.py` | LT8900/LT8910/LT8920 (preamble + bit-reversed sync word + 4..18b trailer + optional length byte + CRC-16 + bit-reversal) | `NRF24l01_SPI.ino` (LT8900 layer) | Yes (0..7) |
| `cc2500_a7105_cyrf.py` | CC2500 (TI PN9 `x^9+x^5+1` init `0x1FF`, prefix `FF E1 1D 9A ED`, CRC-16 `0x8005`), A7105 (4-byte ID code, 7-bit whitening `x^7+x^4+1`, CRC-16), CYRF6936 (8DR 64-chip PN correlation + CRC-16 `0x8005`) | `CC2500_SPI.ino`, `A7105_SPI.ino`, `CYRF6936_SPI.ino` | Yes (0..7 + 2-chip error resilience for CYRF) |

## 3. Unified Dispatch API

```python
from hopdiag_fingerprints import decode_bitstream
frames = decode_bitstream(raw_bytes, "ssv7241", addr_reg=bytes([0xE7, 0xE7, 0xE7, 0xE7, 0x67]))
```
