# Eliminating the fast-reconnect limitation: investigation and EXPERIMENTAL candidate c3x (2026-12-21)

Requested by the operator at 11:45, before accepting non-guarantees N1 and N2 of `DTR_RECONNECT_GUARANTEES.md`.

USBCTL2 (`5a45c491…`) and its reference hashes are **unchanged**. c3x lives in its own tree,
`hopdiag-usb-audit/fw/control3x-src`, and is built only on request (`build_variants.py --only ctl3x`).

c3x is **experimental**:

- self-checked by its author;
- not a candidate until a separate reviewer accepts it;
- hardware-unvalidated.

> **Current revision: c3x r4, `8ee0df3568e75436421821a7593ab8c24836327817848ff6b70f71ceaa6a4aed` (68,412 B)**, in
> `fw/images/experimental/ctl3x-r4`. r1 (`27309597…`, below) is preserved in `fw/images/experimental/ctl3x` as the
> negative control. Pre-review hardening (operator decision 12:07) found three defects in r1; see the end of this file.

**Result: the limitation is avoidable, without giving up the bootloader resets.**

| | |
|---|---|
| Image | `P51_R2_USBCTL3X_EXPERIMENTAL_HW_UNVALIDATED_AETR.bin` |
| SHA-256 | `273095974b1c34f226249f9e29d2d125507ee283d349cdf793c1e8fba0071638` |
| Size | 68,332 B (+416 B over USBCTL2) |
| Firmware id | `fw=p51r2c3x` |

## Answers to the eight questions

**1. DTR handling, reset callbacks, endpoint events (libmaple 1.3.1).**

- `SET_CONTROL_LINE_STATE` is handled in the USB interrupt (`usbNoDataSetup`, `usb_cdcacm.c:756`). It stores
  `line_dtr_rts` and then calls `iface_setup_hook`. This is the one place where every DTR transition is visible.
- `usbReset` (`:664`) clears the ring but calls no user hook.
- The data-OUT callback (`vcomDataRxCb`, `:603`) calls `rx_hook` once per packet. It tells you nothing about the connection.
- `iface_setup_hook` is a single pointer. The Maple serial class sets it to its bootloader hook, and the original hook
  is file-static (not reachable from the sketch).

**2. Latching transitions independently of polling: yes.**

- c3x chains its own hook in front of Maple's. On every DTR **rise**, in the USB interrupt, it records:
  - `cut` = bytes the sketch has taken + bytes unread, i.e. the stream position of the last byte present when this connection began;
  - an incremented generation counter.
- The sketch takes ring bytes only with interrupts masked, so `taken` and libmaple's tail never disagree when the latch reads them.
- What is lost if service calls are late: nothing. The latch does not depend on service-call timing.

**3. Generations, invalidation, freshness.** Compared:

| Option | Assessment |
|---|---|
| (a) Session id in every state-changing command | Cannot stop stale lines: they carry the old session's valid id, and they run before the new HELLO |
| (b) Nonce or time freshness | Same problem; also needs a clock the host and module share |
| (c) Exact stale cut at the connection boundary (c3x) | Old-connection bytes are discarded by position, so they never execute |
| (d) **Generation-triggered invalidation** (c3x) | On a new generation: ownership revoked (`REVOKED_USB`), partial line and duplicate memory cleared, and HELLO required |

**4. A stronger session boundary.** Yes. After a new connection, every command except HELLO, PING, CAPS, VERBS,
STATUS and STOP is refused with `NEED_HELLO` until HELLO. The contract already required HELLO after every reconnect;
c3x enforces it in firmware.

**5. Can a bounded drain leave executable commands across a rapid reconnect?**

- In USBCTL2: yes (N2; demonstrated in `test_dtr_race.py::N2`).
- In c3x: no. The poll discards up to the cut (64 bytes per call) and reads **nothing newer** until the cut is reached.
  The new host's bytes are delayed by at most ⌈255/64⌉ = 4 calls, never mixed with old bytes.

**6. Adversarial sequences on the compiled image** (`test_reconnect_latch_c3x.py`, 8 tests, PASS):

