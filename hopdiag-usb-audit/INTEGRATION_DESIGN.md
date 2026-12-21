# Minimal optional computer control for R2: design, parameters, authorisation, GUI specification (Phases F, G, H)

**Status: implemented (with the changes below) as USBCTL1 protocol 1.** Where this design and `CONTROL_PROTOCOL.md` differ, `CONTROL_PROTOCOL.md` and the firmware are authoritative.

The implementation changed four things against this design:
- reply codes: `REQUESTED_RXnn`, `APPLIED_RXnn`;
- every reply has a `*XX` checksum;
- the configuration hash is FNV-1a-32 over the preset row, not SHA-256;
- APPLY takes effect through the existing protocol restart.

The reference model and its vectors described below were replaced by `tools/p51ctl_model.py` (now a second implementation, checked byte for byte against the firmware) and `tests/fw_vectors.json`.

The executable reference model is `tools/p51ctl_model.py`. It is checked by `tests/test_p51ctl_model.py` (14 tests). Its shared vectors in `tests/vectors.json` are the contract for the firmware and for the GUI.

## 1. Placement and reuse

| Element | Decision | Reason |
|---|---|---|
| Where it runs | `p51_service()` in `loop()` idle time, under the existing 1.5 ms guard | HOPDIAG ran its service inside the RF callback (S-3); R2's placement is already reviewed |
| Line framing `<seq> <VERB> [ARGS]*XX` | Reuse | Already used by the HOPDIAG host tools; verified by EXE tests |
| Intake (≤64 bytes per call, one line per call, 64-byte buffer, LINE_TOO_LONG) | Reuse | EXE `test_one_line_per_service_call`, `test_overlong_line_rejected` |
| Duplicate detection | **Change**: compare seq **and** line digest; reused seq with different text → `ERR,SEQ_REUSED`; STOP and HELLO bypass it | T-1 |
| Framing-error acks | **Change**: echo the parsed seq when the token is numeric | T-2 |
| Ack content | **Change**: `Z,<seq>,OK\|ERR,<code>,fw=<id>,exp=RX<nn>,cfg=<hash>,s=<session>,e=<epoch>` | T-6 |
| Logging | Keep R2's ring, SESSION/EPOCH records and window counters. Acks are another record kind in the same stream | Requirement: do not replace R2 logging |
| RF changes | Only through the existing protocol re-init: `F35_init` → `p51_new_epoch`, the same path EdgeTX's RX_num change takes. **No second scheduler or protocol path** | Requirement |
| Throttle and channels | No verb touches them. INIT, INIT AUTO, control override, ROW, SR, TMAP and BIND are **not reused** | R-3, R-4, R-5 |
| Scheduler | Unchanged. The S-1 fix is a separate commit and experimental build | Requirement |

**Open point (INF).** Before implementation, confirm in `Multiprotocol.ino` which call sequence re-inits the protocol when RX_num changes, and reuse that exact call from `loop()`.

## 2. Enable mechanism

