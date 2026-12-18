# P-51D (SAYZON / Guangdong Weili V214) and A160 / J3-Style Aircraft — Frozen Pre-Inspection Predictions

- **Freeze Timestamp (UTC):** `2026-12-18T12:52:51.510Z`
- **Branch:** `research/sgf22-unified-family-architecture`
- **Base Commit:** `cc0c03e731e9ba2625686d0a9bf993f5106cc8d2` (`origin/main`)
- **Status:** **FROZEN BEFORE INSPECTING ISSUE #1195 RAW CAPTURES OR COMMENTS**

---

## 1. Epistemic Scope and Prior-Knowledge Disclosure

To prevent retrospective rationalization from being misclassified as prospective validation, this document explicitly separates what was already recorded in `RC-Protocol-Lab` prior to this freeze from what has **not** been inspected:

1. **Already recorded in `origin/main` (`research/UPSTREAM_MOD4_CENSUS/`) before this freeze:**
   - `ALL_RELEVANT_UPSTREAM_REFERENCES.csv` (line 38): GitHub issue `pascallanger/DIY-Multiprotocol-TX-Module#1195` (opened 2026-10-05 by `rise2Bfree-mh`) concerns *Sayzon V214 P-51D / A160 unsupported*; photos indicate an XN297L-compatible TX; Pascal requested SPI dumps (`c6021164671`); `Hilly13` planned a capture (`c7472858686`).
   - `PROTOCOL_FAMILY_APPLICABILITY_MATRIX.csv` (lines 14–15): ParkTen J3 Cub (`#1069`) was resolved as an `XK2/P10` variant (`CC CC CC CC CC` addresses, plane-talks-first bind, 9-byte, 250 kbps — **unrelated** to SGF22 despite shared Park10/ParkTen branding). Sayzon V214 P-51D / A160 (`#1195`) was recorded as *unknown (unsupported; no dumps yet)*.
   - `NEXT_COMMUNITY_VALIDATION_TARGETS.md` (Rank 7): Recorded *photos only; no SPI or AUTO dumps yet*.
2. **Explicitly NOT inspected at the time of this freeze:**
   - No live `gh api` query has been made to issue `#1195` (issue body, comments, attachments, or any captures posted after the census).
   - No raw capture files, SPI logs, or XN297Dump logs for V214 P-51D or A160 exist in `RC-Protocol-Lab` at `cc0c03e7`.
   - Any post-freeze inspection of `#1195` will be recorded in a separate document without modifying this frozen file.

---

## 2. Structural Framing: Two Distinct Target Cases

Because brand names and airframe names collide across unrelated RF families (e.g., ParkTen F22S uses SGF22 while ParkTen J3 Cub `#1069` uses `XK2`; "J20" in `#801` uses FX9630 while KF700 J20 uses SGF22), we separate the predictions into two distinct targets:

- **Target A — SAYZON / Guangdong Weili V214 P-51D (`#1195` primary aircraft):**
  - *Primary Hypothesis (H_A1 — F35-Generation SGF22):* Shares the SAYZON F35 2nd-generation SGF22 firmware lineage (5-byte CRC8 flight address `55 id0 id1 id2 crc8`, 9-byte enhanced payload, 3.97 ms 2-pkt/ch dwell, `A0/A1` bind handshake).
  - *Competing Hypothesis (H_A2 — Legacy SGF22 or Unrelated XN297):* Either uses legacy 12-byte SGF22 (`C7 95 3C BB A5` throughout) or is an unrelated XN297L protocol (e.g., `XK2`, `V761`, `FX`, or WLtoys/XK A160 lineage).
- **Target B — A160 / J3-Style Aircraft:**
  - *Critical Disambiguation:* Commercial "A160" (XK A160 J3 Skylark) and "Park10/ParkTen J3 Cub" (`#1069`) are **NOT** monolithic:
    - **Subcase B1 (XK A160 / WLtoys-XK J3 lineage):** Historically `XK` / `XK2` (`CC CC CC CC CC` or `68 94 A6 D5 C3`, 250 kbps or 1 Mbps, Futaba S-FHSS / XK2). **Unrelated to SGF22.**
    - **Subcase B2 (SAYZON-rebadged A160/J3 sharing the V214/F35 TX/RX board):** If the `#1195` A160 literally ships with the same SAYZON XN297L board as the V214 P-51D, then H_A1 applies conditionally.

All predictions below are tagged `[INFERRED]` (conditional on the aircraft belonging to the SAYZON F35 / SGF22 lineage) and paired with explicit falsification criteria.

---

## 3. Frozen 16-Field Prediction Table — Target A (SAYZON / Guangdong Weili V214 P-51D)

