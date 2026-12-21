# Transport contract

Every transport in this milestone is read-only. `write()` raises. No transport sends a firmware verb or an RF command.

| Kind | Where it runs | What it does |
| --- | --- | --- |
| `sim` | Browser, bytes from `GET /api/sim-fixture` | Labeled fixture. Not a bench capture. |
| `replay` | Browser file input, or `ReplayTransport` | Original file bytes. |
| `web-serial` | Browser `navigator.serial` | `requestPort`, `open({baudRate})`, `readable.getReader()`. No `writable`. Permission refusal is an error and opens nothing. Not hardware-tested. |
| `native-serial` | `NativeSerialReader` | Reads an already-open binary file. Does not construct a serial port. The localhost app keeps `hopdiag-ng/host/irx4/link.py` for its own receive-only workflow. |

Clocks, kept distinct:

- `browser_monotonic_ms` from `performance.now()`
- `browser_unix_ms` from `Date.now()`
- firmware timestamps inside the capture
- the lab server's clock on the stored row

None of these is an RF timestamp. The capture engine's device-microsecond clock map is unchanged and is not replaced by browser time.

Partial reads stay in the raw buffer. A line without a newline is not shown as a finished record. The buffer pauses at 8 MiB (backpressure) until the operator resumes. Stop closes the reader and does not discard bytes. The buffer is saved in IndexedDB under `hopdiag-acquire` / `current` and can be recovered after reload.

The original SHA-256 is of those bytes. A declared hash that does not match is rejected and nothing is stored.
