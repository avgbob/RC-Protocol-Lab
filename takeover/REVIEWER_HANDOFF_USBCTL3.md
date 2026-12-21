# USBCTL3 (c4) reviewer handoff: for the independent Claude reviewer

**Candidate.** `fw=p51r2c4`, **c4 r2**. The image hash, source commit and package hash are in `review-packages/usbctl3/MANIFEST.json` and in `CURRENT_HANDOFF.md`.

**Status.**
- Author verification only. **Not accepted.** No hardware was used, nothing was flashed, no RF.
- Hardware stays on hold until your verdict (operator 13:59, 14:03).

**Your checklist:** `openhands-research/usbctl-review/USBCTL3_ACCEPTANCE_CHECKLIST.md` at `c3da4a9`. Each item maps to evidence in §4 below.

## 1. What changed, and where

| Item | Location |
|---|---|
| Contract (authoritative) | `hopdiag-usb-audit/CONTROL_PROTOCOL.md` §3.2 |
| Source | `hopdiag-usb-audit/fw/control4-src/Multiprotocol/`, a new tree copied from c3x r5. Only `P51_usb_control.h` and `SGF22_nrf24l01.ino` differ from c3x r5: `diff -r fw/control3x-src fw/control4-src` |
| Build | `hopdiag-usb-audit/fw/build_variants.py --only ctl4 ctl4-off`. `ctl4` links with `--wrap=usb_cdcacm_set_hooks --wrap=SetDeviceAddress`. `ctl4-off` must equal R2 `e41004b8…` |
| Images | c4 r2: `fw/images/ctl-on-c4/`. c4 r1 `23c1b078…`: `fw/images/experimental/ctl4-r1/`, preserved and superseded (see §3) |
| Preserved, unchanged | c1 `510b8ec1`, c2 `5a45c491`, c3x r1 `27309597`, r4 `8ee0df35`, r5 `84c3d567`, TFIX1 `b3be0d35`, every TI image. TFIX1 is separate: c4 contains no timer change |

**c4 versus c2 / c3x, in short** (§3.2 is the rule):
1. **APPLY stages.** The stage is released only once the receive-ring snapshot taken at APPLY is consumed; the commit point is the `Update_All` restart.
2. **A 384-byte reply queue.** Input is read while replies drain, so cancellation is independent of transmission.
3. **Tick revokes on bind and on autobind.** ARM is refused with `AUTOBIND`. The glue never raises a restart under `WAIT_BIND`, autobind or a bind in progress (r2), and never withdraws a radio-held flag.
4. **A USB bus reset is a connection boundary** (`__wrap_SetDeviceAddress(0)`). Your R-02 stale re-base is kept as a second guard.
5. **STATUS gains `stg=`.** Wire-compatible: protocol 1 hosts ignore unknown keys. `p51ctl_link` accepts `p51r2c4` only with `expect_fw`. Its default accepted id is still c2.

## 2. Environment and rebuild

- xPack `arm-none-eabi-gcc` 8.3.1-1.4 linux-x64, tarball `31338c3b8bdb32d9082a857f6d65a57c033e7d6eba1662a30c7fb3e83ff46597`.
- multi4in1 STM32F1 board package 1.3.1, tarball `1b95420a2db6e780329e8090ce50fa1a1c36058d21f0492743d5d32908ffece3` (`platform.txt` `a82b073a…4323`). The raw GitHub URL can be blocked; a `git clone` of `pascallanger/DIY-Multiprotocol-TX-Module-Boards` contains the same archive.
- Python 3.11 or later (`p51ctl_model.py` now also parses on 3.11), with `unicorn` 2.1.x, `pyelftools` and `capstone`.

```sh
export GCC_BIN=<xpack>/bin BOARD=<pkg>/package_multi_4in1_stm32_board_v1.3.1 NM=$GCC_BIN/arm-none-eabi-nm
python3 hopdiag-usb-audit/fw/build_variants.py --board $BOARD --gcc $GCC_BIN --out /tmp/bv --only ctl4 ctl4-off
sha256sum /tmp/bv/ctl4/*.bin hopdiag-usb-audit/fw/images/ctl-on-c4/*.bin        # must be equal
python3 tools/build_review_packages.py --check                                 # every manifest hash vs the tree
```

## 3. History of the candidate (author side)

