# USA-C: the pre-2019 chunked wait, and why not to put it back

Provenance of the three wrapped intervals is unchanged and is still `USA-C_PROVENANCE.md`. This note is only the interaction of that old wait with serial input, telemetry and protocol changes, checked before any recommendation to restore it.

Upstream parent of `9b499ab7` (`d294616`, the tree `9b499ab7` diffs against) versus HEAD `bcf063c`. Both were read from `Multiprotocol/Multiprotocol.ino`. No scheduler line was edited.

## What the chunk loop actually did

From `eabfd8b` (2016-08-31) until `9b499ab7` (2019-10-31) a callback return above 1000 µs was not one compare. The loop subtracted 500 µs at a time, armed a 0.5 ms compare, called `Update_All()`, and blocked until the compare. A return of 53460 µs was 105 such steps plus a 960 µs remainder. The arithmetic is in `USA-C_PROVENANCE.md`. The part that note does not cover is that each step also serviced the radio:

```c
while (next_callback > 1000) {
    next_callback -= 500;
    OCR1A += 500 * 2;
    /* clear CC1IF after the add — same order as USA-A */
    if (Update_All()) {          /* protocol change */
        next_callback = 0;       /* comment: launch the new protocol ASAP */
        break;
    }
    while (compare flag still clear) /* block ~0.5 ms */
        ;
}
```

`Update_All` then, and still at HEAD, is the only place that:

- copies a completed serial frame (`IS_RX_FLAG_on` → `update_serial_data`) or a PPM frame into `Channel_data`
- calls `Update_Telem()` → `TelemetryUpdate()` for the protocols that send telemetry upstream
- applies the bind switch and, on `IS_CHANGE_PROTOCOL_FLAG_on`, calls `protocol_init()`

`protocol_init` sets `remote_callback = 0` and then installs the new protocol's callback before it returns. `Update_All` returns true only in that case. The chunk loop treated that as "drop the rest of this gap".

So the 53.46 ms FrSky V bind gap was not a blind delay. The module serviced serial, PPM and telemetry about every 0.5 ms, and a model change aborted the remainder.

## What HEAD does instead

`9b499ab7` deleted the chunk loop and arms one compare for `(uint16_t)(remote_callback() << 1)`. While that compare is pending and `diff > 1800` ticks (~900 µs), `loop()` calls `Update_All()` in a tight poll. A protocol change during the wait does **not** cancel the compare. `Update_All` returns with `remote_callback` already pointing at the new protocol, so the `if (remote_callback == 0) break` in the wait does not fire. The old compare runs out, and the new callback starts on the next turn.

Serial and telemetry are still serviced during any wait that has more than ~900 µs left. The three wrapped intervals are all longer than that (FrSky V bind 20.692 ms, Ansluta 32.767 ms, NanoRF 7.232 ms). Restoring the literals is not required to keep input or telemetry running for those three. They are not starved today.

There is a second, coarser path: if a serial or PPM frame is pending and this is the 11th time the protocol did not leave 900 µs of slack, `loop()` calls `Update_All()` once before waiting. That is the "Force update" path. It is how a callback that always returns a short period still drains the radio. The chunk loop did not need it, because a long return serviced `Update_All` on its own 0.5 ms cadence and a short return fell through to the outer cycle.

## What restoring the chunk loop would change besides the three intervals

1. **Air time.** FrSky V bind goes back to ~53.46 ms (the Deviation interval, and MULTI's own interval before 1.3.0.43). NanoRF goes from 7.232 ms to 40 ms. Ansluta goes from 32.767 ms to 65.535 ms. NanoRF and Ansluta have never been on the air at the long interval in a MULTI release. That is the same compatibility point as `USA-C_PROVENANCE.md`, restated so it is not forgotten here.

2. **USA-A, once per chunk.** Each 0.5 ms step publishes the compare and then clears `CC1IF`. Under the edge reading that is a missed-compare window. A 53 ms gap is about 106 windows. The current code has one window per callback. Putting the chunk loop back without clearing the flag first multiplies USA-A by the number of chunks. That is a reason not to restore it as a drop-in, separate from the interval change.

3. **Protocol-change latency.** The old loop aborted the gap. HEAD waits for the compare it already armed. Restoring the abort changes every callback that returns more than 1 ms, not only the three wrapped ones. Several stock protocols sit in the 18–30 ms range (listed under USA-B). Their model-change delay would shrink from "rest of this period" to "next 0.5 ms boundary". That may be what 2016 wanted. It is not what 1.3.0.43 through HEAD have done.

4. **A blocking delay with no `Update_All` would be worse than either.** Serial frames arrive about every 7–22 ms. `update_serial_data` runs only from `Update_All`. A 40 ms or 53 ms spin that did not call it would drop or stall channel updates and would delay `TelemetryUpdate`. Both the chunk loop and the current poll avoid that. An opt-in long wait has to keep one of those two service patterns. It cannot be `delayMicroseconds`.

## Recommendation

Do not put the pre-2019 loop back as the scheduler. Do not widen `remote_callback() << 1` by itself.

Keep today's `uint16_t` conversion as the default. If a protocol is ever given its written interval on purpose, that has to be an explicit opt-in (the shape in `CORRECTIVE_CANDIDATES.md`), and the wait under the opt-in has to:

- call `Update_All` while time remains, either on the current `diff > 1800` poll or at a fixed cadence like the old 0.5 ms step
- decide, in the patch, whether a protocol change aborts the remainder (2016) or lets the armed compare finish (HEAD). Those are not the same
- clear the compare flag before adding the period, if the implementation re-arms in a loop. Otherwise each chunk reopens USA-A

None of that is a firmware change in this branch. The three literals stay wrapped until someone who owns the receivers says otherwise.
