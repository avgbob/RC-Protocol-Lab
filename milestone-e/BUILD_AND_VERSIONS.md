# Building the Milestone E image, and the versions that belong together

For the final build `fw=p51r2e3`, image SHA-256 `22e04745d1647f73c186cbda8ecd6a1efb98f66b64516ce9b9c463ad868cecd0`. It is accepted as software, in emulation. It has no hardware acceptance and was never flashed; the file name still reads SUBMITTED and HW_UNVALIDATED. Nothing here authorizes flashing or RF transmission.

## Build

You need Linux with Python 3 and:

| Tool | Pinned version | Checked by |
|---|---|---|
| Compiler | xPack GNU Arm Embedded GCC 8.3.1-1.4 (`arm-none-eabi-g++` 8.3.1 20190703) | version text |
| Board package | Multi 4-in-1 STM32F1 board 1.3.1 (`package_multi_4in1_stm32_board_v1.3.1`) | SHA-256 of `platform.txt`, `a82b073a…` |

```
git checkout e43b5d81638025602a57501a5a5345d1e4620427
python3 hopdiag-usb-audit/fw/build_variants.py --board <board package> --gcc <compiler>/bin --out <folder> --only e3 e3-off
sha256sum <folder>/e3/P51_R2_E3_SUBMITTED_HW_UNVALIDATED_AETR.bin
```

- **Expected:** the image hash above, 73,228 bytes. Later commits give the same image as long as `hopdiag-usb-audit/fw/control5-src` is unchanged.
- `e3-off` has control compiled out and R2's own `XN297_EMU.ino` put back. The script stops unless it is byte-identical to the published R2 image (`e41004b8…`).
- `BENCH_PROVENANCE.json` beside the image names the commit, whether the tree was clean, and the hash of every source file and pinned library.
- The ELF holds build paths. Its hash (`79ba372a…` for the stored one) differs from folder to folder; the image doesn't.

## Versions

| Part | Version | Where it is defined |
|---|---|---|
| Firmware identity | `p51r2e3` | every reply, `fw=` |
| USB control protocol | 1, revision c4 r3 | `hopdiag-usb-audit/CONTROL_PROTOCOL.md`; `CAPS;p=1` |
| Runtime configuration contract | draft 3 | `RUNTIME_CONFIGURATION_CONTRACT.md` |
| Runtime candidate support | 1 | `CAPS;cv=1` |
| Candidate file format | `rc-lab-candidate/1` | `CANDIDATE_SCHEMA.md` |
| Capability description | `rc-lab-capabilities/1` | `FIRMWARE_CAPABILITY_SCHEMA.md` |
| Reference candidates | `rc-lab-reference-candidates/1` | `backend/candidates.py` |
| Backend interface | `workbench/1` | `GUI_BACKEND_INTERFACE.md` |
| Host library | knows `p51r2e3`; requires the HELLO nonce | `hopdiag-ng/host/p51ctl_link.py`, `KNOWN_FW` |

Limits that the module reports itself in `CAPS`: lease at most 120 s (`lm`), link watchdog 2,000 ms (`lk`), computer bind at most 30 s (`bw`).

## Checking a copy

`python3 review-packages/verify.py milestone-e-e3` re-hashes the image, the ELF, the source and the tests. The emulator needs the two packages in `requirements-emulator.txt`. It reads the symbols from the ELF itself; only the tests that also run the USB driver model (`usbdrv_emu.py`) still need `arm-none-eabi-nm` from the compiler, named in the variable `NM`.
