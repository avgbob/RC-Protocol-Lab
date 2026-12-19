# sniffer_web integration review: two contributor pathways, one validator

Status: **review of source code and emulator/simulated equivalence tests only.** No firmware was flashed, no serial
port was opened, nothing was transmitted, and no hardware validation is claimed. No GUI or firmware code was written.

| Item | Exact source |
|---|---|
| Evaluated HOPDIAG-NG commit | `research/hopdiag-ng-irx4-beta` @ `97f4a55d4c774f1a165d204d3b413c0d3294c7be` (remote HEAD checked before starting) |
| Front end reviewed | `https://github.com/raphaelcoeffic/mpmv2` `tools/sniffer_web/index.html` @ `374a1d4efae60e333aa310cce7857b6d252c5fe8` (upstream `main`, 18 Dec 2026, "sniffer page 22", blob `8d4843a8`, 1884 lines, page version 22). An earlier local copy at `cb6da60` (page 21) was superseded; line numbers below are for `374a1d4`. |
| HOPDIAG-NG files read | `docs/upstream/FIRMWARE_PATHWAYS_INVENTORY.md`, `docs/contributors/CAPTURE_VALIDATION.md`, `host/hdcoll/capture_check.py`, `host/imports/formats.py`, `host/irx4/identify.py`, `host/irx4/ports.py`, `firmware/irx4_rx/irx4_rx.ino` (output ring), `host/hdcoll/contrib_steps.json`, `results/capture_check_vectors_20261219.json.gz` |
| USB core read | STM32duino (Maple) core of the multi4in1 STM32F1 board package 1.3.1, `cores/maple/usb_serial.cpp` L107-132 (write), L214-216 (`operator bool`), L246-330 (reset state machine) |

Pathway A is an existing MULTI-Module debug build running XN297Dump (TRANSMIT-CAPABLE firmware, passive recording,
radio set by hand). Pathway B is the dedicated receive-only firmware `irx4_rx` 0.2.1-candidate (`hdng-rx`, non-blocking
2 KB USB ring, `usbdrop=` reported by `info`, host-controlled acquisitions). Pathway B is still a research path until
its hardware gates pass (inventory §2).

## 0. Findings in one table

