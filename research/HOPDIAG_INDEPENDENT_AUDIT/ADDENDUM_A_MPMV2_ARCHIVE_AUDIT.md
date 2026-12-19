# Addendum A: Attached MPM-v2 Repository and Custom Tools Audit (2026-12-19)

> **Document status:** Standalone copy of Addendum A to the independent engineering audit (`ENGINEERING_AUDIT_AND_ARCHITECTURE.md`).
> **Baseline:** `avgbob/RC-Protocol-Lab` `research/hopdiag-ng-irx4-beta` @ `6d128e8a8aac9d23003c4acaa7cbead9106e8d2b`; upstream `https://github.com/raphaelcoeffic/mpmv2` @ `cb6da60883eed6183e11b6d31d16efda0027a960`.
> **Scrubbing:** Local extraction paths were replaced by `<extracted MPM-v2 archive root>`. The operator-supplied archive and its logs are **not** included in this package. `F35_capture.txt` contains operator PII and must not be committed.
> **Interfaces:** Mentions of `hdng-instrument-caps/3` are **PROPOSED — NOT YET IMPLEMENTED**.

**Archive Audited:** `76841352e89bb8bea262032d7e3eb338fd77984439cec74eaaacabe7af8d162c.zip` (8,099,759 bytes), extracted read-only to `<extracted MPM-v2 archive root>`.

### A.1 Actual Upstream GitHub Remote URL & Base Commit (Proven Byte-for-Byte)
- The archive contains **no `.git` directory** (stripped when downloaded/zipped).
- Its own `docs/status.md` (L130) identifies the upstream repository as **`https://github.com/raphaelcoeffic/mpmv2`** (`main`).
- Byte-for-byte SHA-256 verification against a fresh clone of `https://github.com/raphaelcoeffic/mpmv2.git` proves that **all 965 / 965 upstream files** (including `tools/sniffer_web/index.html`, 88,724 B) match commit **`cb6da60883eed6183e11b6d31d16efda0027a960`** (2026-12-16, *"sniffer page 21: catch the Sanwa transmitter's bind signal"*) — the exact commit pinned in `hopdiag-ng/host/instruments/caps/mpmv2-bench-zbdongle-p.json`.
- Zero upstream files were modified by the user.

### A.2 Complete Inventory of User-Added Tools & Files (14 Files Total)

#### Custom Tool (1 file)
- **`tools/bench/mpm_bench_capture.py`** (13,915 B, `sha256: d61f2c39ad1dab6580b9793d8be54dce86ead8542fde6f789f9bbef30210a6c8`)
  - **Diff vs `avgbob/RC-Protocol-Lab` (`6d128e8a:hopdiag-ng/host/mpmv2_tools/mpm_bench_capture.py`):** **100% byte-for-byte identical (0 diff lines).** No drift, no missing bug fixes, no extra commands.
  - **Reuse verdict:** Already vendored identically in `hopdiag-ng/host/mpmv2_tools/`; keep `hopdiag-ng` as the single source of truth going forward rather than maintaining a second copy inside `mpmv2`.

#### Capture Logs & Transcripts (13 files — Deduplicated Against `RC-Protocol-Lab` `irx4-beta` & `fingerprint-db`)

