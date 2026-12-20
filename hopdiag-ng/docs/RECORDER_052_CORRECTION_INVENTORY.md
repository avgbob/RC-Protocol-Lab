# Recorder 0.5.2 correction inventory

## Source provenance

The distributed `SAYZON-Recorder-0.5.2-candidate.zip` (SHA-256
`7b8bb1d5ac1161af8f9b14c0157e43e8b86511d6860ded6de9a2a5f3485479be`)
was built from repository commit
`63c8ff0a5a84cc9e3244033c80766387421e1546` on
`research/hopdiag-ng-irx4-beta`. Its `app/hdng_app.py` is byte identical to
that revision and declares `0.5.2-candidate`. The ZIP has 860 byte-exact
source members, nine generated package members, and one package-specific
`tests/fixtures/c1_hw_20261219/SOURCE.md`. The five local copies of the
0.5.2 ZIP are byte identical.

This correction branch starts at that source revision. The known working
receiver firmware is outside the proposed change scope.

## Duet integration status

The visible `research/duet-p51-forensics-20261220` branch contains historical
P-51 analysis artifacts, not Stage 1 continuous-reader or Stage 2
capture-boundary source. No branch named for those stages is advertised by
`origin`; no local Stage 1/2 patch or package was found in Downloads. Their
source location has been requested from the user. Integration must use those
implementations when located, rather than recoding them independently.

## Baseline defects to reproduce

* `host/irx4/instrument.py` leaves a module capture running under
  `keep_running`, but `host/irx4/link.py` reads only while `events()` runs.
  Thus host collection pauses during user interaction, analysis and export.
* Capture membership is bounded by host wall time in `events()`, without an
  explicit module-clock start/end pair.
* The instrument reads `usbdrop` after acquisition but does not separately
  account for host loss, malformed records and timestamp discontinuities.
* A nonzero `usbdrop` appends a note; the final verdict still needs an
  integrity gate.

These are source-audit observations, not hardware measurements. The focused
regression will distinguish retrospective corpus replay from hardware proof.
