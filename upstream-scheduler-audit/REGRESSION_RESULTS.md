# Regression results

Command: `gcc -std=c11 -Wall -Wextra -O2` (Debian 12.2.0-14+deb12u1) on `repro/scheduler_host.c`, then the binary. Log: `logs/scheduler_host.txt`. Result: **failures 0**.

The model is not the chip. EDGE and LEVEL are both run. "Lost" means the wait reached 60000 ticks.

## Before any correction (STOCK)

| Input | EDGE | LEVEL |
|---|---|---|
| 8 × 4000 µs, 200 µs work, start count 65000 | interval 8000 ticks, not lost | same |
| Work equals a 1000 µs period | **lost**, diff 0, interval 67536 ticks | not lost, interval 2000 |
| Match edge inside the 2-cycle gap before the clear | **lost**, diff 0 | not lost, flag still set |
| 4000 µs period, work 4050 µs | immediate, interval 8100, not lost | same |
| 20000 µs period, work 500 µs | waits, interval 40000 | same |
| 20000 µs period, work 20100 µs | **lost**, diff 65336, not taken as late | same |

The long non-overrun row is the reason the `0x8000` guard exists. Removing it would fail that row.

## After A only (TFIX: clear, then add, `diff == 0` is late)

| Input | EDGE | LEVEL |
|---|---|---|
| 8 × 4000 µs across the wrap | interval 8000 | interval 8000 |
| Equality case | not lost, interval 2000 | not lost |
| Straddle case | not lost | not lost |
| Short overrun by 50 µs | immediate, interval 8100 | same |
| Long period, no overrun | waits, interval 40000 | same |
| Long period, overrun 100 µs | **still lost** | **still lost** |

## After A+B (elapsed overrun, plus the TFIX order)

| Input | Result |
|---|---|
| Normal 4000 µs stream, both models | interval 8000, not lost |
| Long period, no overrun, both models | interval 40000, not lost |
| Long period, overrun 100 µs, both models | immediate, interval 40200, not lost |
| Equality case, EDGE | not lost |

## Encoding checks (USA-C), same binary

| Return (µs) | Ticks stored | |
|---:|---:|---|
| 4000 | 8000 | |
| 16384 | 32768 | late detect turns off |
| 32768 | 0 | overflow |
| 53460 | 41384 | 20692 µs scheduled |
| 65535 | 65534 | 32767 µs scheduled |

## Compiled-code check, not a behaviour test

`analyze_evidence.py images` on the 14 ELFs: stock order, no `diff == 0` late path. TFIX1 ELF: reversed order, `diff == 0` path present. That confirms the local patch matches candidate A. It is not a second run of the host model.

## Not run

No STM32 rebuild (no `arm-none-eabi-gcc`). No flash. No RF. No Unicorn replay of R2. The host model's 2-cycle gap is the `movw`, not a measured pipeline time.
