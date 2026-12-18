# Uncertainty-Aware Passive-to-Active Reverse-Engineering Automation

**Goal:** Design a principled, uncertainty-aware workflow that transitions from passive RF capture to bounded active bench probing without false confidence, unsafe motor actuation, or overfitting.

---

## 1. Two-Phase Pipeline Architecture

### Phase A: Passive Stock-TX Capture & Hypothesis Generator (Host-Side, Zero RF TX)
1. **Input:** Raw nRF24/XN297 promiscuous dump or SDR IQ capture of stock TX during bind + stick/switch sweeps.
2. **Automated Inference Modules (all emit posterior confidence + explicit `UNKNOWN` flags):**
   - **PHY Classifier:** Locks bitrate (250k/1M/2M), scrambling, CRC-16, Enhanced flag, and payload length.
   - **Channel-Set Extractor:** Clusters observed RF channels; scores exact match against known family LUTs (e.g., `rf_ch[5][4]`) vs. novel channel set.
   - **Checksum / CRC-8 Solver:** Tests standard byte-sum and all 256 CRC-8 polynomials/init values across ≥20 distinct frames; requires **0 false negatives** and **< 10^-6** random collision probability before declaring a match.
   - **Stick / Switch Correlation:** Correlates monotonic byte changes during operator stick sweeps to infer TREA byte offsets, polarity, and flag bitmasks.
3. **Gate to Phase B (Hard Preconditions):**
   - Phase B **cannot start** unless (a) PHY + payload length + checksum are locked with 0 frame errors on passive capture, (b) bind address and at least one bind channel are confirmed, and (c) operator confirms **motors physically disconnected** (`X_MOTORS_OFF`).

### Phase B: Uncertainty-Aware Active Discriminator (Closed-Loop via `hdlab.py` + `hdadaptive.py`)
1. **Hypothesis Space `H`:** Maintains an explicit discrete set of surviving receiver models (e.g., 6 hop permutations × 4 selector rules × 2 row-index rules = 48 models).
2. **Expected Information Gain (EIG) Experiment Selection:**
   - At each step, `hdadaptive.py` selects the next bounded experiment `e*` (identity + condition contrast) that maximizes expected Shannon entropy reduction over surviving models `H`, **subject to observability**:
   - **Observable-RX Path (Enhanced ACK / Telemetry present, e.g., F35):** Automated closed-loop contrasts via RX reply rate / status byte (exact `3.4.1` `Contrast` / `CVerdict` engine).
   - **One-Way / Blind-RX Path (No RF ACK, e.g., CX-10 / legacy one-way planes):** Automation **cannot** score link quality from RF alone; the loop explicitly pauses for a binary operator/camera/servo-pulse observation (`servo_moved? YES/NO`) or an external logic-analyzer / servo-PWM tap on the RX board.
3. **Stopping Rules & Anti-Overfitting Guards:**
   - **Separate Discovery vs. Confirmation:** Any model selected adaptively during exploration MUST pass a **frozen, pre-declared prospective confirmation run** on unseen synthetic TX IDs before being promoted to `[MEASURED]`.
   - **Hard Abstention:** If `C_INVALID` or `C_INCONCL` occurs (e.g., RF interference, low pair count `n < MIN_PAIRS`, or lost activation `A_UNKNOWN`), the loop **halts and flags uncertainty** rather than guessing.
