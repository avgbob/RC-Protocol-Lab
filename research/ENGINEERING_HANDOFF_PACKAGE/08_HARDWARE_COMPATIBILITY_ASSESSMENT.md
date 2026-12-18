# 08 — Hardware Compatibility Assessment (Analytical Only — No Firmware)

**Scope Notice:** This assessment is strictly analytical and based on passive RF observations and published transceiver silicon specifications. **No transmitter firmware, radio-register driver, or flashing procedure is provided.**

---

## 1. Required Transceiver PHY & Packet Envelope (`MEASURED` / `DERIVED`)

| Requirement | Value | Epistemic Status |
|---|---|---|
| Frequency Band & Grid | `2400–2483.5 MHz`, `1 MHz` integer channel steps (`CH50..CH81` observed) | `MEASURED` |
| Modulation & Bitrate | `250 kbps` 2-FSK / 2-GFSK | `MEASURED` |
| Preamble | At least 1 byte `0xAA` immediately before sync | `MEASURED` (exact length >1B `INFERRED`/`UNRESOLVED`) |
| Sync / Address Word | 40-bit (5-byte) `E6 E7 E7 E7 E7` | `MEASURED` / `DERIVED` |
| Coded Payload Length | `30 bytes` (`240 bits`) fixed, `0` trellis terminator bytes | `MEASURED` / `DERIVED` |
| Link-Layer Coding | `K=3 (7,5)` FEC -> `4×4` interleaver -> bit-reversed TI CC2500 PN9 XOR | `DERIVED` |
| Integrity Checks | Outer `CRC-16/CCITT` over `SYNC_5B || pt[0:13]`; inner `CRC-16/MODBUS` over `pt[5:12]` (TX only) | `DERIVED` |

---

## 2. Transceiver Silicon Compatibility Matrix

| Transceiver Family | PHY (`250 kbps` 2-FSK, 1 MHz ISM) | Hardware FEC / PN9 / CRC Native Match? | Raw / Unencoded FIFO Compatibility (Software-Encoded 30B) | Assessment & Epistemic Status |
|---|---|---|---|---|
| **nRF24L01+ / Beken BK242x / XN297-class** | **YES** (`250 kbps` GFSK, 1 MHz steps) | **NO** (no hardware FEC/PN9; native 5B address & CCITT CRC structure matches wire framing) | **YES — Cleanest Analytical Fit** (`30B` fits inside `32B` hardware FIFO with `5B` address `E6 E7 E7 E7 E7` + `1B AA` preamble, hardware CRC disabled) | **`DERIVED`** — Notably, all HOPDIAG passive captures used `nrf250k` raw mode. Exact frequency-deviation tolerance across clones is `INFERRED`/`UNRESOLVED`. |
| **TI CC2500** | **YES** (`250 kbps` 2-FSK/GFSK, flexible synth) | **NO — Hardware FEC/Whitening/CRC INCOMPATIBLE** (see Section 3) | **YES (Raw FIFO Mode)** — Hardware FEC, whitening, and CRC must be disabled; `16-bit` sync + remaining sync bytes + `30B` pre-encoded payload fit within the `64B` FIFO | **`DERIVED`** — Silicon cannot generate this wire format natively, but raw unencoded FIFO can represent the exact bitstream. |
| **TI CC2652P / Multi-Standard 2.4 GHz SoC** | **YES** (`250 kbps` 2-GFSK) | **NO** (software-encoded 30B) | **YES** (raw 36-byte frame `AA + E6E7E7E7E7 + 30B`) | **`DERIVED`** — Used in bench passive capture hardware. |
| **A7105** | **NO / Poor Fit** (native 500 kbps GFSK; 250 kbps non-standard) | **NO** | **Incompatible / Unverified** | **`DERIVED`** — Not suited for 250 kbps 2-FSK without non-standard workarounds. |
| **CYRF6936** | **NO** (DSSS / 1 Mbps GFSK architecture) | **NO** | **Incompatible** | **`DERIVED`** — Incompatible PHY modulation and framing. |

---

## 3. Why TI CC2500 Hardware FEC/Whitening/CRC Cannot Natively Reproduce This Protocol (`DERIVED`)

Verified directly against TI SWRS040C §15–16 and DN504 (`CC2500_HARDWARE_AND_VERIFICATION_AUDIT.md`):

1. **Reversed Whitening Order:** CC2500 silicon whitens plaintext *before* FEC/interleaving on TX; this protocol whitens *after* FEC and `4×4` interleaving.
2. **Bit-Reversed PN9:** CC2500 outputs MSB-first PN9 (`FF E1 1D 9A...`); this protocol XORs with bytewise bit-reversed PN9 (`FF 87 B8 59...`).
3. **Zero Trellis Terminator Bytes:** CC2500 hardware FEC requires 2 trailing zero terminator bytes; this protocol terminates at 30 coded bytes (0 terminator bytes).
4. **40-Bit Sync Word & Outer CRC-16:** CC2500 supports 16/32-bit sync and payload-only `0x8005` CRC; this protocol uses 40-bit `E6 E7 E7 E7 E7` and `CRC-16/CCITT` (`0x1021`) covering `SYNC_5B || pt[0:13]`.
5. **Matching Stages Only:** Only the rate-1/2 `K=3 (7,5)` trellis and `4×4` bit-matrix interleaver match CC2500 silicon.

---

## 4. 4-in-1 MultiProtocol Module Hardware Considerations (`INFERRED` / `UNRESOLVED`)

- Standard 4-in-1 MultiProtocol modules include **CC2500** and **nRF24L01+/BK2425** transceivers on-board (`MEASURED` platform architecture).
- Analytically, the **nRF24L01+/BK2425** radio path is the closest native PHY match (`250 kbps` 2-GFSK, 5-byte address, 1-byte `0xAA` preamble, 32-byte FIFO), while **CC2500** in raw unencoded FIFO mode is a secondary analytical candidate (`DERIVED`).
- **What Remains `UNRESOLVED` Before Any Active Hardware TX Work Could Ever Be Evaluated:**
  1. `TX_ID` power-cycle persistence and solo-TX boot pairing state (`E6_TX2_RESTART`).
  2. `TX2` CH51 operational vs RX bind collision behavior (`E7_PAIR_TX2_RX2`).
  3. Cross-pairing & factory-lock behavior (`E9_CROSSPAIR_TX2_RX3`).
  4. Out-of-sample validation on sealed `TX4`/`RX4` (`E10_HELDOUT_TX4_RX4`).
  5. Exact operational hop-channel visit order, full-cycle dwell timing, and complete `pt[9..11]` switch/gyro/trim bit mapping.
  6. Exact frequency deviation (`Δf`) and preamble length tolerance of the stock aircraft receiver (`UNRESOLVED`).
