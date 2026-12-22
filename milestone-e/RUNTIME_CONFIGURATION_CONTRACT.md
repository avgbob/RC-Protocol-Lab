# Runtime configuration contract (Milestone E): firmware `fw=p51r2e3`, draft 3

**Draft 3** (firmware `p51r2e3`, on the accepted USBCTL3 c4 r3; the development build `p51r2e2` behaves the same and differs only in its name). Commands and hashes are unchanged; the only change in a reply is the new `bw=` item in `CAPS`. New or corrected:
- the base is c4 r3, so `HELLO <nonce>` and the r3 connection and release rules hold here too;
- `APPLY <h> BIND <s>` on a preset answers `ERR,SYNTAX`, as draft 2 already said and `p51r2e1` did not do (§2);
- a revocation during the A1 burst ends the bind before the next A1 (§2.1 step 4);
- the computer's bind request is told from the radio's (§2.1 step 5): in `p51r2e1` the bind could revoke itself with `REVOKED_BIND`, and a radio bind arriving in the same loop pass could be taken for the computer's;
- all revocation reasons are listed (§3.2);
- the received-length fix, and the two log records in which 255 is ambiguous (§6).

Draft 2 (E3) added: the computer-initiated bind (`APPLY <h> BIND <s>`, §2.1), the bind context in the readback (`bd=`), the ownership rules D1/D2 of `DEVELOPMENT_COORDINATION.md` (§3.1) and the exact candidate-lifetime rule (§2). Every statement here is tested on the compiled image by `milestone-e/tests/test_milestone_e.py`.

**Base.** USB control protocol 1, revision c4 r3 (`hopdiag-usb-audit/CONTROL_PROTOCOL.md` §2 and §3.2), unchanged. c4 r3 (`cfc1239`, `90b2833a…`) is accepted as software, in emulation. That accepts no Milestone E image. Milestone E **adds** a runtime candidate to the same transaction:

```
SET … → VALIDATE → APPLY <hash> → stage → release → commit at a protocol restart → CFG readback
```

Every c4 r3 guarantee holds unchanged:
- the commit point and cancellation;
- the reply queue and backpressure;
- bus-reset and connection boundaries;
- the watchdog;
- autobind refusal;
- radio-owned restarts;
- no restart during a radio bind.

**Protocol number.** Stays **1**. Milestone E only adds verbs, keys, codes and `;key=value` items, which protocol-1 hosts must ignore (§6 of the base contract). A host detects support through `CAPS` (`cv=1`) and `VERBS` (`CFG`).

**Firmware.** `fw=p51r2e3`, tree `hopdiag-usb-audit/fw/control5-src`, image `fw/images/milestone-e-e3`. It is the final build, submitted for review: not accepted, never flashed. The development build `p51r2e2` stays in `fw/images/development/e2`. The first image, `fw=p51r2e1` (`8b97eecd…`), is on the rejected c4 r2 and is refused by `p51ctl_link.py`. The image hash cannot be read over USB, so every image has its own `fw=` identity, and the host library refuses an identity that it does not know.

## 1. Objects

- **Preset:** one of the ten immutable compiled reference rows RX00–RX09 (`RUNTIME_PARAMETER_INVENTORY.md` §5). Never modified.
- **Candidate:** a runtime configuration held in RAM.

  | Field | Values | Default |
  |---|---|---|
  | `id` | 3 bytes | — (required) |
  | `a0` | address byte 0 | 0x55 |
  | `crc` | auto or 1 byte | auto |
  | `row` | auto or 0–4 | auto |
  | `ord` | auto or 0–3 | auto |
  | `hop` | auto or 4 distinct channels, 0–83 | auto |
  | `a1` | 0–40 | 14 |
  | `grid` | 0/1 | 0 |
  | `lis` | 0/1 | 0 |
  | `cold` | 0/1 | 0 |
  | `rc` | 0/1 | 0 |

  **Derived** values follow the rule in the inventory: CRC-8/0x07 over `a0 id`; selector `s = Σ id`; row `s mod 5`; order `s & 3`; the SGF22 table. **Overrides** replace a derived value explicitly and are reported as overrides.
- **Configuration index:** `RX00`–`RX09` for a preset, `CU` for a candidate. It appears in STATUS (`req`, `pend`, `act`, `eff`, `stg`) as `RXnn` or `RXCU`.

