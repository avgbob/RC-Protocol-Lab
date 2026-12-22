# P51 USB control: protocol 1 specification

This is the executable contract shared by the firmware, the GUI adapter and the simulators.

**Status:** implemented in firmware and tested offline. Not validated on hardware.

**Revision c2 (USBCTL2, `fw=p51r2c2`, image `5a45c491…`, 2026-12-21).** It corrects IV-F001, IV-F002, IV-F003 and IV-F012 from `claude/independent-research-verification`. The protocol number stays 1: every change adds a code, a revocation reason or a `;key=value` item, which protocol-1 hosts must already ignore.
- **c1** (`fw=p51r2c1`, image `510b8ec1…`) is **SUPERSEDED FOR HARDWARE**. Hosts refuse it by name.
- c2 is **not independently accepted**. It was implemented and self-checked in one session; acceptance needs a separate reviewer (`takeover/HARDWARE_READINESS.md`).

| Role | Implementation |
|---|---|
| Firmware (authoritative) | `fw/control-src/Multiprotocol/P51_usb_control.h`, plus the glue in `SGF22_nrf24l01.ino` under `P51_USB_CONTROL` |
| Second implementation (Python, for GUI adapters and simulators) | `tools/p51ctl_model.py` |
| Shared fixtures | `tests/fw_vectors.json`, generated from the firmware core |
| Agreement checks | `tests/test_model_vs_firmware.py` (3,000 random streams; c2 adds scope changes, two commands per USB chunk, two-call idle passes and scripted APPLY + revocation; 305,465 service calls compared byte for byte); `tests/test_model_fixtures.py` |
| Firmware parser tests | `tests/test_p51ctl_firmware.py` (44, including the c2 regressions; each is mutation-checked) |
| Compiled-image reproduction (c1 and c2) | `takeover/verification/repro_usbctl1.py` (libmaple-faithful USB stub); the independent suite `independent-verification/run_regression.sh` |
| Compiled-code checks | `tests/test_phase_i.py` (the replies of the compiled image, run in an emulator, equal the model) |

If the model and the firmware disagree, the firmware is authoritative and the model has the bug.

**Revision c4 (USBCTL3, `fw=p51r2c4`, CANDIDATE, 2026-12-21).** §3.2 below is the **single authoritative rule** for c4's APPLY commit point, cancellation, output queue, connection boundaries and autobind. It answers the independent review's R-01 to R-05 and R-07 (`openhands/qwen-usbctl-review`). Where §3.2 and an earlier section differ, §3.2 governs c4 and the earlier section governs c1–c3x. c4 is **not accepted**: it goes to the independent Claude reviewer before any hardware request. Source: `fw/control4-src/`. Tests: `takeover/verification/test_usbctl3_matrix.py` (compiled image).

## 1. Transport

- USB CDC, line-oriented. The host sends `\n`- or `\r\n`-terminated lines.
- The module's replies (`Z,`) are interleaved with its existing log lines (`P,`). Every line from the module ends `*XX\n`, where XX is the uppercase hex XOR of every byte before the `*`.
- **Host line:** `<seq> <VERB> [ARG ...]*XX`, at most 63 characters before the line end, at most 3 arguments after the verb (extra tokens give SYNTAX), single spaces.
  - `seq` is 1–65535.
  - `XX` must be uppercase hex. Lowercase is rejected as BAD_CHECKSUM.
- **Reply line, exactly one per accepted host line:**

  ```
  Z,<seq>,<OK|ERR>,<code>,fw=<firmware id>,exp=RX<nn>,cfg=<8 hex>,s=<session>,e=<epoch>*XX
  ```

  - `seq` echoes the host line's sequence number. It is 0 only when the line had no parseable seq, and for unsolicited lines.
  - `fw=p51r2c2` identifies this firmware. A host must refuse `p51r2c1` (superseded) and any identity it does not know.
  - `exp=RX<nn>` is the preset running now (`act`).
  - `cfg` is that preset's configuration hash.
  - `s` is the control session number (increments on HELLO).
  - `e` is the logger epoch: it increments at each protocol restart, as do the logger's `EPOCH` records.
- **Unsolicited line:** `Z,0,OK,REVOKED_<WHY>,...`, with WHY one of LEASE, LINK, OPTION, USB, TX, BIND or **SCOPE** (c2). It is sent once when authorisation ends for a reason other than a host command.
- **Bounded work per firmware service call:**
  - at most 64 bytes read and at most one line executed;
  - at most one reply formatted, and only after the previous reply has been fully sent (backpressure: unread input stays in the USB buffer);
  - replies are written between log lines, never inside one.