| # | Field | Frozen Prediction (under H_A1: SAYZON F35-Gen SGF22) | Epistemic Class | Confidence | Explicit Falsification Criterion |
|---|---|---|---|---|---|
| 1 | **Bind address** | `C7 95 3C BB A5` (5 bytes, XN297 1 Mbps, scrambled, CRC enabled) | `INFERRED` | **Medium** (High if SGF22-family; Low across all XN297) | Any other bind RF address (e.g., `CC CC CC CC CC` -> XK2, or `68 94 A6 D5 C3` -> XK) falsifies H_A1 and SGF22 membership. |
| 2 | **Bind RF channel** | **CH 28** (same as SAYZON F35, KF700 J20, FMS T28); secondary candidate: another single fixed channel from the SGF22 family (`10`, `48`, `78`) | `INFERRED` | **Medium** | Bind occurring on a hopping channel set, or a plane-talks-first bind (XK2 style), falsifies H_A1; a different fixed channel falsifies the CH 28 sub-prediction while still allowing SGF22 membership. |
| 3 | **Bind packet format** | 8-byte enhanced-payload `A0` query (`A0 09 0B 81 00 id0 id1 id2`) waiting for 0-byte enhanced ACK, followed by `A1` confirmation burst (`A1 00 00 00 00 id0 id1 id2`). *Note:* bytes 1–4 of `A0` (`09 0B 81 00`) may differ if they encode model/variant type. | `INFERRED` | **Medium** (structure) / **Low-Medium** (exact bytes 1–4) | 12-byte unacknowledged `5B/5E/61 ... AA 55` bind packets falsify H_A1 in favor of legacy SGF22 (H_A2); non-`A0/A1` handshake falsifies F35-gen bind. |
| 4 | **Identity length** | **3 bytes** (`id0 id1 id2`, with `id1` possibly `0x00` in stock units as seen on F35 TX1 `08 00 92` and TX2 `08 00 B1`, though the receiver likely sums all 3 bytes) | `INFERRED` | **Medium** | A 2-byte payload-only ID (legacy SGF22) or 4-byte ID (unrelated XN297) falsifies the 3-byte identity prediction. |
| 5 | **Flight RF address** | **5-byte ID-derived address:** `55 id0 id1 id2 crc8` | `INFERRED` | **Medium** | Flight remaining on fixed `C7 95 3C BB A5` falsifies F35-gen addressing in favor of legacy SGF22; a different prefix byte (`!= 0x55`) falsifies exact F35 address compatibility. |
| 6 | **Address checksum** | **CRC-8/SMBUS** (`poly = 0x07`, `init = 0x00`, `xorout = 0x00`, no reflection) computed over `[0x55, id0, id1, id2]` | `INFERRED` | **Medium** | Any flight address byte 4 that does not equal `CRC8_0x07(addr[0..3])` falsifies the checksum rule. |
| 7 | **Flight payload length** | **9 bytes** (XN297 enhanced mode, 1 Mbps, scrambled) | `INFERRED` | **Medium** | 12-byte flight payload falsifies H_A1 in favor of legacy SGF22; any other length (e.g. 8, 10, 15, 16 bytes) falsifies both. |
| 8 | **Frequency set** | **4 channels from the canonical 5×4 SGF22 table**, selected by `row = ((id0 + id1 + id2) & 0xFF) % 5` from `{12,27,42,57}`, `{15,30,45,61}`, `{18,33,49,65}`, `{21,36,52,68}`, `{24,39,55,71}` | `INFERRED` | **Medium-High** (conditional on SGF22 family) | Any 4-channel set outside the 5×4 SGF22 table (or a channel count != 4, or a row mismatch with `sum % 5`) falsifies this prediction. |
| 9 | **Traversal selector** | `selector = ((id0 + id1 + id2) & 0xFF) & 3` mapping to sorted-frequency rank cycles: `0 -> 1324`, `1 -> 1432`, `2 -> 1234`, `3 -> 1423` | `INFERRED` | **Medium-High** (conditional on SGF22 family) | Any raw timed stock capture (excluding XN297Dump Bug 1 first-sample artifact) whose directed 4-cycle excludes the predicted rank cycle falsifies this rule. |
| 10 | **Packet period** | **Flight:** ~`3,968–3,990 µs` per packet (full 8-slot tour ~`31.76–31.84 ms`); **Bind:** ~`15.91 ms` half-tour | `INFERRED` | **Medium** | Legacy ~`1,547–1,551 µs` intra-dwell / ~`11.95 ms` inter-channel (~47 ms tour) falsifies F35-gen timing in favor of legacy SGF22; unrelated periods (e.g. 5 ms, 7 ms, 10 ms) falsify both. |
| 11 | **Packets per channel** | **2 packets per channel** per hop (8 packets per 4-channel tour) | `INFERRED` | **Medium** | 3–4 packets per channel (legacy SGF22) or 1 packet per channel falsifies this prediction. |
| 12 | **Sequence behavior** | `packet[0] = ((slot >> 1) & 0x3C) | (slot & 1) | (seq_high ? 0x80 : 0)` across a 120-packet (15-tour) cycle, with continuous Enhanced 2-bit PID incrementing across `A1 -> flight` | `INFERRED` | **Medium** | Constant-per-tour `0x02..0x7A` step-4 counter in `packet[1]` falsifies F35-gen sequence in favor of legacy SGF22; absence of sequence counter or different modulus falsifies both. |
| 13 | **Stick ordering** | **TREA** in `packet[1..4]` (Throttle, Rudder, Elevator, Aileron), 8-bit unsigned `0x00..0xFF` (neutral ~`0x80`) | `INFERRED` | **Medium-High** (conditional on SGF22 family) | Any permutation other than TREA (e.g. AETR), or 10/12-bit stick encoding, falsifies this prediction. |
| 14 | **Mode flags** | `packet[5]` carries 3-position gyro/stabilization mode (`0x10 / 0x14 / 0x18` — beginner/intermediate/expert X-PILOT style), `packet[6]` carries aux/stunt/one-key-aerobatics bit (`0x20` or variant bitmask), `packet[7..8]` neutral trims/trailer `10 42` | `INFERRED` | **Low-Medium** (flags often vary across airframes even within one TX codebase) | Different byte offsets for mode/stunt flags, absence of `10 42` trailer, or legacy `packet[8..11] ... 42 10` layout falsifies exact F35 flag layout. |
| 15 | **Telemetry** | **1-byte enhanced-payload status reply** from aircraft (bit 0 = low-battery warning, bits 7..4 = relative battery level), mostly/solely returned on one anchor channel pair per tour | `INFERRED` | **Medium** | No aircraft replies at all (one-way legacy SGF22), multi-byte telemetry (>1 byte), or different bit encoding falsifies this prediction. |
| 16 | **Unmodified F35 V13 bind & control?** | **Conditionally YES for bind/basic flight ONLY IF** bind channel = 28, `A0` bytes 1–4 (`09 0B 81 00`) are not model-gated by the RX, and address prefix = `0x55`; **Medium risk of partial mismatch** on mode/aux flags (`packet[5..6]`) or stick scaling/reversal (4-channel warbird vs. twin-motor differential-thrust F35) | `INFERRED` | **Low-Medium** (full plug-and-play control) / **Medium** (bind) | Failure of unmodified V13 to receive an `A0` bind ACK on CH 28, or swapped/inverted control surfaces / wrong gyro modes after binding, falsifies plug-and-play V13 compatibility. |