## 2. Commands (all are protocol-1 lines: `<seq> <verb> …*XX`)

**Capability discovery:**
- `CAPS` gives `CAPS;p=1;pr=0-9;lm=120;lk=2000;cv=1;bw=30`. `cv=1` means candidates are supported, candidate schema 1. `bw` is the longest computer-initiated bind in seconds (draft 3); with `lm` and `lk`, every time ceiling can be read from the module.
- `VERBS` lists `…APPLY.CFG`.
- Unknown keys and verbs answer `ERR,UNKNOWN_PARAM` and `ERR,UNKNOWN_VERB`: they are never ignored silently.

**Building a candidate** (armed, in scope, option 2: the same gates as `SET preset`):

| Line | Effect | Reply |
|---|---|---|
| `SET preset RXnn` | requested = preset nn (unchanged from c2) | `REQUESTED_RXnn` |
| `SET from RXnn` | requested = a **new** candidate copied from preset nn (id = high,00,low; behaviour fields of the preset; no overrides). The preset is not changed | `REQUESTED_CU` |
| `SET id HHHHHH` | sets the candidate identity; starts a new default candidate if the requested configuration is a preset or nothing (see *lifetime* below) | `REQUESTED_CU` |
| `SET <key> <value>` for `a0`, `crc`, `row`, `ord`, `hop`, `a1`, `grid`, `lis`, `cold`, `rc` | sets one field; starts a new default candidate (with no identity) if needed. Value `auto` clears an override of `crc`, `row`, `ord` or `hop`. `a0` has no `auto` (`ERR,SYNTAX`): its default is set with `SET a0 55` | `REQUESTED_CU`; `ERR,PARAM_RANGE` / `SYNTAX` / `UNKNOWN_PARAM` |

Value formats:
- `id`: 6 hex digits;
- `a0`, `crc`: 2 hex digits;
- `row`, `ord`, `a1`: decimal;
- `hop`: 8 hex digits, four channels in traversal order (for example `152D1E3D`);
- flags: `0`/`1`.

Any SET clears the pending (validated) configuration, as in c2.

**Lifetime of the requested candidate.** A candidate is edited only while it is the *requested* configuration. `APPLY`, `STOP`, every revocation and `SET preset` leave nothing requested, so the next field SET starts a **new default candidate** (no identity, defaults of §1). It never continues from the applied or the effective configuration. A host therefore sends a **complete** candidate before every VALIDATE: every field, with `auto` for derived values (`milestone-e/backend/candidates.py` `wire()`). This makes the hash depend only on what the host sent, never on firmware history.

**Validate, apply, read back:**

| Line | Effect | Reply |
|---|---|---|
| `VALIDATE` | checks the whole requested configuration; on success it freezes it as **pending** with its hash | `PENDING_RXnn_<h>` or `PENDING_CU_<h>`; candidate errors `ERR,INVALID_NOID`, `INVALID_A1` (a1 = 0 without `rc`, or a1 > 0 with `rc`), `INVALID_COMBO` (`lis` with `cold`, or `rc` with `grid`/`lis`/`cold`), `INVALID_HOPS` (duplicate or > 83) |
| `APPLY <h>` | stages the pending configuration (c4 §3.2.2) | `APPLIED_RXnn` / `APPLIED_CU` |
| `APPLY <h> BIND <s>` | stages the pending **candidate** with a computer-initiated bind of at most `s` seconds, 1–30 (§2.1) | `APPLIED_CU;bind=<s>`; `ERR,SYNTAX` (s outside 1–30, a preset, or another word), `ERR,BIND_EXCEEDS_LEASE` (s greater than the lease remaining) |
| `CFG` | **effective configuration readback**: what `F35_initialize_identity` actually computed at the last protocol restart, captured from the firmware variables it set. Read-only; answered in every session state, like STATUS | see below |

**Readback line:**

```
CFG;src=CU;ad=55090013F1;row=3;ord=0;hop=15342444;a1=28;fl=3;ov=00;bd=0;dg=1A2B3C4D
```

