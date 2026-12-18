# Firmware build toolchain (size comparison)

The local builds behind `results/50_build_sizes.txt` used the versions pinned by upstream CI (`.github/workflows/main.yml`) and Pascal's board index.

| Component | Version | Source | SHA-256 |
|---|---|---|---|
| arduino-cli | 0.32.2 | `github.com/arduino/arduino-cli/releases/download/0.32.2/arduino-cli_0.32.2_Linux_64bit.tar.gz` | `325ae8c036518200a9810dcf2cd447d9cb946e7a9ce9b2691db59dfb50048807` |
| multi4in1 STM32F1 core | 1.3.1 | `package_multi_4in1_stm32_board_v1.3.1.tar.gz` from DIY-Multiprotocol-TX-Module-Boards | `1b95420a2db6e780329e8090ce50fa1a1c36058d21f0492743d5d32908ffece3` (matches the board index) |
| xPack arm-none-eabi-gcc | 8.3.1-1.4 | `xpack-arm-none-eabi-gcc-8.3.1-1.4-linux-x64.tar.gz` | `31338c3b8bdb32d9082a857f6d65a57c033e7d6eba1662a30c7fb3e83ff46597` (matches the board index) |
| arduino-ctags | 5.8-arduino11 | `github.com/arduino/ctags`, tag `5.8-arduino11`, commit `abc8fca7499f44c725122881cd380a88c37abe0e` | built from source |

## Differences from a normal install

The build machine could not reach Arduino's own download server, so:

- The core and the compiler were unpacked by hand into `~/.arduino15/packages/multi4in1/{hardware/STM32F1/1.3.1,tools/xpack-arm-none-eabi-gcc/8.3.1-1.4}` after their checksums were checked against the board index.
- arduino-ctags was built from source. With current glibc headers it only compiles after renaming its `__unused__` and `__printf__` macros (e.g. to `CTAGS_UNUSED`, `CTAGS_PRINTF`); this changes nothing at run time. Debian's `exuberant-ctags` is **not** a substitute: it lacks the `T` field Arduino uses and the sketch fails to compile.
- The `serial-discovery`/`mdns-discovery` tools were absent; arduino-cli prints warnings, which do not affect compilation.
- AVR targets were not built locally (the `arduino:avr` core comes from the same unreachable server). XN297Dump is only compiled on STM32 with `DEBUG_SERIAL` (`Validate.h`), and the AVR jobs passed in upstream CI on the fork.

## Configurations (`build_matrix.sh`)

| Name | Board FQBN | `_Config.h` |
|---|---|---|
| rel-usbdebug | `multistm32f103cb:debug_option=native` | release script: all protocols off, `XN297DUMP_NRF24L01_INO` added (published `mm-stm-xn297dump-usbdebug`) |
| rel-serialdebug | `multistm32f103cb:debug_option=ftdi` | same (published `mm-stm-xn297dump-serial-debug`) |
| ci-usbdebug / ci-serialdebug | as above | CI test trim: FRSKYX, AFHDS2A, MJXQ, DSM |
| usbdebug-allnrf | `debug_option=native` | all NRF24L01 protocols |
| cb-nodebug-nrf | `multistm32f103cb:debug_option=none` | all NRF24L01 protocols (no XN297Dump) |
| c8-nodebug-ci | `multistm32f103c8:debug_option=none` | CI test trim (no XN297Dump) |
| t18-nrf | `multi5in1t18int` | all NRF24L01 protocols (no XN297Dump) |

Each configuration is built twice from the same path, once with the baseline and once with the fixed `XN297Dump_nrf24l01.ino`, so the binaries can be compared byte for byte.
