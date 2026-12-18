# Counterexamples, Scope Boundaries, and Unresolved Questions

## 1. Preserved Counterexamples and Scope Limits `[MEASURED]`

1. **Out-of-family XN297 protocols do NOT obey SGF22 rules (scope boundary):**
   - **WPL D12 / KEI (`#1120`):** `69 A5 37 4D 8B` addr, 16B payload, `1243`-class hop cycles.
   - **FX / SU35 (`#1103`) and `#801` "J20" (FX9630):** Ascending channels, 3B/5B unrelated addresses, 6–7B payloads.
   - **ParkTen J3 Cub (`#1069` = `XK2`):** Brand collision with ParkTen F22S; uses `CC CC CC CC CC`, 250 kbps, plane-talks-first bind.
   - **Cheerson CX-10 Green/Blue (`CX10_nrf24l01.ino`):** Name collision with `SGF22_CX10`; uses `CC..`, 15B payload, nibble-based channel formula.
2. **In-family structural exceptions:**
   - **`SGF22_CX10` (`4C D7`):** Obeys the mod-4 traversal rule (`1423`) and shares `C7 95 3C BB A5` + 12B `42 10` frame, **but breaks** the 5×4 `[12..71]` frequency table (uses `[55..75]`), Enhanced mode (non-Enhanced), `1,550 µs` dwell (uses `4,160 µs`), and dwell-constant sequence (increments `+1/pkt`).
   - **Band 3 `[57, 61, 65, 68, 71]` non-Sturmian proof:** Breaks the hypothesis that the 5×4 table comes from a single affine floor formula `base + floor(a*r + b)` `[DERIVED]`.
   - **SG F22 `2A DE` (`36.28 ms` tour) vs `1F 61` (`47.87 ms` tour):** Breaks the assumption of one fixed Gen-1 tour period even within the SG F22 model `[MEASURED]`.

---

## 2. Unresolved Identities & Open Technical Questions `[UNRESOLVED]`

| # | Open Question / Anomaly | Current Evidence Class | What Would Resolve It |
|---:|---|---|---|
| 1 | **Non-F35 `sel = 1` and `sel = 2` stock captures** (e.g., ParkTen F22S `29 B4`, CX-10 TX B `50 E1`) | `UNRESOLVED` (0 raw stock logs outside F35) | One raw XN297Dump AUTO log from F22S `29 B4` or CX-10 `50 E1` |
| 2 | **SAYZON / Guangdong Weili V214 P-51D & compatible A160 (`#1195`)** | `UNRESOLVED` (photos only as of 2026-12-18) | One XN297Dump AUTO or SPI dump from stock V214 TX (scored against `P51_A160_FROZEN_PREDICTIONS.md`) |
| 3 | **F35 anomalous identity `08 00 91`** & earlier C2 inconclusive selector | `UNRESOLVED` | Targeted re-test of `08 00 91` on HOPDIAG 3.4.1 |
| 4 | **F35 `T0 <= 39.7 ms` vs `T0 >= 40 ms` sign boundary** (anchor-only single-channel loss) | `MODEL-DERIVED / UNRESOLVED` | Generalized HOPDIAG `MASK 0111` anchor-only drop test |
| 5 | **Single-channel stock-TX blindness** (unobserved 3 channels during live 4-ch fades) | `UNRESOLVED` | Multi-channel SDR / 4-sniffer capture during live aircraft fade |
| 6 | **Origin of stock F35 `+63..74 µs/tour` offset** vs MPM `31,760 µs` | `UNRESOLVED` | Stock TX MCU firmware dump or crystal measurement |
| 7 | **F35 `packet[7..8]` live trim encoding, CH6 AUX bench check, and status bits 3..1** | `UNRESOLVED` | Stick-trim + CH6 capture & bench check |
| 8 | **F35 flight validation & real-world in-flight RF loss statistics** | `UNRESOLVED` | Controlled range & flight test of production V13 |