- `src`: the configuration the restart used (`RXnn`, `CU`, or `--` when no F35 restart has run in scope).
- `ad`: the 5-byte flight address.
- `row`, `ord`: the row and order, derived or overridden. **With a hop override they don't describe `hop`:** they are then what would have applied without it.
- `hop`: the 4 channels in traversal order, as transmitted.
- `a1`: the A1 count in effect.
- `fl`: the behaviour flags, a bit field: grid 1, lis 2, cold 4, rc 8.
- `ov`: the overrides in effect, a bit field: crc 1, row 2, ord 4, hop 8, a0 16. The a0 bit means that address byte 0 is not `55`.
- `bd`: the bind context of that restart. `0`: no bind (flight start). `1`: a computer-initiated bind of this candidate (§2.1). `2`: a **radio** bind (EdgeTX); `src` is then always the EdgeTX preset. Not part of the digest.
- `dg`: the **effective-configuration digest**, FNV-1a-32 over these 12 bytes: `[src index (0xFE for CU), ad0..ad4, hop0..hop3, a1, fl]`. It covers what is in effect, not how it was set: a derived value and an override of the same value give the same `dg`. `ov` and the candidate hash tell them apart.
- The reply's own `e=` field is the logger epoch of that restart. The logger's `IDENT` record for that epoch carries the same address and hops, which ties diagnostic evidence to the exact configuration.

**Hashes:**
- `PENDING`/`APPLY` hash, and every reply's `cfg=` field for a candidate: FNV-1a-32 over `[1, 0xFE, id0, id1, id2, a0, ovmask, crc, row, ord, hop0..3, a1, fl]`. The hash covers the **stored** values: a field left `auto` is stored, and hashed, as 0 (its bit in `ovmask` is clear); the derived value is never hashed. `candidates.candidate_hash()` computes it this way.
- For presets: unchanged from c2.

### 2.1 Computer-initiated bind

The P-51 binds only during A0/A1 after a protocol restart, and EdgeTX can only bind its own receiver number. To bind a **candidate** the computer asks for the bind itself:

1. `APPLY <h> BIND <s>` stages the candidate as usual. At release the restart runs **with the bind flag raised by control**, using the candidate's identity and bind behaviour (A1 count, grid, listen, cold, reconnect).
2. The window `s` is bounded by the lease and by 30 s. When it expires while the module is still acquiring (A0/A1/listen), the firmware ends the bind (`End_Bind`) and flight starts with the same candidate. An aircraft that answers ends it earlier, exactly as in a radio bind.
   The window bounds **acquisition**. If it expires when the A1 burst has already started, the burst is completed (at most 40 × 15.9 ms ≈ 0.64 s) and flight starts with the candidate; control stays armed.
3. `CFG` reports `src=CU;bd=1` for this restart.
4. A revocation during the window (STOP, DISARM, lease, link, USB, bus reset…) first ends the computer bind, then reverts to the EdgeTX preset through **one** restart. The no-restart-during-a-bind rule (c4 r2) holds: the revert waits for the bind to end. While acquiring, the bind ends like a bind ended at the radio (`End_Bind`). **During the A1 burst no further A1 is sent:** an A1 already handed to the radio completes, the next callback (at most one 15.9 ms period later) leaves the bind the way a finished burst does, and the revert follows. An aircraft may have seen part of the burst; whether it counts itself as bound is then unknown.
5. A radio bind during the window wins (§3.1). The radio's request is bit 7 of byte 1 of its last serial frame.
   - While that bit is set, a computer bind is not started: control is revoked (`REVOKED_BIND`).
   - If it arrives in the same `Update_All()` that acts on the computer's request, the EdgeTX preset is bound (`src=RXnn;bd=2`).
   - The bind flag that control raises for its own restart is not a radio bind. The bind starts whatever the line end, the packet boundaries or the number of service calls per loop pass.

## 3. When a configuration changes

- **Only at a protocol restart.** Every candidate field is read by `F35_init`. There is no live change.
- The restart is the c4 commit point: APPLY stages; release follows the snapshot rule; the radio's restart flag is raised only in scope, not under autobind, `WAIT_BIND` or a bind.
- **Radio-originated actions always win.**
  - A bind or a receiver-number change revokes control.
  - The restart then uses the EdgeTX preset; it never uses a candidate.
### 3.1 Ownership rules (D1, D2)

