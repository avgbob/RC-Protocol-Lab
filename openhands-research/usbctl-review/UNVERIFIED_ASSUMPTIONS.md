# Unverified assumptions

These assumptions affect the verdict. Each says what would settle it.

| ID | Assumption | Used by | Status | How to settle |
|---|---|---|---|---|
| U-1 | CPI is 1–2 on the STM32F103 at 72 MHz for this code, so 9.6k instructions is under 500 µs | R-05, Q5 | [HYP] | TI images (`takeover/timing/`), bench step T3 |
| U-2 | The USB interrupt latency and the libmaple ISR are as modelled: the hook runs right after `line_dtr_rts` is stored, and no packet callback runs inside a masked `take()` | A6, R-02 | [INF] from `usb_cdcacm.c`; the ISR itself was not executed (the stubs replace libmaple) | Executing libmaple's `usbNoDataSetup` and `vcomDataRxCb` in the emulator, or a hardware trace |
| U-3 | The RX ring's own wraparound and the 192-byte NAK threshold behave as written in `usb_cdcacm.c:603–630` | ring/overflow cases | [OBS] source only; not executed | Emulate the real `usb_cdcacm_rx` and `vcomDataRxCb` with a modelled PMA |
| U-4 | Host drivers do not send `SET_CONTROL_LINE_STATE(0)` at enumeration after a replug | R-03 | [HYP]. If they do, R-03 does not occur | USB capture on Windows usbser and Linux cdc-acm |
| U-5 | The host asserts DTR before writing; bytes written before DTR are dropped (c3x) or never read (c2) | §2 | [HYP] (pyserial default) | Check the `p51ctl_link.open()` port settings on the target OS |
| U-6 | The bench model's autobind bit is off | R-04, Q6 | Unknown for the user's EdgeTX model | Read the model setup on the radio before T3 |
| U-7 | Only the host tool writes to the port during a session | §2, handoff §8 | Stated by the author; not enforceable in firmware | Operator procedure |
| U-8 | The R-04 withdrawal corner is harmless | R-04 | [INF] by reading the wait loop; not executed | Emulate the compiled `loop()` and `Update_All()` with autobind set |
| U-9 | The emulated idle pass (Update_All, then 2 × service) matches the compiled `loop()` | A1 | [OBS] source `Multiprotocol.ino:796–811`; Phase I of the author checks the compiled loop | — |
| U-10 | `taken`/`cut` accesses in c3x are the only cross-context shared state of the latch | R-02/A6 | [OBS] in source; compiled masking checked at `p51ctl_take` only | Review the disassembly of the `stale_left` call sites |
