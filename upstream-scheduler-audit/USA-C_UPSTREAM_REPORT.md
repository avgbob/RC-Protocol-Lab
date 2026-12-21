# MULTI-Module: 16-bit scheduler truncation of callback delays (USA-C)

**Status:** code-confirmed. Not a demonstrated receiver failure. Not sent. Not filed.
**Revision:** `pascallanger/DIY-Multiprotocol-TX-Module` `bcf063c45aa8204437ae3fbd6a1633e03b2aaad1`.
**Scope:** the interval conversion only. Missed-compare (USA-A) and the long-period guard (USA-B) are not asserted in this note.
**Ask:** which interval to keep. Please do not change the three constants, and please do not widen the conversion, in one silent patch.

## Mechanism

`remote_callback()` returns microseconds as `uint16_t`. Since `9b499ab7` (2019-10-31, "Fix (?) protocol issues", first tag `1.3.0.43`):

```c
next_callback = remote_callback() << 1;   /* µs -> 0.5 µs ticks, stored in uint16_t */
OCR1A += next_callback;
```

Timer tick is 0.5 µs on AVR, STM32 and XMEGA. The stored result is:

```text
scheduled_µs = requested_µs mod 32768
```

A return below 32768 µs is exact. 32768 µs schedules 0. The largest exact return is 32767 µs.

Before that commit the same function waited out a long return in 0.5 ms chunks and multiplied only a remainder of at most 1 ms. Long returns were not truncated. Deviation's FrSky-V8 callback returns `53460` as `u16` microseconds and does not do this shift, so Deviation still waits 53.460 ms in bind.

## The three returns at HEAD

These are the only callback returns ≥ 32768 µs. Checked by scanning `return` expressions and every `#define` ≥ 32768 under `Multiprotocol/`. Not scheduled, and not in this table: `ESKY150V2_BINDING_PACKET_PERIOD` (57000, unused; bind returns the literal 30000), `YD717_INITIAL_WAIT` (50000, unused), XN297-dump scan counters.

| Menu name | When | Requested | Scheduled since 1.3.0.43 | Callback vs packet |
|---|---|---:|---:|---|
| FrSky V | Bind only. Data returns 9006 µs and is exact. 200 bind packets | 53460 µs | 20692 µs | One `CC2500_WriteData` per callback |
| Ansluta | Every loop, bind and commands. Bind count 30 | 65535 µs | 32767 µs | One 8-byte `CC2500_WriteData` per callback |
| NanoRF | Every loop. `BIND_DONE` in `init`. No second state | 40000 µs | 7232 µs | One `NRF24L01_WritePayload` of 7 bytes per callback |

```text
53460 * 2 = 106920; 106920 mod 65536 = 41384 ticks; 41384 / 2 = 20692 µs
65535 * 2 = 131070; 131070 mod 65536 = 65534 ticks; 65534 / 2 = 32767 µs
40000 * 2 =  80000;  80000 mod 65536 = 14464 ticks; 14464 / 2 =  7232 µs
```

## Where the numbers came from

Detail is in `USA-C_PROVENANCE.md`. Short form:

- **FrSky V** `53460` was copied from Deviation `frsky1way_cc2500.c` on 2016-08-31 (`7b65233`), while MULTI still chunked long waits. It is exactly `6 * 8910` µs; neither tree explains the factor. No capture of a FrSky transmitter was found behind it. MULTI transmitted about 53.46 ms from 2016-08-31 until 2019-10-30, and 20.692 ms from 1.3.0.43 to HEAD. Deviation still uses 53.460 ms.
- **NanoRF** was added by Pascal Langer on 2020-09-07 (`c9b49483`), after the truncating scheduler. The 40000 µs constant has not changed. There is no issue, no `Protocols_Details` section, and no capture. No MULTI release has ever scheduled 40 ms for it. First tag: `v1.3.1.65`.
- **Ansluta** is PR 566, Konstantin Tretyakov, merged 2021-04-24 (`62c509b0`). The comment and the `~2 sec` bind count assume 65 ms. Pascal's review (include guard, `bind_counter` init, module id) did not mention timing. The author thought the limit was `uint16_t` (65535 µs). The scheduler already wrapped that. First tag: `v1.3.2.86`. No MULTI release has scheduled 65.535 ms. Other public Ansluta projects describe a button burst, not this period; the PR does not cite them as a measurement.

No log shows a receiver, a lamp, or a NanoRF model failing because of the wrap. No log shows one being tested at the written interval on MULTI after 1.3.0.43.

## Why a silent fix is the wrong patch

Widening the tick math and leaving the constants alone changes exactly these three air intervals and no other current callback:

| Protocol | If the literal is honoured | Against which history |
|---|---|---|
| FrSky V bind | 20.692 ms → 53.460 ms (200 packets: ~4.14 s → ~10.69 s) | Restores Deviation and MULTI before 1.3.0.43. Changes every MULTI release since |
| Ansluta | 32.767 ms → 65.535 ms (30 bind packets: ~0.98 s → ~1.97 s) | Matches the comment. Changes every release that ever shipped the protocol |
| NanoRF | 7.232 ms → 40.000 ms (~138 Hz → ~25 Hz) | Matches the constant. Changes the only interval MULTI has ever sent |

Editing the constants down to today's scheduled values preserves MULTI behaviour since 1.3.0.43 and contradicts the Ansluta comment and the Deviation FrSky-V8 gap.

## A way to add long intervals without moving these three

Keep `uint16_t next_callback = remote_callback() << 1` as the default. Add an opt-in that current protocols do not set. Either:

- a `uint32_t schedule_us_override`, normally 0, consumed once by `loop()` and waited in software (the old 0.5 ms chunks, or a 32-bit tick count), or
- a second function pointer, NULL unless a protocol asks for a full-range microsecond delay.

A NULL/0 override leaves FrSky V, Ansluta and NanoRF on the wrapped intervals. Opting one of them in is a separate compatibility change and belongs in that protocol's changelog, not in the scheduler patch. Putting the chunked loop back unconditionally is not that patch: it silently restores all three literals.

## Not claimed

- That any of the three fails to bind or to control a device.
- A measured FrSky transmitter bind gap. The 53460 µs figure is Deviation source.
- USA-A or USA-B. The sign-bit guard stays as it is.
