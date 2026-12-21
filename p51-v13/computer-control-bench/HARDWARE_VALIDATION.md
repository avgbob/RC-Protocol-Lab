# IRX4 Plus computer-control validation gates

This image has **not** been flashed or run on hardware. Keep the aircraft OFF for the first tests and disconnect motors for any later aircraft test. Retain the original R2 binary for rollback (SHA-256 `e41004b8…`). Use the operator's established recovery flashing procedure; the GUI does not flash firmware.

## Stage A — transmitter and USB only

1. Verify the image SHA-256 against `SHA256SUMS.txt` and confirm the module is an IRX4 Plus STM32 with the existing 20 KiB bootloader layout. Select SGF22/F35 on the Q X7 with throttle low and External RF initially disabled. Connect USB and start a passive capture before enabling External RF.
2. With aircraft OFF, compare a normal-mode RX08/Option 0 capture to the preserved R2 behavior. Confirm no `Z` command traffic is emitted without a command and that the normal `P` record stream remains readable by the original recorder.
3. Open the GUI's bench-only control section. Verify `PING` and `STATUS` report the expected capability and EdgeTX-requested RX/Option. `ENTER` must report `mode=1,run=0`; verify RF is off with the 24 MHz logic analyzer or RF receiver. `SET RX 0` and `SET OPT 1` must read back exactly.
4. Run the aircraft-off A0 sequence for short bounded windows. Verify each command acknowledgment and independent STATUS readback, SESSION after logging resumes, `OFF_TIMING/OFF_COUNTS`, A0 event cadence, timeout alternation, and any 32.768 ms anomalies. A `TX_DS` event is TX completion, not receiver acknowledgment.
5. Exercise GUI emergency stop during a bind run. The RF output must stop promptly; record time from stop request to last TX. Repeat with USB disconnected: RF must stop within the watchdog budget under sustained scheduler operation. Check the module remains under computer control with RF off.
6. Measure maximum `p51_service()` duration and RF callback lateness via the diagnostic records and, if possible, GPIO/logic-analyzer timing. The prior 500 µs service-time target is **unverified**. Compare normal-mode timing to the original R2 image and measure any new scheduler anomalies. Stop if the service bound or RF deadline is violated.
7. Disable External RF before issuing an explicit `RELEASE`, or power-cycle the module. RELEASE resumes EdgeTX normal mode and can resume RF; it is deliberately absent from the automated sequence.

## Acceptance and limits

- PASS requires correct ACK/readback, bounded RF stop, clean command/diagnostic framing, no uncontrolled operational packet during controlled bind, and acceptable measured service/callback timing.
- BLOCK if the module continues RF after STOP, watchdog or duration expiry; if the first operational control packet appears during the aircraft-off A0 sequence; if setting readback differs; or if command processing breaches the measured scheduler margin.
- The module's `PING` identifies the `P51_CTRL_1` interface but does **not** attest the module's flash hash. The GUI checks the packaged file hash; firmware identity on the physical module still needs operator provenance and behavioral verification.
- No aircraft binding, control, motor safety or receiver behavior is established by offline tests or transmitter-only validation.
