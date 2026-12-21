# USA-C provenance: FrSky V, NanoRF, IKEA Ansluta

Upstream examined: `pascallanger/DIY-Multiprotocol-TX-Module` `bcf063c45aa8204437ae3fbd6a1633e03b2aaad1`. History is from a partial clone of that repository (`git log -S` / `git blame` / `git show`), not from a fork. No firmware tree in this lab was edited. No issue was opened.

## What actually truncates, and when

`scheduled_µs = requested_µs mod 32768` is what `uint16_t next_callback = remote_callback() << 1` does at HEAD. That statement is not how long delays were scheduled in 2016.

From `eabfd8b` (2016-08-31, "Important changes of the scheduler and interrupts") through the parent of `9b499ab` (2019-10-31), `loop()` did this:

```c
next_callback = remote_callback();          /* still microseconds, uint16_t */
while (next_callback > 1000) {
    next_callback -= 500;
    OCR1A += 500 * 2;                       /* wait 0.5 ms, then repeat */
    /* clear flag, wait for compare */
}
next_callback *= 2;                         /* remainder is at most 1000 µs */
OCR1A += next_callback;
```

The `* 2` ran only on a remainder of at most 1 ms. For a return of 53460 µs the loop subtracts 500 µs until the remainder is ≤ 1000: 105 waits of 0.5 ms (52.500 ms) and a 960 µs remainder. The sum is 53460 µs, plus the cost of the chunk loop. It was not 20.692 ms.

`9b499ab7` (2019-10-31 23:33 +0100, "Fix (?) protocol issues", pascallanger) deleted that loop and stored `(uint16_t)(remote_callback() << 1)` in one add. The commit message is only that subject line. The same commit added `!(next_callback & 0x8000)`. First tag that contains it: `1.3.0.43`. The parent describes as `v1.2.1.85-71-gd294616`. Every release from 1.3.0.43 through HEAD `bcf063c` has the truncating form. `git blame` of the current `return 53460` line does not move after 2016; the scheduler around it did.

Deviation is a different timer. `frsky_cb()` in `DeviationTX/deviation` `src/protocol/frsky1way_cc2500.c` is `static u16` and `return 53460` is a microsecond delay. 53460 fits in 16 bits. Deviation does not shift that value into a 16-bit tick count. Its bind gap is the literal.

## FrSky V

| Item | Record |
|---|---|
| Literal | `return 53460` in bind only. Data path `return 9006`. `FRSKYV_BIND_COUNT` 200. Unchanged as a value from the first MULTI commit through `bcf063c` (`git blame`: the return is `f0646dde`, 2016-09-03, "FrSky1 Fix"; the function was added in `7b65233`, 2016-08-31, "FrSky 1way protocol + cosmetic", which already contained `return 53460`) |
| Author in MULTI | pascallanger. Rename to FrSkyV: `4daec379`, 2016-09-03, "Renamed FrSky protocols to match with receivers" |
| Where 53460 came from | `DeviationTX/deviation` `src/protocol/frsky1way_cc2500.c`, bind arm of `frsky_cb()`, `return 53460`. Protocol enabled by PhracturedBlue, `eb2c62bc50`, 2014-03-03, "Enable frsky-v8 protocol". Later deviation commits (vladislavy 2017, Howard Su 2018–2019) do not replace that return. MULTI's `7b65233` parent is `eabfd8b`, so the copy landed on the chunked scheduler, not on the truncating one |
| Discussion | No MULTI issue or PR attached to this return. `Protocols_Details.md` at `bcf063c` describes FrSkyV (V8R4, V8R7, V8FR, one-way, frequency fine-tune) and does not state a bind gap. Deviation manual describes Frsky-V8 as a manual-bind one-way protocol and does not state 53.460 ms |
| Capture | None found in either tree, and none attached to a MULTI issue, that measures a FrSky transmitter bind gap of 53460 µs. The number is inherited source, not a capture checked in this audit. It is exactly `6 * 8910` µs. Neither tree comments that factor |
| Relative to the truncation | The literal **predates** `9b499ab` by three years. From 2016-08-31 until 2019-10-30 the chunked loop scheduled about 53.46 ms. From `1.3.0.43` onward it schedules 20.692 ms. Both intervals have been in the field: Deviation and early MULTI at the long gap, MULTI since 1.3.0.43 at the short gap |
| Testing of the wrapped interval | No bug report turned up in `repo:pascallanger/DIY-Multiprotocol-TX-Module FrSkyV bind` that says bind spacing broke at 1.3.0.43. That is absence of a report, not a test log. Issue #285 is a bind failure on Jumper 4-in-1 in FrSky D/V and does not discuss this interval. Data-path 9006 µs is under 32768 and was never wrapped |

Callback versus RF: one bind packet per callback (`CC2500_WriteData` then `return 53460`). Bind callback rate and bind packet rate are the same event. The data callback is a different return (9006) and is not USA-C.

## NanoRF

