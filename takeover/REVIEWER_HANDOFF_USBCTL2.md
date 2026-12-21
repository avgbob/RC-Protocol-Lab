# Reviewer handoff: USBCTL2 (`5a45c491…`), for a separate reviewer

> **Superseded as the entry point (2026-12-21, 12:07 decision):** use `review-packages/usbctl-comparative/`, which reviews USBCTL2 and c3x r4 comparatively, with a verified manifest. This file stays as background.

You are the **separate reviewer** the operator requires.

The session that wrote this document designed, implemented and verified USBCTL2, and also ran the independent-
verification (IV) branch's methods on it. Under the operator's rule, that session cannot accept its own firmware.
Your verdict is the acceptance step.

Treat every claim below as **unverified until you reproduce it**. Prefer your own methods where you can.

**Rules for the review:**

- Offline only. No flashing, no hardware operation, no RF, no aircraft.
- Do not modify `claude/unified-protocol-lab-takeover`, `main`, Codex branches or upstream.
- Work on a new branch, e.g. `review/usbctl2-<date>`, made from the takeover head you review.
- Write your verdict to `takeover/review/REVIEW_USBCTL2_<date>.md` on that branch:
  **ACCEPT**, **REJECT** or **ACCEPT WITH CONDITIONS**, with the evidence for each item in §6.
- Record the exact commit you reviewed.
- If you change any code to test it, say so; never ship the change as part of the verdict.

## 1. What is under review

| | |
|---|---|
| Image | `hopdiag-usb-audit/fw/images/ctl-on-c2/P51_R2_USBCTL2_BENCH_ONLY_HW_UNVALIDATED_AETR.bin` |
| SHA-256 | `5a45c491a0625758fe6d90bb1d2376467b9f3ccd165b13ab07f3c938686066e2` (67,916 B) |
| Source | commit `765e009`, `hopdiag-usb-audit/fw/control-src/Multiprotocol/` (`P51_usb_control.h`, glue in `SGF22_nrf24l01.ino`, `P51_control.h`) |
| Firmware id / contract | `fw=p51r2c2`; `hopdiag-usb-audit/CONTROL_PROTOCOL.md` (protocol 1, revision c2) |
| Supersedes | USBCTL1 `510b8ec1…` (`fw=p51r2c1`), which has four confirmed defects: IV-F001, F002, F003, F012 |
| Not in scope | TFIX1 (`b3be0d35…`, timer fix; reviewed separately and never combined), the instrumented TI images (measurement only), GUI |

The c2 change is: `git diff c849ade~1 765e009 -- hopdiag-usb-audit/fw/control-src`.

It contains:

- **F001:** invariant-based withdrawal of the control's own restart flag (glue).
- **F002:** a scope gate. Out of SGF22/F35 the control is refused (`NOT_P51`), ownership is revoked (`REVOKED_SCOPE`), and the restart request is cleared.
- **F003:** retransmissions. Read-only verbs (PING, STATUS, CAPS, VERBS) are executed again. Other verbs are not executed again: they replay as `<code>;rep=1` with current fields.
- **F012:** while no host is attached, up to 64 ring bytes are discarded per service call, through `p51ctl_discard_byte()`.

## 2. Environment (pinned)

| Item | Source | SHA-256 |
|---|---|---|
| xPack arm-none-eabi-gcc 8.3.1-1.4 linux-x64 | `https://github.com/xpack-dev-tools/arm-none-eabi-gcc-xpack/releases/download/v8.3.1-1.4/xpack-arm-none-eabi-gcc-8.3.1-1.4-linux-x64.tar.gz` | `31338c3b8bdb32d9082a857f6d65a57c033e7d6eba1662a30c7fb3e83ff46597` |
| multi4in1 STM32 board package 1.3.1 | `https://github.com/pascallanger/DIY-Multiprotocol-TX-Module-Boards/raw/master/archives/package_multi_4in1_stm32_board_v1.3.1.tar.gz` | `1b95420a2db6e780329e8090ce50fa1a1c36058d21f0492743d5d32908ffece3` (its `platform.txt`: `a82b073a…4323`) |
| Python | 3.10+ with `pyelftools unicorn pyserial` (`playwright` only for GUI suites) | |
| MULTI upstream (some verifiers) | a clone of `pascallanger/DIY-Multiprotocol-TX-Module` as `P51_MULTI_REPO` | |

