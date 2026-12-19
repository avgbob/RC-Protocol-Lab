# HOPDIAG-NG Independent QA Acceptance Report

**Branch:** `antigravity/hopdiag-qa` (based on `origin/research/hopdiag-ng-irx4-beta` @ `ab02b47`)  
**Date:** 2026-12-19  
**Environment:** Windows (PowerShell 5.1), clean stdlib-only Python 3.12.12 venv (no `numpy`, `pyserial`, `jsonschema`, `playwright`, or C compiler installed; vendored `pyserial 3.5` present in repo)  
**Scope:** Independent offline acceptance testing, no hardware flashing, no serial access, no RF transmission, no implementation files modified.  
**Independent QA suite added on this branch:** [test_qa_acceptance.py](../host/tests/test_qa_acceptance.py) (`12 passed, 26 failed / 38 checks`)

---

## 1. Repository & Integration State Inspected

- `antigravity/hopdiag-qa` HEAD: `ab02b47` (matches `origin/research/hopdiag-ng-irx4-beta`).
- Recent integration commits verified:
  - `ab02b47`: GUI delegates assessment/review/simulation to Codex's `hdng-tx-service/1` (`api.py`); replay matcher numeric canonicalization (`2 == 2.0`).
  - `1b5f361`: End-to-end follow-up regression (`test_followup_improvement.py`); interop assertions widened for abstention.
  - `040a852`: Merge `codex/hopdiag-tx` @ `79f46c4` (`hdng-tx-service/1`, `property_dispositions`, historical TX assessment, RX build-inspection tests).
  - `ed1d8e6`: Capability-aware passive follow-up planner (`followup-plan/2`).
  - `c899c9c`: Merge `codex/hopdiag-corpus` @ `3ad89dc` (expanded corpus, recovery ZIP reconciliation, `PAYLOAD_REPLAY.json`).
  - `ea0ea11`: `hdng-hypotheses/4` (candidate packet period corroboration rule).
- Reference audit reviewed (not repeated): `origin/research/hopdiag-independent-audit` @ `f240f09` (`HOPDIAG_AUDIT_FEE04AC.md`, `HOPDIAG_RX_FIRMWARE_COMPATIBILITY_INVESTIGATION.md`).
- **Notable carry-over defects from Grok's `fee04ac` audit still open at `ab02b47`:** MPM-v2 handle leak in `runner.py`, emulated MPM-v2 `instrument_name` in `Recording.acquire()`, stale text in `STATUS.md` and `derive.py`.
- **Worktree hygiene:** `git status --short` shows only `?? hopdiag-ng/host/tests/test_qa_acceptance.py`.

---

## 2. Claimed vs. Demonstrated Capability Matrix

