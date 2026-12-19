# Capabilities and limits (0.3.2-candidate)

Verification levels used below: **sim** = simulation-verified, **hist** = verified on historical captures,
**build** = compiled for the module, **hw** = verified on hardware. Nothing in this beta is **hw** for the IRX4 path.

## 1. What the IRX4 can do with existing firmware

| Firmware | Host-controlled raw capture | Notes |
|---|---|---|
| MULTI-Module production firmware | none | XN297Dump (nRF24L01, and CC2500 at 250 kbit/s) prints to the debug port and is driven from the radio; Scanner reports CC2500 RSSI to the radio; protocol receivers output decoded channels only |
| HOPDIAG 3.4.1 | none | F35 transmit diagnostic. It proved the native-USB host link on the operator's module (17 Dec 2026) |

So an IRX4-only instrument needs new firmware. This beta adds one: `firmware/irx4_rx`, receive-only, 25,016 bytes,
built for the module's USB bootloader, **build + sim**, never flashed.

Board facts used (from `Multiprotocol/Pins.h` and the SPI code of DIY-Multiprotocol-TX-Module): STM32F103CB; all four chips
on SPI2 with separate chip selects; the nRF24L01's CE line is tied high (receive is entered through CONFIG alone); the
A7105 is read over a bidirectional data line; antenna switch on two MCU pins. No chip interrupt line is used, so every
timestamp comes from polling.

## 2. Capability matrix of the four radio chips (with `firmware/irx4_rx`)

| | nRF24L01 | CC2500 | A7105 | CYRF6936 |
|---|---|---|---|---|
| Status | implemented, used | implemented, used | implemented, used | energy survey only |
| Level | sim, build | sim, build | sim (register level), build | sim, build |
| Tunes | 2400–2525 MHz | 2400–2485 MHz | 2400–2484 MHz | 2400–2498 MHz |
| Bit rates | 250k, 1M, 2M | 1.2k to 500k | 500k/n | not used for capture |
| Modulation | GFSK | GFSK configured (2-FSK/MSK/OOK possible on the chip, not offered) | FSK, one modem setting | DSSS, GFSK |
| Raw capture | sync as receive address: 24/32/40 bits, 32 bytes | 16-bit sync exact (32-bit with equal halves; else last 16 bits), or carrier-sense capture; 61 bytes | 32-bit ID code exact; 64 bytes | none |
| Blind capture | **no** (no short correlator, no carrier-sense capture) | **yes**, up to 500 kbit/s | **no** (needs the 32-bit ID; direct mode blocked by board routing) | **no** (needs a start-of-packet code) |
| Used by the engine for | XN297 preamble capture at 1 Mbit/s; any ≥24-bit sync at 1/2 Mbit/s | energy survey and trace; all blind steps; captures after a derived sync | second-chip check of a 32-bit sync; 62–64 byte captures | energy survey when the CC2500 is absent |
| Signal level | above/below about −64 dBm | dBm (datasheet offset, ±4 dB typical) | uncalibrated | uncalibrated |
| Timestamp accuracy on hardware | not measured | not measured | not measured | n/a |

Why the "no" entries are hardware limits and not missing software:

- **nRF24L01:** the receiver only stores a packet after its address matches; the shortest legal address is 3 bytes
  and there is no mode that stores bits on carrier detect. So no blind rate or sync search is possible. What works
  is a capture whose address is known in advance for a whole chip family: the XN297 preamble 71 0F 55 (implemented).
  A 2-byte address (SETUP_AW=0) is outside the datasheet; it is in the firmware as an experiment, off by default.
- **A7105:** FIFO reception starts on the 32-bit ID code. Its direct mode (demodulated bits on a GIO pin) is not
  usable on this board: the driver uses both GIO pins to switch the RF front end between transmit and receive, and
  the pin map gives the MCU no other line to the chip than SPI and chip-select (driver source; schematic not inspected).
- **CYRF6936:** the receiver delivers bytes only after its correlator matches a 32- or 64-chip start-of-packet code.
  Its registers (RX_CFG, RX_CTRL, FRAMING_CFG, SOP_CODE) offer no unsynchronised mode and the MULTI-Module driver
  uses none. Finding out which standard code a transmitter uses is possible in principle and not implemented.

Source of the register sequences: DIY-Multiprotocol-TX-Module drivers for this module family. Antenna switch and
receive amplifier settings in the board layer are **not verified** on any board.

## 3. Which radio families can be discovered

