# HOPDIAG-NG status (2026-12-18)

Nothing here has run on hardware. Nothing has been flashed or transmitted.

| Item | State |
|---|---|
| Inventory of 3.4.1 and research branch | done (previous session) |
| mpm-v2 / Sonoff source audit | done: `docs/MPMV2_SONOFF_AUDIT.md` |
| Architecture (multi-instrument amendment) | done: `docs/ARCHITECTURE.md` |
| Hardware validation plan (Sonoff) | written, not run: `docs/HW_VALIDATION_PLAN_SONOFF.md` |
| mpm-v2 bench adapter | prototype. Covers the transmit guard, host timestamps, reset handling and the version gate. Tested offline: the guard, the parser, and a pty-played bench through upstream's own `mpm_bench.py`. Never tested on a device |
| Clock map | fitted on synthetic data only (23.5 ppm, ±1.5 µs jitter, 3 outliers rejected). Not tested on real captures |
| F35 observation plans | identity → flight address and hops; identical to the production `F35_set_hops()` on 3000 random identities through the oracle |
| Engine core (`firmware/hdng.h/.c`) | written; compiles warning-free as C99 and C++11. **No functional test yet** |
| Profile compiler (`host/hdprof.py`) | written. **No profile compiled yet**; the schema file it references is not written yet |
| F35 / SGF22 profiles, simulator regression, target size/timing, GUI | **paused**: RF backend binding (MPM `XN297_*` API) to be confirmed |
