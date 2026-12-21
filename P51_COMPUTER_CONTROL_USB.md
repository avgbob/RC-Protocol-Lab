# P51 computer-control USB protocol — bench development draft

Source: `p51-v13/buildsrc/Multiprotocol/P51_control.h`, guarded by `P51_DIAG_USB && P51_CONTROL_USB`. This is an optional extension of the R2 image, not a replacement radio implementation. The original R2 image `e41004b8…` is retained.

Input line: `<seq> <VERB> [ARGS]*XX\n`, with sequence 1–65535 and `XX` the XOR of bytes before `*` in uppercase hexadecimal. As in HOPDIAG 3.x, repeating the last sequence returns its prior acknowledgment without executing the command again. Response: `Z,0,<seq>,OK|ERR,<detail>*XX\n`. P51 diagnostic `P,...` lines continue in the existing R2 format. A `Z` response may follow a completed `P` line; the two are never interleaved at byte level.

| Command | Effect |
|---|---|
| `PING` | Identifies `P51_CTRL_1`; refreshes the 2 s watchdog in control mode. |
| `STATUS` | Readback of ownership, EdgeTX RX/Option, effective RX/Option, RF run and authorization flags. |
| `ENTER` | Only on SGF22/F35. Takes ownership, stops RF and snapshots EdgeTX RX/Option. |
| `SET RX 0..9` | Changes the effective preset while RF is off. |
| `SET OPT 0..1` | Changes effective logging option while RF is off. |
| `AUTHORIZE` | Opens a one-run authorization window of 30 s. Host must first obtain operator approval. |
| `RUN 1..60` | Starts an authorized bind experiment for at most the specified seconds. Uses the existing `protocol_init` and `F35_init` path. |
| `STOP`, `RESET` | Stops RF and clears authorization. |
| `RELEASE` | Stops RF, restores EdgeTX settings and releases ownership to normal mode. |

The controlled bind path stops before the first operational control packet. A 2 s host heartbeat timeout, USB disconnection, or run-duration expiry stops RF. The existing R2 A0 timeout and scheduler behavior is retained. The host must read `STATUS` after each acknowledged change and compare effective settings.

**Current validation:** the source compiles with pinned xPack 8.3.1 and STM32F1 1.3.1; source with `P51_CONTROL_USB` disabled reproduces the preserved R2 image byte-for-byte. `test_p51_control.cpp` executes the actual parser and checks sequence replay, config, authorization, stop and watchdog against a mocked radio. No IRX4 hardware timing or RF validation has been performed. Do not flash this development artifact yet.

`p51-v13/computer_control_runner.py` implements the first automated aircraft-off A0 sequence. It is the sole COM reader during control mode, stores the original `P` lines as `usb.raw`, journals commands and `Z` acknowledgments separately, and verifies every changed setting by STATUS readback. The current test coverage uses a fake serial transport; the sequence has not run on the IRX4.

The runner sends STOP but intentionally leaves the module in RF-off computer-control mode. RELEASE is an explicit later action because it restores EdgeTX normal operation, which may resume RF. A module power cycle also clears computer-control ownership.

The 2 s watchdog is checked in the main-loop USB service, so its wall-clock bound depends on that service running. The current offline harness verifies the state transition logic; it does not measure IRX4 scheduler progress, USB service duration or physical RF shutoff. The packaged firmware hash is checked by the GUI, while `PING` verifies the interface version only; the physical module cannot currently attest its own flash hash.
