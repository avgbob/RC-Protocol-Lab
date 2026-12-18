# Protocol Ancestry Analysis

## 1. Evidence-Based Protocol Relationship Matrix

| Lineage Group | Members | Demonstrated Technical Links `[MEASURED]` | Inferred Manufacturer Ancestry `[INFERRED]` | Verdict |
|---|---|---|---|---|
| **Tier 1: Core SGF22 Gen-1** | SG F22, ParkTen F22S, KF700 J20, FMS T28, FX922 (flags) | Identical bind/flight addr `C7 95 3C BB A5`, 1M Enhanced XN297, 12B frame, `+0x40` bind bit, `AA 55` / `42 10` trailers, TREA 8b sticks, 5×4 `[12..71]` table, mod-4 traversal (verified on F22, J20, T28) | Shared OEM RF stack (likely one Chinese toy-plane RF module/firmware supplier rebadged across SG, ParkTen, KF, FMS, FX) | **One shared Gen-1 protocol codebase** |
| **Tier 2: Divergent SGF22 Sub-Branch** | Cheerson CX-10 Red (`SGF22_CX10`, `#542`) | Same `C7 95 3C BB A5`, 12B frame, TREA 8b, `42 10` trailer, mod-4 traversal (`4C D7 -> 1423`), **but** non-Enhanced, `[55..75]` band, `4,160 µs` dwell, `+1/pkt` seq | Same OEM RF family, adapted for low-cost non-Enhanced quadcopter TX/RX | **Genuine in-family sub-branch** |
| **Tier 3: SGF22 Gen-2 Evolution** | SAYZON F35 (PR `#1231` / V13) | Same bind addr `C7 95 3C BB A5` on CH 28, same 1M Enhanced XN297, same 5×4 `[12..71]` table, same `sum8 % 5` + `sum8 & 3` mod-4 traversal, same TREA 8b sticks, swapped `10 42` trailer, **upgraded** to `A0/A1` ACK bind, `55 id0 id1 id2 crc8` flight addr, 9B frame, 3.97 ms 2-pkt dwell, 1B telemetry | Next-generation firmware from the same RF/protocol engineering lineage (upgraded for hardware pipe filtering, persistent bind, faster 31.8 ms tour) | **Genuine Gen-2 evolution of the same protocol family** |
| **Tier 4: Unverified Candidates (`#1195`)** | SAYZON / Guangdong Weili V214 P-51D & compatible A160 | **Post-freeze `#1195` inspection (2026-12-18):** Photos show XN297L QFN20 daughterboard; one stock TX binds both P-51D and A160; both rejected `XK2/X4`, `XK2/P10`, `V911S`, `V761`. **0 RF/SPI dumps yet.** | Same Sayzon brand + Guangdong Weili OEM + XN297L daughterboard as F35; plausible Gen-2 SGF22 sibling | **`UNRESOLVED` — awaiting RF/SPI capture** |
| **Out of Family (Superficial Collisions)** | ParkTen J3 Cub (`#1069 = XK2`), Cheerson CX-10 Green/Blue (`CX10`), `#801` J20 (`FX9630`), WPL D12 (`#1120`), V761, KF606, YD717 | Completely different addresses (`CC..`, `68 94..`, `69 A5..`), packet lengths, bitrates (250K vs 1M), and channel/traversal rules | Brand/airframe name collisions or shared off-the-shelf XN297L RF silicon only | **Independently developed protocols — NOT SGF22** |

---

## 2. Historical Timeline `[MEASURED from upstream git log]`

- **2024-02-15:** `SGF22_nrf24l01.ino` introduced (`31a9f686`, SG F22).
- **2024-09-02:** `SGF22_F22S` added (`64ea7111`, ParkTen F22S, bind CH 10, `+6` hdr).
- **2024-09-26:** `SGF22_J20` added (`f58f7800`, KF700 J20, bind CH 28, `+3` hdr).
- **2025-01-25:** FX922 balance flags added (`b5b2dc37`).
- **2025-04-02:** 3-byte legacy telemetry added (`d19de991`, verified on J20).
- **2025-07-28:** `SGF22_CX10` added (`35f28476`, Cheerson CX-10 red, bind CH 48).
- **2026-08-14:** `SGF22_T28` added (`1fa5452c`, FMS T28, bind CH 28, `+6` hdr).
- **2026-10-05:** Issue `#1195` opened (Sayzon / Guangdong Weili V214 P-51D & A160).
- **2026-10-06 to 2026-12-18:** Issue `#1196` / PR `#1231` (SAYZON F35 reverse engineering, V11 -> V13 mod-4 recovery, Dec 17 confirmation run).

---

## 3. Strongest Evidence For vs. Against One Common Codebase

- **Strongest evidence FOR a shared OEM protocol family `[MEASURED]`:**
  1. Exact 40-bit bind address `C7 95 3C BB A5` shared across all 6 verified variants (chance probability `~2^-40`).
  2. Exact 20-channel non-Sturmian 5×4 table `[12..71]` with `sum8 % 5` indexing shared across Gen-1 and Gen-2 F35.
  3. Exact 4-permutation mod-4 traversal rule `sum8 & 3 -> {1324, 1432, 1234, 1423}` shared across Gen-1 (F22, J20, T28), Gen-1.5 (SGF22-CX10), and Gen-2 (F35) (`p = 3.57 × 10^-6` across 7 non-derivation tests).
  4. Exact TREA 8-bit stick ordering and `42 10` / `10 42` trailer preservation.
- **Strongest evidence AGAINST a single monolithic firmware binary `[MEASURED]`:**
  1. Gen-2 F35 rewrites the transport layer: 9B vs 12B payload, `A0/A1` ACK bind vs timed unacked bind, CRC-8 flight pipe address vs fixed address, 3.97 ms 2-pkt dwell vs 1.55 ms 3-pkt dwell, 1B vs 3B telemetry.
  2. `SGF22_CX10` replaces both the 5×4 frequency table (`[55..75]`) and the timing/PHY (non-Enhanced, 4.16 ms dwell, `+1/pkt` sequence).
- **Conclusion `[INFERRED]`:** This is **multiple generations of a shared manufacturer protocol lineage** (Gen-1, Gen-1.5 CX10 branch, Gen-2 F35), NOT one single binary with only a config byte, and NOT merely independent protocols using the same XN297 RF chip.
