# Transport contract

Transports are read-only. `ReadOnlyTransport.write` raises. The hosted service does not construct `serial.Serial`. The page has no `getWriter` and no `port.writable`.

| Transport | What it is | Tested here |
| --- | --- | --- |
| sim | Labeled one-trial fixture served by the hosted API | Yes, browser and API |
| replay | Operator-selected file, original bytes | Yes, API |
| web-serial | Browser read loop | Simulated `navigator.serial` only |
| native-serial | Read of a file the caller already opened | Yes, as a byte reader. No port was opened |

Clocks stay separate: `browser_monotonic_ms`, `browser_unix_ms`, firmware timestamps inside the log, and the server's row time. None of those is an RF timestamp. The API sets that flag on every submission.

The browser buffer stops at 8 MiB unless a test sets `window.__ACQ_MAX`, and at 30 minutes unless `window.__ACQ_MAX_MS` is set. A partial line with no newline is not shown as a record. Stop closes the reader. IndexedDB key `hopdiag-acquire` / `current` can restore the buffer after refresh or a closed page. That recovery was tested in Chromium.

## USB side effects

Read-only application code is not the same as a side-effect-free open. Primary Claude's `takeover/verification/DTR_RECONNECT_GUARANTEES.md` (present from takeover `f9bfabc`, not re-verified on hardware) says the Maple CDC stack can reset on a DTR fall at 1200 baud, and that a bus reset clears the RX ring. The page refuses baud 1200 before `navigator.serial.requestPort` and before `port.open`. The default remains 115200. The page never writes. Closing a port that was opened at another rate still drops DTR. This phase did not open a device, so it does not add a new guarantee.

No live serial write, firmware verb, or RF control is enabled.
