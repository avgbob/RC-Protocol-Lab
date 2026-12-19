# Capture record format (hdng-session/1)

The interface between capture back-ends (IRX4, the MPM-v2 bench, the simulator, replay, file import) and everything
that reads captures (blind analysis, hypotheses, reports, export). Anything that writes captures into a collection,
or reads them, follows this document. Owner of `host/hdcoll/store.py` and this format: the IRX4/back-end integration
work. Corpus parsing and replay fixtures are developed separately (Codex's worktree): they produce captures through
`Session.add_capture` and do not edit this format.

## Layout

```
<collections root>/<collection id>/
  collection.json                      name, description, declared controls
  sessions/<session id>/
    session.json                       mode, instrument, settings, status, instrument_identity
    captures/A001.json  A001.lines     one record and its verbatim lines per acquisition (read-only once written)
    captures/index.jsonl               one line per capture: id, utc, kind, outcome, phase, n_lines,
                                       lines_sha256, record_sha256, duplicate_of
    operator.jsonl                     every operator prompt and answer, with the declared control positions
    followup_plan.json                 (follow-up sessions only) the missing-evidence requests as planned: actions, adjustments, refusals with reasons
    progress.jsonl                     what the session did, step by step
    transcript.log                     every line sent to / received from the instrument, with UTC and monotonic time
    analysis/NNN/                      derived results; a re-analysis adds NNN+1 and never edits an older one
    imports/                           (import sessions) the original file, read-only, byte for byte
```

## Rules

1. A capture is written once (`open(..., "x")`), made read-only, and hashed into `index.jsonl`. It is never edited,
   replaced or moved to another session. `Collection.verify()` re-hashes every capture.
2. `.lines` holds the instrument's lines verbatim, in order, nothing added. A capture that answered nothing has an
   empty `.lines` and its `outcome` says why.
3. Every record says which instrument made it and what kind of evidence it is (fields below). A reader must not infer
   either from the session's position or from file names.
4. Labels supplied with imported files (file names, protocol names, notes) are kept apart as unverified metadata
   (`labels.json` of the import session) and never written into capture records.

## Capture record (`A###.json`)

| Field | Meaning |
|---|---|
| `id`, `session`, `utc` | capture id, session id, time written |
| `request` | what was asked: `kind` (`rxraw`, `rssiscan`, `rssitrace`, `import`), rate, channel, sync, length, threshold, seconds |
| `phase` | operator phase in force (`tx_off`, `tx_on`, `startup`, `link_*`, `rx_only`) |
| `outcome` | `completed`, `refused`, `no_response`, `host_refused`, `device_error`, `corpus_gap` (replay: the recording cannot answer this request) |
| `note` | instrument limits met or the reason for the outcome |
| `setup`, `replies` | the commands sent and each reply, verbatim |
| `chip`, `path`, `max_len`, `trace_ms`, `bursts`, `bursts_without_sync` | instrument specifics when present |
| `served_by` | which back-end answered (for replay: which recorded capture) |
| `instrument` | back-end id (`irx4`, `irx4-sim`, `mpmv2`, `stored`, ...) |
| `instrument_kind` | session mode: `irx4`, `sim`, `mpmv2`, `replay` (added 0.3.1) |
| `instrument_name` | readable instrument name (added 0.3.1) |
| `provenance` | `SIMULATED`, `RECORDED`, `LIVE-UNVALIDATED` or `LIVE-VALIDATED` (added 0.3.1; records written before it are interpreted from `session.json` `mode`) |
| `n_lines`, `lines_sha256` | size and hash of the `.lines` file |

## Line formats in `.lines`

```
@raw <device_us> <ch> <hex> rssi=<dBm>|lvl=<level>      raw capture after a sync (IRX4 / MPM-v2)
@rx  <device_us> <ch> <hex> crc=ok rssi=<dBm> ...       XN297 receive (MPM-v2)
@rssi <ch> <MHz> busy=<n>/1000 max=<dBm>                 energy survey
@burst <device_us> <duration_us> max=<dBm>               energy trace
@end <kind> ...                                          end of a capture
@pkt <t_us|+dt_us|-> <ch|-> <hex> line=<n> [rssi=<dBm>]  imported packet (payload level), with its line in the original file
```

## Provenance

| Value | Meaning |
|---|---|
| `SIMULATED` | simulator (`hdrx-pysim`) or the MPM-v2 bench emulator: no radio involved |
| `RECORDED` | replay of an earlier recording, or an imported file |
| `LIVE-UNVALIDATED` | captured live by the IRX4 or the MPM-v2 bench through a path not yet validated on hardware |
| `LIVE-VALIDATED` | reserved: used only after the hardware validation checklist has passed for that path |

`session.json` `instrument_identity` records the instrument as it identified itself. A simulated session names the
simulator and the firmware source it models, with `module_firmware: null`. A live IRX4 session records the module
firmware version it reported. An MPM-v2 session records the bench's `info` reply and the pinned upstream commit.