```sh
export GCC_BIN=<xpack>/bin BOARD=<extracted>/package_multi_4in1_stm32_board_v1.3.1 P51_MULTI_REPO=<multi clone>
```

## 3. Reproduce the image

```sh
python3 hopdiag-usb-audit/fw/build_variants.py --board $BOARD --gcc $GCC_BIN --out /tmp/bv
# asserts: r2 = e41004b8…, ctl-on = 5a45c491… (USBCTL2), tfix = b3be0d35…; ctl-off/tfix-off = R2
sha256sum /tmp/bv/ctl-on/*.bin hopdiag-usb-audit/fw/images/ctl-on-c2/*.bin
```

Expected: byte-identical. `BENCH_PROVENANCE.json` records `source_commit` and `source_tree_clean: true`.
`tests/test_release_images.py` also rebuilds c1 from `git archive ac04210`.

## 4. The defects and how to reproduce them (c1 fails, c2 holds)

The defects were first found on the IV branch, `claude/independent-research-verification`, which has its own
findings register.

| Defect | Contract text it violates | Reproduce |
|---|---|---|
| IV-F001 | CONTROL_PROTOCOL §3: a revocation before the restart cancels it without any restart | `takeover/verification/repro_usbctl1.py` cases `IV-F001` (STOP, DISARM, HELLO in the same pass as APPLY) |
| IV-F002 | control only for SGF22/F35 | case `IV-F002`: on Bayang, c1 caused 51 restarts in 0.5 s; c2 causes 0 |
| IV-F003 | retransmission must not execute twice; the reply must be current | case `IV-F003` |
| IV-F012 | input from a gone host must never execute | cases `IV-F012_stub`, `IV-F012_new_host`; `takeover/verification/test_dtr_race.py` |

```sh
xz -dkc hopdiag-usb-audit/fw/images/ctl-on/firmware.elf.xz    > /tmp/c1.elf
xz -dkc hopdiag-usb-audit/fw/images/ctl-on-c2/firmware.elf.xz > /tmp/c2.elf
NM=$GCC_BIN/arm-none-eabi-nm
python3 takeover/verification/repro_usbctl1.py --elf /tmp/c1.elf --nm $NM --json /tmp/r1.json   # = results/repro_c1_510b8ec1.json
python3 takeover/verification/repro_usbctl1.py --elf /tmp/c2.elf --nm $NM --json /tmp/r2.json   # = results/repro_c2_5a45c491.json
python3 takeover/verification/test_dtr_race.py --elf /tmp/c2.elf --nm $NM                       # 7 tests
# IV branch (git worktree add ../iv claude/independent-research-verification):
ELF=/tmp/c2.elf sh ../iv/independent-verification/run_regression.sh      # expected PASSED; with c1: 4 expected failures
```

## 5. Everything else to run

```sh
sh hopdiag-usb-audit/run_all.sh                      # firmware-core tests, model differential, Phase I, TFIX1, release rebuild
GCC_BIN=$GCC_BIN BOARD=$BOARD sh takeover/run_combined_regression.sh   # 29 suites incl. host layer, GUI, dtr_race
python3 takeover/verification/test_restart_invariant.py   # who may raise CHANGE_PROTOCOL_FLAG (static)
```

Mutation testing done by the author, for you to spot-check rather than trust:

| Test | Mutation | Caught by |
|---|---|---|
| F003 test | second STATUS not a true retransmission (M4) | rewritten with a restart between identical lines |
| model ≡ firmware differential | no withdrawal of the restart flag | scripted APPLY + same-chunk revocation blocks |
| restart invariant | planted extra raising site | single-pass lexer (the earlier comment stripper was vacuous) |
| `test_dtr_race` | drain removed from `tick()` | G1 and N2 fail (rebuilt image) |
| host stale-reply rule | `EXPECT` disabled | `N1_host_rule_is_needed` |

