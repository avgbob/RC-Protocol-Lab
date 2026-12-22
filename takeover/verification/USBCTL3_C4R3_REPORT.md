# USBCTL3 c4 r3: corrective revision for RA-01 and RA-02

**Developer evidence. Submitted for independent review; not self-certified. Nothing flashed, nothing transmitted.**

| | |
|---|---|
| Image | `hopdiag-usb-audit/fw/images/ctl-on-c4r3/`, 69,540 bytes, SHA-256 `90b2833a66e8a3131566245d5226a10b68e9063f051e7e2e5fb2d3bebe1b5273` |
| ELF SHA-256 | `dedb509856eb15837f42c37c0247c66840ff1dc4439ed1763ba7347fcaa81438` |
| Identity | `fw=p51r2c4r3` |
| Source | `hopdiag-usb-audit/fw/control4r3-src`, commit `d9f71ef428e97d0ab1abec664e4fcb3693cc3a5b` (clean tree) |
| Control disabled | byte-identical to R2, `e41004b8…` |
| Rebuild | `python3 hopdiag-usb-audit/fw/build_variants.py --board <package 1.3.1> --gcc <xPack 8.3.1-1.4 bin> --out <dir> --only ctl4r3 ctl4r3-off` |

c4 r2 (`1fa0363e…`, `fw/control4-src`) is unchanged: source, image, ELF, package and results. Nothing from TFIX1, the scheduler work, alignment or Milestone E is included.

## 1. RA-01: output of an earlier connection reaches a later one

**Cause.** The control queue is dropped at a boundary, but bytes already given to libmaple stay in its static 256-byte ring and in the IN endpoint, and only `usbReset()` clears them. Also, `Serial` was tested and `usb_cdcacm_tx()` called with interrupts enabled. A boundary between the two sent old bytes to the new connection, and a bus reset during the copy wrote the old head index back over the reset one.

**Correction.**
1. One function, `p51_usb_send()`, hands output over, for replies and logger lines alike. It masks interrupts, checks the connection generation, and sends only when the ring is empty and the IN endpoint is idle. The ring therefore never holds output.
2. After a bus reset nothing old is left. After a DTR reopen at most the one packet already in the endpoint is (≤ 64 bytes). It cannot be recalled, so the host has to reject it.
3. A new connection's output starts with LF.
4. `HELLO <hn>` is answered `SESSION;hn=<hn>` (1–8 letters or digits). `p51ctl_link.open()` attributes nothing before the echo of its own fresh nonce.
5. A session without an echo is possible only for an old image the caller names exactly. It is flagged `nonce_verified: false`, and it cannot ARM unless that is allowed separately.

## 2. RA-02: a later partial line postpones release

**Cause.** `release()` tested the line being received now, not the snapshot's last line. **Correction.** `snap_ended` records when the snapshot's own last line has ended. Reading goes on as before, so every STOP, DISARM and HELLO outcome is unchanged (32 exact cases, RA02g).

## 3. RA-03, RA-04, RA-05

RA-03 is stated as an ordering (§3.2.6). RA-05 is corrected in §3.2.1, §3.2.2 and §3.2.5. RA-04 is in §3.2.8. The cost was cut in three places, with byte-identical replies:
- the reply frame is formatted without `snprintf` (it took about 6,500 instructions per reply);
- the stale-input count is taken once per call instead of twice per byte, and the connection generation is still checked before every byte;
- `strncpy` padding is gone.

## 4. How the RA01d, RA01e and RA01f failures relate

These three cases failed on **c4 r2**, the negative control. RA01d and RA01e pass on c4 r3. RA01f also failed there at first, through a defect in the test harness (below), and passes now. Four compiled images separate the causes; `r2+echo` and `r3−echo` are diagnostic builds that differ from their base only in the HELLO block (`r2+echo` also in its identity string).

| Image | HELLO answered | nonce echoed | old reply in the new connection | RA01d | RA01e | RA01f |
|---|---|---|---|---|---|---|
| c4 r2 | 20/20 | 0/20 | 20/20 | FAIL | FAIL | FAIL |
| r2+echo | 20/20 | 20/20 | 20/20 | PASS | PASS | PASS |
| r3−echo | 20/20 | 0/20 | 0/20 | FAIL | FAIL | FAIL |
| **c4 r3** | 20/20 | 20/20 | 0/20 | PASS | PASS | PASS |

- **First divergence:** the reply to the first HELLO. c4 r2 answers `HELLO <hn>` with plain `SESSION`, because it ignores the extra word. HELLO is executed and a new session starts, but the host cannot identify it.
- All three follow from that alone: with the echo added to c4 r2 and nothing else, they pass. RA01d's text "HELLO went unanswered" is misleading. HELLO was answered, without the nonce.
- **RA01f had a second, unrelated fault, in the harness.** Its transport ran an idle pass in which `Radio.collect()` removed every complete line before the library could read it. The library got no reply on any image, c4 r3 included, so the case could not pass. The injected old `SESSION` was not delivered either. The transport now returns every byte received. No criterion changed, and the case now also checks that bytes arrived. The first failing log is kept (`ra01f_original_harness_c4r3.log`).
- **The echo does not fix RA-01.** `r2+echo` still sends an old reply into every new connection. The hand-over correction and the nonce are two separate parts, and both are needed.
- **An earlier c4 r3 build had a real nonce mismatch.** It accepted hexadecimal nonces only and answered others with `SYNTAX`, so HELLO was not executed and every reopen stalled. The rule is now 1–8 letters or digits in firmware, contract, host and tests. RA01e's expectation for `HELLO xyz` changed with it, from `SYNTAX` to an echo (commit `49e1d95`). RA01j now checks the rule for every printable character and length on both emulators, and against what `open()` really sends.