| Item | Record |
|---|---|
| Introduction | `c9b49483e0`, 2020-09-07, Pascal Langer, subject "NanoRF". New file. `NANORF_PACKET_PERIOD` 40000 from the first line of that commit |
| Later commits | `3b8b2ef376` (2021-02-09, "Protocol init function modified") and `d66bf1a5b3` (2021-02-11, "NRF init changed to most likely default") still `#define NANORF_PACKET_PERIOD 40000` and `return NANORF_PACKET_PERIOD`. No other commit changes the period (`git log -S NANORF_PACKET_PERIOD` is only `c9b4948`) |
| First release tag containing it | `v1.3.1.65` |
| Discussion | No issue titled or matching NanoRF (`search/issues` count 0). No section in `Protocols_Details.md` at `bcf063c`. The commit message is the single word "NanoRF". No capture, no timing note, no second author |
| Relative to the truncation | **After** `9b499ab`. NanoRF never existed on the chunked scheduler. Every tag that ships it schedules 7232 µs, not 40000 µs |
| Original init wait | The 2020 file's `initNANORF()` returned `NANORF_INITIAL_WAIT` (500 µs) once, then the callback returned 40000. 500 µs is representable. Current `NANORF_init()` is `void` and does not use that macro. The steady-state return is still 40000 |

### Callback path, checked at `bcf063c`

`NANORF_init()` sets `BIND_DONE` and loads the radio. There is no bind phase and no sub-state. `NANORF_callback()` is:

```c
NANORF_send_packet();
return NANORF_PACKET_PERIOD;
```

`NANORF_send_packet()` fills 7 channel bytes and calls `NRF24L01_WritePayload` once. One callback, one FIFO write. Callback frequency and RF packet rate are the same. The path is normal operation, not a bind-only arm: any model that selects NanoRF takes it on every slot.

There is no evidence in git of a receiver tested at 40 ms, and no evidence of one tested at 7.232 ms either. The only interval a MULTI build of this protocol can have transmitted, from `v1.3.1.65` to HEAD, is the wrapped one. Whether any user depends on 7.232 ms is not in the repository.

## IKEA Ansluta

| Item | Record |
|---|---|
| Introduction | PR [#566](https://github.com/pascallanger/DIY-Multiprotocol-TX-Module/pull/566), opened 2021-04-19 by Konstantin Tretyakov (`konstantint`). Merged as `62c509b03c`, 2021-04-24, "Add the IKEA Ansluta remote-controllable lighting protocol" |
| Literal at introduction | `return 65535` with the comment that is still at HEAD, and `IKEAANSLUTA_BIND_COUNT 30` commented as `~ 2sec autobind/65ms per loop`. `git log -S 'return 65535'` on that file is only this commit |
| Review | Pascal, 2021-04-21: rename the include guard (underscore was breaking the auto build), initialise `bind_counter` in `init` rather than the callback, and use the module id instead of a fixed `0x01` address byte. Author replied "done" on 2021-04-24. No review comment on the 65 ms figure. No review comment file (pull comments length 0). The PR body describes the lamps and the CC2500 and does not mention a capture or a measured period |
| First tag | `v1.3.2.86` |
| Relative to the truncation | **After** `9b499ab`. The comment shows the author believed the ceiling was the `uint16_t` return (65535 µs). The scheduler had already cut that in half for seven months of releases. The `~2 sec` arithmetic is `30 * 65 ms`. The module has always done `30 * 32.767 ms` ≈ 0.98 s |
| External protocol notes | Other Ansluta projects (matlen67, NDBCK, ESPHome ports) describe a button remote that emits a short burst with an address, not a 65 ms continuous stream. Nothing in PR 566 cites those as a timing source. The 65 ms line is the author's "more than enough", not a quoted capture |

Callback versus RF: one `CC2500_WriteData` of 8 bytes per callback, in bind (`IKEAANSLUTA_PAIR`) and after bind (off / dim / on from throttle). One packet per callback. The interval is the packet period for the whole life of the protocol, not a side state.

No test log is in the PR. If a lamp was tried before merge, it was tried on firmware that already wrapped. That is an inference from the dates, not a recorded pass/fail.

## What this does to the compatibility choice

Restoring the pre-2019 chunked wait, or making `<< 1` a 32-bit add, changes air time for all three. It does not change any current callback that returns `< 32768` µs.

The three do not have the same history:

| Protocol | Written interval ever transmitted by MULTI? | Wrapped interval ever transmitted by MULTI? |
|---|---|---|
| FrSky V bind | Yes, 2016-08-31 until 2019-10-30, and still by Deviation | Yes, from 1.3.0.43 to HEAD |
| NanoRF | No release. The file was added onto the truncating scheduler | Yes, from v1.3.1.65 to HEAD. That is the only MULTI behaviour |
| Ansluta | No release. Same | Yes, from v1.3.2.86 to HEAD. The comment and the `~2 sec` count describe an interval this repository never shipped |

So "keep today's behaviour" and "honour the literal" are different changes, and they are not the same change for FrSky V as for the other two. FrSky V's literal is the Deviation interval and was MULTI's own interval for three years. NanoRF's literal was never scheduled. Ansluta's literal was the author's stated intent and was never scheduled.

No result here is a receiver failure.