| # | Severity | Pathway | Finding (code-grounded) | Consequence for a first session |
|---|---|---|---|---|
| F1 | **Blocker** | B | sniffer_web's `openBench()` sets `dataTerminalReady: false` right after opening (L1151). In the Maple core, `USBSerial::operator bool` is `usb_is_connected && usb_is_configured && usb_cdcacm_get_dtr()` (usb_serial.cpp L214-216). `irx4_rx`'s `hal_write` drops every line while `!Serial` (irx4_rx.ino L89) and `out_flush` discards the ring (L98, "no host: discard"). | With the page's existing open sequence the receive-only firmware prints **nothing**, not even its `info` reply. The page reports "the sniffer doesn't answer" and pulses RTS (L1162-1165), which does nothing useful on the IRX4. The only trace is a `usbdrop=` count that nobody can read. |
| F2 | **Blocker** | A | Same DTR handling: `USBSerial::write` returns at once when `!Serial` (L122-124), so a MULTI debug build prints nothing with DTR low. With DTR high, `write` busy-waits until the host takes the bytes (L127-129). | DTR low: the recording is empty and looks like "nothing received". DTR high with no reader: the MULTI main loop stalls inside the print. XN297Dump then misses packets, and its printed `Time:` intervals grow by whole packet periods. |
| F3 | **Blocker** | A | `benchLine()` only forwards lines that start with `@` (L1179-1186). XN297Dump prints `RX on channel: ...`, `RX: ...us C=...` and `C=.. S=.. A=.. P(n)=..`. | Every Pathway A packet line is silently dropped, so the zip export contains no packets even though the page counted nothing wrong. |
| F4 | **High** | A | On page load, a port granted earlier is opened automatically (`getPorts()` → `afterConnect()` → `openBench()`, L1869-1874). `openBench` writes `"\n"` (L1153), then `info` (L1157), then on failure pulses RTS (L1162-1165). | This breaks the Pathway A rule "open, send nothing" (inventory §2/§4.2) without any contributor action. It is harmless today only by coincidence: the Maple core resets into the bootloader on 1200 baud after a DTR falling edge, or when the first chunk received after such an edge **ends in "1EAF"** (usb_serial.cpp L276-279, L296-317). The page opens at 921600 baud, then lowers DTR (a falling edge if the OS raised it on open), then sends a 1-byte newline, which clears the armed state. Correctness should not rest on the first byte written. |
| F5 | **High** | A, B | The live counters are "`rec.packets` = lines starting with the packet prefix" (L1569-1570), "good = `crc=ok` or syndrome" (L1572-1583), and the status turns green whenever any line arrived in the last second (L1541, L1584-1586). "✓ saved" means `rec.packets > 0` (L1635-1638). None of them is per emitter or per step question. | The 033809 failure class (§6) shows up as a green, rising counter. Contributors see success and stop, then are asked to repeat later. |
| F6 | **High** | A, B | Two clocks are mixed in one file: packet lines carry the device clock (µs), while `@mark <ms>` uses `performance.now() - t0` (L1526, L1651), set by `setTimeout` (L1652) and driven by `setInterval` (L1595). `@time` is host wall clock (L1514). | Prompt times cannot be aligned with packets to better than the chunk latency plus timer throttling. Background tabs clamp timers to ≥1 s, and Chrome's intensive throttling can reach about 1 per minute after 5 minutes hidden. So "which bytes moved during prompt k" cannot be derived from `@mark`. |
| F7 | **High** | B | `capture_check.summarise()` (L61) takes `dt = dt_us` or `printed_us` and never uses `t_us`. `BenchLines` and `SnifferWebCapture` set `dt_us: None` and `t_us` = device clock (formats.py). | Every device-clock recording (Pathway B, mpm-v2 bench) has zero intervals. A good rest recording is judged "packet timing could not be measured, record again", and repeating it can never help (vectors EQ-10 and EQ-11). |
| F8 | **High** | A | `XN297DumpText` uses an unanchored `RX.search` (formats.py L66) after `str.splitlines()` (L61). | A dropped newline merges two records, and the second one is accepted while the first disappears (EQ-07). A stray form feed inside a line splits it into a 3-byte "frame" plus junk (EQ-08). A JS port using `split("\n")` and `\s` would accept the same line as one 8-byte frame. Python and JS disagree before any rule runs. |
| F9 | Medium | A, B | When a read error occurs, the Link opens a new reader, clears its text and sets `skipLine` (L906-919). The next line is discarded uncounted, even when the error fell exactly on a line boundary. `@serial <name>` is logged (L1553), but `@dropped` counts only the page's own `keep()` filter (L1554-1559, L1605). | Lost lines are under-counted by one per error. `@dropped` must not be read as transport loss. |
| F10 | Medium | B | `usbdrop=` counts **bytes**, not lines (irx4_rx.ino L81, L89). It is only visible in an `info` reply, and it also counts bytes dropped while no host was attached (`!Serial`). | Unless the page polls `info` immediately before and after each take and records both replies, drops during a take cannot be told from drops while unplugged. |
| F11 | Medium | A, B | Stopping: one-channel systems send `stop`; others send a newline and wait for `@end` or 2 s (L1607-1616), then set `bench.onEvent = null` (L1618). Lines still in the device ring or OS buffer are discarded. At the next start, stale lines that arrive after the new `onEvent` is set enter the new take. | The tail of take *k* is lost, and its last lines can bleed into the head of take *k+1*. For passive Pathway A nothing marks the boundary, and a real dev recording begins with a stale fragment (`",70,71,...Protocol selected: 63"`). |
| F12 | Medium | A, B | Unplugging during a take sets `running = null` without saving (L1875-1880). "Record again" keeps only the latest take (L1622-1627). | The validator's session context (which takes were rejected, and why) cannot be rebuilt from the export. A failed take leaves no audit trail. |
| F13 | Medium | A, B | The port filter is only CP2102N and XDS110 (L233-234, L1206). The IRX4 and MULTI native USB enumerate as `1EAF:0004` for **both** MULTI debug (TRANSMIT-CAPABLE) and hdng-rx (ports.py L6, L14). | Adding `1EAF:0004` to the filter cannot tell the pathways apart. VID/PID must never set a capability. |
| F14 | Medium | A, B | `bench.pending` is a single slot: the first `@ok`/`@err` line resolves whatever command is waiting (L1179-1183, L1189-1198). | A stale `@ok` from an earlier run can "answer" `info`, which is a false "device ready" path. hdng-rx identity must come from a reply that is matched to its request. |
| F15 | Low | A, B | The export writes `@step <n> <title>` using the page's own numbering (L1840), not `contrib_steps.json` ids. `@note` and the header `# notes:` are free text (L1835, L1840). | The validator needs an explicit step id. Notes and titles are statements, never evidence. The vectors confirm the Python validator already ignores them (EQ-25). |

