# Generalized HOPDIAG Technical Specification (v4.0 Target Architecture)

**Baseline Grounding:** Grounded directly in the existing proven bench harness `hopdiag/3.4.1/` (`Multiprotocol/F35_hopdiag_core.h`, `SGF22_nrf24l01.ino`, `hdconsole.py`, `hdlab.py`, `hdadaptive.py`, `HOST_CONTROL.md`).  
**Scope:** Firmware-side separation between **generic experiment/safety/USB engine** and **protocol-profile RF adapter**, plus host-side command/log contract. **No hardware flashing or bench execution is performed here.**

---

## 1. Architectural Split: Firmware Engine vs. Protocol Adapter

In `hopdiag/3.4.1/`, `F35_hopdiag_core.h` already separates the STM32 real-time experiment state machine, statistical contrast accumulator (`Contrast`, `CVerdict`, `MIN_PAIRS`), and USB serial protocol (`service()`) from the host Python controller (`hdconsole.py` / `hdlab.py`). However, F35 RF specifics (250 kbps XN297, 5×4 channel table, 12-byte Enhanced payload, 10 ms slot cadence) are currently compiled inline.

Generalized HOPDIAG splits firmware into two clean layers:
1. **`hopdiag_engine.h` (Protocol-Agnostic Core — runs on STM32):**
   - Owns the USB serial command parser, structured line logger, bounded experiment runner (rounds, passes, condition alternation, randomized order), paired contrast statistics (`mean`, `ci95`, `ci90`, `C_INVALID / C_SIG_POS / C_SIG_NEG / C_EQUIV / C_INCONCL`), and **all hard safety interlocks**.
   - Never accesses RF registers directly; calls a compile-time or pointer-dispatched `hd_rf_adapter_t` vtable.
2. **`hd_adapter_<family>.h` (Thin Protocol Family Adapter):**
   - Implements 6 bounded primitives:
     - `init_rf(const hd_profile_t *p)` — configure chip (XN297/CC2500/CYRF6936/A7105), bitrate, CRC, scrambling, address width.
     - `set_identity(const uint8_t *id, uint8_t len, uint8_t perm_idx)` — derive channel set and hop order from active profile.
     - `tx_bind_frame(uint16_t slot)` / `tx_flight_frame(uint16_t slot, uint8_t throttle_capped, const uint8_t *sticks)`.
     - `poll_rx_reply(uint8_t *buf, uint8_t *len, int8_t *rssi)` — return ACK / telemetry / status byte if supported.
     - `power_down_rf()` — guaranteed RF silence before `service()` USB flush.

---

## 2. Preserved Hard Safety Interlocks (Non-Negotiable, Inherited from `3.4.1`)

Every interlock proven in `F35_hopdiag_core.h` MUST remain enforced inside the **firmware core** (never delegated to host Python scripts):
1. **Radio Throttle Interlock (`E_THROTTLE`):** `START` and `INIT` are refused unless the radio's physical throttle channel is at minimum.
2. **Motors-Disconnected Confirmation (`X_MOTORS_OFF`, `INIT_ACK_MS = 30000 ms`):** Operator must explicitly confirm motors are physically disconnected; confirmation expires after 30 s.
3. **Hard Throttle Ceiling (`INIT_CAP = 51` = 20% of 255; `INIT_AUTO_THR = 30` ~12% for `INIT_AUTO_MS = 600 ms`):** Compile-time `static_assert(INIT_AUTO_THR <= INIT_CAP)`; zero throttle is enforced outside an active `INIT_MS = 15000 ms` window.
4. **Explicit Activation Tracking (`enum Act { A_UNKNOWN=0, A_NOT=1, A_YES=2, A_INIT=3 }`):** Activation is **never inferred**; bind resets to `A_NOT`; link loss, re-acquisition, or controlled gap resets to `A_UNKNOWN`.
5. **Bounded Non-Blocking USB Service:** `service()` runs only after `LISTEN` with the RF radio powered down, preventing USB jitter from corrupting microsecond RF timing.

---

## 3. Host-to-Firmware Protocol Extensions

- Keep all existing `3.4.1` verbs (`status`, `set mode`, `set ident`, `start`, `stop`, `init`, `run`, `runcfg`, `next`, `auto`) 100% backward-compatible.
- Add two profile-management verbs:
  - `profile list` — lists compiled-in protocol family adapters (e.g., `sgf22_f35`, `sgf22_legacy`, `xn297_generic`).
  - `profile load <json_or_kv>` — loads bounded runtime profile parameters (channel list, bitrate, address, payload length, checksum type, cadence µs) validated against hardware limits (`E_BAD_CFG` on out-of-range values).
- Every log file records a `PROFILE_SHA256` and `PROFILE_JSON` header line so offline analyzers (`hdlab.py` / `hdadaptive.py`) remain self-describing and reproducible.
