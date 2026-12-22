# Run continuity (workbench backend, emulated mode)

Correction for coordination finding PG-1. The backend enforces these rules itself, whatever the client does.

1. **Start.** `experiment/start` reads `CFG` at that moment. It refuses with `409 NOT_EFFECTIVE` unless the source, digest and bind context equal the transaction's `expected` values, at the epoch of its verified readback (no restart since).
2. **End.** `experiment/stop` first processes the firmware's pending notices. A revocation the backend had not polled yet seals the run with its own reason. Then it reads `CFG` again. The run is complete only if source, digest, bind context and epoch all equal the start, and computer control never ended. Going from A to B and back to A, or through a restore and back, returns to the same digest at a new epoch, so it is not complete.
3. **What ends continuity.** STOP CONTROL, baseline restore, lease expiry, USB loss, a new session, any radio-side revocation, and a replacing APPLY. An effective transaction is then marked `revoked` (new reasons `STOPPED` and `RESTORED_BASELINE`), and an open run is sealed as interrupted with the reason.
4. **Records are kept.** Every record is sealed and labelled (`aborted`, `evidence_complete: false`, `stop_reason`). A run left open by a stopped backend stays on disk. `GET runs` lists it with `sealed: false`, `evidence_complete: false`, and `open: true` only while it is this backend's open run.

## Interface changes

All changes are additive; no existing field or code changes meaning.

| Where | Change |
|---|---|
| `transaction.revoked.reason` | also `STOPPED` and `RESTORED_BASELINE`; a transaction marked `revoked` is never effective again (the GUI already treats it so) |
| run record | `continuity {start_cfg, end_cfg, unbroken, why, rule}`; `stop_reason` may be `interrupted: …` or `incomplete: …` |
| `GET runs` items | `open`, `sealed`; open (unsealed) runs are listed |
| `experiment/start` | `409 NOT_EFFECTIVE` also when `CFG` now differs from the verified readback; `409 RUN_OPEN` while another run is open |

Tests: `milestone-e/tests/test_run_continuity.py` (13). The independent reviewer's transition checks pass 37 of 37 at this commit. Their logs are in the coordination repository.
