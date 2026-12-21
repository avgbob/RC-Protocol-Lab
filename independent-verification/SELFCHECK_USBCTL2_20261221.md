# SELF-CHECK of USBCTL2 (takeover `4198daa`/`f93d5fa`): same author, not independent acceptance

**Status label.** This session also implemented USBCTL2, so this is a self-check. It is **not** acceptance. Acceptance needs a separate reviewer.

**Candidate:** `hopdiag-usb-audit/fw/images/ctl-on-c2/` on the takeover branch.
- Binary SHA-256 `5a45c491a0625758fe6d90bb1d2376467b9f3ccd165b13ab07f3c938686066e2` (67,916 B).
- ELF from `firmware.elf.xz`, SHA-256 prefix `c546df2c…`, identical to the clean-tree build.

| Check (this branch's tools) | c1 `510b8ec1` | USBCTL2 |
|---|---|---|
| `tests/test_iv_usbctl1_findings.py` (11 tests, F012 added) | 4 expected failures: F001, F002, F003, F012 | 11/11 pass (`--fixed`) |
| `tests/test_iv_scope.py` (336 combinations) | defect present (expected) | pass |
| `tests/test_iv_differential.py` / `tools/iv_differential.py` (400 streams) | defect present (expected) | 0 disagreements |
| `run_regression.sh` | | **INDEPENDENT REGRESSION SUITE PASSED** (name kept; the run is a self-check) |
| IV proposal `e3d40cc6` with the new F012 test | | fails `test_F012_*` only. It never implemented the drain, so it is not a candidate any more |

## Design differences from the IV proposal, to be judged by the separate reviewer

1. **F001.** The withdrawal rests on an invariant rather than a snapshot: every radio restart request is raised and consumed in one `Update_All()`. A static guard in the takeover branch protects it. Round 2's bind-bit enumeration in this register and the takeover's invariant reach the same conclusion by different routes.
2. **F003.** Read-only verbs are re-executed on retransmission. The IV proposal replays them with `;rep=1`, which would return a stale STATUS body.
3. **F012.** Implemented as "drain while no host". An earlier takeover design flushed at the reconnect edge and also ate the new host's first line; that is the cause of the 20 differential disagreements recorded at 10:41.

## New items for FINDINGS_REGISTER

- **IV-F015** (methodology, confirmed SRC): both emulators stubbed `usb_cdcacm_data_available()` as 0 without a host. libmaple returns the ring count regardless (`usb_cdcacm.c:447`). Fixed here in `tools/iv_ctl_emu.py`. The takeover's `emu_service.Emu` keeps the old stub; its `repro_usbctl1.py` uses a faithful subclass.
- **IV-F002 severity:** c1 restarts an out-of-scope protocol on **every idle pass** while armed (takeover measurement: 51 restarts in 0.5 s on Bayang), not once.
- **IV-F009 also in the takeover simulator:** its `ModelTransport` ran one service call per restart opportunity. Fixed to two calls per pass in takeover `4198daa`.