| File in Attached Zip | Size | Lines | `@rx`/`@raw` Frames | Status vs `RC-Protocol-Lab` | Recommended Disposition |
|---|---:|---:|---:|---|---|
| `tools/bench/REARM_CALIBRATION.log` | 3,140,776 B | 27,568 | 27,500 | **NEW** (Dec 18 18:50Z; not in repo) | **Incorporate** into hardware corpus — directly informs CC2652P re-arm timing! |
| `tools/bench/FRESH_BIND_VALIDATION.log` | 2,016,452 B | 13,151 | 13,043 | **NEW raw log** (Dec 18 18:22Z; analysis in `15b03bc`, raw log absent) | **Incorporate** as primary raw fixture backing `15b03bc`. |
| `tools/bench/HOP_CHANNEL_VALIDATION (1).log` | 725,630 B | 4,760 | 4,726 | **NEW raw log** (Dec 18 17:44Z; analysis in `b3fd560`, raw log absent) | **Incorporate** as primary raw fixture backing `b3fd560`. |
| `tools/bench/KF8XX_MPM_REDUCED_CH50_BIND.log` | 470,159 B | 2,797 | 2,779 | **NEW** (Dec 19 01:19Z; not in repo) | **Incorporate** into KF8XX / held-out corpus. |
| `tools/bench/KF8XX_STOCK_CH52_INIT.log` | 274,161 B | 1,639 | 1,611 | **NEW** (Dec 19 01:14Z; not in repo) | **Incorporate** into KF8XX / held-out corpus. |
| `tools/bench/HOP_CHANNEL_VALIDATION.log` | 3,746,603 B | 24,379 | 24,273 | **Full uncropped version** (same session start `2026-12-18T17:16:13Z` as `HOP_CHANNEL_VALIDATION.log.gz`, which only has 3,074 lines) | **Archive/index** full 24,379-line capture alongside the 3,074-line acceptance slice. |
| `tools/bench/AUTO_SCAN_01.log` | 10,908,892 B | 75,757 | 71,743 | Same session start (`2026-12-18T15:34:01Z`) as `AUTO_SCAN_01.log.gz` (75,752 lines; +5 lines) | Keep canonical `.gz`; note 5-line tail delta. |
| `tools/bench/RX3_SOLO.log` | 50,588 B | 335 | 323 | **Exact duplicate** (LF-normalized) of `20261218_rx_identity/sources/RX3_SOLO.log.gz` | Skip (already archived). |
| `Capture_20261218_095053.txt` | 854 B | 19 | 0 | UTF-16LE bench probe (`bench=1 sniffer=13 dev=cc2652p`, typo `rx 9stop`) | Do not ingest as RF capture. |
| `F35_capture.txt` | 1,100 B | 28 | 0 | PowerShell transcript header (**contains Windows username/hostname PII**, 0 frames) | **Do NOT commit** (PII, 0 capture data). |
| `tools/bench/RX3_STOP.log` | 332 B | 4 | 0 | Control-only stop transcript (`tx=0 rx=0 err=0`) | Do not ingest as RF capture. |
| `tools/bench/kf8x_bindthrottle.log` | 332 B | 4 | 0 | Control-only stop transcript (`tx=0 rx=0 err=0`) | Do not ingest as RF capture. |
| `tools/bench/kf8x_bindthrottle (1).log` | 335 B | 4 | 0 | Control-only error transcript (`@err unknown command start`) | Do not ingest as RF capture. |

### A.3 Live Test Verification with `MPMV2_DIR`
Pointing `MPMV2_DIR` at the extracted archive (`<extracted MPM-v2 archive root>`) and running both previously failing tests on `origin/research/hopdiag-ng-irx4-beta` (`6d128e8a`):
- **`host/tests/test_mpmv2_pty.py`:** **PASS (`FAILURES: 0`)** — verified TX guard refusal (`txp` refused outside active run), reset + gap recovery, validity counts, transcript logging, and disconnect handling.
- **`host/tests/test_mpm_bench_capture.py`:** **PASS (`FAILURES: 0`)** — verified UTC + monotonic-ns stamping, 40 `@rx` verbatim capture, markers never sent to dongle, non-overwrite naming, and Ctrl+C flush of 200 packets.

### A.4 Impact on Integration Plan & Blockers
- **Confirmed Zero Adapter Contract Drift:** Because `mpm_bench_capture.py` is byte-for-byte identical and both `MPMV2_DIR` tests pass with `FAILURES: 0`, **Milestone M3 is lower risk than initially estimated** — the MPM-v2 adapter already works against the exact `cb6da608` tree; it only needs clean packaging (so `MPMV2_DIR` isn't a raw `KeyError` crash) and wiring into `hdcoll/runner.py` + `app/hdng_app.py`.
- **Expanded M1 Corpus Scope:** In addition to the 34 new Oct 2–3 XN297Dump files inside `SAYZON_F35_REDISCOVERED_XN297DUMP_LOGS_20261002-03.zip`, M1 can also incorporate **5 newly recovered raw ZBDongle-P hardware logs (~49,659 `@rx`/`@raw` frames)** plus the full 24,379-line `HOP_CHANNEL_VALIDATION.log` from this archive (while excluding `F35_capture.txt` due to PII and excluding the 0-frame stop/error logs).
- **Highest-Value Next Task Unchanged:** **M2 + M3** (unified `hdng-instrument-caps/3` contract + wiring Sonoff/MPM-v2 into `hdcoll/runner.py` and `app/hdng_app.py`) remains the single highest-value engineering task, now backed by live-passing `MPMV2_DIR` tests.
