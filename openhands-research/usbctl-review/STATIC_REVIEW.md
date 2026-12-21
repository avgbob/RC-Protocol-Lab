# Static review (Phase 3)

Sources:

- c2 glue: `hopdiag-usb-audit/fw/control-src/Multiprotocol/{P51_usb_control.h, SGF22_nrf24l01.ino}`. The c1→c2 diff is `git diff ac04210 765e009 -- hopdiag-usb-audit/fw/control-src` (158 lines).
- c3x: `hopdiag-usb-audit/fw/control3x-src/Multiprotocol/`. Against c2 it changes only `P51_usb_control.h` (+11 lines) and `SGF22_nrf24l01.ino` (+34 lines).
- libmaple (board package 1.3.1):
  - `cores/maple/libmaple/usb/stm32f1/usb_cdcacm.c` (abbreviated `cdc:` below);
  - `cores/maple/usb_serial.cpp`.
- MULTI core: `Multiprotocol.ino`, `_Config.h`, `_MyConfig.h` in the same source tree.

Tags: **[OBS]** direct observation in source or binary · **[REP]** reproduced by execution · **[INF]** inference · **[HYP]** unverified hypothesis.

## 1. USB receive buffering (libmaple)

**RX ring.**
- [OBS] 256 bytes (`cdc:264`).
- `vcomDataRxCb` (`cdc:603`) copies a packet into the ring, then re-enables the OUT endpoint only while unread < 192 (`cdc:628`). Otherwise the endpoint stays NAK until a read.
- `usb_cdcacm_rx` advances `rx_tail` (`cdc:463`). The bytes are never overwritten.
- [OBS] `usb_cdcacm_data_available()` (`cdc:447`) counts unread bytes whether or not a host is attached.

**TX.**
- [OBS] `usb_cdcacm_tx` (`cdc:417`) copies into a 256-byte TX ring (255 usable) and returns the count it accepted.
- [OBS] The glue sends at most 64 bytes per service call (`SGF22_nrf24l01.ino` c2:240, c3x:273: `chunk = avail > 64 ? 64 : avail`).
- [OBS] `poll()` reads no input while a reply is still being sent (`if(S.out_len) return false;`).
- **Consequence:** a reply longer than 64 bytes takes two service calls, and the input behind it waits (FINDINGS R-01).

**Bus reset.**
- [OBS] `usbReset` (`cdc:664`) zeroes `rx_head`, `rx_tail`, `tx_head` and `tx_tail`.
- It calls no user hook and does **not** clear `line_dtr_rts`.

**Line state.**
- [OBS] `SET_CONTROL_LINE_STATE` (`cdc:756`) stores DTR/RTS, then calls `iface_setup_hook` in the USB interrupt.
- [OBS] `USBSerial::operator bool` = connected && configured && DTR (`usb_serial.cpp:214`).

## 2. Connection ownership and DTR transitions

**c2.**
- [OBS] Ownership is revoked (`W_USB`) only when a service call sees `!Serial`.
- [OBS] While no host is attached, the ring is drained at up to 64 bytes per call.
- [INF] A close and reopen between two service calls is invisible to c2. This is the author's N1 (`DTR_RECONNECT_GUARANTEES.md`).
- [REP] Stale `PENDING_RX04` reply observed after a reconnect (`repro_c2.txt`, `IV-F012_stub`).

**c3x latch.**
- [OBS] `__wrap_usb_cdcacm_set_hooks` stores Maple's IFACE hook and installs `p51ctl_iface_hook` through `__real_…`.
- [OBS] The hook latches on a DTR rise (`dtr && !p51ctl_dtr_prev`): `cut = taken + data_available()`, then `gen++`.
- [OBS] The hook then calls Maple's hook unchanged.
- [OBS] In the compiled c3x image, `__wrap_usb_cdcacm_set_hooks` (0x080032f0) is the only caller of the real `usb_cdcacm_set_hooks`. It is called from USBSerial at 0x0800b4da and 0x0800b4e6. The image has no `remove_hooks` path that could unchain the hook. [REP] Bootloader differential B1/B2: 8 OK.

**Counters.**
- [OBS] `taken` is advanced only inside `p51ctl_take()` with interrupts masked (`cpsid`/`cpsie` around `usb_cdcacm_rx`, disassembly 0x08002852–0x08002866).
- [OBS] `stale_left()` reads `cut - taken` masked, as a signed 32-bit value.
- [REP] Wrap at 2^32 is handled (ADVERSARIAL A5).

**Gaps in c3x.**
- [OBS] Neither `cut` nor `dtr_prev` is re-based on a bus reset. `usbReset` empties the ring but leaves `cut > taken`.
  - [REP] The next host's first bytes are discarded as stale (A2).
- [OBS] `line_dtr_rts` survives a bus reset, so `dtr_prev` stays 1 across an unplug and replug.
  - [REP] Under the libmaple model, no new generation is seen (A3).
  - [HYP] Whether a host driver sends DTR=0 at enumeration (which would reset `dtr_prev`) is not known.

**Ownership.**
- [OBS] Bytes the host writes before asserting DTR are never read by c2 or c3x (`read_byte` requires `Serial`).
- [OBS] c3x discards those bytes at the DTR rise.
- [HYP] The host layer asserts DTR before writing. pyserial's default does; not verified for every host.

