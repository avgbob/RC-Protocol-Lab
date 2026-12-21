# Review package: USB control interface, USBCTL2 vs c3x (comparative)

You are an **independent reviewer** with no access to the conversation that produced this work. Everything you need
is in the repository `avgbob/RC-Protocol-Lab`, branch `claude/unified-protocol-lab-takeover`, at the commit recorded
in `MANIFEST.json` (`built_from_commit`).

The author of both candidates (an AI agent) **may not accept its own work**. Your verdict is the acceptance step.
Do not merely re-run the author's tests: the author's tests can share the author's misunderstandings. Look for
what they don't test.

**Rules:**

- Offline only.
- Do not flash, operate hardware, transmit or deploy.
- Do not modify the takeover branch or `main`. Work on your own branch.
- Write your verdict to `takeover/review/REVIEW_USBCTL_<yourname>_<date>.md`.

## 0. Verify you are looking at the right bytes

```sh
python3 review-packages/verify.py usbctl-comparative      # must print VERIFIED
```

| Item | SHA-256 (prefix; full in MANIFEST.json) | Role |
|---|---|---|
| USBCTL2 `P51_R2_USBCTL2_BENCH_ONLY_…bin` | `5a45c491` | current reference candidate (`fw=p51r2c2`) |
| c3x r4 `P51_R2_USBCTL3X_EXPERIMENTAL_…bin` (`experimental/ctl3x-r4`) | `8ee0df35` | preferred experimental successor (`fw=p51r2c3x`) |
| c3x r5 (`experimental/ctl3x-r5`) | `84c3d567` | r4 + logger session boundary (evidence integrity only); **the bench image** the tool's c3x stages gate on. Diff vs r4: one block in `p51_service_body` |
| c3x r1 (`experimental/ctl3x`) | `27309597` | superseded; negative control for the r2 fix |
| USBCTL1 `P51_R2_USBCTL1_…bin` | `510b8ec1` | superseded; has the four defects IV-F001/F002/F003/F012 |
| R2 reference | `e41004b8` | firmware without control |

## 1. What is being decided

1. Is **USBCTL2** acceptable for an aircraft-off bench session?
2. Is **c3x r4** acceptable, and does it **supersede** USBCTL2? If so, the operator will not flash USBCTL2.
3. Specifically: **does c3x actually close the fast-reconnect vulnerability without introducing new timing,
   concurrency, build-compatibility or bootloader defects?**

## 2. Build (reproduce the images bit-exactly)

You need the pinned toolchain:

- xPack arm-none-eabi-gcc 8.3.1-1.4 linux-x64, SHA-256 `31338c3b8bdb32d9082a857f6d65a57c033e7d6eba1662a30c7fb3e83ff46597`, from `https://github.com/xpack-dev-tools/arm-none-eabi-gcc-xpack/releases/download/v8.3.1-1.4/xpack-arm-none-eabi-gcc-8.3.1-1.4-linux-x64.tar.gz`;
- the multi4in1 STM32 board package 1.3.1, SHA-256 `1b95420a2db6e780329e8090ce50fa1a1c36058d21f0492743d5d32908ffece3`, from `https://github.com/pascallanger/DIY-Multiprotocol-TX-Module-Boards/raw/master/archives/package_multi_4in1_stm32_board_v1.3.1.tar.gz`.

```sh
export GCC_BIN=<xpack>/bin BOARD=<extracted>/package_multi_4in1_stm32_board_v1.3.1
python3 hopdiag-usb-audit/fw/build_variants.py --board $BOARD --gcc $GCC_BIN --out /tmp/bv     # R2, USBCTL2, TFIX1 (asserted)
python3 hopdiag-usb-audit/fw/build_variants.py --board $BOARD --gcc $GCC_BIN --out /tmp/bv --only ctl3x   # c3x r4
sha256sum /tmp/bv/*/*.bin
```

c3x needs one linker flag, `-Wl,--wrap=usb_cdcacm_set_hooks`. `build_variants.py` passes it, and it is recorded in
`BENCH_PROVENANCE.json`.

