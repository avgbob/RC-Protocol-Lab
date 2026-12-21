# Draft note for Pascal Langer

Not sent. Not filed. No pull request.

USA-C has a separate, narrower note that includes the 2019 provenance and NanoRF: `USA-C_UPSTREAM_REPORT.md`. The text below is the earlier three-finding draft and is kept as written. Do not send both as if they were one report. USA-D is not in this draft.

---

Pascal,

Three separate observations on `loop()` in `Multiprotocol.ino`, at `bcf063c` (21 Dec 2026). All three are in the stock source. They are not from a protocol we added.

**1. Compare flag cleared after the compare is moved.**

```c
OCR1A += next_callback;
TIMER2_BASE->SR = 0x1E5F & ~TIMER_SR_CC1IF;   /* 0x1E5D */
diff = OCR1A - TCNT1;
if ((diff & 0x8000) && !(next_callback & 0x8000))
    /* already due */;
else
    /* wait for CC1IF */;
```

The same order is on AVR (`TIFR1 = OCF1A`) and on the XMEGA (`TCC1.INTFLAGS`). `diff == 0` is not "already due".

If `CC1IF` is set only when the counter increments onto `CCR1`, then a deadline that is already equal to `CNT`, or that matches during the `movw #0x1E5D` between the two stores, is cleared and the next set is 65536 ticks later. At PSC 35 that is 32.768 ms. A host model of this order does that, and only that, when the callback ends within one timer tick of the period it just returned. An ordinary overrun of less than 16.384 ms still takes the short path. You can see the order in any current STM32 build: `str` to `CCR1`, `movw #0x1E5D`, `str` to `SR`.

I have not run this on an STM32F103. The reference manual says the flag is set when the counter matches, and cleared by software. It does not say whether a clear in the middle of the matching tick sticks. If the flag is level-sensitive for the whole tick, this race does not exist. That is a Blue Pill experiment (write `CCR1 = CNT`, clear, read `SR`), not a radio experiment. I would not call the race confirmed on silicon until that is done.

If the flag is edge-triggered, the small fix is to clear before the add, and to treat `diff == 0` as already due:

```c
TIMER2_BASE->SR = 0x1E5F & ~TIMER_SR_CC1IF;
OCR1A += next_callback;
diff = OCR1A - TCNT1;
if (((diff & 0x8000) && !(next_callback & 0x8000)) || diff == 0)
```

Normal 4 ms callbacks and a 20 ms callback that returns on time still wait the right number of ticks under that change, in the host model.

**2. The `0x8000` test.**

I think the test is right. A 20 ms period leaves a remainder above 32767 ticks, and that remainder must not take the short path. The consequence, which the host model also shows, is that a callback which actually runs longer than a period of ≥ 16.384 ms misses the compare (the match happened before `CCR1` moved) and then waits out the revolution, because the guard hides the negative `diff`. Protocols that return 18–30 ms (FrSky RX, MLink, Hubsan, J6 Pro, and others) have the guard off for late detection. I have not seen one of them overrun. I would not remove the guard. A separate elapsed check (`TCNT1 - old_OCR1A >= next_callback`, taken before the add) closes the overrun without treating a long remainder as late. It is only valid if the callback itself is shorter than 32.768 ms.

**3. `remote_callback() << 1` into a `uint16_t`.**

A return ≥ 32768 µs does not schedule that many microseconds. `53460 << 1` truncated to 16 bits is 41384 ticks, 20.692 ms, which is the FrSky V bind return (`FrSkyV_cc2500.ino`). `65535 << 1` truncated is 65534 ticks, 32.767 ms, which is the IKEA Ansluta return. The comment on the IKEA return asks for 65 ms and mentions the 16-bit limit; the shift cuts the range in half again. I do not know if the receivers have always seen the truncated gap. I would not silently "fix" those constants without checking the receivers.

Happy to send the host model and the disassembly notes if useful. I have not opened an issue.

---

End of draft.
