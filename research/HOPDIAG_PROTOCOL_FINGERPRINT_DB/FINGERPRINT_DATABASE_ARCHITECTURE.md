# HOPDIAG — Automated Protocol Fingerprint Database Architecture

## 1. Purpose & Design Philosophy

The HOPDIAG Protocol Fingerprint Database is a **deterministic, machine-readable, zero-AI RF protocol knowledge base** automatically extracted from upstream `pascallanger/DIY-Multiprotocol-TX-Module` (pinned commit `85810ab2a5cf90950368b2d89505864676cbc62d`).

Its goal is not merely identifying already-implemented protocols. It is designed to uncover:
- **Shared RF physical layers and emulated chipsets** (e.g., XN297/XN297L, SSV7241, BK2425, HS6200, LT8900, RF2500, NRF250K, CC2500, A7105, CYRF6936, SX1276),
- **Shared framing conventions** (preamble/sync words, 9-bit ESB-like Packet Control Fields, bit-reversal, 1-bit packing shifts),
- **Shared encoding and integrity mechanisms** (LFSR whitening, static XOR tables, CRC-16 polynomials/init seeds, modular application checksums), and
- **Probable protocol ancestry** in previously unknown transmitters — while **never forcing a match** when observations are incomplete or contradictory.

## 2. System Architecture

```
Upstream DIY-Multiprotocol-TX-Module (read-only, pinned SHA)
        │
        ▼
[1] hopdiag_fingerprints.extractor
    ├── Parses Multi_Protos.ino & Multiprotocol.h (canonical registry + subtypes)
    ├── Static-analyzes every *_nrf24l01.ino, *_cc2500.ino, *_a7105.ino,
    │   *_cyrf6936.ino, *_ccnrf.ino, *_sx1276.ino, CABELL_nrf224l01.ino
    ├── Tags every feature with epistemic status + {commit, file, line, function}
    └── Emits byte-deterministic JSON + CSV + summary
        │
        ▼
[2] database/protocol_fingerprints.{json,csv} (versioned, schema 1.0.0)
        │
        ├──────────────────────────────┐
        ▼                              ▼
[3] hopdiag_fingerprints.decoders   [4] hopdiag_fingerprints.similarity
    (Offline bitstream decoders:        (Deterministic ranking of protocols AND
     NRF24 SB/ESB, XN297/L, SSV7241,     RF framing families; missing != contradiction;
     BK2425, HS6200, LT8900, CC2500,     never forces match; proposes next
     A7105, CYRF6936, checksums)         distinguishing acquisition)
        │                              │
        └──────────────┬───────────────┘
                       ▼
[5] hopdiag_fingerprints.api & cli  ──► HOPDIAG / HOPDIAG-NG Planner (zero LLM)
```

## 3. Coverage Summary (Pinned Upstream `85810ab2a5cf90950368b2d89505864676cbc62d`)

| Metric | Measured Value |
|---|---|
| Schema Version | `1.0.0` |
| Total Protocols Extracted | **107** |
| Total Subtype Records (incl. single-default protocols) | **280** |
| Explicit Subtypes (`nbrSubProto > 0`) | **242** |
| External Python Dependencies | **0** (pure Python 3 standard library) |

### Breakdown by Physical RF Chipset
| RF Chipset | Protocol Count |
|---|---:|
| `NRF24L01` | 46 |
| `CC2500` | 19 |
| `NRF24L01_OR_CC2500` (`*_ccnrf.ino`) | 17 |
| `CYRF6936` | 13 |
| `A7105` | 9 |
| `SX1276` | 2 |
| `NONE_UTILITY` (`PROTO_CONFIG`) | 1 |

### Breakdown by Emulated / On-Air Framing Chipset
| Emulated / On-Air Chipset | Protocol Count |
|---|---:|
| `XN297` | 31 |
| `CC2500_NATIVE` | 17 |
| `XN297L_ENHANCED` | 11 |
| `NRF24_SB` | 10 |
| `A7105_NATIVE` | 9 |
| `CYRF6936_NATIVE` | 9 |
| `NRF24_ESB` | 7 |
| `NRF250K_EMU` | 3 |
| `RF2500` | 2 |
| `SX1276_LORA` | 2 |
| `HS6200` | 1 |
| `LT8900` | 1 |
| `SSV7241` | 1 |
| `UNKNOWN` (utility) | 1 |

## 4. Non-Modification & Reproducibility Guarantees
- Read-only consumption of upstream `DIY-Multiprotocol-TX-Module`.
- Zero changes to `main`, production MultiProtocol firmware, or Claude's HOPDIAG / HOPDIAG-NG firmware.
- Deterministic JSON (`sort_keys=True`) and CSV output verified byte-identical across repeated runs.