## 3. Command parsing and duplicate detection

**Parsing.**
- [OBS] Lines longer than 63 characters set `in_over` and get one `LINE_TOO_LONG`. [REP] The next line executes (A7).

**Duplicate detection (c2 and c3x).**
- [OBS] `STOP` and `HELLO` are idempotent and never matched as duplicates.
- [OBS] `PING`, `STATUS`, `CAPS` and `VERBS` are re-executed on a retransmission.
- [OBS] Any other verb with the same seq and the same hash gets `<last_code>;rep=1` with the current `exp/cfg/s/e` fields. Same seq with a different hash gets `SEQ_REUSED`.
- [REP] A8 confirms all three behaviours.

**Duplicate memory.**
- [OBS] Only the last command is remembered. A retransmission that arrives after another command is executed again.
- [INF] For ARM this re-arms; SET and VALIDATE are idempotent in effect; a second APPLY is refused once nothing is pending.
- [INF] Low impact, because the host only retransmits its latest command (`p51ctl_link`).

**Comparison with the IV proposal (`patches/IV-F001-F003_usbctl1.patch`).**
- The IV proposal replays every non-idempotent verb as `%s;rep=1` with the current fields, read-only verbs included.
- c2 re-executes read-only verbs instead. The read-only verbs have no side effect other than refreshing `last_rx`, which a retransmission legitimately does.
- [INF] The c2 design is at least as good: the host receives current content instead of a marked replay.

## 4. Restart behaviour (F001) and the scheduler

**Raise sites.**
- [OBS] `CHANGE_PROTOCOL_FLAG_on` appears at three places, all inside `Update_All()` or `update_serial_data()`:
  - BIND_CH (`Multiprotocol.ino:948`);
  - model change (`:1505`);
  - bind bit set (`:1524`).
- [OBS] The glue raises it at one further place (`SGF22_nrf24l01.ino:234`).
- [OBS] `update_serial_data` is called only from `Update_All` (`:862`).
- [OBS] There is no `return` between that call and `if(IS_CHANGE_PROTOCOL_FLAG_on) protocol_init();` (`:958`).

**Counterexample to the stated invariant.**
- [OBS] `protocol_init()` can itself return early **with the flag still set**. With `WAIT_FOR_BIND` and `ENABLE_BIND_CH` (both defined in `_Config.h:58,65` and not undefined in `_MyConfig.h`), the path at `:1329–1332` runs when the model has autobind set and the bind channel is low. It does `WAIT_BIND_on; return;` before `CHANGE_PROTOCOL_FLAG_off`.
- [INF] So "every radio-side restart request is raised **and consumed** inside one `Update_All()`" (`CONTROL_PROTOCOL.md` §3, glue comment) is false in that configuration.
- `test_restart_invariant.py` checks only for returns inside `Update_All`, not inside `protocol_init`, so it cannot detect this.
- [INF] Consequences are in FINDINGS R-04.

**Withdrawal logic.**
- [OBS] The glue withdraws only a flag it raised itself (`p51ctl_raised`).
- [INF] A radio-raised flag can be withdrawn only if a control flag was pending at the same time and the control revoked in that same idle pass, in the autobind wait case above. By analysis the outcome is the same either way: the module waits for the bind channel, which raises the flag again.

**Scheduler.**
- [OBS] One idle pass runs `Update_All()` first, then up to two `p51_service()` calls. Each call starts only if `diff > 3000` ticks (1,500 µs), per `Multiprotocol.ino:807–811`.
- [INF] A flag raised in a service call is consumed by the **next** pass's `Update_All`. A revocation cancels the restart only if it is processed by a later service call of the **same** pass.

## 5. Scope gate (F002)

- [OBS] `p51ctl_in_scope()` = `protocol == PROTO_SGF22 && sub_protocol == SGF22_F35`.
- [OBS] Out of scope, `execute` refuses everything after the option check with `NOT_P51`. `tick` revokes with `W_SCOPE` and clears `restart_req`. The glue raises only in scope.
- [REP] 336-combination sweep and random differential pass on c2 (`iv_regression_c2.txt`). `repro_c3x.txt` shows F002 holds on c3x.

## 6. Bootloader behaviour

- [OBS] c2 does not touch the hooks.
- [OBS] c3x calls Maple's hook after its latch, with the same arguments. The 1200-baud and DTR-fall reset and the "1EAF" `rx_hook` stay Maple's own code (§2).
- [REP] B1/B2 (author's test, run here): 8 OK.

## 7. Timing

**Emulated instruction counts per `p51_service()` call** (`tools/adv_cost.py`, `logs/adv_cost.txt`). The maximum over the command mix, duplicates, the overlong-line read, the no-host drain and the stale discard:

| Image | Max instructions | Highest-cost path |
|---|---|---|
| c2 | 9,315 | STATUS duplicate |
| c3x | 9,643 | STATUS duplicate |

**Comparison with the handoff.**
- [REP] The handoff's 8,976 for STATUS is for one state. The maximum over states is 4–7 % higher.
- [INF] At CPI 1–2 and 72 MHz, that is 129–268 µs. This is inside the plan's under-500 µs per-call criterion, with the 1,500 µs start guard.
- [HYP] Flash wait states and interrupt load on silicon are unmeasured.
