# Build reproduction

| Check | Result |
|---|---|
| xPack arm-none-eabi-gcc 8.3.1-1.4 archive | `31338c3b…` as pinned |
| Board package multi4in1 STM32F1 1.3.1; `platform.txt` | `1b95420a…`; `a82b073a…` as pinned |
| Rebuild of `ctl4` | **byte-identical**, `1fa0363e…`, 68,964 bytes |
| Rebuild of `ctl4-off` | `e41004b8…` = R2 exactly, 63,060 bytes |
| ELF to bin | `objcopy` output equals the bin without its last 24 bytes |
| Review package manifests | `tools/build_review_packages.py --check`: all four match |
| Preserved images | c1 `510b8ec1`, c2 `5a45c491`, c3x `27309597`/`8ee0df35`/`84c3d567`, c4 r1 `23c1b078`, TFIX1 `b3be0d35`: unchanged |

    python3 hopdiag-usb-audit/fw/build_variants.py --board $BOARD --gcc $GCC_BIN --out OUT --only ctl4 ctl4-off

(run from the script's location in the tree)

## Change surface (own tool, `tools/change_surface.py`; output `logs/change_surface.log`)

- Source: only `P51_usb_control.h` and `SGF22_nrf24l01.ino` differ from c3x r5.
- c3x r5 to c4, added: `__wrap_SetDeviceAddress`, `p51ctl_stale_left()`.
- c3x r5 to c4, changed: `p51_service`, `SGF22_init`, `p51ctl::ack/init/revoke`, `usbReset` (its call target). This is as declared.
- The tool also lists `quorem`, `__irq_dma1_channel7`, the init array and the vector table. For the first two, only trailing padding differs. The last two hold addresses that moved; the vector table names the same 76 handlers in c2, c3x r5 and c4.
- **Unchanged:** `loop()`, `SGF22_callback()`, all timer code. TFIX1 is not included.
- RAM: `.bss` 4,912 bytes (c3x r5: 4,504).

Tools: Python 3.13, unicorn 2.1.1, pyelftools, capstone.
