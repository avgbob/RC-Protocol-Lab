# Diagnostic instrumentation audit

The preserved `buildsrc/confirm-listen/Multiprotocol/SGF22_nrf24l01.ino`
source was recovered from the existing worktree. It calls `p51_flush()`
immediately after `A1_SEND`, within `F35_CONFIRM_WAIT_TX`, and after the
confirmation receive check. That flush invokes `usb_cdcacm_tx` inside the RF
callback. Its `A1_SEND` timestamp is taken after `F35_send_bind`, before the
flush. Its timeout timestamp is taken when the accumulated callback delay
`F35_elapsed` reaches 600 us. The 456-461 us event timestamp gap is therefore
not a measured CE-to-timeout interval. USB service, callback execution, and
the timer's scheduled callback edges can make the two clocks differ. A roughly
140 us discrepancy is consistent with this placement, but cannot be assigned
to USB without a hardware timing trace.

`XN297_SetTxRxMode(TX_EN)` clears STATUS bits, lowers CE, flushes TX FIFO,
sets PWR_UP, and raises CE. `XN297_SendPayload` clears STATUS and flushes TX
FIFO again before loading the packet. `XN297_IsPacketSent()` tests TX_DS.
`XN297_SetTxRxMode(RX_EN)` clears STATUS, flushes RX FIFO and sets PRIM_RX;
`TXRX_OFF` also clears STATUS. Thus a later STATUS read cannot reconstruct
the original TX_DS edge. The old log does not prove RF delivery or identify
whether any specific timeout was caused by timing, radio state, FIFO state,
or flag handling. The 13 A1 TX timeouts invalidate the old negative bind
result. The single length-255 reply is an invalid decode, not a 50/51 echo.

The new callback stores fixed-size binary events and never formats or sends
USB inside RF callbacks. It records A0/A1 request, TX completion, TX timeout,
A1 receive or receive timeout, and all six raw reply bytes. It validates the
50/51 identity echo. The main loop services at most one 64-byte USB chunk
only after measuring more than 5 ms to the next scheduled callback. Each
event includes the `micros()` tick at record entry. `LOG_METRICS` reports the
largest observed event-write duration in microseconds; `LOG_OVERFLOW` and
sequence gaps report dropped records. Option 1 suppresses recording at the
event writer without changing RF state transitions or callback delay
expressions. Static regression tests check these properties. They do not
measure RF timing or demonstrate hardware equivalence.

The contributor recorder keeps the port open and reads continuously while
operator instructions are shown. `events.jsonl` holds separate
`host_arrival_utc` and `firmware_tick_us` fields. USB errors, incomplete
lines, sequence gaps, checksums, buffer overflow and echo mismatch mark a
capture partial. The controlled hardware A/B procedure is in the kit README.

The causal-isolation report's conditional 14-to-28 A1 extension would not
test independent operational entry, and its statement that a failed bind
leaves stored identity unchanged is unsupported. RX01 and RX02 therefore
require separate bind attempts. The targeted confirmation audit correctly
rejects CONFIRM_LISTEN as a negative test; its earlier claim that diagnostic
source was unavailable is superseded by the recovered source above. The
A1 RF equivalence work is accepted as packet-construction evidence and was
not repeated. No hardware validation has been performed.