| Family | What this candidate does | Level |
|---|---|---|
| FSK/GFSK with a preamble, up to 500 kbit/s | blind: energy, bit rate, sync, CRC or TI-style FEC framing, second frame type, control bytes, timing, hop channels; A7105 second-chip check | sim; one historical corpus |
| XN297 / XN297L at 250 kbit/s and 1 Mbit/s | energy, then capture after the chip-family preamble and XN297 frame check: address candidates, payload length, payload bytes. Not yet hop order or control bytes at 1 Mbit/s | sim |
| nRF24-native framing at 1 or 2 Mbit/s | energy and burst timing only | sim |
| 2 Mbit/s links | energy only | sim |
| DSSS (DSM, Devo, WK, J6Pro) | energy and burst timing only | sim |
| OOK, LoRa, Bluetooth, Wi-Fi; other bands | energy in band, or nothing | sim |

## 4. What it cannot do, and what would be needed

| Limit | Why | What would lift it |
|---|---|---|
| nRF24-native links at 1 or 2 Mbit/s; any 2 Mbit/s link | the nRF24L01 needs a 24-bit sync known in advance | an operator-supplied address (not implemented); or an SDR / the ZBDongle-P |
| XN297 hop order and control bytes at 1 Mbit/s | the family stage stops at address and payloads | guided control steps and a channel sweep in the family stage |
| DSSS links (DSM, Devo, WK, J6Pro) | the CYRF6936 only delivers packets with known codes | code-hypothesis capture from the fingerprint database, as a labelled post-blind step |
| Captures longer than 61 (CC2500) or 32 (nRF24L01) bytes | chip buffers | streamed CC2500 reads (firmware work) |
| Two channels at once | one receiver active at a time | a second instrument |
| Bind and link with different sync words | the engine carries one sync from bind to link | a second sync derivation on the link channels (held-out world H4 shows this limit) |
| Weak off-channel frames in carrier-sense captures | the chip's carrier-sense threshold | hardware calibration of the threshold |
| Levels in dBm on nRF24L01, A7105, CYRF6936 | chips give no calibrated level | calibration against the CC2500 |
| Bands other than 2.4 GHz | hardware | other hardware |

No tool can identify every protocol from finite captures. Outside the envelope the application keeps the raw data,
says what it could not establish and why, and does not guess.

## 4a. The optional MPM-v2 bench (second instrument)

| | IRX4 Plus (product) | MPM-v2 bench (optional) |
|---|---|---|
| Device | iRangeX IRX4 Plus, `hdng-rx` receive-only firmware (built, never flashed) | Sonoff ZBDongle-P (CC2652P), mpm-v2 firmware `cb6da60`, unmodified |
| Radios | nRF24L01, CC2500, A7105, CYRF6936 (chip routing in the firmware) | one CC2652P |
| Raw capture after a sync | nRF24L01 24-40 bit address, 32 bytes; CC2500 16/32-bit sync or none, 61 bytes; A7105 32-bit ID, 64 bytes | 1 to 4 byte sync, up to 1400 air bytes |
| Energy survey / trace | CC2500 dBm; nRF24 busy flag; CYRF6936 survey | `rssiscan` 128 us window, `rssitrace` 13 us samples |
| Second-chip checks | A7105 cross-check | none |
| Transmit | not possible in the firmware (guarded) | possible in the bench firmware; refused by the host adapter's guard |
| Validated on hardware | no | the bench was used on hardware for the 18 Dec corpus with the earlier command-line tools; its use through this application is **not** validated |
| Tested here | simulator; historical replay | existing bench emulator (`sim/bench_emulator.py`, SIMULATED) over the real adapter; historical replay of the 18 Dec corpus, which this bench recorded |

## 5. Receive-only enforcement

| Layer | Rule | Verified by |
|---|---|---|
| Firmware image | no radio-control protocol linked; no transmit verb | source, `test_irx4_firmware_sim.py` |
| Firmware register guard | every radio register write and strobe passes an allowlist that refuses transmit states | 4 deliberately broken variants are caught; 4,000-line fuzz: guard 0 |
| Chip models | abort on any transmit strobe, state, FIFO write or PA setting | same test |
| Host allowlist | 11 receive verbs with fixed argument grammar; everything else refused before the port | `test_irx4_link.py` (15 allowed, 44 refused) |
| Identity check | the device must answer `hdng-rx=1 tx=never guard=0` | same test |
| Application | checklist required before a module session; no transmit, bind or replay function exists | `test_app_gui.py` |

**Not verified:** that the real chips behave as the models do. That is what the hardware checklist is for.
