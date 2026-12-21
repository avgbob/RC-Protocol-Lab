# GUI and evidence integration

## Live experiment view (`hopdiag-ng/app/ui.html`: `alignView`, `alignTimelines`)

**Status badge.**
- Each status has its own wording: `valid`, `conditional (depends on unvalidated assumptions)`, `ambiguous`, `insufficient evidence`, `invalid`, `stale (no recent anchor)`.
- Only `valid` can be green.

**Always shown:**
- "Automatic retune authorised: yes/no". For `conditional` it adds "a conditional alignment never retunes the second receiver".
- "Hardware-validated: no".

**Separate rows** for:
- packet identity;
- transmission identity, with its basis;
- alias exclusion: status, feasible slot shifts, reason;
- clock offset: latest anchored segment ±, or "unavailable";
- drift, read from the `drift` object: a bounded interval or unavailable with a reason; never a point estimate;
- validity intervals: receiver-1 clock, no extrapolation; more than four are summarised;
- competing correspondences.

**Conditions.**
- For accepted results, the unvalidated inputs and their provenance are listed as "Conditional on…".
- For the other statuses they appear as "Declared inputs (unvalidated)".

**Receiver timelines** (SVG).
- Two rows, receiver 1 and receiver 2.
- For any status other than `valid`/`conditional`, they stay **separate** ("two independent clocks, not mapped") and each shows its own clock span.
- For accepted results, receiver 2 is drawn on receiver-1 time **only through the anchored validity intervals**.

**Monitor failure.** An `alert` box: "Alignment monitor failed: … Receiver 2 was not retuned."

**Completed runs.** Each run with alignment evidence has an expandable panel showing the post-hoc result, plus the host-time diagnostic, labelled "diagnostic only, not used".

Screenshots, rendered from real engine results with the app's CSS:
- `screenshots/alignment_conditional.png`;
- `screenshots/alignment_ambiguous.png`;
- `screenshots/alignment_stale.png`.

**Tests.**
- `test_alignment_gui.py`: 5 headless-Chrome tests, covering every status.
- `test_alignment_regressions.py::Q8_*`.
- The existing `app_gui`, `gui_browser`, `extracted_gui_package` and `ux_workflows` suites: see `REGRESSION_RESULTS.md`.

## Evidence (`alignment_evidence`, `hdng-alignment-evidence/2`, in the experiment journal)

| Field | Content |
|---|---|
| `result` | Full-capture post-hoc `hdng-alignment/2` result from both receivers' action segments (unwrapped device time, one epoch each; an epoch change gives `invalid`). It is also stored in **both** capture records' `alignment` field (receiver 1's record no longer gets `None`) |
| `live_monitor_result` | The last live result (rolling window; includes the window sizes, epoch resets and drops) |
| `monitor_error` | `null`, or the exception text |
| `bounds` | The declared `timestamp_error_us` and `drift_bound_ppm`, with `validated: false` and provenance |
| `host_time_diagnostic` | Coarse host-time offset, envelope scatter, host clock step, and the differential minimum delay required for alias exclusion. **Not used** |
| `captures` | Both capture IDs and their `lines_sha256` (as before) |

**Run validity.** `run.valid` still requires `retune == r2_on_ch21`. Since no result can be `valid` today, a step-D run is recorded with complete alignment evidence but `valid: false`. That is the honest state. The two captures are still preserved and usable for the alignment-free analyses in `INVESTIGATIONS.md` item 10.
