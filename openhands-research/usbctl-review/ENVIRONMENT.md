# Environment

Review of USBCTL2 (c2) and the experimental c3x firmware, 2026-12-21. Offline only: no hardware flashed, no RF, nothing deployed, nothing pushed.

## Workspace

| Item | Value |
|---|---|
| Repository | `/projects/RC-Protocol-Lab-qwen`, a git worktree of `/home/claude/src/lab` (the path did not exist; it was created with `git worktree add -b openhands/qwen-usbctl-review /projects/RC-Protocol-Lab-qwen 4251129…`) |
| Branch | `openhands/qwen-usbctl-review` (local only) |
| Start commit | `4251129688ad73b872c4a1b5e86537da2e1f8ac8` (on `origin/claude/unified-protocol-lab-takeover`) |
| Files written | only `openhands-research/usbctl-review/` (this directory). No firmware or reference file was changed. |

## Host

| Item | Value | Evidence |
|---|---|---|
| OS | Linux, 2 CPU, no GPU | — |
| Python | 3.13.18 | `logs/phase1.txt` |
| Disk | 49 GB free of 252 GB, checked before any build | `logs/phase1.txt` (`df`) |
| Isolated venv | `/tmp/qvenv`: capstone 5.0.9, pyelftools 0.33, pyserial 3.5, unicorn 2.1.4 | `logs/pip_freeze.txt` |
| g++ | `/usr/bin/g++` (HOPDIAG simulator in `run_all.sh`) | — |

## Firmware toolchain

| Item | Value | Evidence |
|---|---|---|
| Compiler | xPack `arm-none-eabi-gcc` 8.3.1 20190703 (8.3.1-1.4), `/home/claude/tc/xpack-arm-none-eabi-gcc-8.3.1-1.4/bin` | `logs/phase1.txt` |
| Board package | multi4in1 STM32F1 1.3.1, `/home/claude/tc/pkg/hardware/STM32F1/1.3.1` | — |
| `platform.txt` SHA-256 | `a82b073acd89b04b3217e531a4fd8a906249b69ad369b8e5bc8238face574323`, equal to the value the handoff records | `logs/phase1.txt` |
| Toolchain tarball hashes | **Not verified.** The toolchain was already installed; no tarball was downloaded, so its archive hash could not be compared. | — |

No large download was needed. The toolchain and board package were already on disk.

## Not available (affects REPRODUCTION.md)

- Playwright and a browser, needed by `test_hopdiag_log_browser`, `test_hosted_browser`, `gui_browser` and `extracted_gui_package`. These are GUI suites, outside the firmware scope of this review.
- A `DIY-Multiprotocol-TX-Module` checkout at commit 0030585a, needed by `p51-v13/verify_stage6.py` (`P51_MULTI_REPO`).
- Hardware of any kind. Every timing figure here is an emulated instruction count, not a measured time.