## 6. Questions for your verdict

1. **The F001 invariant.**
   - Read the glue (`p51ctl_raised`, withdraw when `!restart_req`, raise only in scope and when the flag is clear).
   - Is it true that the only code raising `CHANGE_PROTOCOL_FLAG` is `update_serial_data`, `Update_All` and `p51_ctl_service`?
   - Is it true that a flag raised by the radio is never withdrawn by the control?
2. **The F003 design choice.**
   - c2 re-executes read-only retransmissions, so their content is current. The IV branch's proposal
     (`independent-verification/patches/` on the IV branch; its image is
     `fixtures/usbctl1_iv_proposal_e3d40cc6.bin`) handles retransmissions differently. Compare the two.
   - Is re-execution of PING, STATUS, CAPS and VERBS acceptable under the contract?
3. **The F002 scope.**
   - Is `protocol == PROTO_SGF22 && sub_protocol == SGF22_F35` the right gate?
   - Does any path keep or raise ownership out of scope?
4. **F012 and the reconnect races.** Read `takeover/verification/DTR_RECONNECT_GUARANTEES.md`.
   - **Do you accept the stated non-guarantees N1 and N2, and the judgement in its §4** that host-side measures (G3, G4, G6) are adequate on an aircraft-off bench?
   - Or do you require a firmware change? Note that the obvious one disables the Maple bootloader resets.
4b. **c3x (experimental).** `takeover/verification/RECONNECT_LATCH_C3X.md` closes N1 and N2 with a chained USB hook.
   - Should the bench session test USBCTL2, or should c3x be reviewed and replace it?
   - Run `test_reconnect_latch_c3x.py` and check the bootloader differential (B1, B2).
5. **The timing estimate.** Bench checks U4b, U4f and U4g (`hopdiag-usb-audit/HARDWARE_VALIDATION_PLAN.md`) cover:
   - instruction counts: STATUS 8,976 (correction, independent review R-05: 8,976 is one state; the maximum per call over all states is 9,315 for c2, 9,643 for c3x r1, 9,696 for r4/r5; for USBCTL3 see takeover/verification/USBCTL3_REPORT.md §5); all commands +320–575 vs c1;
   - the 1,500 µs guard.

   Are the criteria right? Steps T3 and A of the plan measure them on hardware.
6. **The validation package.** Approve or reject `dist/P51-Hardware-Validation-Package.zip` by hash, for steps T3 and A.
   The current hash is in `CURRENT_HANDOFF.md`, "Deliverables".

## 7. Known limitations of the evidence

- **The emulators execute the compiled code, but time is estimated.**
  - Unicorn counts instructions. `cycles = instructions × CPI` with CPI between 1 and 2 is an estimate.
  - The instrumented builds (`takeover/timing/`) exist to measure it on hardware.
- **USB is stubbed at the libmaple boundary.**
  - `usb_cdcacm_tx/rx/data_available` and `USBSerial::operator bool` are replaced by stubs.
  - The interrupt-side behaviour is modelled, not executed: packet arrival, NAK flow control, `SET_CONTROL_LINE_STATE`.
  - `data_available` has been faithful in all three emulators since 2026-12-21 (DTR document §5).
- **"Two implementations" share an author.**
  - The Python model (`tools/p51ctl_model.py`) and the firmware core were written by the same lineage.
  - Model ≡ firmware over 3,000 streams shows consistency, not correctness against the contract.
- **The IV branch's tests were run by the author, not by an independent party.**
- **Nothing has run on hardware.**

## 8. Assumptions the author made (challenge them)

- `loop()` calls `p51_service()` twice per idle pass, each call started only with more than 1,500 µs before the next RF callback.
  `Update_All()` then consumes the restart flag in the same pass. (Verified in the compiled `loop()` by Phase I; re-check.)
- The radio never needs the control's restart once ownership is revoked. The EdgeTX preset is restored on revoke only
  if the computer preset is running.
- The host tool is the only writer on the port during a session. Another program writing to the port is outside the contract.
- 64 bytes and one line per poll keep `p51_service()` under the guard (emulated: STATUS is the most expensive reply).