- **Compile time:** `P51_USB_CONTROL`, off by default. With it off, the image must equal R2 byte for byte (differential case C1). With it on and runtime-disabled, the RF-path functions (`SGF22_callback`, `F35_*`, `XN297_*`, `loop()`'s scheduler block) must be identical by function diff (case C2).
- **Run time:** EdgeTX SGF22 option **2** permits computer control. In R2, option 0 logs and option 1 suppresses logging; any other value currently logs like 0 (SRC `p51_recording() { return option != 1; }`).
  - Option 2 therefore keeps logging on, and additionally *permits* ARM.
  - Option is live (R2 reads it every service call). Moving it away from 2 at the radio revokes authorisation within one service call. **This is the transmitter-side veto.**
  - Option persists in the EdgeTX model. That is why option 2 is necessary but **not sufficient**: control also needs a USB ARM with operator prerequisites and a bounded lease. After any reset the module is disarmed.
- **Rejected:** option alone as the enable (persists silently across sessions). A USB-only enable with no transmitter-side veto (would make flight safety depend on the computer).

## 3. Configuration semantics

| Name | Meaning |
|---|---|
| EdgeTX | RX_num preset selected at the radio. Always the fallback |
| Computer | Preset requested by `SET preset`. Stored only, no effect |
| Pending | Computer value after `VALIDATE`; carries a config hash |
| Active | What the radio actually runs. Changes only by `APPLY <hash>` (matching the pending hash), which goes through a protocol re-init and starts a new epoch |
| Effective | Pending if set; else computer if armed; else EdgeTX. Reported by STATUS |

Revocation (STOP, DISARM, lease expiry, link loss, option veto, HELLO) clears computer and pending. If active differs from EdgeTX, it reverts through one re-init.

## 4. Parameters (Phase G)

R2 defaults, verified in source **and** in the compiled image: `p51_configs` at 0x08010cae, 70 bytes, matches the source row for row (EXE `test_r2_preset_table_matches_source`).

| Preset | Identity (high, low) | A1 count | Listen | Stock grid | Reconnect | Cold A1 |
|---|---|---|---|---|---|---|
| RX00 | 08 14 | 14 | – | – | – | – |
| RX01 | 09 13 | 14 | – | – | – | – |
| RX02 | 09 13 | 28 | – | – | – | – |
| RX03 | 09 13 | 28 | ✓ | – | – | – |
| RX04 | 09 13 | 28 | ✓ | ✓ | – | – |
| RX05 | 41 0F | 14 | – | – | – | – |
| RX06 | 41 0F | 28 | ✓ | ✓ | – | – |
| RX07 | 09 13 | 0 | – | – | ✓ | – |
| RX08 | 08 14 | 0 | – | – | ✓ | – |
| RX09 | 08 14 | 14 | – | – | – | ✓ |

Hop behaviour in R2 (SRC `F35_set_hops`, `F35_send_control`):
- The row is `sum % 5` and the order `sum & 3`, where `sum = id1 + id2 + id3`. Both are fixed for the session by the identity.
- At flight start `packet_count = 0`. The channel is `hopping_frequency[(packet_count >> 1) & 3]`: it advances every 2 packets. `packet_count` wraps at 120.
- The hop counter is driven by the packet counter, not by time, so a lost TIMER2 compare delays the hop sequence but does not skip it (INF from source).

The four hop-parameter kinds the brief asks to distinguish:

| Kind | In R2 | Proposed |
|---|---|---|
| Initial-only hop selection (start index at flight start) | Not present (always 0) | Deferred. It would be new code on the RF path and needs its own review and hardware test |
| Persistent offset (every hop shifted) | Not present | **Not proposed.** It changes the transmitted protocol: a speculative P-51 variant |
| Traversal-order change | Not present (order fixed by identity) | **Not proposed** (same reason) |
| Counter/scheduler relationship (hop per 2 packets) | Present, fixed | Unchanged |

**First release:** `SET preset RX00..RX09` only, so every selectable configuration is already in the reviewed R2 table. **0x26 is not adopted** (no such value in R2; P-1).

## 5. Authorisation model (Phase H)

Each requirement has a test in `tests/test_p51ctl_model.py`.

| Requirement | Mechanism | Test |
|---|---|---|
| Disabled by default and after reset | RAM-only state; option 2 needed; ARM needed | `test_disabled_by_default_and_after_reset` |
| Bounded RF authorisation | `ARM <nonce> <lease_s 1..120> <PMRF>` | `test_bounded_lease_and_no_silent_extension` |
| No silent extension | Traffic never extends the lease; second ARM refused; RENEW needs the nonce and is logged | same; `test_renew_needs_nonce` |
| Validation before activation | SET → VALIDATE (hash) → APPLY \<hash\> | `test_rf_change_only_after_validate_and_matching_apply` |
| Invalid or expired cannot start RF | Checksum, range and lease checks before any re-init | `test_expired_or_invalid_commands_cannot_start_rf` |
| Throttle and failsafe stay safe | No channel, throttle, bind, row or gap verbs | `test_no_channel_or_throttle_verbs` |
| Emergency stop | STOP, always accepted, bypasses duplicate memory, reverts to EdgeTX | `test_emergency_stop_reverts_to_transmitter_config`, `test_stop_with_reused_seq_still_executes` |
| Disconnect watchdog | No valid line for 2,000 ms while armed → revoke | `test_disconnect_watchdog` |
| Transmitter veto | Option ≠ 2 → revoke | `test_transmitter_option_veto` |
| Operator confirms physical prerequisites | ARM requires P (propellers off), M (motors disconnected), R (restrained) and F (failsafe verified) | `test_operator_prerequisites_required` |
| Flight never depends on the GUI | Channels always from the transmitter; GUI loss → revert to the EdgeTX preset | `test_disconnect_watchdog` |

Note: operator prerequisites are an **assertion over USB**, as HOPDIAG's MOTORS_DISCONNECTED was. The firmware cannot verify them, so the GUI must make the operator confirm each one explicitly, and the log records them.

## 6. GUI command and capability specification

| Verb | Arguments | Auth | Result codes |
|---|---|---|---|
| HELLO | – | none | SESSION (new session number; revokes) |
| PING / CAPS / STATUS | – | none | PING / CAPS / STATUS |
| STOP | – | none | STOPPED |
| ARM | nonce, lease_s 1..120, letters PMRF | option 2 | ARMED_n, LEASE_RANGE, PREREQ_MISSING, ALREADY_ARMED, OPTION_NOT_PERMIT |
| RENEW | nonce, lease_s | armed | RENEWED, RENEW_REFUSED |
| SET preset | RX00..RX09 | armed | COMPUTER_RXnn, PRESET_RANGE, NOT_ARMED |
| VALIDATE | – | armed | PENDING_RXnn_\<hash\>, NOTHING_TO_VALIDATE |
| APPLY | hash | armed | ACTIVE_RXnn, APPLY_REFUSED |
| DISARM | – | any | DISARMED |

Generic codes on any line: NO_CHECKSUM, BAD_CHECKSUM, LINE_TOO_LONG, SYNTAX, SEQ_REUSED, UNKNOWN_VERB.

**CAPS** (planned content, one J-style line): `caps=1,fw=<id>,presets=0-9,lease_max=120,link_ms=2000,option_permit=2,verbs=HELLO|PING|CAPS|STATUS|STOP|ARM|RENEW|SET|VALIDATE|APPLY|DISARM`.

GUI behaviour:
1. Send HELLO on connect.
2. Show the EdgeTX, computer, pending, active and effective values separately.
3. Require four explicit confirmations before ARM.
4. Send PING at least every 500 ms while armed.
5. Keep STOP visible at all times.
6. Never retry APPLY automatically.
7. On any ERR, re-read STATUS before acting.
8. Treat a missing ack within 1 s as unknown, not failed.
