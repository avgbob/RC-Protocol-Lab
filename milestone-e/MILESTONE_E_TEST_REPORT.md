# Milestone E test report: final build `p51r2e3`

**The author's own verification (DEV), all in emulation. The image is accepted as software, in emulation. It has no hardware acceptance and was never flashed.** It covers the consolidated candidate `e5f88af4aadfefcccec3df6d5b22456467ec7043`; §6 says what ran on that commit and what is inherited.

| | |
|---|---|
| Image | `hopdiag-usb-audit/fw/images/milestone-e-e3/P51_R2_E3_SUBMITTED_HW_UNVALIDATED_AETR.bin`, 73,228 bytes |
| Image SHA-256 | `22e04745d1647f73c186cbda8ecd6a1efb98f66b64516ce9b9c463ad868cecd0` |
| ELF SHA-256 | `79ba372af542b6e259568263d057104124fd260e685e5befd8601b9f3e8cfdb3` |
| Built from | `e43b5d81638025602a57501a5a5345d1e4620427`, clean tree |
| §1 to §4 were run at | `1b6b0e3a94554ee07d456dd9a8e3b6bcd12c239a`; logs in `results/e3/`. The image is the same, byte for byte, in the candidate. What was run again there is in §6 |
| Base | USBCTL3 c4 r3, `90b2833a…`, accepted as software in emulation |

How to build it and which versions belong together: `BUILD_AND_VERSIONS.md`.

## 1. Presets and arbitrary configurations

- **Equivalence:** each of the ten presets, sent as a runtime candidate, gives the radio exactly the frames and periods that c4 r3 gives with the compiled preset. 20 of 20 runs (flight start and bind) are identical, and every readback equals an independent derivation. Details: `REFERENCE_CANDIDATE_EQUIVALENCE.md`.
- **Arbitrary candidates:** identities, address bytes, CRC, rows, orders and hop sets that no preset has are accepted, applied, transmitted and read back. No limit of the first bench session is compiled in.
- **Invalid ones** are refused by firmware and host for the same reasons.

## 2. USB control guarantees on this image

| Suite | Result |
|---|---|
| USBCTL3 matrix | 139 of 139 |
| RA-01 and RA-02 cases of c4 r3, unchanged, with the image's own USB driver executed | 14 of 14 |
| RA01g: DTR close and reopen at every instruction around a send | 0 of 6,426 positions fail |
| RA01c: bus reset at every such position | 0 of 6,429 positions fail |
| Connection latch | 8 of 8 |
| Host library | 29 of 29 |
| Restart rules in the source | 3 of 3 |

Interrupts are held back during the hand-over to the USB driver, so none was taken inside it. The sweeps prove that, not that a reset inside the driver would be harmless.

## 3. Adversarial cases of Milestone E

`tests/test_milestone_e.py`: 62 of 62; with the three cases for a damaged reply added at `12c3626`, 65 of 65, run again on the candidate. Among them:
- A session that ends while a candidate flies, in eleven ways: one restart, back to the EdgeTX preset, with that preset's digest and channels.
- A revocation in the A1 burst: no further A1. STOP is tested at seven positions for six bind behaviours, seven other revocations at one position for three behaviours.
- A computer bind starts at each of 72 timings, and a radio bind close to it always wins. A bind of a preset by the computer is refused.
- `ComputerBindStarts` and the A1 cases fail on the first development image, so they do detect these faults.

## 4. Cost and resources

The limit is 18,000 instructions for one service call (500 µs at 72 MHz with two cycles per instruction).

| Measurement | Instructions |
|---|---|
| Worst service call found, independent reviewer's tool | **15,455** |
| Reviewer's directed search | 14,221 |
| New commands, directed and 24 random mixes | 13,849 |
| Random traffic with the USB driver executed | 11,712 |
| Longest run with interrupts held back | 1,411, about 20 to 39 µs |

These are the largest values found, not proven bounds, and they leave out interrupts. Time on the real chip is not measured.