## 1. Serial timestamps

**What is a time in each pathway.**
- **A (XN297Dump AUTO "RX on channel")**: `Time:` is the MCU timer difference to the previously **received** packet, on any
  channel and from any emitter (formats.py docstring, upstream lines 489-494). It is an inter-arrival time of the tool, not
  a packet period. It includes scanning gaps and, with F2, time spent blocked in USB writes.
- **A (enhanced "RX: <n>us C=..")**: printed interval, trustworthy only between consecutive accepted records on the same
  channel (formats.py L144-152). It is unknown after `Bad CRC` or a channel change.
- **A (detection lines "C=.. S=.. A=.. P(n)=..")**: **no time at all**.
- **B (`@raw <t> <ch> <hex>`)**: absolute device clock in µs, masked to 32 bits (pysim L288-295, `t & 0xFFFFFFFF`), wrapping
  every 71.6 min. It resets on a firmware restart.
- **Host**: WebSerial delivers chunks whose arrival time (`performance.now()`) reflects USB polling, OS buffering
  (`bufferSize` 1 MiB, L863) and event-loop scheduling. It is not a packet time.

**Pitfalls and rules.**
1. Host arrival times are **never evidence** of packet timing. The page may log them for diagnostics only.
2. Device-clock intervals are `(t_i − t_{i−1}) mod 2^32`, accepted only in `(0, 60 s]` and only within one clock epoch. A
   restart line (`# hdng-rx ready`, `# mpm-v2 bench ready`, `@restart`) starts a new epoch. Hygiene as in 0c3a311 §1.2. The
   validator must actually use `t_us` (F7).
3. Printed intervals are attributed to an emitter only when the previous record belongs to the same emitter. An interval
   whose two ends belong to different transmitters means nothing.
4. A tool mode without time (detection lines) is **instrument-limited** for every timing question, never "record
   again" (EQ-09).
5. `@mark` must carry the **device clock** of the last packet line received before the prompt was shown, alongside the
   host ms (for example `@mark <host_ms> dev=<last_t_us> <text>`). Movement windows are then defined on the packet clock. On
   Pathway A, which has no absolute clock, they are defined by record index. Timed prompts must be shown only while the
   tab is visible: the page should pause the take and log `@hidden`/`@visible` on `visibilitychange`, because timer
   throttling moves prompts by seconds.

## 2. Recording boundaries

1. **Drain on start.** Pathway B is host-controlled: send `stop`, read until quiet for 100 ms, then poll `info`
   (record `usbdrop`), then start the acquisition and write a `@begin take=<n>` line. Only lines after the device has
   acknowledged the acquisition belong to the take. Pathway A cannot be commanded, so the page records continuously and
   marks boundaries (`@begin`/`@end` with the index of the first and last complete line). It discards the partial line in
   progress at `@begin` and records `head_boundary=clean` only when the Link had no partial text at that moment.
2. **Drain on stop.** Pathway B: `stop`, wait for its acknowledgement plus 100 ms of quiet, then poll `info` again. Pathway A:
   keep reading for 250 ms after the contributor presses Stop, but attribute those lines to the take only up to the press
   time plus the measured chunk latency. The current 2 s `@end` race (L1615) neither drains the device ring nor bounds bleed.
3. **Partial lines.** A line in progress at a boundary is a boundary artefact, not damage. It is excluded and flagged
   (`partial_head`, `partial_tail`), and never counted as malformed (spec S3.3-S3.4, EQ-05, EQ-06).
4. **Started too late / stopped too early.** These are step-semantic, not transport questions. A bind take must contain
   the identity change (inventory steps; capture_check bind branch). A control take must contain the return to centre.
   The page can help before the take starts: for bind, refuse Start until the contributor confirms the aircraft is **off**.
   For control, show the "back to the middle" prompt and keep recording 3 s after it.

## 3. Buffering and framing

1. **Chunks are arbitrary.** `ReadableStream` chunks split anywhere: inside CRLF, inside a UTF-8 sequence, inside a hex token.
   The Link's `TextDecoder` with `stream: true` plus `indexOf("\n")` is correct for this (L884-898; EQ-02, EQ-03 test it). Its
   `trim()` also strips form feeds and other Unicode spaces that Python's `splitlines()` treats as line ends.
   Both sides must use the canonical rule: only LF, CRLF and lone CR end a line, and a line containing another C0
   control is malformed (S3.2, S4.1; EQ-04, EQ-08).