---

## 4. Frozen 16-Field Prediction Table — Target B (A160 / J3-Style Aircraft)

Because "A160 / J3-style" refers to **two distinct commercial ecosystems**, we state an explicit **branching prediction**:

- **Subcase B1 (True XK A160 / WLtoys-XK J3 Cub / ParkTen J3 Cub `#1069`):**
  - **Prediction:** **NOT in the SGF22 family** (`High` confidence for ParkTen J3 Cub `#1069` = `XK2` `[MEASURED in upstream]` and XK A160 = `XK` / Futaba S-FHSS `[INFERRED from upstream XK_ccnrf.ino / XK2_ccnrf.ino]`).
  - All 16 SGF22/F35 fields are predicted **NOT to match** (`CC CC CC CC CC` or `68 94 A6 D5 C3` address, 250 kbps or S-FHSS, plane-talks-first bind for XK2, non-SGF22 channels, **unmodified F35 V13 will NOT bind or control**).
  - *Falsification of B1:* Observing bind address `C7 95 3C BB A5` and the 5×4 SGF22 frequency table on an A160/J3 capture.

- **Subcase B2 (SAYZON-branded A160/J3 reported alongside V214 P-51D in `#1195`, if sharing the same SAYZON XN297L board):**
  - **Prediction:** Identical to **Target A (Table 3)** on fields 1, 4–13, and 15 (**Medium** confidence conditional on sharing the SAYZON V214/F35 board); higher probability of differences on **Field 2** (bind channel), **Field 3** (`A0` model bytes 1–4), and **Field 14** (mode/aux flags, e.g., 3D/6G/vertical/aerobatics buttons).
  - **Field 16 (Unmodified F35 V13 compatibility):** **Low** confidence for full plug-and-play control without checking `A0` model bytes, bind channel, and 4-channel servo vs. differential-thrust mixing; **Medium** confidence for bind if it is literally the same SAYZON F35/V214 RX firmware.
  - *Falsification of B2:* Any capture showing non-SGF22 address/channels (confirming B1/unrelated XN297) or legacy 12-byte SGF22 framing.

---

## 5. Summary of Decisive Minimum Observations Needed to Score These Predictions

1. **One XN297Dump AUTO or SPI bind+flight capture** from a stock V214 P-51D TX (and separately from an A160 TX) immediately scores Fields 1–12 and 15.
2. **Stick-sweep + switch-toggle capture** scores Fields 13–14.
3. **One controlled bench bind + surface/motor-disconnected check with unmodified F35 V13** scores Field 16 (never treating bind ACK or telemetry alone as proof of correct control acceptance).

---
*End of frozen prediction declaration. Do not edit after commit; record any subsequent post-freeze inspection of issue `#1195` in a separate section/file.*
