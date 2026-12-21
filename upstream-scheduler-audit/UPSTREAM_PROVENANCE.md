# Upstream provenance

Upstream clone examined: `https://github.com/pascallanger/DIY-Multiprotocol-TX-Module`, HEAD `bcf063c45aa8204437ae3fbd6a1633e03b2aaad1`, 2026-12-21 12:13:27 +0100, subject "H36/Aurora".

The scheduler is `Multiprotocol/Multiprotocol.ino` `loop()` lines 741–812 at that commit. The lines that matter:

```c
next_callback = remote_callback() << 1;          /* line 757 */
cli();
OCR1A += next_callback;                          /* line 761 */
#ifndef STM32_BOARD
    TIFR1 = OCF1A_bm;                            /* line 763 */
#else
    TIMER2_BASE->SR = 0x1E5F & ~TIMER_SR_CC1IF;  /* line 765, value 0x1E5D */
#endif
diff = OCR1A - TCNT1;                            /* line 767 */
sei();
if ((diff & 0x8000) && !(next_callback & 0x8000)) /* line 769 */
```

`git blame` at HEAD assigns 761–769 to `9b499ab7d1b182cfdf2758a7afaabf7b2fa89377` (2019-10-31, "Fix (?) protocol issues"), except the debug string and a comment edited later the same fortnight. No commit from `9b499ab7` to `bcf063c` changes the order "add compare, then clear the flag, then sample".

## When the two behaviours arrived

| Behaviour | First commit | Date | What changed |
|---|---|---|---|
| Update `OCR1A`, then clear the compare flag, then form `diff` | Already present in the parent of `9b499ab7`. STM32 path added in `f557609e9e0e0b356c1c42207186ff0091669e14` | 2016-10-16 | "STM32 board & DSM fixes". The parent AVR/XMEGA loop already cleared the flag after the compare write |
| `!(next_callback & 0x8000)` | `9b499ab7` | 2019-10-31 | Replaced `while (diff & 0x8000) { reschedule immediately }` with the guarded test. Without the guard, a still-future wait longer than 32767 ticks looks negative |
| Timer rate | `init_HWTimer` / AVR `TCCR1B` | same files, current HEAD | STM32 `PSC = 35`, `ARR = 0xFFFF` (line 1762). AVR `TCCR1B = CS11` (line 463). XMEGA event prescale 16 (line 320). All three are a 2 MHz, 16-bit free-running counter: one tick = 0.5 µs, one revolution = 32.768 ms |

`0x1E5F & ~CC1IF` is `0x1E5D`. Status bits are rc_w0, so that write clears only `CC1IF`. It is not a read-modify-write of `SR`.

## USA-C is the same 2019 commit, not the 2016 remainder shift

Before `9b499ab7`, `loop()` subtracted 500 µs and waited 0.5 ms until the return was ≤ 1000 µs, then did `next_callback *= 2` on that remainder only (`eabfd8b`, 2016-08-31, still present in the parent of `9b499ab7`). A return of 53460 µs was not stored as a single 16-bit tick count. `9b499ab7` replaced that loop with `next_callback = remote_callback() << 1` into a `uint16_t`. That is the first commit that truncates a request ≥ 32768 µs. Protocol-level history is `USA-C_PROVENANCE.md`.

## Platforms that compile this path

The decision is not under `#ifdef STM32_BOARD`. Only the clear instruction is.

| Build | Counter | Clear | Uses the 0x8000 test |
|---|---|---|---|
| `STM32_BOARD` (F1 module, TIM2 channel 1, output compare, polled) | 72 MHz / 36 | `TIM2_SR = 0x1E5D` | yes |
| ATmega328p | 16 MHz / 8 | `TIFR1 = OCF1A` | yes |
| `ORANGE_TX` (XMEGA TCC1) | event clock / 16, documented as 0.5 µs | `TCC1.INTFLAGS = CCAIF` | yes |

`Pins.h` maps `OCR1A` / `TCNT1` / `TIFR1` per target (lines 340–367). Channel 1 is not an ISR on STM32: `init_HWTimer` sets output-compare mode and does not set `CC1IE`. `loop()` polls the flag.

## What our trees did

Compared by disassembly, not by assuming the C diff.

| Image | `CCR` store, then `movw #0x1E5D`, then `SR` store | `diff == 0` is its own late path |
|---|---|---|
| 12 HOPDIAG images, V11REF, R2 | yes | no |
| Lab TFIX1 ELF (not upstream, not one of the 14) | no: clear, then the add and the store | yes (`cmp r4, #0` / `beq` at the `bpl` target) |

R2's `loop` critical section is at `0x08006fbe`–`0x08006fd8` in `p51-v13/consolidated-build-r2/firmware.elf` (bin sha256 prefix `e41004b8e0a9`). That is the stock order. USB service in R2 sits later, in the idle window, and does not move these stores.

TFIX1 (`hopdiag-usb-audit/fw/images/tfix/firmware.elf.xz`) is the only image in the scan that clears first. It is our candidate, built on top of upstream, and it is how USA-A was already being patched locally. Upstream HEAD does not contain it.

## Not introduced by the aircraft work

The defective order is in Pascal's tree at the 2016 STM32 introduction and is still at HEAD on 2026-12-21. HOPDIAG, P51, USB control and the F-35 calibration hooks call into this loop; they do not own it. They can change how often a callback ends inside the one-tick window. That is exposure, not authorship.
