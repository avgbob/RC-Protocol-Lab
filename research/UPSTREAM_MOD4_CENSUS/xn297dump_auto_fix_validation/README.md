# XN297Dump AUTO fixes (#1233): validation

Validation of the two one-line fixes Pascal requested in [#1233](https://github.com/pascallanger/DIY-Multiprotocol-TX-Module/issues/1233). The defects themselves are described in [`../xn297dump_auto_audit/`](../xn297dump_auto_audit/).

| | |
|---|---|
| Upstream baseline | `de509f77bb917ed1dbe90b272a9a8b06748c3079` (master, Dec 18 2026; `XN297Dump_nrf24l01.ino` identical to `85810ab`) |
| Branch | [`avgbob/DIY-Multiprotocol-TX-Module:xn297dump-auto-fixes`](https://github.com/avgbob/DIY-Multiprotocol-TX-Module/tree/xn297dump-auto-fixes) |
| Fix A | `f02db641e6cff12bf5150384c4cfa3496be2a806`: `packet_count=0;` on Phase 3 channel timeout |
| Fix B | `0a44b6ff98868c017fbf0b0df0f4a7a47d634e8c`: `continue;` after `i=0;` in the channel order summary loop |
| Upstream CI on the branch | [run 50358761601](https://github.com/avgbob/DIY-Multiprotocol-TX-Module/actions/runs/50358761601): all Test and Build jobs passed |

## What kind of evidence this is

| Evidence | Done | Where |
|---|---|---|
| Source-level simulation: upstream's own Phase 3 C code compiled on a PC against a simulated transmitter, radio and timer | yes | `results/10_*`, `20_*`, `30_*` |
| Historical log replay: archived `time_rf` tables through the compiled summary loop | yes, 27 repo-held sessions (+3 synthetic) | `results/40_*` |
| Firmware builds and size comparison | yes, 8 STM32 configurations | `results/50_*`, `build/` |
| Upstream CI | yes | link above |
| **Hardware validation** (an AUTO dump taken with the fixed firmware) | **no, still outstanding** | |

The simulation shows what the code does with modelled packet timing. It does not show what a particular transmitter does.

## Reproduce

```sh
git clone https://github.com/avgbob/DIY-Multiprotocol-TX-Module mpm
git -C mpm fetch origin xn297dump-auto-fixes
git -C mpm fetch https://github.com/pascallanger/DIY-Multiprotocol-TX-Module master
./run_validation.sh mpm          # about 1 minute; needs gcc (ASan/UBSan), python3, patch
git diff --stat results/         # empty: results are deterministic
```

The firmware size comparison needs the toolchain in `build/TOOLCHAIN.md`. It switches `mpm` to a detached checkout of the fix commit:

```sh
./build/build_matrix.sh mpm /tmp/mpm-builds > results/50_build_sizes.txt
```

## How the harness works

`harness/extract.py` cuts three pieces verbatim out of each source variant: the `case 3:` block (up to `case 4:`), the summary `do`/`while` loop and `XN297Dump_overflow()`. `harness/harness.c` `#include`s them unchanged. Four variants are built: baseline, Fix A only, Fix B only, and both (the branch head). Only the hardware is simulated:

- **Timer:** TIM2 at 2 MHz (72 MHz / 36), `TCNT1` = low 16 bits, overflow flag on wrap, as in the firmware.
- **Main loop:** each pass of the `while(1)` loop takes `L` µs and then does `scan_counter++` and `XN297Dump_overflow()`. The Phase 3 timeout is therefore 100,001 passes (about 0.2–0.7 s for the L = 2–7 µs used here).
- **Transmitter:** fixed hop sequence and packet period, deterministic per-packet loss. A packet is received when the radio is tuned to its channel during that pass.
- **Phase 2 → 3 entry:** the same statements as the `.ino` (unchanged by either fix).

Checks per run: whether the summary finished, entries printed twice, entries printed out of order, valid `time_rf` entries never printed (counted at `free(time_rf)`), stored minima below the true interval (**contaminated**) or above it because a target packet was lost (**loss-inflated**, a measurement limit and not a defect), and whether the printed order equals the true hop order when the stored minima are accurate.

## Results

**Directed tests** (`results/10_harness_*.txt`): index 0 as reference and as non-reference, index 0 smallest, the 8-channel 40 ms cycle (timeouts with odd counts), a silent channel, all channels silent (empty table), one channel, two channels with either as reference, a lossy channel. Every variant gives the expected outcome (0 failed checks).

**10,000 randomized runs per variant** (1–8 channels, random reference index, period 1–10 ms, loss, start phase, loop time):

| Variant | Odd-count timeouts | Contaminated | Omitted entry | Wrong order (accurate minima) | Hangs / duplicates / unsorted |
|---|---:|---:|---:|---:|---|
| Baseline | 5,095 | 2,749 | 6,458 | 3,442 | 0 / 0 / 0 |
| Fix A | 5,423 | **0** | 6,411 | 5,335 | 0 / 0 / 0 |
| Fix B | 5,095 | 2,749 | **0** | 0 | 0 / 0 / 0 |
| Fix A + B | 5,423 | **0** | **0** | **0** | 0 / 0 / 0 |

No AddressSanitizer or UBSan reports in any variant.

**Differential check** (`results/20_differential.txt`): with packet loss identical across variants, runs that trigger neither defect print byte-identical output with the fixes. Fix A changes one more kind of run: a timeout with an **even** non-zero count, where the baseline carried the count into the next channel. That channel then hit the 25-packet cap early (e.g. 3 timing samples instead of 12). With the reset every channel gets its full 12 samples. All 1,081 (Fix A) and 275 (A + B) differing runs without an odd-count timeout are of this kind. Runs with no carry-over at all are identical (3,505/3,505 and 2,011/2,011).

**Exhaustive summary tables:** all 5,460 tables of 1–6 entries with values from {none, 1, 2, 3}. The baseline loop omits an entry in 2,303. The fixed loop prints every valid entry exactly once, in ascending order.

**CX-10 `4C D7`, #542** (`results/30_cx10_sweep.txt`): hop order 55-71-60-66, 12,788 µs slot, 420 runs over loop time and start phase. Baseline 78 wrong summaries, Fix A 0. This reproduces the mechanism, not the exact archived 2,636 µs sample.

**Historical replay** (`results/40_historical_replay.txt`): the tables replayed by `../xn297dump_auto_audit/reproduce_190ebaef_summary_omission.py` (27 repo-held post-190ebaef sessions + 3 synthetic examples). Run through the compiled loops:
- the baseline reproduces the Python translation in 30/30
- the fixed loop matches the Python fixed translation in 29/29
- in 15 tables the fix restores entries, e.g. 19 in #1103, 64/66 in #1069, 44/45 in #1054, 12 in #1120.

The 18 sessions held only as GitHub issue attachments were not re-downloaded here.

**Firmware size** (`results/50_build_sizes.txt`): only `XN297Dump_callback()` changes, +8 bytes (+4 in the all-NRF build).

| Configuration | Flash change | RAM change |
|---|---|---|
| Published XN297Dump USB-debug / serial-debug | 0 / 0 bytes | 0 |
| CI USB-debug test config | +16 bytes | 0 |
| CI serial-debug test config | 0 bytes | 0 |
| USB-debug with all NRF24 protocols | 0 bytes | 0 |
| No-debug builds (128 KB, 64 KB, T18) | byte-identical | – |

## Limitations

- No hardware validation yet. The confirming test is an AUTO dump with the fixed firmware on a transmitter whose hop order is known.
- The simulation models a fixed hop period and an ideal radio (no tuning delay, no CRC errors). Real loop pass times vary.
- AVR targets were not built locally. They passed in CI, and XN297Dump is not compiled for AVR.
- A separate, unverified edge case found during review is described in [`ZERO_CHANNEL_EDGE_CASE.md`](ZERO_CHANNEL_EDGE_CASE.md). It is not addressed by this change.

## Files

| Path | Content |
|---|---|
| `run_validation.sh` | Rebuilds the four variants from git and runs everything below |
| `harness/extract.py` | Cuts the unmodified C code out of each `.ino` variant |
| `harness/harness.c` | Simulator, directed tests, randomized runs, exhaustive summary tables |
| `harness/cx10.c` | CX-10 `4C D7` sweep |
| `harness/hist.c`, `harness/dump_tables.py` | Historical tables through the compiled summary loop |
| `harness/compare.py` | Differential and historical comparisons |
| `build/build_matrix.sh`, `build/TOOLCHAIN.md` | Firmware builds, toolchain versions and checksums |
| `results/` | Output of the scripts, committed as produced |