## 5. Results on the submitted image

Logs: `takeover/verification/results/usbctl3-c4r3/`. "External" runs were done by other sessions on separate machines, from the public commit, as developer testing. They are not independent acceptance.

| Test | Result |
|---|---|
| RA01a: 5 output states × 3 read states × 3 boundaries | 45 of 45 pass; at most the one loaded packet, 64 bytes |
| RA01c: bus reset at every instruction of the hand-over, every 10th elsewhere (external) | 0 of 6,362 positions fail |
| RA01g: DTR fall and rise, same positions | 0 of 6,359 fail |
| RA01d: 100 reopens with unread output | pass |
| RA01h: 100 reopens, STATUS before HELLO, preset running | control revoked every time |
| RA01e, RA01j: nonce rule in firmware, host library and both emulators | pass, 147 firmware cases and 20 host opens |
| RA01f, RA01i: host library | pass |
| RA02a to RA02g | 7 of 7 pass |
| Historical USBCTL3 matrix | 139 of 139 pass |
| Reconnect and bootloader suite | 8 of 8 pass (also c4 r2 and c3x r5) |
| Largest service call found | 15,464 instructions, an estimated 215–430 µs, limit 500 µs |
| Longest run with interrupts masked | 1,411 instructions, an estimated 20–39 µs |
| Combined regression at `03c8150` | 49 of 49 suites pass (`combined_regression_03c8150_SUMMARY.txt`). Later commits changed only the interrupt sweeps, which are not in it, and documents, evidence and manifests |

**Negative controls.** They must fail:

| Image | Cases | Result |
|---|---|---|
| c4 r2 | RA01a, b, d, e, f; RA02a, c, d | all fail. RA01c failed in the first version of the sweep (1,699 of 2,486 positions) and in a thinned run of the corrected one |
| c4 r3 without the nonce echo (external) | RA01f | fails: `open()` refuses |
| c4 r3 with the host library of `9d9b248` (external) | RA01f | fails: old `REVOKED_USB` notices reach the caller; the old library also accepts an old `SESSION` and opens without an echo |
| c2 (external) | RA01a, RA01h | fail; control is still armed after a fast reopen |
| c4 r2, corrected DTR sweep in full | RA01g | fails at 6,911 of 6,911 positions; 2,272 interrupts were taken on a driver instruction |
| c3x r5 (RA01h external) | RA01a, RA01d, RA01e, RA01h | all fail; RA01h only because no nonce is echoed: control was revoked in all 100 reopens |
| c4 r2 (external) | RA01h, RA01i, RA01j | RA01h fails for the same reason; RA01i fails and RA01j ends in an error. Those two are weak controls, because the cases assume c4 r3's identity and echo |
| c2 | RA01d, RA01e | fail |

**What the sweeps show, and what they don't.** On c4 r3 no interrupt is ever *taken* inside the USB driver. 2,295 positions aim at a driver instruction, and the firmware holds those interrupts back until the hand-over is finished. The sweeps show that this masking works and that nothing old follows. They do not show that a reset in the middle of the driver code would be harmless. On c4 r2, without the masking, such interrupts do land there, and the sweep fails. On hardware the USB peripheral also clears its endpoint registers by itself at a bus reset, even while the interrupt is masked. The emulator applies that change only when the handler runs.

**An earlier sweep result was wrong and is withdrawn.** Up to commit `03c8150` the DTR fall and rise shared one instruction counter, so each was taken at about half the intended position and none reached the hand-over. RA01b used the same code. 49 bus-reset positions lay beyond the end of a call. An external run found both. Since `4857268` the sweep checks where every interrupt is taken. The pass criteria did not change.

**RA01b is superseded by RA01g** (independent review of c4 r3) and is kept only as written, with its old logs. A failure of RA01b is a known fault of that test, not of the firmware. It can fail on c4 r3. It reads the endpoint when the interrupted call ends, not at the boundary. When a boundary comes early in the call, it takes the new connection's own first packet (`REVOKED_USB`) for an old one. RA01g judges the same sweep at the boundary, and is stricter: RA01b would excuse an old packet handed over after the boundary.

**RA01d cannot show a missed revocation**, because its HELLO revokes control before its STATUS. RA01h covers that.

## 6. Test tools changed for this revision

- `usbctl3_emu.py`: an interrupt injected inside an IT block is taken after the block; the OUT endpoint follows libmaple's two thresholds; EP1R reads idle in the stub model.
- `usbdrv_emu.py`: runs the compiled USB transmit driver. It has snapshots, a read budget, and a mode without the per-instruction hook for phases without injection (35 runs byte-identical in both modes).
- `test_reconnect_latch_c3x.py`: its emulator now reads an idle IN endpoint, which c4 r3 checks before sending. For images that echo the nonce it expects the `REVOKED_USB` notice to arrive and be held back by the host library.