| Capability | Claimed Level (`BETA_STATUS.md` / Docs) | Demonstrated Here (Clean Windows Stdlib-Only) | Actual Classification |
|---|---|---|---|
| App self-test (`hdng_app.py --self-test`) | Pure stdlib, no numpy needed | `PASS` (12s, 44 captures, 26 findings, hashes ok, zip export) | **Simulated / Demonstrated offline** |
| Vendored `pyserial 3.5` fallback | No pip install needed | `PASS` (imports cleanly even under Inkscape Python) | **Demonstrated offline** |
| IRX4 receive-only link guard (`test_irx4_link`) | Allowlist + refusal | `PASS` (6s) | **Simulated / Host-only** |
| IRX4 firmware C sim (`test_irx4_firmware_sim`) | Register guard + fuzz | `SKIP` (no C compiler on Windows clean env) | **Untested in this env** |
| IRX4 chip families (`test_irx4_families`) | XN297 1M/250k + A7105 | `PASS` (149s) | **Simulated** |
| Real 18 Dec corpus replay (`test_collections_replay`) | 250k FEC, ch/fields | `PASS` (46s) | **Historical-capture replay** |
| Real XN297Dump import (`test_import_real_dumps`) | Payload-level parse | `PASS` (6s) | **Source-derived / Recorded payload** |
| Payload replay freeze (`test_payload_replay`) | Frozen replay regression | **`FAIL`** (42/51 `blind_sha256` stale after `ea0ea11`) | **Broken regression** |
| MPM-v2 bench session (`test_mpmv2_session`) | Optional instrument | **`FAIL`** (`os.openpty` missing on Windows) | **Untested on Windows** |
| Hardware identification (`test_identify`) | 2-step listen/probe | **`FAIL`** (`import pty` -> no `termios` on Windows) | **Untested on Windows** |
| Vendored MPM-v2 integrity (`test_vendored_mpmv2`) | Byte-identical vendored | **`FAIL`** (16/17 fail SHA256 due to CRLF checkout) | **Windows git defect** |
| Channel-confidence corpus (`test_channel_confidence_corpus`) | Hash-checked corpus | **`FAIL`** (CRLF checkout breaks `CORPUS_SHA`) | **Windows git defect** |
| Browser GUI workflow (`test_app_gui`) | Full browser UX | `SKIP` (no Playwright); new TX/follow-up UI untested even with Playwright | **Partially tested / New UI untested** |
| TX offline API + follow-up (`test_followup_improvement`, `test_tx_followup_interop`) | End-to-end reassessment | `PASS` (25.3s / 15.2s), **but bypasses HTTP/UI** | **Simulated (API-only)** |
| TX offline VM build & bridge (`test_rx_tx_bridge`, `test_protocol_spec`) | Neutral slice -> VM | Not runnable without MSVC `unit_host.exe` CLI arg | **Untested in this env** |
| RX build inspection (`test_rx_build_inspection`) | Cross-platform hooks | `PASS` (0.4s) | **Source/manifest verified** |
| Historical TX assessment (`test_historical_tx_assessment`) | Corpus assessment | `PASS` with git access; **fails in worktree sandbox / non-git copy** | **Historical / Git-dependent** |
| IRX4 / MPM-v2 physical hardware RX | None claimed | Not tested (out of scope) | **Hardware-unvalidated** |

---

## 3. Clean-Environment Existing Test Summary

- **From `tools/run_beta_tests.py` (clean stdlib venv, Windows):**
  - `PASS`: `test_irx4_link` (6s), `test_irx4_families` (149s), `test_report_defects` (90s), `test_collections` (29s), `test_collections_replay` (46s), `test_hypotheses` (57s), `test_transition_controls` (39s), `test_followup` (19s), `test_import_real_dumps` (6s), `test_byte_roles` (4s), `test_capture_analysis` (0s), `test_channel_confidence` (0s).
  - `PASS` (run directly, fast core batch): `test_encoding_vectors` (0.2s), `test_hw_fixtures` (0.3s), `test_hw_forensics` (0.8s), `test_instruments` (0.1s), `test_rx_identity` (17.3s), `test_tx_profile` (0.2s), `test_verify_ota` (2.1s), `hdng_app.py --self-test` (12s).
  - `PASS` (2 draws benchmark, pure Python without numpy): `test_emitters_synthetic.py 2` (17s, accuracy 1.000).
  - `FAIL`: `test_identify` (Windows `pty`), `test_mpmv2_session` (Windows `os.openpty`), `test_vendored_mpmv2` (CRLF SHA256), `test_channel_confidence_corpus` (CRLF SHA256), `test_real_corpus_manifest` (sandbox `.git` worktree access only — **passes** with git access: `598 items, 0 changed or missing`).
  - `SKIP`: `test_irx4_firmware_sim` (no C compiler), `test_app_gui` (no Playwright), `test_contract_envelope` (no `jsonschema`).
  - **Remaining slow suite (`task-49`):** `test_emitters_synthetic` (60 draws, ~8.5 min without numpy), `test_fec_corpus`, `test_live_blind1_replay` still running at report generation time — results will be appended when notified.
- **Unlisted tests NOT executed by `run_beta_tests.py` (8 total):**
  - `test_followup_improvement`: `PASS` (25.3s)
  - `test_tx_followup_interop`: `PASS` (15.2s)
  - `test_rx_build_inspection`: `PASS` (0.4s)
  - `test_payload_replay`: **`FAIL`** (42/51 `blind_sha256` stale; also calls `git show HEAD:...`)
  - `test_historical_tx_assessment`: **`FAIL` without git access** (`git show 3ad89dc:...`); `PASS` with git access
  - `test_protocol_spec_schema`: **`FAIL`** (`ModuleNotFoundError: jsonschema`, no skip guard)
  - `test_protocol_spec`: **`FAIL`** (`IndexError: sys.argv[1]`, no usage/skip guard)
  - `test_rx_tx_bridge`: **`FAIL`** (`IndexError: sys.argv[1]`, no usage/skip guard)

