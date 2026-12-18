# P-51D / A160 Minimum Bench Test Plan (Pre-Hardware Protocol)

**Status:** Planning Artifact Only (No bench experiments or hardware flashing initiated).  
**Goal:** Resolve the 4 untestable/ambiguous predictions from `P51_A160_PREDICTION_SCORING.md` using the **minimum number of safe, bounded bench measurements** if/when a P-51D or A160 stock TX/RX pair is placed on the bench.

---

## 1. Safety Prerequisites
- **Propeller removed / motor physically disconnected** before any power-up or active TX test.
- Passive RF capture first (no active transmission until bind address, bitrate, and payload length are confirmed).

---

## 2. Minimum 4-Step Resolution Sequence

| Step | Target Unknown | Method | Minimum Data Needed | Decisive Pass / Fail Criterion |
|---|---|---|---|---|
| **Step 1: Passive Stock-TX Sniff (Bind + Flight)** | Bitrate (1M vs 250k), Enhanced flag, payload length, bind address, CRC-8 polynomial, stick/switch byte map | nRF24 / MultiProtocol Scanner or SDR capture of stock TX during power-on bind + 10 s flight while moving T/R/E/A + switches | 1 bind burst + 50 flight packets + 1 sweep per stick/switch | **Pass (SGF22-like):** 12-byte payload, TREA in bytes 0–3, CRC-8 matches `0x07`/`0x8D`/`0xB3` or sum. **Fail:** Different framing/chip -> exit SGF22 family. |
| **Step 2: Channel-Set Check (2+ TX IDs)** | Whether hopping channels come from `rf_ch[5][4]` and which ID byte selects row (`id[0] % 5` vs `id[3] % 5`) | Sniff stock TX channels; then transmit bind with 1–2 synthetic IDs having different `id[0] % 5` and `id[3] % 5` | Active channel set for 2 distinct IDs | **Pass:** All 4 channels match `rf_ch[row][0..3]`. **Fail:** Channels outside `rf_ch[5][4]` -> new channel table required. |
| **Step 3: 4-Selector Traversal Probe (`sel ∈ {0,1,2,3}`)** | Whether P-51D/A160 RX implements `sel = (id[2]+id[3]) % 4` | Bind RX to 4 synthetic TX IDs (1 per `sel ∈ {0,1,2,3}`), run bounded active hop-order contrast (HOPDIAG Stage 1/2) | 4 identities × 6–10 rounds (motor disconnected, zero throttle) | **Pass:** All 4 identities lock/respond strongest on predicted permutation (`p = 7.72 × 10^-4` prospective). **Fail:** Any `sel` favors a different permutation -> document variant rule. |
| **Step 4: Transport / Telemetry Check** | Legacy one-way vs. F35 Enhanced-ACK bind/telemetry | Inspect RX ACK payload / status byte during bind and flight | 1 bind handshake + 5 s linked steady-state | Determines whether subtype attaches to legacy `SGF22_DATA1` or F35 Enhanced state machine inside `Arch B`. |

---

## 3. Expected Bench Effort
- **Steps 1–2 (Passive + Channel Check):** ~20–30 minutes once hardware is on the bench.
- **Steps 3–4 (Active 4-ID Traversal + Telemetry):** ~25–40 minutes with Stage 1 Generalized HOPDIAG.
- **Total:** **~45–70 minutes** for complete, publication-grade characterization of P-51D or A160.
