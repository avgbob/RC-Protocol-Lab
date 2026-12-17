# Reproducible F35 firmware builds without arduino-cli's ctags step

These scripts reproduce what `arduino-cli 0.32.2 compile` does for `multi4in1:STM32F1:multistm32f103cb` (core 1.3.1):

1. Merge the sketch: `Multiprotocol.ino` first, then the other `.ino` files sorted, with `#line` markers.
2. Add function prototypes. `protos.txt` was produced by `protogen.py`, which adds a prototype only when the
   compiler reports a missing declaration, copied verbatim from that function's own definition header.
3. Compile with the platform's flags (`flags.sh`).
4. Link the core objects in the order recorded in CI's ELF (`core_link_order.txt`).
5. Run objcopy, then the board package's `do_version` hook, which appends the firmware signature.

The result is byte-identical to CI for both references (`build_all.sh` asserts it on every run). That makes these
local builds a valid stand-in for CI when verifying diagnostic variants.

**Requirements.** The multi4in1 STM32F1 1.3.1 board package and its xPack gcc 8.3.1-1.4 installed under
`$ARDUINO_DATA` (default `~/.arduino15`; `arduino-cli core install multi4in1:STM32F1@1.3.1` puts them there),
plus python3 and git.

**Usage:** `ARDUINO_DATA=~/.arduino15 ./build_all.sh /path/to/checkout-with-0001-patch`

**Outputs** (in `out/`):
- `L0`, `U0`–`U7` `.bin` and `.elf`
- `function_diffs.txt`
- the verification printout

The script stops on:
- a reference hash mismatch;
- a variant identical to U0 (no-op guard);
- a missing switch;
- a failed disassembly assertion.
