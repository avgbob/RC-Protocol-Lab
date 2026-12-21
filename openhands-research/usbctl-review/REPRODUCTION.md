# Reproduction (Phases 1 and 2)

All commands were run from `/projects/RC-Protocol-Lab-qwen` with:

```
export PATH=/tmp/qvenv/bin:$PATH
export GCC_BIN=/home/claude/tc/xpack-arm-none-eabi-gcc-8.3.1-1.4/bin
export BOARD=/home/claude/tc/pkg/hardware/STM32F1/1.3.1
NM=$GCC_BIN/arm-none-eabi-nm
xz -dkc hopdiag-usb-audit/fw/images/ctl-on/firmware.elf.xz               > /tmp/q_c1.elf
xz -dkc hopdiag-usb-audit/fw/images/ctl-on-c2/firmware.elf.xz            > /tmp/q_c2.elf
xz -dkc hopdiag-usb-audit/fw/images/experimental/ctl3x/firmware.elf.xz   > /tmp/q_c3x.elf
```

Full command output is in `logs/`. Each line below is an observation from that output.

## Phase 1: evidence verification

| Check | Result | Log |
|---|---|---|
| Committed image hashes: c2 `5a45c491…` (67,916 B), c1 `510b8ec1…`, TFIX1 `b3be0d35…`, c3x `27309597…` (68,332 B) | match `BENCH_PROVENANCE.json` and the handoff | `phase1.txt` |
| Provenance: c2 from source commit `765e009`, c3x from `1941df03`, both `source_tree_clean: true`; c3x `extra_ldflags: -Wl,--wrap=usb_cdcacm_set_hooks` | as claimed | `phase1.txt` |
| Rebuild at HEAD 4251129 (`hopdiag-usb-audit/fw/build_variants.py`) | r2, ctl-off and tfix-off = `e41004b8…`; ctl-on = c2 `5a45c491…`; tfix = `b3be0d35…`; ctl3x = `27309597…`. All byte-identical to the committed images | `build_variants.txt`, `build_ctl3x.txt` |
| Committed ELF ↔ committed bin | For c1, c2 and c3x, `objcopy -O binary` of the ELF is a byte-identical prefix of the bin. The 24 remaining bytes are the MULTI signature `multi-x00001b81-01030477` that `build_bench_reproducible.py:26` appends | `elf_vs_bin.txt` |
| Validation package `dist/P51-Hardware-Validation-Package.zip` | SHA-256 `b6b64ab66410463d321d6ef551a3b1f1a489042ff8a034050686280ca9f05041`, 462,759 B, equal to `CURRENT_HANDOFF.md`. `SHA256SUMS.txt` inside verifies 33/33 entries. Its USBCTL2 image is `5a45c491…`. It contains no c3x image | `package_verify.txt` |

## Phase 2: existing offline tests

| Suite | Image | Result | Log |
|---|---|---|---|
| `takeover/verification/repro_usbctl1.py` | c1 | F001, F002, F003, F012 reproduce (contract fails) | `repro_c1.txt` |
| same | c2 | all contracts hold | `repro_c2.txt` |
| same (**run by this review, not by the author**) | c3x | **IV-F001 contract fails for STOP, DISARM and HELLO** (`flag_pending_after_pass: true`). F002 and F012 hold | `repro_c3x.txt` |
| `test_dtr_race.py` | c2 | 7 OK | `dtr_race_c2.txt` |
| `test_reconnect_latch_c3x.py` (includes B1/B2 bootloader differential) | c3x vs c2 | 8 OK | `latch_c3x.txt` |
| `test_restart_invariant.py` | source | 1 OK | `restart_invariant.txt` |
| IV regression (`independent-verification/run_regression.sh`: findings, 336-combination scope sweep, random differential) | c2 | PASSED | `iv_regression_c2.txt` |
| same | c3x | **findings test FAILED: `test_F001_revocation_before_restart_causes_no_restart` (STOP)**; scope and differential not reached (the script stops at the first failure) | `iv_regression_c3x.txt` |
| `takeover/run_combined_regression.sh` (contains `hopdiag-usb-audit/run_all.sh`) | all | 27 PASS, 5 FAIL. All 5 failures are environmental: Playwright missing (4 browser suites) and no `P51_MULTI_REPO` checkout (`verify_stage6`). Every firmware-related suite passes, including `usb_audit_run_all` ("ALL OFFLINE CHECKS PASSED") | `combined_regression.txt`, `combined_regression_suites/` |

The c3x failures were not reported in the handoff. The cause is analysed in FINDINGS.md R-01. It is not an emulator artefact: the same failure appears in the author's own harness and in the independent one.

## Commands

```
python3 takeover/verification/repro_usbctl1.py --elf /tmp/q_c3x.elf --nm $NM --json /tmp/repro_c3x.json
(cd /home/claude/src/lab/independent-verification && ELF=/tmp/q_c3x.elf sh run_regression.sh)
sh takeover/run_combined_regression.sh /tmp/q_combined
python3 openhands-research/usbctl-review/tools/adv_cases.py --c2 /tmp/q_c2.elf --c3x /tmp/q_c3x.elf --json out.json
python3 openhands-research/usbctl-review/tools/adv_cost.py /tmp/q_c2.elf /tmp/q_c3x.elf
```
