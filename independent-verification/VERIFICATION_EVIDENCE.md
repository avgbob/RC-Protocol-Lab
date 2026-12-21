# VERIFICATION_EVIDENCE: claims about ac04210 and how each was checked independently

| # | Claim | Method (independent of the original tests) | Result | Evidence |
|---|---|---|---|---|
| 1 | Remote state | `git ls-remote` | `claude/hopdiag-usb-regression-audit` = ac042102…95b0 | — |
| 2 | Images: R2 63,060 B, USBCTL1 67,716 B, TFIX1 63,076 B | SHA-256 of `git show origin/...:<path>` (remote objects, not the working tree) | e41004b8…52e4, 510b8ec1…d1cc, b3be0d35…f26b | — |
| 3 | R2 unchanged; compiled-out builds = R2 | Recipe run directly (`build_bench_reproducible.py --src`), not `build_variants.py` | control-src without define → e41004b8; timerfix-src without define → e41004b8; with each define → 510b8ec1 and b3be0d35 | session log |
| 4 | Committed ELF = delivered image | pyelftools: PT_LOAD bytes from 0x08002000 + signature | Equal for R2, USBCTL1, TFIX1 | `results/iv_binary_ac04210.json` |
| 5 | USBCTL1 keeps the original timer code | capstone comparison with literal-pool and jump-table handling | `loop` equal after relocation normalisation | same |
| 6 | Only SGF22_init and p51_service differ (USBCTL1) | Three-level comparison (exact / moved / normalised / masked raw) | different = {SGF22_init, p51_service}; `timer_attach_interrupt` equal only after masking (inline data) | same |
| 7 | TFIX1 differs only in loop; no control code | Same, plus string and symbol search | different = {loop}; no `p51r2c1`, no `p51ctl` symbols | same |
| 8 | Control runs outside the RF callback | Static call graph (direct calls + function pointers in literal pools) from SGF22_callback and from every vector-table entry | No control function reachable; only from `loop` | same. Caveat: indirect calls through RAM pointers (remote_callback) are not traced |
| 9 | Lifecycle safety properties | Compiled image (p51_service + SGF22_init) vs an independent specification model, 400–500 random adversarial streams | Replies agree; **two restart-defect classes found** (IV-F001, IV-F002); IV-F003 found by a directed test | `results/iv_counterexamples_usbctl1_ac04210.json`, `tests/test_iv_usbctl1_findings.py` |
| 10 | Old configuration cannot be applied after a newer SET | Compiled (directed) | Holds (APPLY_REFUSED, no restart) | test |
| 11 | No command executes after lease expiry | Compiled (directed + random) | Holds | test |
| 12 | Radio wins at restart (RX change, bind) | Compiled SGF22_init | Holds | test |
| 13 | TFIX1 removes the lost compare; normal scheduling preserved | Independent emulator: cycle-weighted cost model, EDGE and LEVEL semantics | TFIX1: 0 losses in every model; same start times as R2. R2: 34/32 (EDGE) and 0 (LEVEL) | `results/iv_timer_models.json` |
| 14 | Patched control (IV proposal) | Compiled patched image: findings tests (`--fixed`) + 300-stream differential | Passes; 1 residual (bind bit), documented | `patches/` |
