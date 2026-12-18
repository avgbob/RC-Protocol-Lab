# Generalized SGF22-Family HOPDIAG Plan

*Basis:* Actual HOPDIAG 3.3, 3.4, and 3.4.1 source in `hopdiag/3.4.1/Multiprotocol/F35_hopdiag_core.h` (1,479 lines) and `hopdiag/3.4.1/tools/hopdiag_host/`. **(Design plan only — no firmware modified or flashed.)**

## 1. Audit of Existing HOPDIAG 3.4.1 Capabilities

| Component in `F35_hopdiag_core.h` / Host Tools | Reusable Unchanged? | What Is Currently Hardcoded to F35? |
|---|---|---|
| **USB/Serial Command Verb Parser & Machine-Readable Log Stream** (`LOG_FORMAT.md`, `hdconsole.py`, `hdlab.py`) | **100% Reusable** | Nothing F35-specific in framing, ring buffer (`RING = 128`), or `service()` chunked logging. |
| **Paired-Round Statistical Engine & Scoring** (`MIN_PAIRS = 6`, sign-flip tests, `SETTLE_SLOTS`, `MEAS_SLOTS`) | **100% Reusable** | Slot counts assume ~4 ms slots; just make `settle_slots` / `meas_slots` host-configurable. |
| **Channel-Suppression & Blackout Modes** (`Mode S` retain-one, `Mode F` blackout, `Mode E` frozen-vs-advancing, `Mode X/M` probe) | **95% Reusable** | **Gap discovered in Dec 17 run:** HOPDIAG 3.4.1 cannot suppress *only* the single anchor channel while leaving the other 3 channels active (needed for direct anchor-only loss testing). Adding a 4-bit `ch_mask` verb fixes this in ~15 lines! |
| **Packet Template & Sequence Generator** | **Needs Parameterization** | Hardcoded to 9-byte F35 payload, `((slot>>1)&3C)|(slot&1)|0x80`, `10 42` trailer, 120-slot wrap. |
| **Bind & RF Address Strategy** | **Needs Parameterization** | Hardcoded to `C7 95 3C BB A5` -> `A0/A1` -> `55 id0 id1 id2 crc8`. Cannot drive Gen-1 fixed-address 12B `5B..AA 55` bind or custom `A0[1..4]` model headers. |
| **Timing Schedule** | **Needs Parameterization** | Hardcoded `PERIOD_U = 3970`, `3968/3988`, `W520/P95/D600/R700`, 2 pkts/ch. Needs configurable `pkts_per_ch` (1–4), `intra_us`, `slot_us`, `rx_win_us`. |
| **Telemetry / ACK Decoder** | **Needs Parameterization** | Hardcoded to 1-byte Enhanced payload (`len == 1`). Needs selectable `0B ACK`, `1B status`, `3B legacy (id0 id1 flag)`, or `raw hex pass-through`. |

---

## 2. Minimal Parameterization (One `hd_profile_t` Struct + 4 New Host Verbs)

Instead of rebuilding diagnostic firmware for every new aircraft (e.g., V214 P-51D, A160, ParkTen F22S, FMS T28), add **one runtime-configurable `hd_profile_t` struct** (~40 bytes RAM) set over USB serial before starting a session:
1. `PROF <gen:1|2> <bind_ch> <plen> <enh:0|1> <pkts_per_ch> <intra_us> <slot_us> <rx_win_us>`
2. `ADDR <bind_hex5> <flight_mode:FIXED|CRC8_55|CUSTOM> [flight_hex5]`
3. `TPL <bind_hex_template> <flight_hex_template> <seq_mode:LEGACY_P1|F35_P0|CX10_INC>`
4. `MASK <4bit_ch_enable_mask>` *(enables direct anchor-only loss, e.g., `MASK 0111` drops anchor only while keeping 3 channels live — directly resolving the X1/X2 open question from Dec 17!)*

---

## 3. Programmable Investigation Workflow for a Newly Encountered Aircraft

1. **Step 1 — Passive Capture (5 min):** Run fixed-bug `XN297Dump AUTO` on the stock TX (aircraft off) -> obtain bind address, bind channel, payload length, Enhanced flag, ID bytes, and timed 4-channel order.
2. **Step 2 — Profile Load (1 min, zero reflash):** Send `PROF`, `ADDR`, `TPL` over USB to Generalized HOPDIAG.
3. **Step 3 — Bind & Row Verification (3 min):** Sweep the 5 SGF22 rows (or custom channels) and record bind ACK / flight telemetry replies -> confirms frequency table and ID-to-row rule.
4. **Step 4 — Traversal & Clock Identification (5 min):** Run paired `Mode S` (retain-one) and `Mode F` (blackout) across 4 synthetic IDs covering `sel = 0, 1, 2, 3` -> confirms receiver traversal rule and timeout/dwell clock.
5. **Step 5 — Stick & Feature Mapping (5 min, motors disconnected):** Toggle live `T` mode and sweep TREA + flag bytes -> verifies actual control-surface acceptance (never inferring control from telemetry alone).

**Result:** Cuts new-aircraft decoding from days of iterative firmware rebuilds to a **~20-minute programmable bench session** with zero reflashing!