- **Duplicates:**
  - A line with the same seq **and** the same text as the previous accepted line is a retransmission. Handling changed in c2 (IV-F003):
    - **Read-only verbs** (PING, STATUS, CAPS, VERBS) are executed again, so the reply is current.
    - **Any other verb** is not executed again. The reply repeats the original outcome (`OK`/`ERR` and code) with `;rep=1` appended to the code, and carries the **current** `exp/cfg/s/e` fields.
    - A host must never update a displayed configuration from a `;rep=1` reply; it reads STATUS instead.
    - c1 replayed the original reply byte for byte, including its by then stale `exp/cfg/e`.
  - The same seq with different text gives `ERR,SEQ_REUSED` and is not executed.
  - STOP and HELLO are never blocked by the duplicate memory. HELLO clears it, so a host may restart its numbering after HELLO.
- **Connecting** (c2, IV-F012):
  - While no USB host is attached (`Serial` false: DTR low or not configured), the module drains and discards its CDC receive buffer. libmaple clears that buffer only on a USB bus reset, so without the drain, bytes from a vanished host would execute after a DTR-only reconnect.
  - A host must send a blank line, then HELLO, after every connect, before any other command. It retries HELLO if no reply comes; HELLO is safe to repeat.

### 1.1 Connection semantics in the experimental revision c3x (r4 control, r5 logger)

`fw=p51r2c3x`:

- **r4** `8ee0df35…`: the control revision reviewed in `review-packages/usbctl-comparative`.
- **r5** `84c3d567…`: r4 plus a logger change only, and the bench candidate.

Both are **experimental and hardware-unvalidated**. Neither is accepted, and USBCTL2 (c2) remains the reference.
The protocol number stays 1: c3x adds one error code (`NEED_HELLO`) and changes when a session ends; it adds no verb.
A host written for c2 that follows §1 ("blank line, then HELLO after every connect") works unchanged.

**Connection.**

- A *connection* begins at every DTR rise, i.e. a host opening the port. It is latched in the USB interrupt, independently of the main loop.
- A connection also ends whenever the loop observes no host: DTR low, or not configured, as after a USB bus reset (libmaple clears its receive ring on a bus reset but keeps the old DTR level).
- An RTS-only change, or DTR re-asserted while already high, is not a new connection.

**At every connection boundary:**

| What | Rule |
|---|---|
| Input already in the receive ring when DTR rose | discarded, exactly by byte position. It is **never** parsed, including a complete line, a HELLO or an APPLY. Discarding is bounded at 64 bytes per service call; no newer byte is read until it is done |
| A line being read when the boundary occurs | the poll stops reading; the partial line is dropped |
| Ownership | revoked (`REVOKED_USB`, sent to the new host as the usual unsolicited line). An APPLY whose restart is pending follows the USBCTL2 revoke rule: at most one restart to the computer preset and back; the EdgeTX preset is in effect afterwards |
| Duplicate memory | cleared |
| A reply formatted for the old connection and not yet sent (r2) | dropped, never sent to the new host |
| Commands before HELLO | `HELLO`, `PING`, `CAPS`, `VERBS`, `STATUS` and `STOP` are answered. Every other verb (including reserved ones) gets `Z,seq,ERR,NEED_HELLO,…` and has no effect. HELLO opens the session; a stale HELLO cannot, because it is discarded with the stale input |
| Logger (P lines, r5) | the logger session ends too. A partly sent P line is not continued to the new host; it is counted as a partial loss. Output resumes with a `SESSION` marker whose leading `\n` ends any fragment |

**Control-plane safety vs evidence-stream integrity.** These are separate properties.

- *Control-plane safety* (r4): no command from an earlier connection executes in a later one, and no reply crosses connections.
- *Evidence integrity* (r5): every capture begins at a `SESSION` marker that accounts for losses.

A fragment reaching a new host under r4 could not affect control: it is not a control line, and it carries no
`Z,` prefix. It only made that capture start mid-record.

**Residual (r5).** A DTR rise *during* the loop's USB send of a P line can let that call's remaining bytes through.
The next line starts with `\n` and is a `SESSION` marker, so such a fragment is terminated, carries no `P,`
prefix, and is visible to the host as one non-record line.

**Host obligations** (unchanged from §1, now enforced):

