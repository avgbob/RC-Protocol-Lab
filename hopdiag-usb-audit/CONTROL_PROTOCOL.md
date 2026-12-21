# P51 USB control: protocol 1 specification

This is the executable contract shared by the firmware, the GUI adapter and the simulators.

**Status:** implemented in firmware and tested offline. Not validated on hardware.

| Role | Implementation |
|---|---|
| Firmware (authoritative) | `fw/control-src/Multiprotocol/P51_usb_control.h`, plus the glue in `SGF22_nrf24l01.ino` under `P51_USB_CONTROL` |
| Second implementation (Python, for GUI adapters and simulators) | `tools/p51ctl_model.py` |
| Shared fixtures | `tests/fw_vectors.json`, generated from the firmware core |
| Agreement checks | `tests/test_model_vs_firmware.py` (3,000 random streams, 217,778 service calls compared byte for byte); `tests/test_model_fixtures.py` |
| Firmware parser tests | `tests/test_p51ctl_firmware.py` (33) |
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
  - `fw=p51r2c1` identifies this firmware.
  - `exp=RX<nn>` is the preset running now (`act`).
  - `cfg` is that preset's configuration hash.
  - `s` is the control session number (increments on HELLO).
  - `e` is the logger epoch: it increments at each protocol restart, as do the logger's `EPOCH` records.
- **Unsolicited line:** `Z,0,OK,REVOKED_<WHY>,...`, with WHY one of LEASE, LINK, OPTION, USB, TX or BIND. It is sent once when authorisation ends for a reason other than a host command.
- **Bounded work per firmware service call:**
  - at most 64 bytes read and at most one line executed;
  - at most one reply formatted, and only after the previous reply has been fully sent (backpressure: unread input stays in the USB buffer);
  - replies are written between log lines, never inside one.
- **Duplicates:**
  - A line with the same seq **and** the same text as the previous accepted line is a retransmission: the previous reply is sent again unchanged, and the command is not executed again.
  - The same seq with different text gives `ERR,SEQ_REUSED` and is not executed.
  - STOP and HELLO are never blocked by the duplicate memory. HELLO clears it, so a host may restart its numbering after HELLO.

## 2. Verbs

| Verb | Args | Requires | OK code | ERR codes |
|---|---|---|---|---|
| PING | – | – | `PING` | – |
| CAPS | – | – | `CAPS;p=1;pr=0-9;lm=120;lk=2000` | – |
| VERBS | – | – | `VERBS;HELLO.PING.CAPS.VERBS.STATUS.STOP.ARM.RENEW.DISARM.SET.VALIDATE.APPLY` | – |
| STATUS | – | – | `STATUS;tx=RXnn;req=RXnn;pend=RXnn;act=RXnn;eff=RXnn;arm=0/1;lease=<s>;opt=<n>;rst=0/1` (`--` = none) | – |
| HELLO | – | – | `SESSION` (revokes; new session) | – |
| STOP | – | – | `STOPPED` (revokes; reverts) | – |
| ARM | nonce(1–8 chars) lease_s(1–120) letters ⊇ PMRF | option 2 | `ARMED_<s>` | OPTION_NOT_PERMIT, SYNTAX, LEASE_RANGE, PREREQ_MISSING, ALREADY_ARMED, BIND_ACTIVE |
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
4. ARM, RENEW, DISARM;
5. armed (NOT_ARMED);
6. SET, VALIDATE, APPLY;
7. UNKNOWN_VERB.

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

**Revocation** (STOP, DISARM, HELLO, lease, link, option, USB, TX, BIND) clears requested, pending and effective. If a computer preset is running, it raises the same restart to return to EdgeTX. An APPLY whose restart has not yet happened is cancelled without any restart.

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
