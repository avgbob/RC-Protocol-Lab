# Interaction state model

The interface never shows a configuration as active until the module's own replies establish it. Every state below is computed from evidence: protocol-1 replies, STATUS fields, `IDENT` log records, or host transport events. It is never computed from what the host intended. The prototype implements this in `app.js` `tstate()` and `boundary()`. The production source of truth is `hopdiag-ng/host/p51ctl_link.py` (`Link`, `control_state`).

## 1. Configuration transaction states

| State | Entered when (evidence) | Leaves when | Shown as |
|---|---|---|---|
| Disconnected | no port open | the operator opens a port | strip: NO INSTRUMENT |
| Connected | port open, no valid `Z` reply yet (or logger-only `P` lines) | HELLO answered `SESSION` | strip: CONNECTED |
| Firmware identified | a reply carries `fw=`. The host accepts only known ids: c1 is refused by name, unknown ids are refused | CAPS answered | bench: firmware + review status |
| Capabilities discovered | `CAPS;p=1;pr=0-9;…` and `VERBS;…` read; `PARAM` probe answered `UNSUPPORTED` | a candidate is staged | bench: capability line |
| Configuration staged | operator picked a candidate for this run (host only) | validation runs | pipeline 4 |
| Configuration validated | host schema checks pass (ranges, I-1…I-3) **and** a preset realises it on this firmware | ARM dialog opened | pipeline 5 |
| RF authorization pending | the per-run dialog is open (P/M/R/F, lease) | Arm or Cancel | dialog |
| RF disarmed | no `ARMED_*`, or after STOP/DISARM/revocation | `ARMED_<s>` reply | top bar: Control disarmed |
| Configuration application pending | SET/VALIDATE/APPLY sent; APPLY not yet answered | reply or timeout | pipeline 7 "requested" |
| Configuration applied | `APPLIED_RXnn` (BR-3 *acknowledged*) | STATUS read | pipeline 7 done; readback still open |
| Readback verified | STATUS `act`=`eff`=requested, `rst=0` (BR-3 *confirmed*) **and** the newest `IDENT` equals the derived id, CRC and hops | experiment starts | pipeline 8 green |
| Readback mismatch | STATUS or `IDENT` contradicts the request | STOP, then recovery | pipeline 8 red; run blocked |
| Experiment active | recording started after a verified readback | STOP CONTROL, finish, or fault | top bar ⏺; strip |
| Experiment stopped | STOP answered **and** STATUS shows the revert (`act` = EdgeTX preset) | evidence sealed | pipeline 9 done |
| Connection lost | transport error or missing host | reconnect | strip red: "losing USB does not mean the module stopped" |
| Recovery required | after connection loss, or a revocation during a run | HELLO + STATUS on a new session | bench: recovery line |
| State unknown | a command unanswered (BR-3 *unknown*), an unsolicited `REVOKED_*`, or a lease or watchdog expiry | STATUS read | every derived field greyed STALE until STATUS |

Rules:
1. **Requested and reported are separate columns everywhere.** The Workbench table shows host-requested values next to module-reported values, field by field, with the source of each: STATUS `act`/`eff`/`rst`/`stg`, `cfg=`, or the `IDENT` record.
2. **A failed transaction never turns into success.**
   - `ERR` → *refused*.
   - No reply → *unknown*.
   - A `;rep=1` reply never updates displayed configuration (contract §1).
3. **Staleness.** A bench value is tagged REPORTED (from the module, current session), INFERRED (derived by the host), STALE (from before the latest revocation, reconnect or restart), HOST (host-side fact), OPERATOR (typed) or SIM.
4. **Logger-only firmware** (R2) skips the control states. The pipeline shows "radio-selected run", and the identity is verified from `IDENT` only.

## 2. Operating boundaries (strip under the top bar, always visible)

| Boundary | Meaning | Colour |
|---|---|---|
| SIMULATED / PRACTICE | nothing is connected to hardware | sim (dashed) |
| OFFLINE REPLAY | a recorded file is being analysed | info |
| RECEIVE-ONLY RECORDING | logger-only firmware or read-only recorder: the app sends nothing | ok |
| CONNECTED · COMPUTER CONTROL DISARMED | the module transmits whatever EdgeTX commands; the computer changes nothing | neutral |
| COMPUTER CONTROL ARMED | a computer preset may run at the next restart; lease and watchdog shown | rf |
| CONNECTION LOST | revocation by the firmware; recovery required | bad |
| EXPERIMENTAL / UNVALIDATED FIRMWARE | the review status from the firmware record, always in the bench panel | warn |

The strip always carries the same sentence: **"RF off: EdgeTX External RF off, or radio power off."**

## 3. Safety interactions

| Interaction | Design |
|---|---|
| Arm | Per-run dialog. The four confirmations are listed with their exact texts from `p51ctl_link.CONFIRMATIONS`, all unticked. The lease (1–120 s) is typed, never defaulted. Nothing is remembered and the Arm button stays disabled until all are set. The server verifies the same keys. Closing the dialog authorises nothing. Option 2 and autobind off are radio settings; c4 enforces autobind (`AUTOBIND`). |
| Disarm | `DISARM`; shows the STATUS-confirmed revert. |
| Abort (queue item) | `STOP`, then mark the queue item *aborted*. Evidence is kept. |
| **STOP CONTROL** | In the top bar on every page, never inside a collapsible panel. Label and tooltip state exactly what it does: ends computer control and reverts to the EdgeTX preset. It is **not** an RF off switch. |
| Emergency (RF) stop | Physical: EdgeTX External RF off or radio power off. Stated permanently in the strip and in Learn. The disabled P51_CTRL_1 `EMERGENCY RF STOP` stays disabled (UX-23). |
| Connection loss | Strip turns red. Firmware revokes (`REVOKED_USB`, at most one restart back to EdgeTX). The app requires reconnect → blank line → HELLO → STATUS. |
| Watchdog / lease expiry | Unsolicited `REVOKED_LINK` / `REVOKED_LEASE` appear in the log, the strip and the run record. The run is marked aborted, never failed-by-candidate. |
| Radio-originated revocation (TX change, bind, scope, autobind, option) | Shown as a valid observation of the radio's veto (p51ctl_experiment outcome *revoked*), not as a module failure. |
| Configuration mismatch | Blocks the run; offers STOP and recovery. |
| Recovery | New session, STATUS read, nothing carried over from before. |
| Return to normal radio control | Any revocation; confirmed only when STATUS shows `act` = EdgeTX preset. |
| Closing the serial port | Never treated as "module stopped". The DTR change itself is a connection boundary (c3x/c4). |
