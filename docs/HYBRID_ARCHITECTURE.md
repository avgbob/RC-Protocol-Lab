# Hybrid architecture — browser recorder, Python analysis

Audit date: 2026-12-21. Source of truth for existing tools: `avgbob/RC-Protocol-Lab` `main` (tree `26170a83c239373ddfbda8b7aaee9b26c58df6da`). The private repository currently publishes only `source-derived-rx-models/`; the validated host tools live in the public tree under `hopdiag/`.

This is not a language migration. The hopdiag firmware, the radio script, and `f35hd_analyze.py` stay the authorities for RF timing, cancellation, and statistical verdicts.

## What the hosted browser does

A visitor on desktop Chrome or Edge can allow a USB serial port, record the hopdiag USB log, and export the same `.lines` file the Python analyzer already reads. Firefox, Safari, and phones are not claimed. The page does not install Python, Node, a desktop executable, an extension, or a serial bridge.

The recorder is passive. It does not send bytes, does not heartbeat the calibration console, and does not flash firmware. Stopping the page stops the recorder only. The module keeps running until the radio program stops it.

Capture does not wait on the network. Raw lines are buffered locally. Host timestamps are labeled as receive times, not firmware event times. IndexedDB can be evicted, so export is the archive.

## Classification

| Existing piece | Class | Decision |
| --- | --- | --- |
| `f35hd_logger.py`, `f35cal_core.Console`, pyserial | Local capture | Web Serial replaces this for the hosted workflow. The script stays for desktop use. |
| XOR checksum and sequence gap in the logger | Capture integrity, specified in `LOG_FORMAT.md` | Implemented in the browser so a capture can be checked offline. Not a port of the analyzer. |
| `f35hd_analyze.py` (3.0 through 3.4.1 and the final host copy) | Reusable Python | Not rewritten. No hosted worker is attached, so the page will not upload a log or invent a verdict. |
| `f35cal_core.py` command console (`V`, `B`, measurement runs) | Python, writes to firmware | Not exposed in the browser. Command validation stays next to the firmware it matches. |
| `rx_models.py` | Background modeling | Not rewritten. |
| Hopdiag firmware, `f35hd.lua` | On-device, timing-critical | Unchanged. RF schedule and cancellation remain authoritative there. |
| `hopdiag_sim` C++ simulator | Native desktop | Not ported. The page includes a log-line fixture so the recorder can be exercised without hardware. It is marked simulated. |
| `SHA256SUMS` evidence files | Shared contract | Export writes `.lines`, `.raw` (`<UTC ISO> <line>`), and SHA-256 sums of those exact bytes. |
| MULTI 8E2 host frame and `MP` telemetry | Shared wire contract, separate from the USB log | Read-only decoder. The default profile is the ASCII hopdiag log. The page does not transmit frames. |

## What was not found

No existing web UI, WebSocket server, or local HTTP serial bridge is in the published tree. A browser frontend that required a local Python process would not meet the zero-install capture path. Analysis is the part that stays Python, and it runs after export, not under the serial read loop.

## Worker, later

If a hosted analyzer is added, it should be an explicit submit of an already-exported `.lines` file to `f35hd_analyze.py` in a container. The job result is a report. It must not be on the path that reads USB, and server arrival time must not be written back as a hardware timestamp. Supabase is not required for local capture. Do not add it until shared experiment records are actually stored.

Vercel (or any static host) is enough for the recorder. It must not proxy serial.

## Preserved checks

Browser tests cover the XOR line contract, sequence gaps including the 16-bit wrap, the EdgeTX 27-byte host frame, split `MP` status reassembly, and SHA-256 of the `.lines` bytes. They do not replace `f35hd_analyze.py` cross-checks. Those remain the Python tool’s tests and the `ANALYZER CROSS-CHECK` line.