| Test | Scenario | Result |
|---|---|---|
| L1 | reconnect entirely between two service calls, with stale HELLO, CAPS, **pending APPLY** and STATUS | nothing executes, no stale reply, `REVOKED_USB`, 0 restarts, EdgeTX preset in effect |
| L2 | ring partly drained (one absent call), then a fast reconnect | no stale line, complete or partial, executes |
| L3 | new connection without HELLO | STATUS answered; ARM → `NEED_HELLO`; after HELLO, ARM OK |
| L4 | an RTS change with DTR held high (same host) | not a new connection; the session continues |
| L5 | bytes written after the rise | kept and served |
| L0 | disassembly | the compiled `USBSerial::begin()` calls the wrapper, not the original |

Mutation check: with the cut ignored, L1, L2 and L5 fail.

**7. Does keeping the bootloader conflict with this? No.**

- The link flag `-Wl,--wrap=usb_cdcacm_set_hooks` routes Maple's own `usb_cdcacm_set_hooks()` call (from `USBSerial::begin()`) to `__wrap_usb_cdcacm_set_hooks`.
- The wrapper keeps Maple's hook pointer and installs the latch, which calls Maple's hook **unchanged** after latching.
- The RX hook (the `1EAF` path) is passed through untouched.
- Differential test B1: for six DTR/baud sequences, `reset_state` and the 1200-baud watchdog reset are identical in USBCTL2 (Maple's hook called directly) and c3x (chained).
- B2: `rx_hook` is Maple's `rxHook`; `iface_setup_hook` is the latch.
- The earlier conclusion that an IFACE hook "would disable the bootloader resets" in `DTR_RECONNECT_GUARANTEES.md` §4 was true only for *replacing* the hook. Chaining avoids it.

**8. Cost and remaining limits.**

| | c3x vs USBCTL2 |
|---|---|
| Code | glue +35 lines, core +12 lines, one link flag (recorded in `BENCH_PROVENANCE.extra_ldflags`) |
| Flash | +416 B (68,332 B; headroom 52,476 B) |
| RAM | +17 B |
| Idle service call (emulated) | 3,159 → 3,189 instructions (+30) |
| Worst call seen, STATUS (emulated) | 8,977 → 9,289 (+312, +3.5%): masked byte reads |
| USB interrupt | a few instructions more, per control request only (rare) |
| Interrupt masking | about 20 instructions per byte taken; at most 64 bytes per call |

Remaining limitations:

- **Recipe dependence.** The image needs the linker flag. Without it, the build fails: `__real_usb_cdcacm_set_hooks` is undefined. It cannot silently lose the latch.
- **Arduino IDE builds.** An IDE build cannot pass the flag; c3x is a recipe-built bench image.
- **A host that never raises DTR is never served.** This is unchanged (`Serial` requires DTR).
- **Ordering assumption.** A new host's data must follow its DTR rise. This holds for every OS driver that asserts DTR on open (Linux `cdc-acm`, Windows `usbser`, macOS); a program that writes before raising DTR would have its first bytes discarded. That fails safe (`NEED_HELLO` / no reply).
- **The masked interrupt itself is not emulated**, and hardware interrupt interleaving is untested. The masking argument is by inspection.
- **No firmware-core harness, Python model, or differential coverage for c3x yet.** Those exist for c2 only.
- **Hardware-unvalidated.**

## Recommendation

Adopt the c3x approach as the USBCTL successor only after a separate review. If accepted:

- port the latch to the PC harness and the Python model, and extend the differential;
- update `CONTROL_PROTOCOL.md` (`NEED_HELLO`, reconnect semantics).

USBCTL2 stays the candidate under review. The two should be reviewed together, so the bench session tests the one
that is accepted.

Reproduce:

```sh
python3 hopdiag-usb-audit/fw/build_variants.py --board $BOARD --gcc $GCC_BIN --out /tmp/c3 --only ctl3x
xz -dkc hopdiag-usb-audit/fw/images/ctl-on-c2/firmware.elf.xz > /tmp/c2.elf
python3 takeover/verification/test_reconnect_latch_c3x.py --elf /tmp/c3/ctl3x/firmware.elf --c2 /tmp/c2.elf --nm $GCC_BIN/arm-none-eabi-nm
```


## Pre-review hardening: r2–r4 (operator decision 12:07)

c3x is the **preferred experimental successor**. It is not accepted, and USBCTL2 stays the preserved reference.

**Three defects found in r1 by new tests, each fixed in its own revision:**

| Rev | Defect in the previous revision | Fix | Test that catches it |
|---|---|---|---|
| r2 | A reply formatted for the old connection (host not reading) was delivered to the new host. It is indistinguishable when it is the old HELLO's `SESSION` | pending output dropped at the boundary | `test_c3x_adversarial` A6, plus A10 (negative control: r1 leaks the old `Z,71`) |
| r3 | A USB bus reset clears the ring but **not** libmaple's stored DTR, so the open after re-enumeration (DTR=1 again) was not a rise. A pending stale claim could then discard the new host's first bytes | an *observed* absence voids the claim, forgets DTR (the next open is a rise) and requires HELLO | A9 |
| r4 | A rise during a poll's read loop took effect only at the next poll, so a line still partly in the ring at the rise could execute | the read loop stops when the generation changes | C1: interrupt at every 240th instruction boundary, deferred while CPSR.I is set; the session counter proves execution. Fails r3 at instruction 5,106; passes r4 |

### Coverage before independent review

| Requirement (12:07) | Evidence |
|---|---|
| Harness and model cover c3x | `FWCTL_VARIANT=c3x`: the harness compiles the c3x core unchanged with the latch mirrored. The model has the c3x latch (`Module("c3x")`) |
| Full applicable USBCTL2 corpus on c3x | 44/44 `test_p51ctl_firmware` (reply vectors identical except the identity); differential 600 streams / 59,199 calls including DTR rises mid-line |
| Interrupt/service concurrency, atomicity | C1 (every interleaving at instruction granularity; masked windows deferred). The byte take masks `cpsid i … cpsie i` around `usb_cdcacm_rx`; the latch reads `taken` and the ring count, which are consistent under the mask |
| Rapid reconnects, ring wrap, full ring, partial commands, pending APPLY, bus reset | A1–A5, A8, A9, on libmaple's **real** receive code. A5: an APPLY still in the ring never runs; an APPLY already executed with its restart pending gives 0 or 2 restarts and ends on the EdgeTX preset |
| DTR/baud combinations | `test_reconnect_latch_c3x` B1 (reset state and the 1200-baud reset identical to USBCTL2) and B2 |
| Stale state outside the ring | partial line, duplicate memory and pending output are cleared; ownership is revoked (`REVOKED_USB`); HELLO is required. A restart already requested follows the USBCTL2 revoke rule (A5). Logger output (P lines) is **not** covered; see "Remaining" |
| A stale HELLO cannot open a session | A7: a HELLO in the ring at the rise is discarded; ARM → `NEED_HELLO` |
| Legitimate new-session commands are kept | A8: lines written right after the rise, before any poll, in several packets: all answered. L5 (`test_reconnect_latch_c3x`) |

### Cost (compiled images, emulated; `results/c3x_r4_cost.json`)

| | USBCTL2 | c3x r4 | Δ |
|---|---:|---:|---:|
| Flash (`.text` + `.data`) | 64,608 B | 65,104 B | +496 B |
| RAM (`.data` + `.bss`) | 8,112 B | 8,136 B | +24 B |
| Stack depth, worst service call | 888 B | 896 B | +8 B |
| Idle service call | 3,159 | 3,194 | +35 instructions |
| Worst service call (STATUS) | 8,977 | 9,338 | +361 (+4.0 %) |
| Worst call, 4-command burst | 9,012 | 9,391 | +379 |
| Interrupts masked, per byte taken (real libmaple `usb_cdcacm_rx`) | 0 | 63 instructions | about 0.9–1.75 µs extra latency for USART2, TIMER3 and USB interrupts |
| USB interrupt, per SET_CONTROL_LINE_STATE | Maple hook | + latch (a few instructions) | rare |

### Portability and build integration

| Question | Finding |
|---|---|
| Other STM32 environments | The MULTI STM32 targets all use the multi4in1 STM32F1 board package (libmaple, `usb_cdcacm_set_hooks`, `USBSerial::begin`). Verified on 1.3.1 (the pinned one) only; other package versions need the same disassembly check (L0). Non-STM32 targets (AVR, OrangeRX) have no USB CDC and no P51 control |
| Without forking libmaple | Yes. The flag only redirects the core's own call; libmaple is unchanged |
| Pinned recipe (this repo) | `build_variants.py --only ctl3x` passes the flag (recorded in provenance) |
| Upstream CI and scripted builds | MULTI CI runs `arduino-cli compile`; add `--build-property "compiler.c.elf.extra_flags=-L{build.variant.path}/ld -Wl,--wrap=usb_cdcacm_set_hooks"` (the board's own value plus the flag) |
| Arduino IDE | An opt-in board menu option in the Boards repo (`build.flags.ldspecs=-Wl,--wrap=usb_cdcacm_set_hooks`), or a per-machine `platform.local.txt`. **The flag must not be global**: other sketches would fail to link, since they lack `__wrap_usb_cdcacm_set_hooks`. That fails loudly, never silently |
| Failure mode if the flag is missing in a c3x build | link error (`__real_usb_cdcacm_set_hooks` undefined): the latch cannot be lost silently |

### Assumptions (evidence status)

- **H1 (assumption).** A host's undelivered OUT data never arrives after the *next* host's DTR rise.
  - Linux waits for output to drain, with DTR still high, before dropping DTR, and purges the rest on close.
  - Other OS drivers are not verified.
  - If H1 is false, such bytes are treated as the new connection's input. They are still subject to framing, checksums, `NEED_HELLO` and the confirmations.
- **H2 (inference from source).** libmaple calls the interface-setup hook after storing `line_dtr_rts` (`usb_cdcacm.c:756`).
- **H3 (inference, untested).** The real interrupt timing on hardware matches the instruction-level model (Cortex-M3 takes interrupts between instructions; `cpsid` defers them).

### Remaining before acceptance

- **Logger output.** A partially sent P line of the logger can still reach a new host after a fast reconnect. This is logger code shared with R2, not the control. It costs one bad line in a capture, not a command.
- **Contract.** `CONTROL_PROTOCOL.md` is not yet revised (`NEED_HELLO`, reconnect semantics).
- **No instrumented c3x build yet.** See the hardware-matrix section of `HARDWARE_VALIDATION_PLAN.md`.
- Independent review; hardware.


## r5: logger boundary (2026-12-21, 12:56 request)

**Investigation.** Under r4, the logger only ended its session when a service call *saw* `Serial` false.

**Observed on the compiled image** (`test_c3x_adversarial.py` E1 and E2): after a fast reconnect, r4's new host
received the tail of the old host's partly sent P line (`9000,A0_SEND,0,2,3,*76`) with no `SESSION` marker, so the
new capture began mid-stream and record 1 vanished silently.

- **Control safety:** unaffected. A fragment is not a control line.
- **Evidence integrity:** affected.

**r5** `84c3d567d5f2d65d088265ed045e1ee43cff72261e61a378a21ba8dcd468b55d` (68,524 B, `fw/images/experimental/ctl3x-r5`).

- The logger follows the same connection generation as the control latch: the partial line is counted as partial loss, and output resumes with `SESSION`.
- E1 passes on r5 and fails on r4.
- All other c3x suites pass unchanged on r5: adversarial A1–A10, C1, C2; latch L0–L5, B1, B2; core corpus 44/44.
- Instrumented r5: `3ac65b877eb4aedf0d34a6434e7aabbbc7d7518329246aa8b528fcac67083348` (`ctl3x-r5-ti`).
- r4's image and source (commit `1a86e5c`) are preserved.
- The validation tool's c3x stages now gate on **r5's** hash. A reviewer may accept r4's control logic and r5 as the bench image; the r4→r5 diff is the logger block only.