- **c4 r1 `23c1b078…`**, built from the clean commit `df0ceca`, was never submitted.
- It passed the author's matrix. The pinned IV differential (`7cb16db`, `run_regression.sh` with `ELF=`) then showed one c4-only difference class, `restart_not_allowed_by_spec`. Cause: with a computer preset running, a radio bind flagged **without** its restart made r1's revocation raise the revert restart **during the bind**, which re-initialises the bind. With the real radio ordering this is unreachable, because a bind is always raised and consumed together with its restart. Radio ownership must not rest on that ordering, though.
- **r2** adds `!IS_BIND_IN_PROGRESS` to the raise condition. The matrix case `B8_bind_without_restart` fails on r1 and passes on r2.
- The other IV-differential classes on c4 are the intended rules:
  - `NEED_HELLO`, which c3x r5 shows too;
  - `NOT_ARMED` / `BIND_ACTIVE` after a bind, from §3.2.3 item 6.

  The IV model predates both. Details: `takeover/verification/USBCTL3_REPORT.md` §4.

## 4. Commands and where each checklist item is shown

| Checklist | Command or evidence | Expected |
|---|---|---|
| A1–A4 | §2 rebuild; `tools/build_review_packages.py --check`; `BENCH_PROVENANCE.json` (`source_tree_clean: true`, `source_commit`); `objcopy -O binary` of the ELF equals the bin minus its last 24 bytes | equal hashes |
| A5, A7 | `python3 independent-verification/tools/iv_binary.py` (yours), or `arm-none-eabi-nm --size-sort` diff c2 → c4. The changed functions are listed in `USBCTL3_REPORT.md` §2; `loop()`, `SGF22_callback`, the vectors and all TIMER code are unchanged | as declared |
| B0 | `CONTROL_PROTOCOL.md` §3.2 | — |
| B1–B9, C1–C6, D2/D3/D5, F1/F3/F5, G1/G2 | `python3 takeover/verification/test_usbctl3_matrix.py --jobs 2` (every image: c1, c2, c3x r1/r4/r5, c4 r1, c4). Historical failures are listed per image in `usbctl3_expected_failures.json` | `RESULT: OK`; c4 r2 139/139 PASS (about 2 h for all seven images; `--from-json results/usbctl3/matrix_final.json` re-classifies the stored run) |
| B10 | `repro_usbctl1.py --elf c4.elf` (IV-F001 STOP/DISARM/HELLO, F002, F003, F012: `contract_holds` true); your IV `run_regression.sh` with `ELF=c4.elf` (findings `--fixed` PASS, 336-combination scope sweep PASS; differential: see §3) | as stated |
| C7 | `test_reconnect_latch_c3x.py --elf c4.elf --c2 c2.elf --nm $NM --fw p51r2c4` (bootloader B1/B2 identical to c2; latch L0–L5) | 8 OK |
| D4 | `takeover/verification/test_restart_invariant.py` (c2, c3x, c4 trees; protocol_init early returns) | OK |
| E1–E4 | your `adv_cost.py` on c4; the matrix's per-call maxima; `USBCTL3_REPORT.md` §5 | see the report |
| F4 | IV scope sweep (B10) | PASS |
| G3 | `FWCTL_VARIANT=c4 python3 hopdiag-usb-audit/tests/test_p51ctl_firmware.py` (the c4 PC harness sends one chunk of at most `min(64, rate)` per call; `FW.rate()`) | 44 OK |
| G4 | `C2_ELF=c4.elf C3X_ELF=c4.elf sh openhands-research/usbctl-review/run_review.sh` | see the next section |

### G4 with your own cases: two criterion issues

- **A2:** its verdict requires `"PONG"` in the replies. The firmware's PING reply code is `PING` on every image, so A2 cannot pass on any image. On c4 the new host is served (`SESSION`, `PING`), and that happens in your reset model, which runs no hook: so it is c4's second guard, the R-02 re-base, that works there.
- **A6a/A6b:** these inject at fixed c3x r1 addresses (`0x080035AC`, `0x0800351C`) and report `fired: 0` on any other image. The USBCTL3 matrix injects at the `usb_cdcacm_rx` call located by symbol and honours PRIMASK as the NVIC does (C5, C2b), and it asserts that the injection fired.

## 5. Not established

- No silicon timing. Every time figure is an emulated estimate.
- Host-driver DTR behaviour at enumeration (your U-4). c4 no longer depends on it: a replug is a bus reset.
- The `usbReset` → `SetDeviceAddress(0)` call order is taken from the libmaple source (board package 1.3.1). The wrap is verified in the linked image; the order in which the ISR empties the rings is modelled, not executed.
- PostgreSQL, Docker and hardware: outside this candidate.
