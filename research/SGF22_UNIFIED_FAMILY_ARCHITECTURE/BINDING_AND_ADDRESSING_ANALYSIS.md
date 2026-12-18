# Binding and Addressing Analysis

*Supporting data:* `SGF22_nrf24l01.ino`, `PROTOCOL_FIELD_COMPARISON.csv`, `data/family_packets_and_timing.json`.

## 1. Bind vs. Flight Addressing Matrix `[MEASURED]`

| Variant | Bind RF Address | Bind Ch | Bind Protocol | Flight RF Address | ID Acceptance & Reconnection |
|---|---|---|---|---|---|
| **SG F22** | `C7 95 3C BB A5` | `78` | Timed 50× 12B unacked (`5B ... AA 55`) | `C7 95 3C BB A5` (fixed) | Autobind on every power-up; RX filters 2B ID in payload `[2..3]` |
| **ParkTen F22S** | `C7 95 3C BB A5` | `10` | Timed 50× 12B unacked (`61 ... AA 55`) | `C7 95 3C BB A5` (fixed) | Same as F22 |
| **KF700 J20** | `C7 95 3C BB A5` | `28` | Timed 50× 12B unacked (`5E ... AA 55`) | `C7 95 3C BB A5` (fixed) | Same as F22 |
| **FMS T28** | `C7 95 3C BB A5` | `28` | Timed 50× 12B unacked (`61 ... AA 55`) | `C7 95 3C BB A5` (fixed) | Same as F22 |
| **SGF22-CX10** | `C7 95 3C BB A5` | `48` | Timed 50× 12B unacked (`C5 ... AA 55`) | `C7 95 3C BB A5` (fixed) | Non-Enhanced; RX filters 2B ID in payload `[2..3]` |
| **SAYZON F35** | `C7 95 3C BB A5` | `28` | **ACKed `A0` (8B -> 0B ACK) + 14× `A1` (8B)** | **`55 id0 id1 id2 CRC8_0x07`** | Persistent bind! Reconnects without rebind after RX power loss (~1 s) or TX power loss (instant); throttle-blip activation required after both `[MEASURED]` |

---

## 2. CRC-8 Address Generation (SAYZON F35) `[MEASURED]`

F35 flight addresses follow `[0x55, id0, id1, id2, crc8]` where `crc8` is **CRC-8/SMBUS** (`poly = 0x07, init = 0x00, xorout = 0x00, refin = false, refout = false`):
- TX1 `08 00 92` -> `55 08 00 92 14` (computed `0x14`, exact match)
- TX2 `08 00 B1` -> `55 08 00 B1 FD` (computed `0xFD`, exact match)
- RX50 `2F 00 6A` -> `55 2F 00 6A A7` (computed `0xA7`, exact match)

**Why this matters architecturally `[DERIVED]`:**
- Moving the 3-byte identity into the XN297 hardware RX pipe address with a CRC-8 guard byte lets the XN297L baseband reject foreign transmitters in hardware (zero MCU wakeups from other pilots on the same RF channel), frees 2 payload bytes, and enables **persistent binding** (normal power-up skips `A0/A1` and jumps straight to `55 id0 id1 id2 crc8`).
- Meanwhile, keeping `C7 95 3C BB A5` on CH 28 for the `A0/A1` bind handshake preserves the **exact same bind pipe** as KF700 J20 and FMS T28!

---

## 3. Can Legacy and F35 Binding Share One State Machine? `[DERIVED]`

- **Conceptually:** Both are 2-phase procedures (`BIND_PHASE -> FLIGHT_PHASE`).
- **Practically (for MCU flash & ISR simplicity):** They differ fundamentally in **scheduling and completion trigger**:
  - **Gen-1 Legacy:** Open-loop timed burst (`50 × 11.95 ms = ~600 ms`), no ACK listening during bind, same 12-byte packet builder with bit 6 (`+0x40`) set and `AA 55` trailer, same `C7 95 3C BB A5` address after bind.
  - **Gen-2 F35:** Closed-loop half-duplex `A0` TX -> poll `TX_DS` -> 700 µs RX window waiting for 0-byte Enhanced ACK -> 14× `A1` confirmation burst (`222.7 ms`) -> RF address switch to `55 id0 id1 id2 crc8`.
- **Intermediate variants:** No intermediate protocol (e.g., fixed-address `A0/A1` or unacked `55 id0 id1 id2 crc8`) has been observed in any upstream capture or MultiProtocol implementation `[MEASURED]`. `SGF22_CX10` is a *divergent* Gen-1 variant (non-Enhanced, different band/dwell), NOT an intermediate step toward F35.
