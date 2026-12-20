"""HOPDIAG-NG milestone 1: capture integrity and generalized frame/channel/hop analysis (receive-only, host side).

Modules, in dependency order:

  reader     continuous serial reader: one thread owns the port and appends every line to an append-only raw store;
             it never analyses, never waits for the operator and does not know what the screen shows
  clock      32-bit device-time unwrapping and the device-to-host clock map (lower envelope of read latency)
  segments   capture boundaries in device time; every stored line belongs to exactly one segment
  verdict    three-part recording verdict (valid / on target / answers the question) with loss awareness
  frames     single frame classifier: bind / control / ack / telemetry / unknown (raw evidence kept for all)
  channels   channel validation with adjacent-channel and image rejection (control frames only)
  hopcycle   hop-cycle timing and traversal-order reconstruction with margins
  sticks     physical-control wording and stick-mode inference
  simmodule  virtual-time model of the module's output path (2 KB ring, USB, host buffer) for tests and replays

Nothing here transmits, builds or flashes firmware. No protocol identity, channel or payload meaning is built in:
everything protocol-specific comes from the stored data or from data the caller passes in."""