## 3. Tests and their known answers

```sh
pip install pyelftools unicorn pyserial
NM=$GCC_BIN/arm-none-eabi-nm
xz -dkc hopdiag-usb-audit/fw/images/ctl-on-c2/firmware.elf.xz > /tmp/c2.elf
xz -dkc hopdiag-usb-audit/fw/images/experimental/ctl3x-r4/firmware.elf.xz > /tmp/c3x.elf
xz -dkc hopdiag-usb-audit/fw/images/experimental/ctl3x/firmware.elf.xz > /tmp/c3x_r1.elf
xz -dkc hopdiag-usb-audit/fw/images/ctl-on/firmware.elf.xz > /tmp/c1.elf
```

| Command | Known answer |
|---|---|
| `python3 hopdiag-usb-audit/tests/test_p51ctl_firmware.py` | 44 OK (c2 core, PC harness) |
| `FWCTL_VARIANT=c3x python3 hopdiag-usb-audit/tests/test_p51ctl_firmware.py` | 44 OK (c3x core; reply vectors identical except the identity) |
| `python3 hopdiag-usb-audit/tests/test_model_vs_firmware.py --streams 600` | 600 streams, 59,975 calls, OK |
| `FWCTL_VARIANT=c3x python3 hopdiag-usb-audit/tests/test_model_vs_firmware.py --streams 600` | 600 streams, 59,199 calls, OK |
| `python3 takeover/verification/repro_usbctl1.py --elf /tmp/c1.elf --nm $NM --json r1.json` | equals `results/repro_c1_510b8ec1.json` (defects present) |
| `python3 takeover/verification/repro_usbctl1.py --elf /tmp/c2.elf --nm $NM --json r2.json` | equals `results/repro_c2_5a45c491.json` |
| `python3 takeover/verification/test_dtr_race.py --elf /tmp/c2.elf --nm $NM` | 7 OK; documents USBCTL2's **non-guarantees** N1 and N2 |
| `python3 takeover/verification/test_reconnect_latch_c3x.py --elf /tmp/c3x.elf --c2 /tmp/c2.elf --nm $NM` | 8 OK, including the bootloader differential B1 and B2 |
| `python3 takeover/verification/test_c3x_adversarial.py --elf /tmp/c3x.elf --r1 /tmp/c3x_r1.elf --nm $NM` | 12 OK; C1 prints "masked window … 63 instructions" |
| same, with c3x rebuilt **without the r4 line** (delete `if(p51ctl_usb_generation() != S.usb_gen) break;` in `fw/control3x-src/Multiprotocol/P51_usb_control.h`, rebuild `--only ctl3x`) | C1 **fails** (that is why r4 exists; r2–r4 were committed together, so r3 has no commit of its own) |
| `python3 takeover/verification/measure_c3x_cost.py --c2 /tmp/c2.elf --c3x /tmp/c3x.elf --tc $GCC_BIN` | equals `results/c3x_r4_cost.json` |
| `sh hopdiag-usb-audit/run_all.sh` | ALL OFFLINE CHECKS PASSED |
| `GCC_BIN=… BOARD=… sh takeover/run_combined_regression.sh` | overall PASS |

## 4. Findings so far, with their evidence status

Labels:

- **observed**: shown by a test on the compiled image or the real source;
- **inferred**: reasoned from source, not executed;
- **assumed**: not established.

