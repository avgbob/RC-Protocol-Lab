# Protocol Ancestry Qualification (Evidence Tiers & Competing Hypotheses)

**Claim Audited:** `PROTOCOL_FAMILY_COMPARISON.md` in `6d7f3812` leaned toward describing the SGF22 family (F22, F22S, J20, CX-10, T28, F35, plus P-51D/A160) as variations of one common manufacturer protocol lineage.  
**Verdict:** **Qualified.** Existing evidence supports a **shared RF-protocol / reference-SDK lineage**, but **cannot distinguish** between a single-OEM firmware lineage and a shared chipset-vendor / RF-module reference SDK reused by multiple unrelated toy-plane factories.

---

## 1. Strict Separation of Five Evidence Levels

| Evidence Level | Epistemic Label | What Is Established Today for the SGF22 Family | What Is NOT Established |
|---|---|---|---|
| **1. Proven from Source/Capture** | `[PROVEN]` | All 6 subtypes use XN297 1 Mbps (or 250 kbps on F35) framing, the exact same 20-byte `rf_ch[5][4]` channel table (row = `id[0] % 5` or `id[3] % 5`), 12-byte TREA-first control payloads, and CRC-8 (`0x07`/`0x8D`/`0xB3` variants) or byte-sum checksums. | Does not prove all boards were coded by the same OEM engineering team. |
| **2. Strongly Supported on Tested Hardware** | `[MEASURED]` | On F35 RX#1, the 4-way traversal permutation rule `sel = (id[2]+id[3]) % 4` is prospectively confirmed across all 4 selector values (`p = 7.72 × 10^-4`, Bonferroni `M=10` bound `0.00772`). | Does not prove other F35 batches or legacy SGF22 receivers implement all 4 selector branches. |
| **3. Plausible Engineering Hypothesis** | `[HYPOTHESIS]` | **Hypothesis H1 (Single-OEM Firmware Family):** One toy-RC OEM iterated one internal firmware branch across F22 -> T28 -> F35 -> P-51D/A160.<br>**Hypothesis H2 (Shared Chipset-Vendor / Reference SDK):** Multiple independent OEMs bought turnkey XN297 / Panchip / BK2425-compatible TX/RX reference designs (or pre-programmed RF MCUs) whose SDK shipped with that exact 5×4 channel table and 12-byte TREA packet template. | **H1 and H2 are currently observationally indistinguishable** from RF captures and MultiProtocol source alone. |
| **4. Speculative** | `[SPECULATIVE]` | Exact chronological order of product releases, whether F35's 250 kbps / 120-slot scheduler was forked from F22S or from a parallel 2.4 GHz plane SDK, or whether the `(2,1) = 0x1F` channel anomaly was a deliberate Wi-Fi nudge vs. a copy-pasted typo. | Cannot be resolved without MCU markings, PCB/firmware dumps, or supply-chain documentation. |
| **5. Unverified** | `[UNVERIFIED]` | Traversal rule on `sel ∈ {0, 1, 2}` for non-F35 models (T28, J20, CX-10, F22, F22S, P-51D, A160); factory ROM table vs. arithmetic generator; whether P-51D/A160 use Enhanced ACK payloads or legacy one-way packets. | Requires targeted bench captures or RX probing. |

---

## 2. Why Distinguishing H1 (Single-OEM) vs. H2 (Reference SDK) Matters Practically

- **For MultiProtocol architecture:** **It does not matter.** Whether two protocols came from one OEM or from one chipset vendor's SDK, sharing a 20-byte LUT and TREA/CRC helper (`Arch B`) is safe, while forcing divergent transport state machines into one profile engine (`Arch C`) is fragile under *both* hypotheses (because OEMs routinely customize bind/telemetry/bitrates on top of a shared SDK).
- **For reverse-engineering new models:** **H2 warns against over-extrapolation.** Under a shared reference SDK, two planes can share the exact 5×4 channel table and TREA layout while having **completely different** bitrates, Enhanced-mode flags, bind addresses, or telemetry state machines — exactly what we observed between legacy SGF22 and F35.
