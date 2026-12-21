# Adversarial tests

**Method.** `tools/rv_emu.py` executes the compiled image including its real USB driver, and can raise an interrupt at any instruction where interrupts are enabled. `tools/adversarial.py` holds the cases. None is taken from the author's 139.

**Negative control.** c3x r5 gives 2 restarts for APPLY and STOP in one transfer, so R-01 is a real defect in the old image and not a product of the author's harness.

| Group | What was tried | Result on c4 r2 |
|---|---|---|
| Transfer | APPLY+STOP in one transfer; split at every byte; two packets; newer partial line | Held, except **RA-02** |
| Interrupts | STOP packet, bus reset and DTR cycle injected throughout the APPLY call and the next one | Held: always exactly 0 or 2 restarts, radio preset restored |
| Stale replies | reopen; bus reset; reset during the copy | **RA-01** |
| Transactions | second APPLY and STOP at each stage; radio receiver, protocol, bind, autobind and option change at each stage | Held; the contract table is incomplete (RA-05) |
| Radio signal loss | loss while staged, released and applied | Held: revoked on the first call after return |
| Pressure | queue saturation; watchdog under backpressure; 4,000 random bytes; 25 bus resets | Held |
| Time | lease and link across the 32-bit millisecond wrap | Expiry held. STATUS shows `lease=0` until the wrap (cosmetic, once per 49.7 days) |
| Fuzz | random mixes of all of the above | Held |

**Is "input already waiting" sufficient?** Yes for one USB packet: the ring holds it whole when APPLY executes. No for a STOP in a later packet, even from the same host write. That is inherent, but the contract must say so (RA-05). The cancellation boundary is explicit and was enforced consistently, apart from RA-02.

**Author's matrix.** The 139 cases use a USB model without the driver's transmit ring in every case except the B1 ring variants. That is why they could not show RA-01.

**Corrections to my own tests before these results:** the first lease-wrap test did not advance past the lease, and the first garbage test had too few line ends. Both were fixed and rerun.

**Narrowed XN297 assertion** (`HARNESS_UB_FINDING.md`; separate from the firmware verdict). Narrowing is justified: the old value depended on uninitialised stack bytes. What is lost is the end-to-end check that a two-byte reply decodes as two bytes. The parser is still checked directly. The uninitialised read remains in the reference firmware and should be tracked as its own defect.
