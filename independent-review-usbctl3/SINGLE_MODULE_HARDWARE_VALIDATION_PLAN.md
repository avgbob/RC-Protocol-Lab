# Single-module hardware validation plan

**Not authorised.** It applies to a corrected, accepted revision, never to `1fa0363e…`.

**Needs:** one IRX4 Plus, its EdgeTX radio, one USB cable, a PC. No second receiver, Sonoff, alignment, cross-calibration or retuning. The existing acceptance and hardware documents were checked and require none.

**Cost:** one flash plus the restore. No servo or throttle action. The aircraft stays off until step 6, which is optional.

**Before starting:** autobind off, option 2, propellers off. The operator reads all steps first, and nothing runs until they say go.

| # | Step | Operator | Pass |
|---|---|---|---|
| 0 | PC-only rehearsal of the whole script | none | runs clean |
| 1 | Flash; read identity | flash once | new `fw` id and hash; `arm=0` |
| 2 | Idle, 60 s | radio on | service ≤ 500 µs, lateness as R2 |
| 3 | Scripted control: refusals; APPLY+STOP in one packet (0 restarts); APPLY then STOP (2); second APPLY and STOP; lease and link expiry; partial line after APPLY with `\r\n` | none | exact restart counts from the epoch field |
| 4 | Scripted port close and reopen, 100 times, with replies unread | none | no reply from an earlier session |
| 5 | Radio and cable: option 2→0→2; receiver number change; bind; unplug while armed, replug | about 5 actions, prompted one at a time | revoked each time; radio preset runs; HELLO required |
| 6 | Load: STATUS every 100 ms during bind, 60 s | one bind | service ≤ 500 µs; remaining margin ≥ 500 µs; R2 lateness limits |
| 7 | Restore the normal firmware | flash back | |

Stop at the first failure and keep the log. Steps 1–4 need no operator action after the flash, so a failure there costs one flash.

**What one module cannot show:** that nothing is transmitted on *other* channels at the same moment. That needs an independent receiver. It is a separate optional measurement, not an acceptance condition here.
