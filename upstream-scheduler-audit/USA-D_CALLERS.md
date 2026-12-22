# USA-D callers of XN297_ReadEnhancedPayload

Upstream `bcf063c`. The function is `static` in `Multiprotocol/XN297_EMU.ino`. Every call is direct. There is no function-pointer or wrapper caller. `F35_hd_read` is not in this tree.

`len` below is the second argument. With CRC on, `XN297_SetRXAddr` programs the pipe to `len + 4` bytes (PCF + payload packing + CRC), clamped to 32. `XN297_ReceivePayload` then reads `len + 4` into `uint8_t buffer[32]`.

Shared destinations, `Multiprotocol.ino`:

| Object | Size | Who writes it from this call |
|---|---|---|
| `packet_in` | 32 (`TELEMETRY_BUFFER_SIZE`) | OMP, Kamtom, UDIRC, SGF22, REALACC, XERALL, SHENQI2 |
| `packet` | 50, or 150 if `ESKY150V2_CC2500_INO` | GW008, XN297Dump |

No call passes `len > 28`, so none of them overflow `buffer[32]` on the receive copy. A decoded PCF of 29..32 still reads off the end of that array. A decoded PCF of 0..32 writes that many bytes into the destination. Both destinations are at least 32 bytes, so that write does not cross the object. It does write past `len` whenever the PCF says so, and it does that before the CRC result is known.

All nine call sites pass `XN297_CRCEN` and `XN297_SCRAMBLED`. `XN297_CRCDIS` has no caller. OMP and UDIRC are `ccnrf` (NRF24L01 or CC2500, 250 kbit). The others listed as NRF are NRF24L01 only. The two `ReadPayload` paths copy the same count; the suite round-trips both.

| Caller | File | `len` | Pipe (CRC on) | What a good frame is | Return handling |
|---|---|---|---|---|---|
| OMP | `OMP_ccnrf.ino:188` | 16 | 20 | 16-byte telemetry. Voltage at bytes 2..3 | `== 16` accepts. The `else` still reads `packet_in[0..3]` and salvages a voltage if the prefix is `01 00`. That depends on the write-before-CRC |
| Kamtom | `Kamtom_nrf24l01.ino:134` | 16 | 20 | 16-byte bind reply, `packet_in[0]==0xA0` and address bytes | `== 16` only |
| UDIRC | `UDIRC_ccnrf.ino:140` | 15 | 19 | not checked against 15 | `!= 255` is success for any size, and sets `rf_ch_num = 1` |
| SGF22 | `SGF22_nrf24l01.ino:238` | 12 | 16 | telemetry is **3** bytes, address in the first two | `== 3` only. A 12-byte PCF would not be accepted |
| GW008 | `GW008_nrf24l01.ino:99` | 15 | 19 | 15-byte bind, id at `[0]` and `[14]` | `== 15` only. Destination is `packet`, not `packet_in` |
| REALACC WLV8TX | `REALACC_nrf24l01.ino:184` | 6 | 10 | bind reply is **3** bytes (`0xB3` / `0xB5`) | `!= 3` returns immediately |
| XERALL | `XERALL_nrf24l01.ino:213` | 10 | 14 | 10-byte ack (`0x11` / `0x12`), or **empty** (`len == 0`) which pauses the transmitter | `!= 255`, then the two sizes. Other sizes are ignored after the write |
| SHENQI2 | `SHENQI2_nrf24l01.ino:123` | 8 | 12 | 8-byte bind reply | `== 8` only |
| XN297Dump | `XN297Dump_nrf24l01.ino:471,572,621` | discovered, ≤ 26 | ≤ 30 | whatever the sniffer just classified | `res++` then `if (res)`. Return 255 wraps to 0 and is a failure. Return 0 (empty success) becomes 1 and is a success. A spurious `pcf_size` in 0..32 is displayed as a valid packet of the *requested* length |

Dump's maximum request is 26, not 32. `XN297Dump_process_packet` scans `i < 30` and `packet_length` includes the address (3..5 bytes). `29 - 3 = 26`. `26 + 4 = 30`, which fits `buffer[32]`. The receive-copy overrun (`len > 28`) is not reachable from current callers. The PCF-indexed read past `buffer[32]` (`pcf_size >= 29`) does not depend on `len` and is reachable from every caller.

SGF22, REALACC and XERALL are why `len` cannot mean "the only legal size". They were added after `9356e76` and they require a shorter PCF than the pipe. A fix that rejects `pcf_size != len`, or that hardcodes the HOPDIAG limit of 1, drops those packets.