2. **Merged lines** (a lost LF) must fail an **anchored** full-line grammar (EQ-07).
3. **Background tabs.** WebSerial reads continue in a hidden tab, but timers are throttled (§1.5). Under memory pressure
   the browser may also discard the tab: the page should warn before hiding and log visibility changes.
4. **Loss accounting.** Pathway B: lines lost ≥ ⌈Δusbdrop_bytes / longest record line⌉, plus one per `@serial` error
   (S5.4; EQ-13). Pathway A: USB-CDC is flow-controlled, so no bytes are lost on the wire. Loss appears instead as missed
   packets in the MCU (F2) and as `Time:` intervals near whole multiples of the period. The validator can detect this
   only statistically (period-lattice test, MATHEMATICAL_CONTINUATION I2.4).
5. **Duplicates.** A replayed buffer repeats identical lines. On a device clock, identical `(epoch, t, ch, bytes)` within 8
   lines is one packet (S6; EQ-12). Without a clock, duplicates cannot be told from resends and are kept.

## 4. Missing data and silent failures: what an empty take can mean

| Observation | Pathway A meaning | Pathway B meaning | Correct verdict / instruction |
|---|---|---|---|
| Port opens, zero bytes ever | DTR low (F2) or a MULTI release build (prints nothing) | DTR low (F1) or not hdng-rx | not a capture problem: the device check fails before any step |
| Only `Protocol selected: N`, N ≠ 63 | radio is on another protocol | n/a | **contradictory, "select XN297Dump AUTO"** (EQ-19). Today: "record again with the tool running", a repeat that cannot help |
| `XN297 dump` header, no packets | AUTO still searching, or nothing on air | n/a | rx_alone: valid. Other steps: too few packets (keep the transmitter close, record the full time) |
| hdng-rx `info` OK, no `@raw` | n/a | wrong chip, rate or channel set by host | the host's acquisition plan, not the contributor, must change |
| `usbdrop` rises during the take | n/a | host not reading fast enough | insufficient, "keep this page in front while recording" (EQ-13) |

TRANSMIT-CAPABLE boundary: on Pathway A the page must never write to the port. That includes the newline,
`info`, `stop` and signal changes, so the Pathway A adapter needs its own read-only Link mode. "Device ready" for
Pathway A means "dump lines are arriving now", not "the device answered".

## 5. Device capabilities and identity

1. **USB IDs only suggest which adapter to try.** `1EAF:0004` is both MULTI debug and hdng-rx (ports.py). The Sonoff ZBDongle-P and
   any CP210x device share `10C4:EA60`.
2. **Capability comes from what the device says.** It is RECEIVE-ONLY only after `info` returns `hdng-rx=1 tx=never guard=0`
   with a real `fw=` (identify.py), in a reply matched to the request (F14). hdng-rx must not print `bench=1` (inventory
   §4.2), or the page offers transmit tools. Pathway A is "MULTI debug, XN297Dump output seen": TRANSMIT-CAPABLE,
   listen-only.
3. **Capability descriptor per take.** Each take should carry a `@caps` line (pathway, firmware, fixed_channel,
   has_device_clock, has_printed_interval, chips/rates). The validator then applies instrument limits from declared
   capabilities instead of guessing them from the format name (today: `fixed = enhanced or mpmv2 single channel`).
4. **No false green light.** "Ready" requires (a) an identified capability, (b) a test read with at least one parseable line
   of the expected grammar (Pathway A) or an acknowledged acquisition (Pathway B), and (c) DTR asserted (F1/F2).

## 6. Misleading quality counters

A counter is useful only if it increases with the **answer to the step's question**.

| Counter today | Why it misleads | Replacement (per step, per emitter) |
|---|---|---|
| packets (L1570) | counts every emitter, duplicates and side frames | packets **of the session's transmitter** (S7.2) |
| "good" / CRC OK (L1572-1583) | a correct CRC proves a frame is intact, not that it is yours or that it answers the question | not shown |
| packets/s, green status (L1541) | Wi-Fi or a neighbour's toy turns it green | green only when the step's sufficiency statistic is met |
| unique channels (pooled) | 033809: other emitters supply the coverage (EQ-14) | own channels with ≥ 3 frames, after attribution (S7.3) |
| "✓ saved" (L1635) | any packet at all | the validator verdict and its one instruction |

