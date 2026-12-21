# Guided experiment execution checkpoint

The generic planner consumes a corrected `hdng-experiment-definition/1` study. The live path will use `ReaderLink` and `GuidedStep` from `host/capture_ng`, with the existing `irx4.link.check_command` allowlist unchanged. An experiment session owns the serial port until finalization; the reader stays active across prompts and browser refreshes. Every run becomes an immutable `Session.add_capture` record containing original `@raw` lines, channel, power-on order, capture quality, and the first **observed** frame. State and decisions are persisted with the Collection.

The P51 study's A step initially needs one valid run in each order. It repeats only on conflicting summaries or poor coverage. B21 initially needs two valid runs in each order. Optional B52/B36/B68/D are never launched automatically. D needs a second verified receive-only instrument and independently measured clock alignment; one-receiver execution cannot satisfy it. No run infers an uncaptured transmission or absence on a blind channel.

The computer-control firmware remains separate while Claude audits historical USB code. The current binary and R2 reference remain unchanged.