---

## 4. Prioritized Defect Register

Severity scale: **P0** (data/integrity/release blocker), **P1** (major workflow, correctness, or false-positive defect), **P2** (significant usability/portability/edge-case defect), **P3** (low/latent/doc drift).

### P1 — High Severity

#### DEF-01: Integration regression — 42/51 `PAYLOAD_REPLAY.json` `blind_sha256` hashes stale
- **Category:** Integration regression / test gap
- **Source:** [PAYLOAD_REPLAY.json](../corpus/PAYLOAD_REPLAY.json), [test_payload_replay.py](../host/tests/test_payload_replay.py#L10-L11), [run_beta_tests.py](../tools/run_beta_tests.py#L10-L16)
- **Cause:** After merging `codex/hopdiag-corpus` (`c899c9c`), commit `ea0ea11` updated `flow.blind()` (adding `packet_period_candidate`), invalidating `blind_sha256` for 42 of 51 fixtures. `test_payload_replay.py` is not in `run_beta_tests.py`, so the regression went undetected.
- **Repro:** `python hopdiag-ng/host/tests/test_payload_replay.py` → `AssertionError` at L11 (`QA-REG-PAYLOAD-REPLAY-HASH`: `42/51 fixtures have stale blind_sha256`).
- **Acceptance criteria:** Regenerate `PAYLOAD_REPLAY.json` after verifying the `packet_period_candidate` diff is strictly intended; add `test_payload_replay` to `run_beta_tests.py`; `build() == expected` passes on Windows and Linux.

#### DEF-02: `hyp.py` falsely names protocols from 16-bit sync suffix matches & uncorrected multi-period tool intervals
- **Category:** Discovery false positives
- **Source:** [hyp.py](../host/hypotheses/hyp.py#L255-L261), [hyp.py](../host/hypotheses/hyp.py#L303-L312)
- **Details:**
  1. `_compare("sync_word")` checks `o[-len(q):] == q`, so a 32-bit sync `dead7d7d` matches 16-bit `Skyartc` (`7d7d`) as a **STRUCTURAL** support; combined with coarse `rf_chip: CC2500`, `hyp.rank()` returns `named=True, leading=['Skyartc']`. (`HoTT` also has a 2-byte sync `2c6e`.)
  2. Tool-interval corroboration `(n/84)^k <= 0.02` does not correct for the number of candidate periods (`m`) in `source_says`. `FX` (2 channels, 10 periods, 4 payload lengths) is falsely named (`named=True, leading=['FX']`) on any 6-byte dump observed on `[2414, 2424]` with a tool interval near any of its 10 periods.
- **Repro:** `QA-HYP-SYNC-SUFFIX-MATCH` in [test_qa_acceptance.py](../host/tests/test_qa_acceptance.py); direct `hyp.rank()` probe on `Skyartc` and `FX`.
- **Acceptance criteria:** Exact sync-length match required for `STRUCTURAL` support (shorter suffix matches downgraded to non-structural/neutral); tool-interval corroboration accounts for multiple candidate periods (or requires `m`-adjusted bound); both adversarial probes return `named=False, abstain=True`.

#### DEF-03: Re-analysing a follow-up session silently drops follow-up findings
- **Category:** Missing-evidence reassessment / workflow regression
- **Source:** [runner.py](../host/hdcoll/runner.py#L374-L382), [runner.py](../host/hdcoll/runner.py#L447-L451)
- **Details:** `Runner.reanalyse()` runs with `mode="stored"` and `followup_requests=None`, ignoring `followup_plan.json` and the child session's follow-up captures. On `demo250k`, re-analysing the follow-up session drops `['bind_transition', 'check_coverage', 'followup_evidence', 'inner_check']`.
- **Repro:** `QA-FU-REANALYSE-PRESERVES-FINDINGS` in [test_qa_acceptance.py](../host/tests/test_qa_acceptance.py).
- **Acceptance criteria:** `reanalyse()` on a session with `followup_of` / `followup_plan.json` replays parent captures + child follow-up captures and reproduces the exact same set of findings (including `followup_evidence`, `check_coverage`, `inner_check`, `bind_transition`).

#### DEF-04: Chained follow-ups (`parent → child → grandchild`) discard grandparent captures
- **Category:** Missing-evidence reassessment / operator workflow
- **Source:** [runner.py](../host/hdcoll/runner.py#L351), [protocol_spec.py](../host/tx/protocol_spec.py#L29-L44)
- **Details:** `Stored(self.parent or s)` reads only the immediate parent's index. On `demo250k`, `parent` has 45 captures, `child` has 2 new captures, and `grandchild` re-acquires **41 captures** from scratch instead of replaying the lineage.
- **Repro:** Confirmed via 3-session chain probe (`parent caps: 45 child new caps: 2 grandchild new caps: 41`).
- **Acceptance criteria:** Either recursively chain `Stored` over ancestor sessions (and match in `protocol_spec.evidence_index()`) OR explicitly forbid creating a follow-up from a follow-up session with a clear UI/API error.

#### DEF-05: `followup.py` crashes on partial RSSI and counts all-malformed captures as `evidence_obtained=True`
- **Category:** Missing-evidence reassessment / data integrity
- **Source:** [followup.py](../host/hdcoll/followup.py#L214-L219), [followup.py](../host/hdcoll/followup.py#L349)
- **Details:**
  1. `_summ()` computes `sorted(c["rssi"] for c in good if c.get("rssi") is not None)[len(good) // 2]` — raises `IndexError` when fewer than half of valid frames carry `rssi`.
  2. `evidence_obtained = bool(ok and any(v for v in summ.values() if isinstance(v, (int, float))))` evaluates to `True` when `frames=0, malformed=5` (or when `rssi_dbm_median` is non-zero).
- **Repro:** `QA-FU-SUMM-PARTIAL-RSSI` and `QA-FU-MALFORMED-NOT-EVIDENCE` in [test_qa_acceptance.py](../host/tests/test_qa_acceptance.py).
- **Acceptance criteria:** Compute median over `rssis = sorted(...)` using `len(rssis) // 2`; set `evidence_obtained` to `True` only when actual valid data was captured (e.g., `frames > 0`, `channels_with_energy > 0`, or `lines > 0` for traces).

#### DEF-06: `reassessment.property_dispositions` drops RX abstentions (masked by existing tests)
- **Category:** Missing-evidence reassessment / test-masking defect
- **Source:** [protocol_spec.py](../host/tx/protocol_spec.py#L242-L258), [test_followup_improvement.py](../host/tests/test_followup_improvement.py#L69), [test_tx_followup_interop.py](../host/tests/test_tx_followup_interop.py#L46-L47)
- **Details:** `reassess()` reads `evidence.get("results")` and `evidence.get("refused")` but never `evidence.get("abstained")`. Dispositions for `duplicates` and `failsafe` carry `refusals: []`, `acquisition_results: []`, and no `abstentions` field. Both existing tests masked this by reading `fe.get("abstained")` directly instead of checking `property_dispositions`.
- **Repro:** `QA-REASSESS-KEEPS-ABSTENTIONS` in [test_qa_acceptance.py](../host/tests/test_qa_acceptance.py).
- **Acceptance criteria:** Add `abstentions` to each `property_dispositions` entry (matching `followup_evidence.value.abstained`) and update schema/validator/GUI table to display refusal and abstention reasons per property.

#### DEF-07: Same-second filename collision in `tx/assess` and `tx/approve` (and `identify`)
- **Category:** GUI / HTTP workflow failure
- **Source:** [hdng_app.py](../app/hdng_app.py#L137), [hdng_app.py](../app/hdng_app.py#L255-L261), [hdng_app.py](../app/hdng_app.py#L296), [hdng_app.py](../app/hdng_app.py#L302)
- **Details:** `_txsave()` uses `open(path, "x")` with 1-second timestamp `%Y%m%d%H%M%S`. Rapidly clicking "Assess again" or calling `tx/assess` twice in one second returns **HTTP 400** (`[Errno 17] File exists`). Same pattern at L137 (`identify`). (Exports were already fixed in `store.py` with a `-2` suffix loop.)
- **Repro:** `QA-HTTP-TX-ASSESS-COLLISION` in [test_qa_acceptance.py](../host/tests/test_qa_acceptance.py).
- **Acceptance criteria:** Reuse a unique suffix loop (or microsecond/counter suffix) in `_txsave()` and `identify` report saving; 5 consecutive calls within 1 second all return HTTP 200 with 5 distinct preserved files.

#### DEF-08: MPM-v2 serial-port & transcript handle leak (open from Grok `fee04ac` audit)
- **Category:** Resource leak / live session failure
- **Source:** [runner.py](../host/hdcoll/runner.py#L276-L282), [runner.py](../host/hdcoll/runner.py#L295-L316), [runner.py](../host/hdcoll/runner.py#L412-L416)
- **Details:** `Runner.run()`'s `finally:` block only closes `self.link`; `self._bench` and its transcript file handle `tf` opened in `_open_mpmv2()` leak on every MPM-v2 session. `_open_irx4(reopen=True)` also drops the old `tf` handle without closing it. On Windows, leaked COM port handles block subsequent sessions until process exit.
- **Repro:** `QA-PROV-MPMV2-HANDLE-CLOSE` in [test_qa_acceptance.py](../host/tests/test_qa_acceptance.py).
- **Acceptance criteria:** Close `self._bench` (and underlying serial + transcript handles) in `finally:` and close previous `tf` on IRX4 reopen; two back-to-back MPM-v2 sessions succeed on the same port.

#### DEF-09: `Collection.verify()` misses tampered `result.json`, stray capture files, and truncated `index.jsonl`
- **Category:** Collection integrity & provenance
- **Source:** [store.py](../host/hdcoll/store.py#L194-L206)
- **Details:** `verify()` only checks files listed in `captures/index.jsonl`. Modifying `analysis/001/result.json`, dropping unindexed `captures/A999.json`/`.lines`, or removing the last line of `captures/index.jsonl` all yield `verify()["ok"] == True`.
- **Repro:** `QA-INT-DETECT-RESULT-TAMPER`, `QA-INT-DETECT-STRAY-CAPTURE`, and `QA-INT-DETECT-TRUNC-INDEX` in [test_qa_acceptance.py](../host/tests/test_qa_acceptance.py).
- **Acceptance criteria:** `verify()` additionally validates (a) every `analysis/*/result.json` against `result.sha256`, (b) any `captures/A*.json`/`.lines` file absent from `index.jsonl`, and reports failures cleanly without breaking valid collections.

---

### P2 — Medium Severity

#### DEF-10: Missing `.gitattributes` breaks SHA-256 verification of vendored files & corpus on Windows
- **Category:** Windows installation & portability
- **Source:** repo root (no `.gitattributes`, `core.autocrlf=true`), [test_vendored_mpmv2.py](../host/tests/test_vendored_mpmv2.py), [test_channel_confidence_corpus.py](../host/tests/test_channel_confidence_corpus.py#L80-L82)
- **Details:** Git converts text files to CRLF on Windows checkouts. All 16 text files in `mpmv2_cb6da60/SHA256SUMS` and `grok_4eb1dee/validation/channel_confidence_corpus.json` match their expected SHA-256 **exact to the byte with LF**, but fail on Windows checkout bytes.
- **Repro:** Run `test_vendored_mpmv2.py` or `test_channel_confidence_corpus.py` on a Windows clone with `core.autocrlf=true`.
- **Acceptance criteria:** Add `.gitattributes` forcing `eol=lf` (or `-text`) for vendored/hash-checked files and fixtures; both tests pass on fresh Windows and Linux checkouts.

#### DEF-11: `Start-HOPDIAG-NG.cmd` and `Check-Hardware.cmd` fall through to `python` on app exit error
- **Category:** Windows installation & launcher bug
- **Source:** [Start-HOPDIAG-NG.cmd](../Start-HOPDIAG-NG.cmd#L4), [Check-Hardware.cmd](../Check-Hardware.cmd#L5)
- **Details:** Both use `where py >nul 2>nul && (py -3 ...) || (python ...)`. If `py -3` launches the app and the app exits non-zero (e.g., port 8765 already in use or error), `cmd.exe` immediately invokes `python` as well — which on PCs with Inkscape/QGIS/MSYS2 resolves to a different Python (`C:\Program Files\Inkscape\bin\python.exe` on this machine!).
- **Repro:** `QA-WIN-Start-HOPDIAG-NG.cmd`, `QA-WIN-Check-Hardware.cmd` in [test_qa_acceptance.py](../host/tests/test_qa_acceptance.py).
- **Acceptance criteria:** Replace with `if errorlevel 1` branch on `where py` alone so only one Python interpreter is ever invoked.

#### DEF-12: GUI workflow gaps in `ui.html` (missing abstentions, unguarded blocked review/sim, missing disposition reasons)
- **Category:** GUI workflow failures
- **Source:** [ui.html](../app/ui.html#L263-L266), [ui.html](../app/ui.html#L276-L298)
- **Details:**
  1. Uploaded-file follow-up preview (`#fup`) renders `pl.refused` only; `pl.abstained` is silently omitted.
  2. `txPanel` renders "Show the exact handoff to review" / approve / simulate buttons even when `rep.decision === "blocked"` (e.g., `sim` sessions).
  3. `txPanel` disposition table shows `evidence_obtained`, `disposition`, and `finding_status` without RX refusal or abstention reasons.
- **Repro:** `QA-UI-FUP-SHOWS-ABSTAINED`, `QA-UI-TX-BLOCKED-GUARD`, `QA-UI-TX-DISP-REASONS` in [test_qa_acceptance.py](../host/tests/test_qa_acceptance.py).
- **Acceptance criteria:** `#fup` preview lists `pl.abstained` with reasons; `txPanel` disables/explains review & simulate when `decision !== "offline-candidate-requires-review"`; disposition table displays RX refusal/abstention reasons. Add browser coverage in `test_app_gui.py`.

#### DEF-13: Windows-incompatible POSIX `pty` usage in `test_identify.py` and `sim/bench_emulator.py`
- **Category:** Windows testability & portability
- **Source:** [test_identify.py](../host/tests/test_identify.py#L7), [bench_emulator.py](../sim/bench_emulator.py#L132), [test_mpmv2_session.py](../host/tests/test_mpmv2_session.py#L37)
- **Details:** Both crash on Windows (`ModuleNotFoundError: No module named 'termios'`; `AttributeError: module 'os' has no attribute 'openpty'`).
- **Acceptance criteria:** `test_identify.py` uses an in-memory fake serial stream (`open_port`) on Windows (or skips cleanly); `bench_emulator.py` supports a TCP/in-memory transport on Windows (or `test_mpmv2_session.py` skips cleanly with explicit `SKIPPED:`).

#### DEF-14: Failed `Store.import_zip()` leaves orphaned `.import_*` dirs with read-only files on Windows
- **Category:** Collection integrity / Windows cleanup
- **Source:** [store.py](../host/hdcoll/store.py#L139-L148)
- **Details:** `import_zip()` sets `stat.S_IREAD` before `os.rename()`. If an error occurs afterward, `shutil.rmtree(tmp, ignore_errors=True)` fails silently on Windows because read-only files cannot be unlinked without clearing `S_IREAD`.
- **Repro:** `QA-INT-ZIP-CLEANUP-WINDOWS` in [test_qa_acceptance.py](../host/tests/test_qa_acceptance.py).
- **Acceptance criteria:** Provide an `onexc`/`onerror` chmod handler in `shutil.rmtree` (or apply `chmod` only after `os.rename`); zero `.import_*` directories remain after any failed import.

#### DEF-15: `Recording.acquire()` labels emulated MPM-v2 captures as `"MPM-v2 bench (Sonoff ZBDongle-P)"` (open from Grok `fee04ac`)
- **Category:** Provenance accuracy
- **Source:** [runner.py](../host/hdcoll/runner.py#L135)
- **Details:** Uses `INSTRUMENT_NAMES.get(r.mode, r.mode)` unconditionally, even when `r.identity["simulated"]` is `True`.
- **Repro:** `QA-PROV-EMU-INST-NAME` in [test_qa_acceptance.py](../host/tests/test_qa_acceptance.py).
- **Acceptance criteria:** Use `(r.identity or {}).get("instrument")` when emulated so capture records never claim physical ZBDongle-P hardware.

#### DEF-16: `protocol_spec.assess()` reports only the first contradicted required property
- **Category:** Missing-evidence reassessment
- **Source:** [protocol_spec.py](../host/tx/protocol_spec.py#L173-L179), [protocol_spec.py](../host/tx/protocol_spec.py#L211-L213)
- **Details:** Stops at the first `bridge.Rejected` in `_construct_profile()` and rewrites `missing_information` only for `report["comparisons"][0]`, leaving additional mismatched properties labelled generic `unresolved`.
- **Repro:** `QA-TX-MULTI-CONFLICT` in [test_qa_acceptance.py](../host/tests/test_qa_acceptance.py).
- **Acceptance criteria:** When two or more required properties mismatch the template, all of them appear in `comparisons` and carry `status: "contradicted"` in `missing_information`.

#### DEF-17: Embedded `\r` in capture lines breaks `n_lines` roundtrip
- **Category:** Collection integrity
- **Source:** [store.py](../host/hdcoll/store.py#L280-L284), [store.py](../host/hdcoll/store.py#L310-L316)
- **Details:** `add_capture()` records `n_lines=len(lines)` and writes `\n`, but `capture()` calls `f.read().splitlines()`, which also splits on `\r` (`recorded n_lines=2`, returned `3` lines).
- **Repro:** `QA-INT-CR-ROUNDTRIP` in [test_qa_acceptance.py](../host/tests/test_qa_acceptance.py).
- **Acceptance criteria:** Either strip/reject `\r` before hashing and writing, or split strictly on `\n` when reading back (`text.rstrip("\n").split("\n")`).

#### DEF-18: Tests that crash or skip silently without demonstrating coverage
- **Category:** Test quality
- **Source:** [run_beta_tests.py](../tools/run_beta_tests.py#L10-L41), [test_protocol_spec.py](../host/tests/test_protocol_spec.py#L29), [test_rx_tx_bridge.py](../host/tests/test_rx_tx_bridge.py#L21), [test_protocol_spec_schema.py](../host/tests/test_protocol_spec_schema.py#L10), [test_app_gui.py](../host/tests/test_app_gui.py#L13)
- **Details:**
  - `run_beta_tests.py` omits 8 tests, checks `"SKIPPED"` only on the last stdout line, and indexes `splitlines()[-1]` without guarding empty stdout on `--self-test`.
  - `test_protocol_spec.py` and `test_rx_tx_bridge.py` crash with `IndexError` when run without CLI args.
  - `test_protocol_spec_schema.py` crashes with `ModuleNotFoundError: jsonschema` (unlike `test_contract_envelope.py` which skips cleanly).
  - `test_app_gui.py` does not test `#/hw`, `txPanel`, `#fup` follow-up UI, capture compare dialog, zip import, or session resume, and hardcodes `/tmp/hdng_gui_fail.png`.
  - `test_real_corpus_manifest.py` prints blank `FAIL ` without stderr when `build_real_corpus_manifest.py` fails.
- **Acceptance criteria:** All tests emit explicit `SKIPPED:` or clean usage errors when prerequisites are missing; `run_beta_tests.py` lists all host tests and reports `NOTRUN`/`SKIP` accurately; `test_app_gui.py` covers `txPanel` + `#fup` preview + `#/hw` and uses `tempfile.gettempdir()`.

---

### P3 — Low / Latent / Documentation Drift

| ID | Summary | Source | Acceptance Criteria |
|---|---|---|---|
| DEF-19 | `/api/probe` with missing `"port"` returns HTTP 200 with `KeyError: 'port'` instead of HTTP 400 | [hdng_app.py](../app/hdng_app.py#L155-L167) | Return HTTP 400 with clear validation message |
| DEF-20 | `hwdiag._windows_devices()` raises unhandled `JSONDecodeError` on malformed PowerShell JSON | [hwdiag.py](../host/irx4/hwdiag.py#L46) | Catch `ValueError` and return `(None, "device list parse error: ...")` |
| DEF-21 | `flow.blind()` includes `dt == 0` in `intervals` when identical timestamps appear (inconsistent with `dt_us` branch) | [flow.py](../host/imports/flow.py#L155) | Filter `dt > 0` before binning intervals |
| DEF-22 | `hyp.rank()` channel-match chance `(n/84)^k` not clamped with `min(1.0, ...)` (latent; no DB entry currently has `n > 84`) | [hyp.py](../host/hypotheses/hyp.py#L305) | Wrap with `min(1.0, ...)` |
| DEF-23 | `runner._same()` treats `True != 1` while `protocol_spec.evidence_index()` uses Python dict `==` (`True == 1`) | [runner.py](../host/hdcoll/runner.py#L75-L87), [protocol_spec.py](../host/tx/protocol_spec.py#L35) | Reuse canonical comparison helper across both |
| DEF-24 | `hdng_app.py` uses `json.load(open(...))` without `with` in `_txload()` and other sites (file-handle leak) | [hdng_app.py](../app/hdng_app.py#L265) | Use `with open(...)` context managers |
| DEF-25 | `test_historical_tx_assessment.py` & `test_payload_replay.py` shell out to `git show`, failing in non-git/sandboxed environments; stale log message `"RX parser integration pending"` | [test_historical_tx_assessment.py](../host/tests/test_historical_tx_assessment.py#L19), [test_payload_replay.py](../host/tests/test_payload_replay.py#L77) | Skip git-blob checks gracefully when git is unavailable; remove stale message |
| DEF-26 | Stale docs: `STATUS.md` says `0.2.0-candidate` / "IRX4 Plus as the only capture instrument"; `derive.py` L135/139 says XN297 1M preamble is "planned; not in this beta"; `INSTALL_WINDOWS.md` L9 still asks to `pip install pyserial` despite vendored pyserial 3.5 | [STATUS.md](../STATUS.md#L3), [derive.py](../host/hdcoll/derive.py#L135), [INSTALL_WINDOWS.md](../docs/beta/INSTALL_WINDOWS.md#L9) | Reconcile all three against `BETA_STATUS.md` `0.3.2-candidate` |
| DEF-27 | Pure-Python fallback performance: `test_emitters_synthetic.py 2` takes 17s without `numpy` (~8.5 min for 60 draws) | [test_emitters_synthetic.py](../host/tests/test_emitters_synthetic.py) | Document expected runtime without `numpy` or speed up fallback |

---

## 5. Checks That Passed (Independent Verification)

- `QA-HTTP-AUTH` / `QA-HTTP-HOST`: Tokenless requests and foreign `Host:` headers rejected with HTTP 403.
- `QA-HTTP-MISSING-CAP`: Missing capture ID returns HTTP 404.
- `QA-INT-BASE` / `QA-INT-EXPORT-NO-COLLIDE` / `QA-INT-DETECT-LINES` / `QA-INT-ZIP-TRAVERSAL`: Fresh verify, same-second exports, tampered `.lines` detection, and zip path-traversal rejection all pass.
- `QA-DISC-LABEL-ISOLATION`: Identical dump bytes imported under `SGF22_real_capture.txt` (`SGF22`) vs `Bayang_fake_label.txt` (`Bayang`) produce identical blind findings.
- `QA-DISC-UNKNOWN-ABSTAINS` / `QA-DISC-GARBAGE-ABSTAINS` / `QA-DISC-NOISE-250K-ABSTAINS`: Independent unknown 11-byte XN297 dump, garbage text file, and 250k noise-only simulated world all abstain cleanly without false protocol claims.
- `QA-HWDIAG-SINGLE-OBJ`: Single PowerShell JSON object is properly wrapped into a list.

---

## 6. Ownership Routing

- **Claude (`research/hopdiag-ng-irx4-beta`):** DEF-02, DEF-03, DEF-04, DEF-05, DEF-07, DEF-08, DEF-09, DEF-10 (`.gitattributes`), DEF-11, DEF-12, DEF-13, DEF-14, DEF-15, DEF-17, DEF-18 (`run_beta_tests.py` + `test_app_gui.py`), DEF-19–DEF-24, DEF-26.
- **Codex (`codex/hopdiag-tx` / `codex/hopdiag-corpus`):** DEF-01 (`PAYLOAD_REPLAY.json` regeneration after Claude confirms `ea0ea11`), DEF-06 (`property_dispositions` abstentions), DEF-16 (`assess()` multi-conflict reporting), DEF-18 (`test_protocol_spec*` / `test_rx_tx_bridge` guards), DEF-25.

