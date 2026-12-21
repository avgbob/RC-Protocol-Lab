# Findings: USBCTL3 c4 r2 (`1fa0363e…`)

One command reproduces them all (exit code 1 while a contract statement is violated):

    python3 tools/repro_findings.py --elf c4.elf --repo <repo root> --nm <arm-none-eabi-nm>

| ID | Severity | Blocks | Summary |
|---|---|---|---|
| RA-01 | Major (evidence integrity) | **Yes, C4** | Old replies reach a new connection |
| RA-02 | Moderate | **Yes, B5** | Later input can postpone an APPLY |
| RA-03 | Minor | No | A revert already raised is not withdrawn for a later bind |
| RA-04 | Moderate (documentation) | No | Published maximum cost is too low |
| RA-05 | Minor (documentation) | No | Contract statements that are wrong or missing |

## RA-01: a reply of an earlier connection is delivered to a later one

**Contract.** §3.2.4: "a reply is never delivered to a later connection". Checklist C4 requires the same.

**Cause.** At a boundary the firmware drops its own 384-byte queue. Replies already handed to `usb_cdcacm_tx()` are in libmaple's 256-byte transmit ring, or in the endpoint's packet, and nothing clears those when DTR falls or rises.

**Reproduction.**

| Case | Result |
|---|---|
| a. Host A sends STATUS, stops reading and closes. Host B opens and sends **nothing** | B receives A's complete STATUS reply with a valid checksum |
| b. The same on the **author's** emulator with `tx_model="ring"` | B receives `STATUS;…arm=1;lease=60…`, although control has been revoked |
| c. A bus reset interrupts `usb_cdcacm_tx()` during its copy | 11 of 121 interrupt positions leave old bytes in the ring; complete old replies with valid checksums are delivered |

Case c: the interrupted function writes its saved head index back after `usbReset` has zeroed it. This race is in the upstream driver.

**Consequence.** No control or RF effect was found. The new host can read a false state, such as "armed", with a valid checksum. The project's `p51ctl_link.open()` accepted the dead connection's `SESSION` (`s=2`) as the answer to its own HELLO while session 3 was in force; its `EXPECT` filter does not catch this. Captured evidence can therefore contain records of another session.

**Why the author's tests missed it.** `case_c4_lifecycle` uses the `cap` model at rate 0, so no byte ever enters a transmit ring. It also clears the host's buffer before checking.

**History.** c2 and c3x r5 behave the same. This is not a regression, but c4 is the revision that promises otherwise.

**Required correction.**
1. After any §3.2.5 boundary, no byte of a reply formatted before it may reach the new connection. This covers the transmit ring and a reset during the copy.
2. If a packet already loaded in the endpoint cannot be recalled, the contract must say so and bound it (at most 64 bytes). The host must then be able to reject it. A checksum is not enough: a complete PING reply fits in 64 bytes.
3. C4 must be tested with a transmit ring or the real driver code, without clearing the host's buffer, with the reset case at interrupt granularity. It must fail on c2, c3x r5 and c4 r2.

## RA-02: with `\r\n`, input that arrives after APPLY can postpone it

**Contract.** §3.2.2 item 6: input arriving after APPLY executed "never postpones release"; release comes within one poll after the snapshot's last line.

**Cause.** `\r` ends the APPLY line and `\n` stays as the snapshot's last byte. The next poll reads `\n` and continues into newer input. `release()` tests `S.in_len`, the length of *whatever* line is current, not the line holding the last snapshot byte.

**Reproduction.** APPLY, then the partial line `77 STA` in the next packet:

| Line end | Restart |
|---|---|
| `\n` | after 1 idle pass |
| `\r\n` | not within 400 passes (1.6 s) |
| `\r\n`, line completed at 1.8 s | commits **then** |
| `\r\n`, line never completed | never; `REVOKED_LINK` after 2 s, although APPLY was answered `APPLIED` |

`p51ctl_link.frame()` always sends `\r\n`.

**Consequence.** It fails towards *not* applying, and STOP still cancels. But the preset can start long after the host stopped waiting (`settle_s` is 1.5 s), which mislabels an experiment. A host that writes whole lines does not trigger it.

**Required correction.** Release must depend only on the snapshot: every snapshot byte consumed, and the line holding the last one ended. Test B5 with a partial line arriving after APPLY has executed, with both line ends, asserting the exact pass.

## RA-03: a revert already raised stays raised when a bind follows

§3.2.6 says control never re-initialises a bind. r2 stops *raising* a revert during a bind. If the revert flag was raised just before and a bind is then flagged without its own restart, the flag stays set. `Update_All()` always raises a restart together with a bind, so this is not reachable today. It is the remaining half of the case r2 was made for. **Required:** withdraw it, or state the reliance on that ordering.

## RA-04: the published maximum cost omits the USB driver

- The author's 10,556 instructions and the reviewer tool's 10,123 are both measured with the USB functions stubbed out.
- Executing them gives up to **14,023** per call (quick fuzz run).
- At 72 MHz and CPI 2 that is an estimated 389 µs, not 293 µs. It is still under 500 µs, before any interrupt load.
- **Required:** state the new figure and what each figure includes.

## RA-05: contract corrections

| Statement | Observed |
|---|---|
| §3.2.2 table: a revocation before release causes 0 restarts | 1 if a computer preset is already running (the revert). The behaviour is right; the row is incomplete |
| §3.2.1: the OUT endpoint is re-enabled at 192 unread bytes or fewer | The driver's read path re-enables it at 64 or fewer |
| (missing) | While radio input is lost, `loop()` does not call `p51_service()`. STOP is not answered until the signal returns. RF is off meanwhile, and control is revoked on return |
| (missing) | A STOP sent in a *later* USB packet than APPLY can arrive after commit and gives 2 restarts. To cancel for certain, both must be in one packet of at most 64 bytes |
| (missing) | Selecting another model with the same protocol, subtype and receiver number is invisible to the firmware, so control is not revoked. Make it an operator precondition |
