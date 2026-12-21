# USB disconnect/reconnect on USBCTL2: which guarantees exist (2026-12-21)

> **Update (11:45 request):** N1 and N2 are avoidable without losing the bootloader resets: see `RECONNECT_LATCH_C3X.md` (experimental candidate c3x, chained hook). §4 option 1's conflict applies only to *replacing* the Maple hook.

The assignment asked me to investigate two things:

- whether a rapid DTR disconnect/reconnect can occur entirely between two firmware service calls;
- whether residual buffered bytes can survive the bounded drain.

It asked me to establish which guarantees actually exist.

**Short answer:** yes to both, under conditions stated below. Some properties are guaranteed, and some are not.
The cases that are not guaranteed have bounded effects, which the compiled image and the host layer demonstrate.

Evidence status: source reading plus compiled-image emulation, by the same session that wrote USBCTL2.
That makes this a **self-check**, and it is listed for the separate reviewer.

## 1. Facts from the shipped sources

All paths are in board package 1.3.1 (`cores/maple/...`), which is the one in the pinned recipe.
`SERIAL_USB` is defined by the recipe (`p51-v13/build_bench_reproducible.py:33`).

**libmaple USB CDC (`libmaple/usb/stm32f1/usb_cdcacm.c`):**

- **RX ring.** The ring is `CDC_SERIAL_RX_BUFFER_SIZE` 256 (`:264`), so at most 255 bytes are unread.
- **Bytes available.** `usb_cdcacm_data_available()` = `(rx_head − rx_tail) & 255` (`:447`). It has **no host, connection or DTR condition**.
- **Flow control.**
  - After each received packet, the OUT endpoint is re-armed only if fewer than 192 bytes are unread (`:628`); otherwise it NAKs.
  - `usb_cdcacm_rx()` re-arms it again once 64 bytes or fewer are unread (`:476`).
  - So bytes beyond the ring wait on the host, never in the module.
- **Ring reset.** The ring is reset **only** in `usbReset()` (`:708`), i.e. on a USB bus reset.
- **DTR.** DTR is `line_dtr_rts`, written by the `SET_CONTROL_LINE_STATE` control request in the USB ISR (`:756`). It is a level. No count of transitions is kept, and the variable is file-static.

**Maple serial class (`usb_serial.cpp`):**

- `USBSerial::operator bool` = connected && configured && DTR (`:214`). `p51ctl_host_present()` returns `Serial` (`SGF22_nrf24l01.ino:115`).
- `begin()` installs two hooks (`:75`).
  - `ifaceSetupHook` (`:239`): on a **DTR falling edge while the line coding is 1200 baud**, it starts the watchdog and spins, which resets the MCU.
  - `rxHook` (`:293`): after a DTR falling edge, the first received packet whose last four ring bytes are `1EAF` jumps to `wait_reset()`, which resets the MCU.
  - Both hooks are linked in USBCTL2 (`nm`: `ifaceSetupHook`, `rxHook`, `wait_reset`).

**USBCTL2 (`P51_usb_control.h`):**

- `tick()` runs at the start of every poll, and every `p51_service()` call is one poll. It samples host presence once.
- When no host is present, `tick()` does three things:
  - revokes control (`W_USB`);
  - clears the partial line;
  - discards at most `READ_MAX` = 64 ring bytes (`:219–226`).
- A poll with a host present reads at most 64 bytes and executes at most one line.

## 2. Guarantees

| ID | Guarantee | Holds because | Shown by |
|---|---|---|---|
| G0 | A USB bus reset (unplug/replug, host port reset, re-enumeration) empties the ring | `usbReset()` | source |
| G1 | If the host is seen absent on ⌈U/64⌉ consecutive service calls, all U stale bytes are discarded and none executes | the c2 drain; nothing arrives while no host writes | `test_dtr_race.py::G1` (fails with the drain removed) |
| G2 | One service call that sees the host absent revokes control (`REVOKED_USB`) and clears the partial line | `tick()` | `::G2` |
| G3 | A new host's session is clean once its HELLO is processed. The blank line `p51ctl_link.open()` sends first ends any stale partial line, which is refused as one malformed line, not merged into HELLO. HELLO revokes any ownership and resets duplicate memory | `open()`, `line()`, `revoke()` | `::N1`, `::N2` |
| G4 | The host layer matches its own opening replies even when stale replies precede them. HELLO must answer `SESSION`, CAPS `CAPS;…`, VERBS `VERBS;…`; a same-seq reply of another kind is logged as `stale` and skipped. `open()` reports the session from its last reply | `p51ctl_link.EXPECT`, `_await` | `::N1_host_rule_is_needed`: without the rule, a stale `STATUS` with seq 1 is taken as HELLO's reply |
| G5 | No repository tool can trigger the 1200-baud reset. Every tool opening the module uses 115200, and a parameterised rate defaults to 115200 with no caller passing 1200. Protocol-1 lines end in `\n`, so they cannot end in `1EAF` | static check | `::HostOpenRate` |
| G6 | Independently of USB, ownership expires. The link watchdog revokes after 2 s without a valid line, and the lease after at most 120 s | `tick()` | firmware-core tests |

