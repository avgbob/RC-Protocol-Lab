# P-51 with its own IDs: untested bench file

> **Take the propeller off, and don't fly with it.** This firmware has not run on a real module yet.
> **The motor can start by itself:** if the radio is switched off and on while the plane is connected and the throttle is up, the motor runs again at once. Pull the throttle all the way down before you switch the radio on.

**[Download the zip](https://github.com/avgbob/RC-Protocol-Lab/raw/claude/project-thread-iaf81f/diagnostic-firmware/4-milestone-e/p51-own-id-test/P51-own-ID-test.zip)** and follow the [test sheet](TEST-SHEET.txt), which is also in the zip. The test takes about 5 to 10 minutes, plus flashing.

**Only the firmware file:** [`P51_OWN_ID_13480_AETR.bin`](https://github.com/avgbob/RC-Protocol-Lab/raw/claude/project-thread-iaf81f/diagnostic-firmware/4-milestone-e/p51-own-id-test/P51_OWN_ID_13480_AETR.bin), 117,616 bytes, the same file as in the zip. Read the [test sheet](TEST-SHEET.txt) before you flash it. Its complete source is in the zip, in the folder `source/`. SHA-256:

```
844841873643b0ac0bfec820814c60cc2c73da1662ee8582e25b58e7e564f165
```

The earlier file, [`P51_CANDIDATE_FULL.bin`](../p51-candidate-prop-off-test), sends the same IDs on every module. This one makes them from the module's own ID and the receiver number. The test answers one question: does the plane accept the new IDs?

| In the zip | What it is |
| --- | --- |
| `P51_OWN_ID_13480_AETR.bin` | The firmware to test, version 1.3.4.80, for the iRangeX IRX4 Plus, channel order AETR |
| `TEST-SHEET.txt` | What to do and what to write down |
| `way-back/P51_CANDIDATE_FULL.bin` | The earlier file, to go back to |
| `source/` | The complete source and how it was built |

Checked in an emulator only: with the same ID it sends a P-51 the same packets as the earlier file. Checksums are in [SHA256SUMS.txt](SHA256SUMS.txt).

## License

A changed version of the [DIY Multiprotocol TX Module](https://github.com/pascallanger/DIY-Multiprotocol-TX-Module) firmware, copyright Pascal Langer and contributors. GNU General Public License, version 3 or later ([`LICENSE`](../../../LICENSE), [`NOTICE.md`](../../../NOTICE.md)). No warranty.
