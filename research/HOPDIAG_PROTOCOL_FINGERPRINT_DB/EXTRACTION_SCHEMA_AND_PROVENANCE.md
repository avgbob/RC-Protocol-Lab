# Extraction Schema and Source Provenance Specification

## 1. Epistemic Status Taxonomy

Every single extracted feature in `database/protocol_fingerprints.json` is wrapped in a `FeatureField` object:

```json
{
  "value": "<structured value>",
  "status": "CONFIRMED_CONSTANT | RUNTIME_GENERATED | IMPLEMENTATION_ASSUMPTION | UNKNOWN",
  "provenance": [
    {
      "commit": "85810ab2a5cf90950368b2d89505864676cbc62d",
      "file": "Multiprotocol/FQ777_nrf24l01.ino",
      "line": 44,
      "function": "<file-scope>",
      "snippet": "const uint8_t ssv_xor[] = {0x80,0x44,0x64,..."
    }
  ],
  "notes": ""
}
```

### Feature Status Definitions
- **`CONFIRMED_CONSTANT`**: Directly encoded literal, register constant, macro expression, or lookup table verified in the pinned source file.
- **`RUNTIME_GENERATED`**: Derived dynamically at runtime from `MProtocol_id`, `rx_tx_addr[]`, `RX_num`, or per-model state.
- **`IMPLEMENTATION_ASSUMPTION`**: Default chipset behavior or TX-side assumption inferred from driver initialization (e.g., `NRF24L01_Initialize()` defaulting to 1 Mbps when no `SetBitrate` call overrides it, or TX-side observation of RX recovery).
- **`UNKNOWN`**: Not determinable from TX source code alone (e.g., internal RX timeout/recovery state machine when no RX capture or firmware dump exists).

## 2. All 18 Structured Feature Groups Extracted per Protocol

1. `rf_chipset`: Physical transceiver switch (`SW_NRF`, `SW_CC2500`, `SW_A7105`, `SW_CYRF`, `SW_SX1276`, or dual-chip `NRF24L01_OR_CC2500`).
2. `emulated_chipset`: On-air framing layer (`XN297`, `XN297L_ENHANCED`, `NRF24_SB`, `NRF24_ESB`, `SSV7241`, `BK2425_COMPAT`, `HS6200`, `LT8900`, `RF2500`, `NRF250K_EMU`, `CC2500_NATIVE`, `A7105_NATIVE`, `CYRF6936_NATIVE`, `SX1276_LORA`).
3. `modulation_phy`: Modulation format, bitrates (kbps), and CC2500-register-decoded deviation (kHz) and RX channel bandwidth (kHz) using `FXOSC = 26 MHz`.
4. `preamble_sync`: Preamble bytes/pattern, sync word, or A7105 4-byte ID code / CYRF SOP PN code.
5. `addresses`: Static bind/sync address arrays (exact hex) and flight-address construction mode (`STATIC_ADDRESS` vs `RUNTIME_RX_TX_ADDR`).
6. `identity`: Identity length in bytes, derivation sources (`MProtocol_id`, `rx_tx_addr`, `RX_num`), and ID checksum/CRC presence.
7. `binding`: Bind procedure (`AUTOBIND_ON_INIT` vs `MANUAL_BIND_FLAG`), bind channels/frequencies (MHz), and `BIND_COUNT`.
8. `frequency_hopping`: Hopping algorithm classification (`STATIC_TABLE_CYCLIC`, `PER_ID_DERIVED_TABLE`, `LINEAR_OR_MODULAR_HOP`, `SINGLE_CHANNEL`), unique channels, MHz equivalents, and named tables.
9. `packet_timing`: Packet/payload lengths (bytes) and callback transmission intervals (`periods_us`) parsed from macros and `return` statements in the protocol's callback function.
10. `burst_dwell`: Consecutive `WritePayload` calls per callback (e.g., `3` in `FQ777_nrf24l01.ino`) and repeat/dwell logic indicators.
11. `packet_framing_pid_seq`: Framing family, PID usage, and sequence/packet counter usage.
12. `bit_ordering_alignment`: MSB/LSB ordering, `bit_reverse()` usage, and 9-bit PCF 1-bit packing shift indicator.
13. `whitening_scrambling`: XN297 LFSR (`x^7 + x^3 + 1`, seed `0x71`), SSV7241 30-byte `ssv_xor[]`, HS6200 `HS6200_scramble[]`, RF2500 `RF2500_scramble[]`, CC2500 TI PN9 (`PKTCTRL0` bit 6), A7105 hardware whitening, CYRF DSSS PN codes, or custom XOR tables.
14. `crc_checksum`: Hardware CRC-8/CRC-16, XN297 CRC-16 (`0x1021`), SSV7241 CRC-16 (init `0x3C18`), CC2500 CRC-16 (`0x8005`), software CRC, and application-level `sum8`/`xor8` checksums.
15. `error_correction`: FEC, Manchester, RF2500 4x redundant encoding, CYRF DSSS spreading, and packet burst repetition.
16. `control_fields`: Extracted `convert_channel_*` and `Channel_data[]` call counts and sample mappings.
17. `telemetry`: Telemetry support flags and `SetTxRxMode(RX_EN)` turnaround detection.
18. `receiver_sync_recovery`: Observed TX-side behaviors (autobind, failsafe, bidirectional RX turnaround, enhanced PID/ACK) explicitly distinguished from `UNKNOWN_FROM_TX_FIRMWARE_ALONE` for internal RX timeout/recovery.

## 3. Regeneration Command

```bash
python3 -m hopdiag_fingerprints.cli extract \
  --upstream-dir /path/to/DIY-Multiprotocol-TX-Module \
  --out-dir database
```
