# Capture check: behavioural specification, version 2.1.0 (`hdng-capture-check/2`)

> The browser recorder that uses the JavaScript implementation is legacy (frozen; `docs/ROADMAP.md`). The Python
> reference stays in use for per-acquisition checks in host-controlled sessions.

One specification, two implementations:
- `host/hdcoll/capture_check.py`: the Python reference, used by HOPDIAG-NG.
- `contrib/web/capture_check.js`: JavaScript, used inside the sniffer_web page.

Values (thresholds, reason codes, verdicts, the exact instruction texts) live in
`host/hdcoll/capture_check_spec.json`, which both implementations load. Behaviour is fixed by the golden vectors
`host/tests/vectors/capture_check_golden.json.gz`. Both implementations must reproduce, for every case and in order:
the verdict, the reason codes, `repeat`, the instruction text, the target identity and the moved bytes
(`host/tests/test_capture_check.py`, `contrib/web/test_capture_check_golden.js`).

**Changing behaviour:** change the JSON or this document, bump `version`, regenerate the vectors with
`tools/make_capture_check_golden.py` (it refuses unless every case still gives its hand-written expected verdict), and
make both implementations pass. Free-text details (`detail`) are not part of the contract.

**Scope:** XN297Dump output from a MULTI-Module debug build, either the AUTO lines (`RX on channel: c, Time: tus P: ..`)
or the fixed-channel enhanced lines (`RX: tus C=c Enhanced pid=.. S=Y A= .. P(n)= ..`). Inputs are ASCII device
output. Other formats are a Python-only extension, outside this specification.

## Conventions (Python semantics, reproduced in JavaScript)

- Lines are split as Python's `str.splitlines()`: no trailing empty line; `\r\n`, `\n`, `\r` and the other Unicode
  line breaks all split.
- Whitespace splitting is `str.split()`.
- The median is `statistics.median` (the mean of the two middle values for an even count).
- Counts keep first-appearance order; "top" is the largest count, and on a tie the first seen.
- Byte values are two lower-case hex digits; byte arithmetic is modulo 256 with a non-negative result.

## Stage 1: parse

**Detection.** If a line in the first 400 000 characters matches `^RX:\s*\d+us C=\d+ Enhanced pid=`, the input is
**enhanced**. Otherwise, if the first 400 000 characters contain `RX on channel:`, `XN297 dump, address length=`,
`Packet detected` or `C=\d+ S=[YN] A=`, it is **AUTO text**. Otherwise there is no capture.

**AUTO text.** For each non-empty stripped line, in this order:
1. `RX on channel:\s*(\d+),\s*Time:\s*(\d+)us\s*P:((?:\s+HH)+)\s*$` (searched) gives a record: channel, interval
   `Time` and data. A file whose first record precedes any segment line opens segment 0.
2. A line containing `RX on channel` that fails item 1 is **malformed**.
3. `XN297 dump, address length=` opens a segment without an address.
4. `(?:(250K|1M|2M)\s+)?C=(\d+)\s+S=([YN])\s+A=((?:\s*HH)+)\s+P\((\d+)\)=((?:\s*HH)+)` (searched) opens a segment
   with that address, and is also a record with no interval.

**Enhanced.** Each stripped line fully matching `RX:\s*(\d+)us\s+C=(\d+)\s+(.*)` is a printed line; any other line
breaks continuity.
- A body of `Bad CRC` breaks continuity and is not a record.
- A body is a packet if it fully matches `(?:Enhanced pid=(\d+)\s+)?S=([YN])\s+A=\s*((?:HH\s*)+)P\((\d+)\)=\s*((?:HH\s*)*)`
  with exactly `n` data bytes. Otherwise it is malformed and breaks continuity.
- A packet is continuous when it follows a packet on the same channel with the same address and S flag. Otherwise it
  opens a segment.
- Its interval is the printed time when continuous, otherwise none; its fallback interval is the printed time.
- The other lines, with the enhanced lines blanked, are then parsed as AUTO text, and their segments and records are
  appended. Records are ordered by line.

**Frames:** channel, data, the segment's address (or none), and the interval (or the fallback interval).
`record_lines` = records + malformed.

## Stage 2: identities

A frame's identity is `addr:<address>` when the tool printed one, else `len:<bytes>`. Identities of different kinds
are never compared. **Substantial** identities have at least `min_regime_frames` frames. The **dominant** identity is
the top substantial identity, if it has at least `dominance` (0.8) of the substantial frames.

## Stage 3: byte measures (on a given frame set)

