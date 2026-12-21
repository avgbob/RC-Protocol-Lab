# Operator guidance specification

Code: `hopdiag-ng/app/ux/instructions.js` (schema), `guidance.js` (card, focus mode, audio, cue log), `guide.html` (practice).

## Structured instruction schema `upl-instr/1`

The schema is built **in the browser** from sources that already exist. No backend schema was changed.

| Field | Meaning |
|---|---|
| `schema` | `"upl-instr/1"` |
| `source` | `{kind: engine\|experiment\|p51-step\|practice, phase/step/experiment}` |
| `text` | the original wording, always kept and always shown ("Exact instruction") |
| `kind` | `stick`, `rest`, `power`, `switch`, `trim`, `press`, `optional`, `sequence`, `text` (fallback) |
| `stage` | `prepare`, `move_now`, `act`, `retry`, `baseline`, `plan` |
| `control` | `{name, kind}` from the Collection's declared controls |
| `position` | engine position key (`left`, `half_right`, `full`, `p2`, `away` …) |
| `action` | transmitter action from `transmitter.js` (`stick`, `axis`, `from`, `to`, `line`, `title`) or `null` |
| `power` | `{tx, aircraft, binding}` parsed from the engine's `[State now: …]` |
| `timing` | see below |
| `steps` | numbered sub-steps (experiment definitions, P51 steps) with per-step timing and safety flags |
| `settings` | radio settings to make (EdgeTX RX number, Option) |
| `needs` | why a graphic is withheld and what to set |

Fallback: an unrecognised phase becomes `kind: "text"`, keeping the engine's own sentence. A power phase that the
engine reuses for a different instruction (e.g. `tx_off` with "move the transmitter … to about 30 cm") also keeps the
engine's sentence and gets no power headline (found by the workflow test).

## Timing semantics (no invented durations)

| `timing.type` | Where it comes from | What the UI shows |
|---|---|---|
| `until_next` | engine prompts (the step lasts until Done) | "no timer · hold until the next instruction". Focus mode shows the **elapsed** time since the instruction appeared, labelled "browser clock — no target duration". |
| `capture_window` | engine "NOW: … (the capture is already running)" prompts, with `seconds` and `running_s` from `/api/state` `running.current` | recording badge, "x s of y s capture", remaining time "reported by the application" |
| `operator_timed` | experiment-definition text such as "for 15 s after the aircraft responds" | "operator-timed 15 s" badge. Never automatic, because the start is a human observation. |
| `none` / `practice` | plans; practice mode | practice uses the assignment's illustrative 3 s / 2 s / 3 s, labelled "illustrative timing" |

## Focus mode

* Open it with the **Focus mode** button or `F` in a running session. `Esc` closes it. Keyboard focus stays inside
  the dialog.
* Phase strip: Setup · Prepare · Move now · Hold · Return to baseline · Complete (plus Paused). The phase is derived
  from the instruction. Focus mode never advances an experiment by itself.
* Headline at `clamp(2.2rem, 5.2vw, 4.6rem)`, followed by a one-line physical description and the animated
  transmitter. Done, Skip and Pause are at least 64 px tall. STOP is on the far right, red, and labelled with a ■ glyph
  as well as text.
* Live status: recording state and capture health (USB disconnects) **as reported by the application**.
* A SIMULATED or PRACTICE banner is shown across the top whenever that applies.
* Re-arm guard: a press within 600 ms of an instruction change is ignored and logged (`press_ignored_rearm`). This
  stops one double-press from answering two prompts. STOP is never guarded.

## Audio (optional, off by default)

Cues: prepare, countdown, now, hold complete, return, complete, error, abort. Error and abort use a square wave and a
different rhythm. There are mute (checkbox), volume, preview buttons and optional spoken words (browser
`speechSynthesis`). Audio never replaces on-screen text.

## UI cue log and clock honesty

`UPL.guide.LOG` records `instruction_shown`, cue requests, operator presses, re-arm ignores, settings saves and
focus open/close. Each record has `t_ui_ms` (`performance.now()`, monotonic, this page only) and a wall-clock
string. Audio records include `AudioContext.baseLatency`/`outputLatency` when the browser reports them.
`CLOCK_NOTE` states that these times are when the UI *requested* a display or sound. They are not display, speaker
or operator time, and they are not synchronised with capture, module or firmware clocks. The log can be downloaded
as JSON. Keeping it with the session evidence is BR-6.

## Practice mode (`/guide`)

The page is served without the API token and contains no `fetch`. The workflow test asserts that it makes no request
other than `/guide` and `/ux/*`. It offers stick, throttle and Q X7 switch sequences with repetitions, pause, skip,
abort, audio preview, inline stepping and the component reference. Every view carries the PRACTICE banner.

## Requested versus measured

Every transmitter graphic carries "REQUESTED POSITION — not measured" in the drawing and in its accessible title.
No text claims a movement was detected. Tests check both.
