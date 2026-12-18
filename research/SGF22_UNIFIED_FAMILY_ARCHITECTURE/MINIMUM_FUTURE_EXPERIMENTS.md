# Minimum Future Experiments (Ranked by Information Gained / Effort)

| Rank | Experiment / Capture | Effort | Information Gained | Resolves |
|---:|---|---|---|---|
| **1** | **One stock V214 P-51D XN297Dump AUTO or SPI capture (`#1195`)** | ~15 min (owner with sniffer; Hilly13 ordered one Dec 18) | **Highest:** Blind prospective test of all 16 frozen predictions in `P51_A160_FROZEN_PREDICTIONS.md`; establishes whether Gen-2 SGF22 is a multi-aircraft SAYZON platform | `#1195` P-51D / A160 family membership & Gen-2 generality |
| **2** | **One ParkTen F22S `29 B4` (or CX-10 `50 E1`) raw XN297Dump AUTO capture** | ~10 min (existing owner `rdba2k` / `hexwell`, aircraft off) | **Very High:** First non-F35 raw stock test of a `sel = 1` (`1432`) prediction; directly closes the biggest coverage gap in the mod-4 rule | Non-F35 `sel = 1/2` stock verification |
| **3** | **Fix the 2 upstream XN297Dump AUTO bugs (`86778c59`, `190ebaef`)** | ~10 min PR (2 lines of code) | **High leverage:** Prevents future contributors from posting corrupted "Channel order:" summaries across *all* XN297 protocols | Tooling reliability for all future MPM captures |
| **4** | **Complete remaining F35 V13 bench checks (CH6 AUX, trims, TABLE-order ID) + range/flight test** | ~30 min | **High (operational):** Closes the remaining bench gaps noted in Dec 17 `FINAL_INTERPRETATION.md` and validates airworthiness | Production V13 flight readiness |
| **5** | **Generalized HOPDIAG `MASK 0111` anchor-only drop test on F35** | ~1–2 h (small patch + 10 min bench run) | **Medium:** Directly measures single-channel anchor-only loss instead of relying on simulation across the `T0 = 39.7 ms` cliff | X1/X2 sign ambiguity |
| **6** | **F35 `08 00 91` targeted re-check & `packet[7..8]` trim sweep** | ~20 min | **Low-Medium:** Resolves one anomalous ID and live trim byte encoding | Minor F35 completeness items |
| **7** | **Multi-sniffer 4-channel live-fade capture on stock F35 TX** | High (4 sniffers / SDR) | **Low (engineering):** Only academic unless an unexpected adaptation is suspected | Single-channel stock-capture blindness |