The **modal** frames are the frames of the most common data length (length > 0). A byte position is **automatic** (it
changes without any control) if any of the following holds:
- it changes between more than `counter_change_share` of consecutive frames;
- its run-collapsed values number at least `counter_min_runs` runs and `counter_min_values` distinct values, and the
  most common step between runs makes up at least `counter_step_share` of the steps;
- on at least `channel_byte_min_channels` channels, each channel has its own distinct most common value covering at
  least `channel_byte_share` of that channel's frames.

A **moving** byte is a non-automatic position with at least two values, each held in at least `sustain` frames.
**Timing** needs at least `min_intervals` positive intervals; it is regular when at least `near_median_share` of them
lie within `near_median_tolerance` of their median.

## Stages 4 to 7: the check (`check(text, step, control, context)`)

`context` holds the session's earlier results. Only results with verdict valid or instrument-limited are used. The
first failing rule decides the outcome; its reason code supplies the verdict, `repeat` and the instruction. In an
instruction, `{control}` is the control's label from `control_labels` (the control's own name if it has no label; "the
control" if none is given) and `{other}` is the other control's label. A reason that has an
`instruction_xn297dump` text uses that text for XN297Dump inputs.

**Stage 4, integrity:**
- no capture → `not_capture`;
- malformed / max(1, record_lines) > `max_malformed_share` → `garbled`;
- fewer than `min_packets` frames (except `rx_alone`) → `too_few_packets`.

**Stage 5, same recording:** the text equals an accepted recording's text, or both have the same frame count and at
least `same_frames_share` of the frames match position by position → `same_recording`.

**Stage 6, the session's identities:** the targets of accepted results.
- tx_alone targets are the **search identities**.
- bind, rest, control and switches targets are the **link identities**.
- **Known link identities** are the link identities of a kind present among this recording's substantial identities.

**Stage 7, by step:**

- **rx_alone:** at least `min_packets` frames with a link identity → `rx_alone_tx_on`. Otherwise valid; a recording
  with no packets is valid.
- **tx_alone:**
  - a substantial identity is a link identity, and the dominant identity is none or a link identity →
    `tx_alone_link_present`;
  - otherwise no dominant identity → `attribution_uncertain`;
  - otherwise valid, with the dominant identity as target.
- **bind:**
  - fewer than two substantial identities: the one present is a search identity → `bind_not_bound`; else a search
    identity of the same kind exists → `bind_started_late`; else → `bind_no_change`.
  - otherwise order the substantial identities by the median position of their frames (ties: first appearance).
    A = first, B = last. The overlap is the share of A's frames after B's first frame. Overlap > `bind_overlap_max` →
    `attribution_uncertain`. B is a search identity and A is not → `bind_reversed`. Otherwise valid, with B as target.
- **link_rest, control, switches.** Target:
  - with known link identities, the present one with the most frames (ties: first appearance); none present →
    `other_emitter`;
  - without known link identities, the dominant identity; none → `attribution_uncertain`.

  Then only the target's frames are used (**channel coverage from other identities never counts**). Fewer than
  `min_packets` of them → `too_few_packets`.
- **link_rest:**
  - more than `rest_moving_bytes_max` moving bytes → `rest_moved`;
  - fewer than `min_channels_hop` channels → `rest_single_channel_tool` (enhanced input) or `rest_few_channels`;
  - fewer than `min_intervals` intervals → `rest_few_intervals`;
  - irregular timing → `rest_irregular_scanning`;
  - otherwise valid.
- **control, switches:**
  - no moving byte → `control_not_moved` or `switches_not_changed`;
  - a control step whose moving bytes equal those of an accepted control step for another control →
    `control_same_as_other`;
  - otherwise valid, with the moving bytes as `moved_bytes`.

**Verdicts:** valid, insufficient, contradictory, instrument-limited, and **undetermined**. Undetermined is an
abstention: which device sent the packets cannot be established reliably. It requires no repeat and gives one hint.

## History

- 2.1.0: control labels in instructions ("the throttle", "the left/right stick"...), and a "not moved" instruction that
  fits a one-way throttle too. Instruction texts only; verdicts and reason codes are unchanged.
- 2.0.0: target-identity attribution and the undetermined verdict, reason codes, shared vectors.

## Permanent regressions in the vectors

- `F35/regression_033809` and `F35/regression_foreign_channels`: the target transmitter is on one channel and other
  identities are on several. The verdict must not be valid. A mutation test (channels counted over all frames) fails
  exactly these two cases.
- `ident-auto/regression_auto_foreign_channels`: the same in AUTO output.
- Identity cases: several emitters with a known session target, two emitters with no session yet (abstain), a foreign
  emitter that moves while the target doesn't, an interleaved bind (abstain), a reversed bind, the aircraft switched on
  during the transmitter-alone step, and a foreign device during "aircraft alone".
