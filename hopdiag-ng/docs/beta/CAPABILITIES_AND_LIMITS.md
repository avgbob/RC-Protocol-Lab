# Capabilities and limits (0.1.0-beta)

Verification levels used below: **sim** = simulation-verified, **hist** = verified on historical captures,
**build** = compiled for the module, **hw** = verified on hardware. Nothing in this beta is **hw** for the IRX4 path.

## 1. What the IRX4 can do with existing firmware

| Firmware | Host-controlled raw capture | Notes |
|---|---|---|
| MULTI-Module production firmware | none | XN297Dump (nRF24L01, and CC2500 at 250 kbit/s) prints to the debug port and is driven from the radio; Scanner reports CC2500 RSSI to the radio; protocol receivers output decoded channels only |
| HOPDIAG 3.4.1 | none | F35 transmit diagnostic. It proved the native-USB host link on the operator's module (17 Dec 2026) |

So an IRX4-only instrument needs new firmware. This beta adds one: `firmware/irx4_rx`, receive-only, 25,016 bytes,
built for the module's USB bootloader, **build + sim**, never flashed.

## 2. Capability matrix of the four radio chips (with `firmware/irx4_rx`)

| | nRF24L01 | CC2500 | A7105 | CYRF6936 |
|---|---|---|---|---|
| Status | implemented | implemented | partly implemented | energy survey only |
| Level | sim, build | sim, build | sim (register level), build | sim, build |
| Tunes | 2400–2525 MHz | 2400–2485 MHz | 2400–2484 MHz | 2400–2498 MHz |
| Bit rates | 250k, 1M, 2M | 1.2k to 500k | 500k/n | not used for capture |
| Raw capture | sync = receive address, 24/32/40 bits, up to 32 bytes | 16-bit sync exact (32-bit with equal halves; otherwise last 16 bits), or carrier-sense capture of the burst; up to 61 bytes | 32-bit ID code, up to 64 bytes (firmware command only; the engine does not use it yet) | not possible without the transmitter's DSSS codes; not implemented |
| Blind capture | no | yes, up to 500 kbit/s | no | no |
| Signal level | above/below about −64 dBm | dBm (datasheet offset, ±4 dB typical) | uncalibrated number | uncalibrated number |
| Timestamp | when polling sees the packet, minus payload time | when polling sees the sync flag, or computed from buffer fill | when polling sees packet end | none |
| Timestamp accuracy on hardware | not measured | not measured | not measured | n/a |

Source of the register sequences: DIY-Multiprotocol-TX-Module drivers used on this module family. Whether the
module's antenna switch and receive amplifier settings in the board layer are right for every board revision is
**not verified**.

## 3. What the beta can establish (supported envelope)

- **Blind discovery (sim):** FSK/GFSK links from 1.2 to 500 kbit/s in 2400–2485 MHz: where the energy is, bit rate,
  a sync word, framing with a plain CRC-8/16 (plain, PN9, inverted) or the TI-style FEC (K=3 convolutional, 4×4
  interleave, PN9), a second frame type of the same framing, bytes that follow declared controls, byte roles,
  identities, frame period, hop channels versus off-channel copies, a receiver's own emissions.
- **Historical captures (hist):** the 18 Dec 2026 corpus of the two-motor toy aircraft link replays through the
  same engine inside a collection.
- **Energy and timing only (sim):** anything else in the band. Occupancy and burst timing are inventoried, content
  is not captured.

## 4. What it cannot do, and what would be needed

| Limit | Why | What would lift it |
|---|---|---|
| Blind capture at 1 or 2 Mbit/s | only the nRF24L01 receives those rates and it needs a 24-bit sync | a capture with the XN297 preamble as the sync, or an operator-supplied address (both planned, not in this beta); or an SDR / the ZBDongle-P |
| XN297-scrambled payload decoding inside a collection | the passive engine covers plain CRC and TI FEC | wiring the existing blind XN297 engine (`host/blindrf`, `host/xn297probe`) into collections |
| DSSS links (DSM, Devo, WK, J6Pro) | the CYRF6936 only delivers packets with known codes | code-hypothesis capture from the fingerprint database, as a labelled post-blind step |
| Captures longer than 61 (CC2500) or 32 (nRF24L01) bytes | chip buffers | streamed CC2500 reads (firmware work) |
| Two channels at once | one receiver active at a time | a second instrument |
| Bind and link with different sync words | the engine carries one sync from bind to link | a second sync derivation on the link channels (held-out world H4 shows this limit) |
| Weak off-channel frames in carrier-sense captures | the chip's carrier-sense threshold | hardware calibration of the threshold |
| Levels in dBm on nRF24L01, A7105, CYRF6936 | chips give no calibrated level | calibration against the CC2500 |
| Bands other than 2.4 GHz | hardware | other hardware |

No tool can identify every protocol from finite captures. Outside the envelope the application keeps the raw data,
says what it could not establish and why, and does not guess.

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
