# Adversarial cases (Phase 4)

## Method

The harness was written for this review and executes the **compiled** images in Unicorn:

- `tools/adv_emu.py`: driver and USB model.
- `tools/adv_cases.py`: the cases.
- Results: `logs/adv_cases.txt`, `logs/results_adv.json`.

It extends the IV branch's Unicorn driver with the following.

**A libmaple-faithful USB boundary:**
- the ring is counted whether or not a host is attached;
- `Serial` = connected && DTR;
- `usbReset` empties the ring, runs no hook and keeps DTR.

**SET_CONTROL_LINE_STATE:**
- DTR is stored, then the image's **own compiled** `p51ctl_iface_hook` is executed (c3x).

**Interrupt injection:**
- the compiled hook runs as an ISR at an exact instruction inside `p51_service()`;
- registers are saved and restored;
- `cpsid`/`cpsie` masking is honoured.

**Idle-pass model, as in `loop()`:**
- `Update_All()` consumes a pending restart flag (modelled by the compiled `SGF22_init()` plus a clear of the flag);
- then two `p51_service()` calls.

**Not modelled:**
- the 192-byte NAK threshold (inputs stay below it);
- packet timing;
- real interrupt latency.

## Results: 14 PASS, 5 FAIL

| Case | Property checked | c2 | c3x |
|---|---|---|---|
| A1 APPLY+STOP in one write | STOP cancels the APPLY with 0 restarts (`CONTROL_PROTOCOL.md` §3) | PASS at session 1 (APPLY reply 64 B); **FAIL at session 10** (66 B): 2 restarts | **FAIL** at session 1 (65 B) and 10 (67 B): 2 restarts |
| A2 bus reset after the DTR-rise latch, before the stale discard | the next host's first bytes are read | n/a | **FAIL**: 42 stale bytes latched, ring reset; the new host's `1 HELLO`, `2 PING` (23 B) are silently discarded, 19 more bytes still owed, no reply |
| A3 unplug and replug while the port is open (no DTR edge reaches the device) | the new connection is recognised (c3x: NEED_HELLO); no replay of the old reply | PASS (W_USB revoke while unplugged; no replay) | **FAIL**: `gen` stays 1; `ARM` accepted without HELLO |
| A4 two reconnects between polls; stale complete APPLY plus a partial line | stale APPLY never executes; HELLO works | — | PASS (0 restarts, `REVOKED_USB`, `SESSION`) |
| A5 32-bit counter wrap (`taken` = 0xFFFFFFF0) | exact discard across the wrap | — | PASS |
| A6a DTR fall as an ISR inside the read of an APPLY line (after 0, 5 and 15 bytes) | the APPLY never restarts the radio | — | PASS ×3 |
| A6b DTR fall as an ISR inside the stale discard (after 0, 10 and 40 bytes), then a third connection | no stale line executes; the third connection is served exactly | — | PASS ×3 |
| A7 200-character line, then a valid line | `LINE_TOO_LONG`, then `PING` | PASS | PASS |
| A8 duplicates | APPLY replay `;rep=1` with `exp=RX04`; `SEQ_REUSED`; STATUS re-executed; 1 restart | PASS | PASS |

**Not exercised by these cases**, because the inputs stayed below the NAK threshold:
- RX-ring index wraparound;
- ring overflow.

The ring's own wrap is libmaple code that the stubs replace. See UNVERIFIED_ASSUMPTIONS U-3.

## Why A1 fails: trace

From the c3x image, session 1, one service call per row (`logs/adv_cases.txt` and the trace in the review session):

```
call 0: APPLY read and executed, flag raised, reply 65 B formatted, 64 B sent        flag=1
call 1: 1 B of the reply sent; poll() reads nothing while out_len != 0                flag=1
-- next pass: Update_All consumes the flag: restart into RX04
call 2: STOP read: revoke, restart_req again (restore EdgeTX preset)                  -> second restart
```

On c2 at session 1 the APPLY reply is exactly 64 bytes, so call 1 reads STOP and withdraws the flag. A `fw=` string one character longer (c3x) or a two-digit `s=` or `e=` value (c2) changes the outcome.

## Reproduce

```
python3 openhands-research/usbctl-review/tools/adv_cases.py --c2 /tmp/q_c2.elf --c3x /tmp/q_c3x.elf --json /tmp/adv.json
python3 takeover/verification/repro_usbctl1.py --elf /tmp/q_c3x.elf --nm $NM   # the author's harness: IV-F001 fails on c3x
```