- send a blank line, then HELLO, after every open;
- skip replies whose kind does not match the command (`p51ctl_link.EXPECT`);
- never open the port at 1200 baud (Maple reset-to-bootloader).

**Assumption H1** (not verified for Windows and macOS): a host's unsent data is discarded or delivered before its DTR
falls, never after the next host's DTR rise.

Evidence:

- `takeover/verification/test_c3x_adversarial.py`, `test_reconnect_latch_c3x.py`;
- `FWCTL_VARIANT=c3x` firmware-core tests and differential;
- `takeover/verification/RECONNECT_LATCH_C3X.md`.

## 2. Verbs

| Verb | Args | Requires | OK code | ERR codes |
|---|---|---|---|---|
| PING | – | – | `PING` | – |
| CAPS | – | – | `CAPS;p=1;pr=0-9;lm=120;lk=2000` | – |
| VERBS | – | – | `VERBS;HELLO.PING.CAPS.VERBS.STATUS.STOP.ARM.RENEW.DISARM.SET.VALIDATE.APPLY` | – |
| STATUS | – | – | `STATUS;tx=RXnn;req=RXnn;pend=RXnn;act=RXnn;eff=RXnn;arm=0/1;lease=<s>;opt=<n>;rst=0/1` (`--` = none) | – |
| HELLO | optional host nonce `hn`, 1–8 characters `0-9 A-Z a-z` (c4 r3; ARM's nonce length, letters and digits only because it is echoed) | – | `SESSION` (revokes; new session); with a nonce `SESSION;hn=<hn>` (c4 r3, §3.2.4) | SYNTAX (c4 r3: a malformed nonce or a third token; HELLO is then not executed) |
| STOP | – | – | `STOPPED` (revokes; reverts) | – |
| ARM | nonce(1–8 chars) lease_s(1–120) letters ⊇ PMRF | option 2, SGF22/F35 | `ARMED_<s>` | OPTION_NOT_PERMIT, **NOT_P51** (c2), SYNTAX, LEASE_RANGE, PREREQ_MISSING, ALREADY_ARMED, BIND_ACTIVE |
| RENEW | nonce lease_s(1–120) | armed | `RENEWED` | RENEW_REFUSED |
| DISARM | – | option 2 | `DISARMED` (revokes; reverts) | OPTION_NOT_PERMIT |
| SET | `preset RXnn` (or `preset n`) | armed | `REQUESTED_RXnn` | NOT_ARMED, SYNTAX, PRESET_RANGE |
| VALIDATE | – | armed | `PENDING_RXnn_<hash>` | NOT_ARMED, NOTHING_TO_VALIDATE |
| APPLY | hash | armed | `APPLIED_RXnn` | NOT_ARMED, APPLY_REFUSED, BIND_ACTIVE |
| BIND, LOG, EXP, PARAM | any | – | – | **UNSUPPORTED** (reserved, see §6) |
| anything else | – | – | – | UNKNOWN_VERB (once permitted and armed; earlier gates answer first) |

**Generic errors:** NO_CHECKSUM, BAD_CHECKSUM, SYNTAX, LINE_TOO_LONG (seq 0), SEQ_REUSED.

**Order of checks for a verb:**
1. the always-allowed verbs (PING, CAPS, VERBS, STATUS, STOP, HELLO);
2. reserved verbs (UNSUPPORTED);
3. option 2 (OPTION_NOT_PERMIT);
4. the radio selected SGF22 subtype F35 (NOT_P51; c2, IV-F002);
5. ARM, RENEW, DISARM;
6. armed (NOT_ARMED);
7. SET, VALIDATE, APPLY;
8. UNKNOWN_VERB.

## 3. Configuration semantics

| Name | STATUS field | Meaning |
|---|---|---|
| EdgeTX | `tx` | RX_num chosen at the radio. Always the fallback |
| Requested | `req` | Set by SET; no effect by itself. Cleared by a new SET, APPLY or revocation |
| Pending | `pend` | Requested value after VALIDATE, with its hash. A new SET clears it |
| Effective | `eff` | What the next protocol restart will run: the applied computer preset while authorised, otherwise EdgeTX |
| Active | `act` | What is running now. It changes only at a protocol restart |

**APPLY** sets the effective preset and, if it differs from the active one, raises the **existing** protocol restart: `CHANGE_PROTOCOL_FLAG_on`, handled by `Update_All()` → `protocol_init()` in `loop()`. This is the same path an EdgeTX receiver-number change takes.

During that restart, `F35_initialize_identity` takes its preset from `p51ctl::init_preset()`. Under the following conditions it uses the EdgeTX preset and revokes:
- a bind is in progress;
- the EdgeTX RX_num differs from its value at ARM;
- the module is not armed.

So the transmitter always wins.

**Revocation** (STOP, DISARM, HELLO, lease, link, option, USB, TX, BIND, SCOPE) clears requested, pending and effective. If a computer preset is running, it raises the same restart to return to EdgeTX.

**An APPLY whose restart has not yet happened is cancelled without any restart.**
- This is true from c2 (IV-F001). c1 left the shared restart flag set, so APPLY followed by STOP in one USB chunk still restarted.
- The glue withdraws its own pending flag. This is sound because every radio-side restart request is raised and consumed inside a single `Update_All()` call: a flag pending at a service call is the control's own. `takeover/verification/test_restart_invariant.py` fails if that structure changes.
- A restart that the radio requested for any reason (model, range, bind, bind channel) is never withdrawn.
- **Bind:** APPLY is refused while binding (`BIND_ACTIVE`). A bind started at the radio is raised and consumed by `Update_All()` together with any pending control restart. That restart then runs the radio's configuration with the bind, revokes control (`REVOKED_BIND`) and does not use the computer preset.

**Scope** (c2, IV-F002): control exists only while the radio selects SGF22 subtype F35, the only protocol whose restart consults the presets.
- Outside that scope, every state-changing verb answers NOT_P51.
- Anything held is revoked with REVOKED_SCOPE.
- The glue never raises a restart. c1 restarted another protocol on every idle pass while armed.


## 3.2 Revision c4 (USBCTL3): commit point, cancellation, output queue, connection boundaries, autobind

This section is the authoritative contract for **c4 r3, `fw=p51r2c4r3`** (tree `fw/control4r3-src`). c4 r2 (`fw=p51r2c4`, image `1fa0363e…`, tree `fw/control4-src`) is preserved unchanged and was rejected for findings RA-01 and RA-02; the r3 changes are marked **(r3)**. r3 tests: `takeover/verification/test_usbctl3_r3.py`.

The rest of this section applied to `fw=p51r2c4` as well. Every rule has an exact-value test in `takeover/verification/test_usbctl3_matrix.py` (case ids in brackets), run on the compiled image and on every historical image.

### 3.2.1 Terms

- **Service call:** one `p51_service()` call. `loop()` makes an **idle pass**: `Update_All()`, then up to two service calls, each only if at least 1,500 µs remain before the RF deadline.
- **Poll:** the control part of a service call, in this order: `tick()` (revocation reasons), the stale discard (§3.2.5), at most one reply or notice formatted, at most `READ_MAX` = 64 bytes read and at most **one** line executed, then `release()`.
- **Receive ring:** libmaple's 256-byte CDC receive buffer. After a received packet the OUT endpoint stays enabled only while fewer than 192 bytes are unread (`vcomDataRxCb`); once it is NAKed, a read re-enables it only when at most **64** bytes remain unread (`usb_cdcacm_rx`). The ring never holds more than 255. (r3 correction of the earlier wording, RA-05; the test emulator models both thresholds.)

### 3.2.2 APPLY: stage, release, commit point (R-01)

1. A valid APPLY (armed, pending hash matches, not binding) **stages** the pending preset and records the **input snapshot**: the stream position of the last byte that is in the receive ring at that moment. Its reply is `APPLIED_RXnn`, unchanged on the wire. STATUS shows the stage as `stg=RXnn`.
2. The stage is **released** by the first poll that ends with:
   - every snapshot byte consumed, **and**
   - the line holding the last snapshot byte ended (terminated, or already rejected as overlong), **and**
     **(r3)** this is a property of the snapshot alone: it holds from the first delimiter at or after the last snapshot byte (or when that line is rejected as overlong). A partial line that starts after the snapshot never holds release back. With `\r\n` line ends the `\n` is the snapshot's last byte; c4 r2 tested whatever line was current instead, so a later partial line postponed release indefinitely (RA-02) [test_usbctl3_r3 RA02a–f], **and**
   - the connection generation unchanged and a host present.

   Release sets the effective preset. If it differs from the active one, the glue raises the existing protocol restart (`CHANGE_PROTOCOL_FLAG_on`).
3. The **commit point** is the `Update_All()` → `protocol_init()` that consumes that restart. It is the only point at which an APPLY changes RF.
4. **Outcome of a revocation** (any reason in §3.2.3), exactly:

   | When the revocation is processed | Restarts caused by control | Test |
   |---|---|---|
   | Before release (staged), no computer preset running | **0** | [B1, B2, B3_before_*, B5, B6] |
   | Before release (staged), a computer preset already running (a second APPLY) | **1**: the revert to EdgeTX (RA-05 correction of the row above) | matrix B4 |
   | After release, before the commit point (the other service call of the same idle pass) | **0**: the glue withdraws the flag it raised | [B4_between_calls_*/same_pass] |
   | After the commit point | **2** (apply, revert to EdgeTX) | [B4_after_*, B4_between_calls_*/next_pass] |
   | Radio-originated (scope change, bind, receiver-number change): the radio's own restart runs | **0** before the commit point, **1** after it; the radio's restart is never withdrawn | [B3_before_scope/bind/tx_change, B4_after_*, B8] |

5. **Every revocation present in the snapshot is processed before release.** Reply length, the host's read rate and USB packet boundaries do not change any outcome above.
6. **Bound.** Release happens within one poll after the snapshot's last line, and the snapshot holds at most 255 + 63 bytes. Input that arrives after APPLY executed is outside the snapshot, so continuous traffic never postpones release [B5_continuous: release in pass 2, restart in pass 3, with a new line before every service call]. While the output queue has room, at most ⌈318 / 2⌉ = 159 polls are needed: two bytes is the shortest line that gets a reply. If the output queue is full, see 3.2.4.
   **Input after the snapshot (r3, stated explicitly; RA-05).** Reading is not stopped at the snapshot's end: a **complete** line already in the ring when the snapshot's last line ends is executed in that same poll, before `release()`, as in c4 r2. The outcome of a revocation (STOP, DISARM, HELLO) depends only on whether it is **read before the commit point**, not on the line end:
   - in the snapshot, whole or split across writes: 0 restarts;
   - in a later write, read by the next service call of the same idle pass: 0. With `\r\n` it is read in the same poll as the snapshot's final `\n`, before release; with `\n` release already happened in APPLY's own call and the glue withdraws the flag it raised (table above);
   - read after the commit point: 2 (apply, then revert).
   An ordinary line (for example STATUS) in any of these positions never changes the outcome: 1 restart. A host cannot know which idle pass reads its write, so **to cancel an APPLY with certainty, send APPLY and the revocation in one write of at most 64 bytes** (one packet) [test_usbctl3_r3 RA02g: every verb × position × line end, exact values].
   **Continuous input** [RA02e]: with a new line before every service call, the first already in the ring when APPLY executes, the restart comes at idle pass 2 with `\n` and pass 3 with `\r\n` (its final `\n` is the snapshot's last byte and is read one poll later).
7. A retransmitted APPLY (same seq and hash) is answered `APPLIED_RXnn;rep=1` with the current fields. It neither stages again nor restarts [F1_duplicate_staged].

### 3.2.3 Revocation reasons and precedence

`tick()` runs at the start of every poll, before any input. It checks in this order; the first that applies revokes:

1. new connection generation (§3.2.5) → `USB`;
2. no host (`!Serial`: DTR low, or not configured) → `USB`;
3. option ≠ 2 → `OPTION`;
4. outside SGF22/F35 → `SCOPE` (no revert restart: the radio's own restart has already changed protocol);
5. the radio's model has autobind set → `AUTOBIND` (c4);
6. a bind in progress → `BIND` (c4; until c3x only at the restart);
7. EdgeTX receiver number changed since ARM → `TX`;
8. lease expired → `LEASE`;
9. no valid line for `LINK_MS` = 2,000 ms while armed → `LINK`.

Then the line executed in this poll, if any. STOP, DISARM and HELLO revoke immediately. Then `release()`. So a revocation always precedes a release in the same poll.

Revocation clears requested, pending, **staged** and effective. If a computer preset is running, it raises one restart back to EdgeTX. The glue may withdraw only a flag it raised itself (§3.2.6).

### 3.2.4 Output queue, backpressure, a host that stops reading (R-01)

- Replies and notices are queued **whole**, first in first out, in a 384-byte queue. The glue sends at most one 64-byte chunk per service call, between logger lines.
- A line is read only when the queue has room for one more reply (`OUT_LINE` = 176 bytes; the longest reply is 155). Input is therefore read and executed **while earlier replies are still being sent**: cancellation does not wait for transmission [B7]. With the queue empty, at least three replies fit before reading pauses.
- **Host reads slowly:** outcomes are unchanged at every rate from 1 to 64 bytes per call [B1, B2].
- **Host stops reading:**
  - When the queue cannot take another reply, further input stays in the USB ring and is not read.
  - A stage whose snapshot is not yet consumed is therefore **never released** while the host is not reading.
  - The link watchdog revokes after 2,000 ms without a line read (`REVOKED_LINK`): 0 restarts [B6_host_stops_link].
  - If the host resumes, every reply is delivered once, in order [B6_host_stops_resumes].
- **Ordering and isolation:** replies are sent in execution order. A reply carries the `s=` of the session that was current when it was formatted [F3]. At a new connection generation or with no host, the queue is dropped.
- **(r3) What can cross a connection boundary (RA-01).** Below the control queue, libmaple keeps a 256-byte static transmit ring and the IN endpoint's packet; it clears them only in `usbReset()`, and the sketch can reach neither. c4 r2 delivered whole replies of a dead connection, with valid checksums, to the next host. r3:
  1. hands bytes to libmaple through one function only, with interrupts masked, and only when (a) the output belongs to the current connection generation and (b) libmaple's ring is empty and no data packet is in flight (`usb_cdcacm_get_pending() == 0 && !usb_cdcacm_is_transmitting()`). Control replies and logger lines both use it. So **at most one packet (≤ 64 bytes)** formatted before a boundary is ever outstanding;
  2. a **bus reset** leaves nothing: `usbReset()` empties ring and endpoint, and the masked hand-over can no longer interleave with the copy inside `usb_cdcacm_tx()` (whose saved head index was otherwise written back over the reset's zeroed indices) [RA01c: reset at every instruction of the hand-over];
  3. at a **DTR-only boundary** the one outstanding packet cannot be recalled: it is delivered to the next host **before** any byte formatted for it, and it is at most 64 bytes. A complete short reply (PING) fits, so a checksum cannot reject it;
  4. the first byte of every new connection's control output is LF, so such a packet can never join the new host's first line;
  5. **host obligation:** after every open, send `HELLO <hn>` with a fresh, unpredictable nonce; attribute nothing to the connection (no reply, no `REVOKED_*` notice, no `P,` line) until `SESSION;hn=<hn>`; afterwards accept only replies whose `s=` equals that reply's. A HELLO **without** a nonce is executed as before and answered plain `SESSION`, which a host cannot tell from an old one; `hopdiag-ng/host/p51ctl_link.py` therefore always sends a nonce and its `open()` **fails** when no echo comes. The one exception is a caller that names an image older than r3 exactly (`Link(legacy_fw=...)`, whole identity compared; never the default or "any image"). Such a session keeps the RA-01 exposure: its result and every STATUS carry `nonce_verified: false`, and ARM is refused unless the caller also sets `arm_without_nonce` [RA01i];
  6. **timing:** with the host reading, the echoed `SESSION` arrives within **4 idle passes** after the HELLO line is written, at any of these boundaries (tested with 4);
  7. **unconfigure without a bus reset** (SET_CONFIGURATION 0, then 1) is invisible to the firmware: libmaple's `usbSetConfiguration()` changes nothing for configuration 0, so `Serial` stays true and no hook runs. It is not a connection boundary for the image; the bound is the same as for a DTR reopen (the one loaded packet), and the host rule in 5 covers it. After a bus reset: 0 bytes [test_usbctl3_r3 RA01a–j].
  This replaces the c4 r2 sentence "a reply is never delivered to a later connection [C4]", which the image did not meet.

### 3.2.5 Connection boundaries (R-02, R-03)

A new **connection generation** begins at:
- every DTR rise, latched in the USB interrupt (c3x);
- every **USB bus reset**. c4 wraps the reset's `SetDeviceAddress(0)` call (`-Wl,--wrap=SetDeviceAddress`; only `usbReset` is redirected: the `SET_ADDRESS` path in `usb_core.c` resolves inside its object and is not wrapped; this is checked in the compiled image).

An **observed absence** (a poll sees `!Serial`) is also a boundary (c3x r3).

At a boundary:
- ownership is revoked (`USB`) and any stage is cancelled;
- the partial input line, the duplicate memory and the output queue are dropped;
- every verb except HELLO, PING, CAPS, VERBS, STATUS and STOP answers `NEED_HELLO` until HELLO.

**Stale input:**
- bytes present in the ring at a DTR rise belong to the earlier connection and are discarded exactly, before anything newer is read;
- a bus reset empties the ring and re-bases the stale count to zero, so the next host's bytes are never discarded (R-02) [C1, C2];
- as a second guard, if more stale bytes are owed than the ring holds, a reset happened and the count is re-based (the review's R-02 signal);
- a replug is a bus reset, whether or not the host driver sends DTR = 0 at enumeration [C3].

Bytes written while DTR is low are never executed [C6].

**STATUS (r3, RA-05; two readings that need care):**
- `act=` is the preset of the last F35 start. After the radio selects another protocol it keeps that value (for example `act=RX04`) although F35 no longer runs. Read `act` only while the module answers in scope: a gated verb then gives `NOT_P51`.
- `lease=` shows 0 for a live lease while the lease end lies beyond the wrap of the 32-bit millisecond clock (once in 49.7 days). The lease itself is compared modulo 2³² and ends on time; `arm=` is authoritative.

**Operator preconditions (r3, RA-05; stated, not enforced):**
- While the radio's input signal is lost, `loop()` does not call `p51_service()`: STOP is not answered until the signal returns. RF is off meanwhile, and control is revoked when it returns.
- Selecting another model with the same protocol, subtype and receiver number is invisible to the firmware, so control is **not** revoked. Do not change models while control is armed. Maple's bootloader resets (1200 baud with DTR fall, `1EAF`) remain Maple's own code: the interface hook is chained, as in c3x.

### 3.2.6 Restart-flag ownership and autobind (R-04)

- **ARM** is refused with `AUTOBIND` while the radio's model has autobind set (`protocol_flags` bit 4). An armed or staged control is revoked (`AUTOBIND`) if autobind appears [D2, D5].
  - Reason: with autobind set and the bind channel low, `protocol_init()` returns early (`WAIT_BIND_on; return;`, `Multiprotocol.ino` 1328–1334) with RF stopped, and RF resumes only through a bind.
  - So on such a model any control restart would stop RF or force a bind. **Control never stops RF and never binds.**
- The glue raises the restart only in scope, with autobind clear, `WAIT_BIND` clear and **no bind in progress** (c4 r2). A revert owed during a radio bind waits for the bind to end; normally the radio's own bind restart settles it first, through `init_preset`. Control never re-initialises a bind [B8_bind_without_restart].
- **(r3, RA-03) The ordering this relies on.** A revert raised by control just *before* a bind is flagged stays raised: the glue does not withdraw it when the bind appears. That is safe only because, in serial mode, `Update_All()` raises the restart flag in the same step as any bind it starts, so the flag is then the radio's own, and withdrawing it would cancel the radio's bind restart. No path today flags a bind without its own restart. A future change that flags a bind without raising the restart must add the withdrawal [B8_bind_without_restart covers the reachable order].
- **The glue never withdraws a flag it did not raise.** It forgets its own flag once `Update_All()` has acted on it, including when `protocol_init()` left it set in the `WAIT_BIND` path. From then on the flag belongs to the radio [D3].
- `takeover/verification/test_restart_invariant.py` fails if:
  - a new raising site appears;
  - `Update_All()` gains an early return;
  - `protocol_init()` gains an early return that leaves the flag set, other than the `WAIT_BIND` path this rule covers.
- Autobind **off** is still a documented bench precondition for USBCTL2 (review R-04). For c4 it is enforced.

### 3.2.7 Duplicates (R-07)

- Unchanged from c2: only the **last** command is remembered.
- A retransmission of an earlier command after another command is executed again. ARM then answers `ALREADY_ARMED` [F1].
- **Host obligation:** retransmit only the latest command, with the same seq and bytes, as `p51ctl_link` does.

### 3.2.8 Cost (R-05, RA-04)

Limit: one `p51_service()` call stays below **500 µs** (18,000 instructions at 72 MHz and 2 cycles per instruction). `loop()` starts a call only with at least 1,500 µs left before the RF deadline. Counts are emulated; any time derived from them is an **estimate**, not a measurement. Per-call time on silicon is still to be measured.

| Figure, c4 r3 image `90b2833a…` | Instructions | Estimate, CPI 1–2 |
|---|---:|---|
| Largest `p51_service()` call found | @@MAX@@ | @@MAXUS@@ µs |
| Longest run with interrupts masked, inside that call | 1,411 | 20–39 µs |

- **Included:** the whole call with the compiled USB driver executed (`usb_cdcacm_rx`, `usb_cdcacm_tx`, `vcomDataTxCb`), the logger, stale input, long, unknown and malformed lines, retransmissions and revocations. **Not included:** interrupts taken during the call, and flash wait states beyond CPI 2.
- The maximum is the largest found by the searches, not a proven bound. Earlier published figures (10,556 for c4 r2) were measured with the USB driver replaced by stubs, and are too low.
- The masked run is the hand-over to libmaple (§3.2.4). It lies inside the service call, so the 1,500 µs guard covers the RF callback. A radio serial byte at 100,000 baud lasts about 120 µs.

## 4. Configuration hash

```
cfg = FNV-1a-32( [PROTO=1, index, high, low, a1_count, listen, stock_grid, reconnect, cold_a1] )
```

- Formatted as 8 lowercase hex digits.
- The bytes are the R2 `p51_configs` row, checked against the image by `tests/test_binary_inspection.py`.
- FNV-1a-32: offset 2166136261, prime 16777619, xor then multiply, mod 2³².
- Known values: RX00 `fb75353a`, RX01 `09b284ef`, RX04 `8ac7be0a`.

## 5. Authorisation lifecycle

```
           option != 2 ──────────────────────────────────────────┐
DISARMED ──ARM (option 2, PMRF, 1..120 s, not binding)──> ARMED ──SET──> requested ──VALIDATE──> pending ──APPLY <hash>──> applied
   ^                                                        │                                                              │
   └──── STOP | DISARM | HELLO | lease end | 2 s without a valid line | USB lost | option != 2 | RX_num change | bind ◄────────┘
                       (revert to the EdgeTX preset through one protocol restart if a computer preset is running)
```

- Traffic never extends the lease.
- RENEW requires the ARM nonce and sets the lease to at most 120 s from now.
- A second ARM while armed is refused.
- After a power cycle the module is disarmed with nothing pending (RAM only).

## 6. Versions and extension

- `CAPS;p=<protocol>` is the protocol version.
  - A host must read CAPS after HELLO and refuse to arm if `p` is newer than it understands.
  - Within one protocol version, codes and fields are only ever added. A host must ignore unknown `;key=value` items and unknown trailing `,key=value` fields.
- Reserved verbs answer `ERR,UNSUPPORTED` in protocol 1, so a host can probe for capabilities without risk.
- Planned additions, each behind the same gates (option 2, ARM with PMRF, bounded lease) and the same SET → VALIDATE → APPLY-at-restart flow. None starts RF outside a protocol restart.

| Planned verb | Purpose | Extra prerequisites |
|---|---|---|
| `LOG 0\|1` | Logging on/off from the computer (today: option 0/1) | none beyond ARM |
| `PARAM <name> <value>` | Experiment parameters (§7) staged into `requested`, validated as a set, hashed with the preset | applied only at restart |
| `EXP START\|STOP <id>` | Automated aircraft-off experiment runs: a sequence of APPLYs with dwell times, each logged | lease covers the whole run; STOP aborts |
| `BIND START\|STOP` | Bounded bind window (≤ N s), only when the radio is not binding | separate confirmation letter, logged; never extends a lease |

Not planned: throttle or channel overrides, control-surface overrides, unrestricted live hop changes, or any USB-only RF start. These HOPDIAG features are excluded (audit §2, matrix R-3 to R-5).

## 7. Research parameters (from `p51-v13/contributor-r2-run/SGF22_INIT_EVIDENCE.md`) for PARAM

Each would be a new field in the hashed configuration, defaulting to V13 behaviour, range-checked in VALIDATE. **None is implemented in protocol 1.**

| Parameter | Default | Range |
|---|---|---|
| `op_counter_start` | 0 | 0–119 |
| `op_first_hop_index` | derived | 0–3 |
| `op_seq_flag_initial` | 1 | 0/1 |
| `op_start_delay_us` | V13 grid | 0–50,000 |
| `op_slot_us` | 3,970 | 3,960–3,990 |
| `a1_count` | 14 | 1–40 |
| `post_ack_extra_a0` | 0 | 0–4 |
| `a1_on_a0_grid` | 0 | 0/1 |
| `a1_listen_window_us` | 0 | 0–1,500 |
| `inter_a1_power_down` | 0 | 0/1 |
| `bind_identity` | generated | any |

Some of these change the transmitted protocol. They are experiment parameters for aircraft-off bench runs and need their own review before they are added. `0x26` is not among them.