| # | Claim | Status |
|---|---|---|
| F1 | USBCTL2 fixes IV-F001, F002, F003 and F012 relative to USBCTL1 | observed (repro, emulated compiled images) |
| F2 | USBCTL2: a DTR fall and rise between two service calls is invisible (N1); the 64-byte bounded drain can leave executable stale lines (N2) | observed (`test_dtr_race`) |
| F3 | c3x latches each DTR rise in the USB interrupt, discards exactly the bytes present at the rise, and requires HELLO | observed (compiled image, emulated interrupt entry) |
| F4 | c3x keeps Maple's bootloader resets unchanged (1200-baud DTR-fall reset; `1EAF`) by chaining the original hook through `--wrap` | observed for six DTR/baud sequences (B1); the identity of the hook pointers is observed (B2) |
| F5 | r1 had three defects, fixed in r2 (pending reply), r3 (bus reset leaves libmaple's DTR set) and r4 (rise during a poll) | observed (A6/A10, A9, C1 fails r3) |
| F6 | The byte take masks interrupts around `usb_cdcacm_rx`; the latch reads a consistent `taken` + ring count | observed (C1 sweep, every 240th instruction) / inferred (single-core M3 semantics) |
| F7 | Cost: +496 B flash, +24 B RAM, +8 B stack, +35 idle, +361 worst-call instructions, 63-instruction masked window | observed in emulation; **cycles and µs are estimates** |
| A1 | A host's undelivered data never arrives after the next host's DTR rise (Linux drains before dropping DTR, and purges on close) | **assumed** for Windows and macOS |
| A2 | libmaple calls the interface-setup hook after storing `line_dtr_rts` | inferred (`usb_cdcacm.c:756`) |
| A3 | Emulated instruction-level interleaving represents hardware interrupt timing | **assumed** |
| A4 | Only the multi4in1 STM32F1 board package 1.3.1 is relevant | inferred; other versions not checked |

## 5. Unresolved questions (please challenge)

1. Is there **any** path by which bytes present before a DTR rise can still be executed in c3x? Candidates to try:
   - a rise during `p51ctl_discard_byte`;
   - two rises inside one masked window;
   - a rise exactly when `stale_left()` reads `cut` and `taken`;
   - `taken` wrapping at 2^32 (only exercised in the PC harness);
   - a SET_CONTROL_LINE_STATE with RTS only.
2. Can the latch **discard legitimate** new-session bytes? Consider:
   - a host that writes before raising DTR;
   - a bus reset with no observed absence (the loop blocked for longer than an enumeration);
   - a host that toggles DTR while staying the same session.
3. Is `NEED_HELLO` the right contract? Is `STATUS` before HELLO acceptable, or should every command but HELLO be refused?
4. **Build compatibility.** Is the `--wrap` approach acceptable upstream (arduino-cli `--build-property`; an opt-in board menu), or should libmaple gain an official accessor?
5. Does the logger's partially sent P line (not covered by c3x) matter for bench evidence integrity?
6. Are the emulator's stubs at the libmaple boundary hiding anything? Packet arrival and `usbReset` are injected, not executed.
7. Is USBCTL2's N1/N2 limitation acceptable for aircraft-off bench use if c3x is rejected? See `DTR_RECONNECT_GUARANTEES.md` §4.

## 6. Acceptance and rejection criteria

**ACCEPT c3x r4 (and supersede USBCTL2)** only if all of these hold:

- you reproduce the image hash from source with the pinned recipe;
- no path in §5.1 executes stale input, and none in §5.2 discards legitimate input;
- the bootloader behaviour is unchanged across the DTR/baud combinations you choose;
- the worst service call stays well under the 1,500 µs guard: emulated about 9,400 instructions, or 130–260 µs at CPI 1–2;
- you find the build integration acceptable.

**REJECT** if any of these is found:

- a reproducible stale execution;
- discarded legitimate bytes;
- a changed bootloader behaviour;
- a timing regression that could break the RF schedule;
- an image that does not reproduce.

**ACCEPT WITH CONDITIONS** is allowed: state each condition and the test that would discharge it.

State USBCTL2's verdict separately; it is only needed if c3x is rejected or comparative evidence is required.

For a bench verdict on c3x, name **r5** (`84c3d567…`): the tool gates on it. Review r4 → r5 as an additional diff.

A verdict file **must contain the exact image SHA-256 and the word ACCEPT or REJECT**. The validation tool reads it to
unlock that image's bench stages (`--accepted-review`).
