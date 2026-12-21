# Eliminating the fast-reconnect limitation: investigation and EXPERIMENTAL candidate c3x (2026-12-21)

Requested by the operator at 11:45, before accepting non-guarantees N1 and N2 of `DTR_RECONNECT_GUARANTEES.md`.

USBCTL2 (`5a45c491…`) and its reference hashes are **unchanged**. c3x lives in its own tree,
`hopdiag-usb-audit/fw/control3x-src`, and is built only on request (`build_variants.py --only ctl3x`).

c3x is **experimental**:

- self-checked by its author;
- not a candidate until a separate reviewer accepts it;
- hardware-unvalidated.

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