## 3. Not guaranteed, and the bounds

**N1. A reconnect entirely between two service calls is invisible.**

The firmware samples DTR, and nothing records an edge. A host can close and reopen the port, sending two
`SET_CONTROL_LINE_STATE` requests, in about 1–2 ms of USB time. The interval between two service calls is longer than
that whenever the loop is inside its 1,500 µs pre-callback guard, in an RF callback, or in `Update_All()`. So it can happen.

The consequences are:

- Ownership persists until the new host's HELLO (G3). G6 still bounds it.
- Complete stale lines still in the ring execute **in the old session**, before the new host's HELLO. Their replies
  reach the new host, which skips them (G4).
- An authorised APPLY written by the old host just before the reconnect has one of two outcomes:
  - **0 restarts**, if the new HELLO arrives in the same loop pass: the c2 same-pass rule withdraws the restart;
  - **2 restarts**, if HELLO arrives later: apply, then revert to the EdgeTX preset on HELLO.
  - Never 1. In both cases the EdgeTX preset is in effect after HELLO (`::N1_stale_apply_bounded`).

**N2. The drain is bounded.**

With U stale bytes and k service calls that see the host absent, `max(0, U − 64k)` bytes survive. U ≤ 255, so k ≥ 4
always suffices. The new host's input follows the survivors in FIFO order:

- complete surviving lines execute first (in the old session);
- a surviving partial line is ended by the new host's blank line and refused (`::N2` checks the exact set).

**N3. Not determined offline: the maximum interval between service calls.**

The instrumented timing builds measure callback gaps and per-call cost, but not the longest gap between two service
calls. The real probability of N1 and N2 therefore depends on an unmeasured quantity. Adding that counter would change
the TI images (a TI2 revision), so it is listed rather than done.

**In practice.** Any repository tool takes tens of milliseconds or more to reopen the port (process start,
`open()`), which is many service calls. N1 and N2 need either another program reopening the port within about 1–2 ms,
or a reopen while the loop is busy.

## 4. Options that would close N1 (not implemented; decision for the reviewer and operator)

1. **Count DTR edges in the USB interrupt.**
   - `usb_cdcacm_set_hooks(USB_CDCACM_HOOK_IFACE_SETUP, …)` replaces the Maple hook rather than chaining to it, because the original is static.
   - Doing it would disable the 1200-baud and `1EAF` bootloader resets, which the PC flashing workflow relies on.
   - Closing N1 this way needs a core change or a reimplemented hook. That is a new USBCTL revision, and a new review.
2. **Sample DTR in a 1 kHz interrupt** (SysTick).
   - This narrows N1 to reconnects shorter than 1 ms, but does not close it.
   - It touches interrupt code.
3. **Host-side only** (current state).
   - G3, G4 and G6, plus the practice of not reopening within milliseconds.
   - The effect of N1 is bounded, as shown in §3.

My assessment: option 3 is adequate for an aircraft-off bench. The worst case is one late execution of a command the
old host had deliberately sent within its lease, followed by a revoke on the next HELLO. A reviewer should still
confirm or reject this judgement.

## 5. Emulator stubs (corrected)

| Emulator | `usb_cdcacm_data_available()` before | after |
|---|---|---|
| `hopdiag-usb-audit/tools/emu_service.py` | 0 while no host (hid stale bytes) | ring count, as libmaple (this commit); every user re-run: `run_all.sh` PASS, c1 repro identical |
| `independent-verification/tools/iv_ctl_emu.py` | 0 while no host | ring count (IV branch, earlier) |
| `takeover/verification/repro_usbctl1.py` `FaithfulEmu` | ring count | unchanged; now the same as the base class |

## 6. Reproduce

```sh
xz -dkc hopdiag-usb-audit/fw/images/ctl-on-c2/firmware.elf.xz > /tmp/c2.elf
python3 takeover/verification/test_dtr_race.py --elf /tmp/c2.elf --nm $GCC_BIN/arm-none-eabi-nm
python3 takeover/verification/repro_usbctl1.py --elf /tmp/c2.elf --nm $GCC_BIN/arm-none-eabi-nm --json /tmp/r.json
```

The committed result is `takeover/verification/results/repro_c2_5a45c491.json`.
