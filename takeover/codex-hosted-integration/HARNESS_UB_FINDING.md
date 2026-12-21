# Host-harness disagreement (Codex `9348540` vs takeover): undefined behaviour in the reference firmware's XN297 reader

**Finding (takeover session, 2026-12-21 15:20).** The test `test_unusual_but_valid_reply_is_an_observation_not_corruption` gives opposite results in different environments, and **neither** expectation is a property of the firmware:
- Codex's environment: every OP_REPLY logged as 255. Codex rewrote the assertion to that.
- This environment: every OP_REPLY logged as length 2. The original assertion passes here, and Codex's fails (`crc_fail_replies` = 0).

**Cause.** `XN297_ReadEnhancedPayload(msg, len)`, in `p51-v13/buildsrc/Multiprotocol/XN297_EMU.ino` (upstream MULTI code, unchanged in the reference firmware):
- reads only `len + 2` bytes into an **uninitialised** 32-byte stack `buffer`;
- then takes the payload length `pcf_size` from the frame itself;
- with `F35_process_status()` asking for 1 byte and the aircraft sending 2, it unscrambles and CRC-checks `buffer[3..5]`. These bytes were never received; they are whatever the stack held.

**Evidence.** `ub_probe.py`: the same source and the same 2,000,000-tick scenario, changing only the optimisation level.

| Build | OP_REPLY values (504 replies) |
|---|---|
| `g++ 13.3 -O0` | 2 × 504 |
| `g++ 13.3 -O1` (the harness's flags) | 2 × 504 |
| `g++ 13.3 -O2` | 255 × 504 |

**Consequences.**
- **Test.** The test now asserts only what is deterministic:
  - no data loss;
  - more than 300 OP_REPLY events;
  - each one is either the unusual length 2 or the CRC failure 255;
  - the summary's two counters add up to the event count.

  The parser's own unusual-length classification is still checked separately, as Codex added.
- **Firmware (on the aircraft, not the harness).** On the module the same read path can accept or reject a longer-than-requested status reply depending on stack contents. This bears only on F35 telemetry decoding of unusual replies (`F35_telem_decode`), not on RF timing. The reference firmware is **not** modified here. A fix would be an upstream or experiment-level change, reviewed separately.
- No firmware, image or reference hash changed.