The counter worth showing during a take is the **step's own progress statistic**:
- rest: own channels n/3 and intervals n/10;
- control: "a byte has held 2 values" plus the return to centre;
- bind: "identity changed".

The validator's realised information gain (MATHEMATICAL_CONTINUATION S1) can be shown as a progress bar. This is what
lets a contributor stop as soon as a step has its answer and avoid repeats later.

## 7. Prioritised recommendations (adopt sniffer_web without rewriting it)

1. **R1 (blocker): two device adapters with explicit signal policy.** hdng-rx adapter: open at 115200 with DTR **asserted**
   and never touched, no RTS pulses, matched `info`. XN297Dump adapter: read-only Link that never calls `write` or `signals`,
   DTR asserted, its own line handler that accepts non-`@` lines (F1-F4). Disable auto-connect for both (L1869-1874).
2. **R2 (blocker): run the canonical layer in the page** before any counting: reassembly, line classes, partial
   head/tail, epochs, dedup, loss (spec S2-S6). Save the bytes exactly as received, plus the canonical facts.
3. **R3 (high): per-take envelope in the export.** `@begin take=<n> step=<contrib id> head_boundary=<clean|unknown>`, `@caps ...`,
   `@ok info ... usbdrop=` before and after, `@end take=<n> tail=<clean|partial>`, `@check verdict= reason= instruction=
   sha256=<canonical>`. Keep **every** take, including rejected ones, so the session context can be rebuilt (F11, F12, F15).
4. **R4 (high): fix the Python validator gaps before porting.** Use `t_us` (F7), anchor the grammars, LF/CR-only splitting
   (F8), choose the main emitter as the session identity (EQ-15), detect shortened repeats (EQ-21), add the
   deterministic-cycle masquerade rule (EQ-16), wrong-mode detection (EQ-19) and same-length attribution (EQ-14).
   Otherwise the JS port inherits them.
5. **R5 (high): replace live counters** with per-step own-emitter progress (§6).
6. **R6 (medium): device-clock `@mark`** and visibility logging (§1.5).
7. **R7 (medium): equivalence gate.** The JS validator ships only when it reproduces `equivalence_vectors/vectors.json`
   exactly (26 vectors: verdict, reason, instruction and canonical facts), **in addition to** the development vectors. Those
   development vectors are real-recording cases tuned during development (CAPTURE_VALIDATION.md), and they contain no
   transport edge cases.
8. **R8 (medium): one instruction, checked counterfactually.** Before showing a repeat instruction, require that the
   repeat can change the failing statistic under the declared capabilities (MATHEMATICAL_CONTINUATION S2). Otherwise
   return instrument-limited with no repeat.

## 8. Python 97f4a55 against the shared behaviour (equivalence vectors, emulator/simulated)

`python3 equivalence_vectors/verify_python_equivalence.py --hopdiag-ng <hopdiag-ng> --label 97f4a55`. Full detail is in
`equivalence_vectors/results/python_97f4a55_equivalence.json`.

| Class | Count | Vectors |
|---|---|---|
| Agree (verdict and reason) | 14 / 26 | EQ-01-06 (chunking, CRLF, UTF-8 split, lone CR, partial tail/head), 17, 18, 20, 22-26 |
| False acceptance (spec rejects, Python accepts) | 5 | EQ-07 merged lines, EQ-08 form feed, EQ-14 same-length contamination (033809 class), EQ-15 foreign emitter outnumbers the session transmitter, EQ-16 phase-counter masquerade |
| Unnecessary repeat (spec accepts or instrument-limited, Python asks for a repeat) | 3 | EQ-09 no time field, EQ-10 device clock, EQ-11 device clock across the 2^32 wrap |
| Same verdict, different reason / instruction | 3 | EQ-12 duplicates, EQ-13 usbdrop, EQ-21 shortened repeat |
| Different verdict class | 1 | EQ-19 wrong device mode (Python: insufficient, "record again with the tool running") |

Informative cross-check: the spec oracle gives the same verdict as the development expectation on 23 of the 25
development vectors (`results/oracle_on_dev_vectors.json`). The two differences are degraded copies of an accepted
recording (bind with its start removed, rest cut mid-line), which the stricter repeat rule (S9.1) recognises as the
same recording. This is a property of the development method, which built "new" cases by cutting accepted files. It is
not a property of real contributor recordings, and those two development cases should be rebuilt from independent
recordings.