| Resource | This image | More than c4 r3 |
|---|---|---|
| Image | 73,228 bytes; 47,580 below the flash limit | 3,688 |
| RAM, static | 8,672 bytes | 120 |
| Stack in a service call | 848 bytes | 8 |
| RF callback | 3,536 instructions | 1 less |

## 5. Known behaviour, for reading results

- **The first flight frame after a bind is late,** once for each bind, as in c4 r3 and R2: 16,735 µs after the last A1 in the listen modes, so RX04 and RX06 leave the stock grid by 825 µs at that one step (measured by the independent USB reviewer).
- If only the bind *window* ends, a started A1 burst is completed, at most 0.64 s. A revocation cuts it.
- After a USB reopen, one old packet of at most 64 bytes can arrive first. The host must use the HELLO nonce; the library requires it.
- In the log, 255 in `A0_LISTEN` and `A0_POST_ACK` can mean "nothing received" or "damaged" (contract §6).
- **CRC in emulation:** the runs in `results/e3/` used a board model that left out the two CRC defaults of `protocol_init()`. The firmware sets both itself. Since `12c3626` the model sets them too, and a reply with a wrong CRC is shown to be refused. Those three tests (`DamagedReply`) cover the reader of the A1 reply only (`p51_read_confirm`), not `XN297_ReadEnhancedPayload`, which the model replaces. No suite changed its result with the corrected model (`results/p13/`).

- **Over-long status replies** (CF-17): the length fix is in the image. For a telemetry reply in flight it rests on the source file's hash, identical rebuilds and a host test over every claimed and requested length from 0 to 32. **That path is not exercised in the emulated image,** because the scripted aircraft never sends such a reply.

## 6. The combined regression on the candidate

**Fresh, on exactly `e5f88af4aadfefcccec3df6d5b22456467ec7043`: 70 suites, 70 passed,** on 2026-12-22 from 19:34:11 to 19:45:54 UTC, by the author. None was skipped and none was repeated after a failure.

| Fresh | Result |
|---|---|
| Milestone E tests on the final image | 65 of 65 |
| RA01f and RA01i on the final image, the two cases that use the host library | pass |
| Connection latch on c3x, c4, c4 r3 and the final image; DTR race; adversarial c3x cases | 8 of 8 each; 7; 14 |
| USB audit, protocol corpora, differential, restart rules, stored matrix, length test | pass |
| Workbench: backend, continuity, link, gate, answers, state, stage policy, pages in the browser | pass |
| The serial adapter, and the link's 29 cases over it | 30 of 30; 29 of 29 |
| Link and gate cases over the port with a stand-in for the serial port; what is new on a port | 31; 29 |
| Host, recorder, hosted, contract and harness tests | pass |
| The public package, unpacked; the evidence tool | 19 of 19; 11 of 11 |
| The bench script, emulated and on a stand-in port | the accepted result; 12 of 12 cases |

In emulation the bench script leaves three steps as "not assessed", because an emulator can't judge them. That is the accepted result there, and no pass of those steps.

**Inherited, NOT run on the candidate.** Their inputs are the same files, or the one change in the emulator was shown not to reach them.

| Inherited | Ran at | By |
|---|---|---|
| Connection and release cases on c4 r3, with both interrupt sweeps | `f5c11e0` | the author; the cases without the sweeps also an independent reviewer |
| The same cases on the final image, except RA01f and RA01i | `f5c11e0` | the author, and an independent reviewer |
| Matrix, 11 cases on all 11 stored images | `5983ac2` | the coordinator |
| Full matrix on the final image, 139 cases | `c9e341a` | an independent reviewer |
| Both sweeps on the final image, the cost figures of §4, the ten presets of §1 | `c9e341a` | independent reviewers |

The logs, their hashes and the reasons are in the project's private record.

## 7. What emulation cannot show

The radio chip, the main loop's schedule, USB timing and the aircraft are models. Not shown: what goes on air, whether an aircraft binds or answers, the service time on the chip, and behaviour on a real USB host. **Nothing here has run on Windows,** neither the Workbench nor the serial port nor the package.
