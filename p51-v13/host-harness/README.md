# Host harness: execute the real diagnostic source

`harness.cpp` compiles the actual sources with the host compiler, replacing only the hardware below the SPI byte level:
- `buildsrc/Multiprotocol/SGF22_nrf24l01.ino`, `XN297_EMU.ino`, `NRF24l01_SPI.ino` (diagnostic build);
- for comparison, V13 `0030585a` `SGF22_nrf24l01.ino` (`v13/`, unmodified copy).

The replacement hardware is:
- an SPI-level nRF24 emulator with CE permanently active (STM32 `NRF_CE_*` are empty);
- a host clock;
- a 255-byte CDC ring.

`fwsim.py` drives these through a Python port of `loop()`. The port includes:
- the outer `Update_All` loop;
- the two-call service block with the per-call 1,500 µs check;
- the wrapped-negative guard;
- the Short-CB path.

`fwsim.py` also contains named, adjustable models of:
- CPU costs;
- USB host drain;
- aircraft replies;
- radio completion time.

```
cd p51-v13/host-harness
python3 -m unittest -v test_firmware_harness test_bench_recorder
python3 expected_spi_transcript.py --rx 1 --slots a1
```

Requirements: `g++`, Python 3.

**What this is:** executable behaviour of the real source above SPI.

**What it is not:**
- MCU timing;
- RF;
- USB hardware behaviour.

All costs and the aircraft are models.
