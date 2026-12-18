# Unified Implementation Design

*Supporting benchmark:* `experiments/compile_size/`, `data/compile_size_results.json`.

## 1. What Can Be Shared vs. What Must Stay Separate

| Subsystem | Shareable Across Gen-1 & Gen-2? | Rationale `[DERIVED]` |
|---|---|---|
| **5×4 Hop Table + `sum8 % 5` + `mod-4` Permuter** | **YES** (`sgf22_compute_hops(sum, apply_mod4)`) | Identical math across F22, F22S, J20, T28, F35 (CX10 overrides with 2-entry fixed table). |
| **RF Base Init (`XN297_Configure`, `C7 95 3C BB A5`, `bind_chan[]`)** | **YES** (`sgf22_rf_init_common(rx_len)`) | 100% identical PHY and bind address across all 6 subprotocols. |
| **TREA 8-bit Stick Packer** | **YES** (`sgf22_pack_trea(dst)`) | Identical order and `convert_channel_8b()` calls (offset `+4` legacy, `+1` F35). |
| **Telemetry Watchdog & Cooldown Tracker** | **YES** (`sgf22_telem_update/tick`) | Both Gen-1 (3B) and Gen-2 (1B) track `v_lipo1` low-batt + 252-packet loss timeout + keepalive/cooldown. |
| **Transport & Bind State Machine (ISR Callback)** | **NO (keep 2 compact engines)** | Gen-1 is an open-loop 3-resend burst (11.95 ms) with fixed address; Gen-2 F35 is a closed-loop `TX_DS`-polled half-duplex `A0/A1` + 700 µs RX-window engine (3.97 ms). Merging them adds branches inside the timing-critical ISR and *increases* flash! |
| **Mode / Feature Flag Encoding** | **PARTIAL** | 3-position CH5 masks and trailer bytes fit tiny tables; CX10 rate switches and F35 `seq_high` latch are cleaner as small dedicated branches. |

---

## 2. Three Competing Architectures Compared

### Architecture A — Existing MultiProtocol V13 (`SGF22_nrf24l01.ino`)
- Separate `SGF22_init` / `SGF22_callback` and `F35_init` / `F35_callback`, sharing only `SGF22_set_hops()` and `SGF22_RF_init()`.
- Pros: Zero regression risk to legacy subprotocols; zero extra ISR indirection; already bench-verified (5/5 Stage 1 pass).
- Cons: Duplicates TREA stick packing, telemetry watchdog/age logic, and `F35_set_hops` temporary-buffer copy.

### Architecture B — Shared Helpers + Separate Legacy & F35 Transport Engines **(RECOMMENDED)**
- Extracts 4 tiny static helpers (`sgf22_compute_hops`, `sgf22_pack_trea`, `sgf22_rf_init_common`, `sgf22_telem_reset/update/tick`) while keeping `archB_legacy_cb()` and `archB_f35_cb()` as separate, flat, zero-indirection state machines.
- If a **second** Gen-2 aircraft (e.g., V214 P-51D) is later captured and differs only in bind channel, `A0[1..4]` bytes, or CH5/CH6 masks, a compact ~16-byte `f35_gen2_cfg_t` descriptor can be added *exclusively* inside the Gen-2 engine without touching Gen-1!

### Architecture C — Fully Parameterized Declarative Profile Engine
- One `static const sgf22_profile_t PROFILES[6]` table (~22 bytes/entry -> 132+ B `.rodata`) driving a unified `archC_init()` and `archC_callback()`.
- **Proposed Profile Struct (evaluated in `experiments/compile_size/arch_c_profile_engine.c`):**
```c
typedef struct {
    uint8_t  bind_ch, addr_mode, bind_mode, hop_mode;
    uint8_t  payload_len, enhanced, pkts_per_ch, hdr_offset;
    uint8_t  flags_mode, ch5_high_mask, ch5_mid_mask, ch10_mask;
    uint8_t  telem_mode, trailer0, trailer1;
    uint16_t slot_period_us, intra_period_us, bind_period_us;
} sgf22_profile_t;
```
- **Adversarial Finding `[MEASURED]`:** With 6 subprotocols (5 Gen-1 + 1 Gen-2), Arch C **loses** to both Arch A and Arch B on flash, RAM, and ISR branching! It only breaks even if 3+ distinct Gen-2 transport variants eventually materialize.

---

## 3. Clean Pseudocode for Recommended Architecture B

```c
// Shared once-at-init math (used by both Gen-1 and Gen-2)
void sgf22_compute_hops(uint8_t sum, bool apply_mod4) {
    const uint8_t *row = HOP_TBL[sum % 5];
    const uint8_t *ord = apply_mod4 ? MOD4_ORD[sum & 3] : MOD4_ORD[0];
    for (uint8_t i = 0; i < 4; ++i)
        hopping_frequency[i] = row[ord[i]];
}

// Note: Do NOT enable apply_mod4 on Gen-1 legacy subprotocols until sel 1/2
// non-F35 stock captures or receiver bench tests confirm Gen-1 RX compatibility!
```
