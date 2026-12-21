# GUI and simulator milestone verification

Checkpoint branch: `codex/unified-protocol-lab-gui`. No firmware binary, RF packet implementation or production F35 source was changed in this milestone.

## Guided capture

The generic Collections experiment path uses the unchanged receive-only allowlist (`host/irx4/link.py`), verifies `hdng-rx=1 tx=never guard=0`, checks the nRF24 capability, and owns one serial port via `ReaderLink` and its continuous reader. `GuidedStep` marks instruction, Record and NOW independently of the reader; each cut becomes an immutable Collection capture with original `@raw` lines, channel, power-on order, first **observed** decoded frame, coverage, loss and clock uncertainty. `experiment_state.json` persists the run history. Browser refresh or closure does not close the reader. An interrupted app process is marked in session metadata; reconnect re-verifies the device before another run. A disconnect invalidates the interrupted capture. A partial serial tail is preserved in `raw_store.jsonl` and reported separately from evidence sufficiency.

A uses one valid run per order initially; B21 uses two per order. Sufficient A recommends B21. Extra B52/B36/B68 runs require operator opt-in. Optional D now accepts a distinct second receive-only port only after both instruments identify correctly. The second receiver stays on bind channel until ten matching, CRC-valid A0 packets are observed on both receivers; an observed ACK before that threshold prevents retuning. Each receiver gets its own immutable capture, and the matched-A0 affine fit records sample count, offset and residual. Its absolute synchronization accuracy remains unvalidated on hardware; the UI says so. A one-port session still refuses D. No first observed frame is labeled first transmitted.

## Computer-control simulation

The simulator models the current `P51_CTRL_1` host-visible commands and adds simulator-only `CAPS/BEGIN/PARAM/COMMIT/GET` for the proposed atomic 11-field contract. The actual host `ControlLink` and `run_aircraft_off` execute the logging-off baseline and logged A0 window against the simulated transport. Every run requires an explicit simulation authorization and stops after its bounded window. It emits clearly labeled **SIMULATED** evidence, verifies the serial tail, runs the independent R2 analyzer, computes a conservative next recommendation and exports a SHA-256-authenticated ZIP. No hardware or RF is used.

## Firmware boundary

`P51_control.h:15-22` powers the radio path off; `:51-126` contains executable command parsing, readback, authorization and RF start/stop state transitions; `:130-162` services bounded USB chunks and the host watchdog. `SGF22_nrf24l01.ino:166-168` includes it only under `P51_CONTROL_USB`; `:1059-1062` stops before a first operational packet. `Multiprotocol.ino:759-762` services controlled USB in the idle loop. The 11-field atomic API is **not** present in the firmware and must not be sent to it. Claude's historical USB audit remains a gate for further firmware integration.

## Offline verification and limits

Linux tests cover the reader, segmenter, guided planner/executor, dual-receiver retune with original stock A0 packet bytes, disconnect/reconnect, background duration finish, raw tail, P51 recorder cancellation/finalization, full diagnostic event pagination, current host runner against the USB simulator, invalid atomic config, ACK retry, watchdog, emergency cancel and ZIP hashes. The Windows review ZIP was extracted to a new temporary directory; all embedded hashes, the packaged self-test and Chromium GUI simulation passed. This is not Windows execution or physical IRX4 validation. USB timing, callback lateness, receiver behavior and RF safety remain unmeasured.