- **D1, STOP CONTROL is not RF OFF.** STOP, DISARM and every revocation return ownership to the radio; the module keeps transmitting the EdgeTX configuration. Milestone E has no RF-off command; RF is switched off at the radio (or by removing power). The GUI must name these two actions differently.
- **D2, no silent identity substitution.** A radio-initiated bind always uses the EdgeTX preset, revokes control (`REVOKED_BIND`) and is reported as `CFG;src=RXnn;…;bd=2`. A host that requested a candidate therefore sees `src` and `dg` disagree with its expectation and must report *readback mismatch*, never the candidate as active. A computer bind (`bd=1`) is the only way a candidate is bound.

- **Restoring the baseline.**
  - STOP, DISARM, HELLO, lease, link, option, USB, bus reset, TX change, bind, scope and autobind all revoke. If a candidate or preset is running, they revert to the EdgeTX preset through one restart (c4).
  - Explicit restore: `SET preset RX<EdgeTX>`, VALIDATE, APPLY.
- **Interruption.**
  - Candidates live in RAM only. A power cycle or reset gives the EdgeTX preset with nothing pending.
  - A USB disconnect, reconnect or bus reset revokes (USB) and reverts.
  - After any reconnect the host must HELLO and read `CFG` before believing any configuration.

### 3.2 Why control ended

A host command that ends control (STOP, DISARM, HELLO) is answered by its own reply. Any other end sends one unsolicited line, `Z,0,OK,REVOKED_<WHY>`:

| Line | Cause | EdgeTX configuration afterwards |
|---|---|---|
| `REVOKED_LEASE` | the lease expired without RENEW | the same preset |
| `REVOKED_LINK` | armed, and no valid line for 2 s | the same preset |
| `REVOKED_OPTION` | the radio's option value left 2 | the same preset |
| `REVOKED_USB` | the USB connection was lost, reopened or reset. The line goes to the next connection, before its SESSION, so a host that follows the nonce rule sees it as unattributed | the same preset |
| `REVOKED_TX` | the receiver number changed at the radio | the new receiver number's preset |
| `REVOKED_BIND` | a bind started at the radio | the EdgeTX preset, binding (`bd=2`) |
| `REVOKED_SCOPE` | the radio selected another protocol or sub-protocol | none: `CFG;src=--` |
| `REVOKED_AUTOBIND` | the model has autobind on | the EdgeTX preset |

With a candidate flying, each of the first four ends in exactly one restart to the EdgeTX preset, and `CFG` then says `src=RXnn` with that preset's digest. The same reasons apply during a computer bind (§2.1 step 4).

## 4. State the host must distinguish (BR-3 extended)

| State | Basis |
|---|---|
| requested | the host sent SET and got `REQUESTED_*` |
| validated / pending | `PENDING_*_<h>` received; the host's own hash of what it sent equals `<h>` |
| staged | `APPLIED_*` received (`stg=` in STATUS while the snapshot is consumed) |
| applied | STATUS `act=` names it after a restart |
| **effective (confirmed)** | `CFG` `dg=` equals the digest the host computes **independently** from its candidate (reference derivation), `src` names it, and `bd` is 0 or 1 |
| readback mismatch | `CFG` is valid but `dg` differs from the host's expectation, or `src` differs |
| unknown | no `CFG` since the last restart, boundary or reconnect, or a non-Milestone-E firmware |

A successful `APPLIED` reply is **never** reported as the effective configuration.

## 5. Compatibility

- **USBCTL3 (c4 r2, c4 r3) and older** answer `CFG` with `UNKNOWN_VERB` and `SET id` with `SYNTAX`. Hosts fall back to presets only: capability `cv` absent.
- **Milestone E hosts on older firmware** offer preset candidates only. They never fake a readback.
- **Every protocol-1 reply format of c4 is unchanged** except that STATUS may show `RXCU`.

## 6. Log records: when 255 is ambiguous

`XN297_ReadEnhancedPayload()` now returns 255 when a received frame claims a longer payload than was asked for, instead of reading bytes that the radio never delivered. In the `P,` log, 255 in the length field means:

| Record | Field | 255 means |
|---|---|---|
| `A0_LISTEN` | second | **nothing received, or** a frame that was too long or failed its CRC. The record does not tell them apart |
| `A0_POST_ACK` | second | the same |
| `OP_REPLY` | first | a frame was received, but was too long or failed its CRC |

An analysis must therefore not count 255 in `A0_LISTEN` or `A0_POST_ACK` as "no answer". An empty acknowledgement is still length 0 (`ACK_EMPTY`).
