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
| HELLO | – | – | `SESSION` (revokes; new session) | – |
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
