# Minimum hardware validation: Sonoff ZBDongle-P as a passive HOPDIAG instrument

**Nothing in this plan has been run.** Each stage needs the operator's go. Standing rules apply throughout:

- the aircraft's motors are physically disconnected;
- HOPDIAG/V13 throttle interlocks stay in force;
- no automatic flashing;
- the dongle never transmits: the adapter's transmit guard is on and every stage below is receive-only;
- PR #1231, V11, V13 and HOPDIAG 3.4.1 are not modified.

Tools come from the pinned mpm-v2 checkout (`cb6da60`), used unmodified, plus `hopdiag-ng/host/instruments`.

| # | Stage | Operator action | Commands (host) | Pass criterion | Stop if |
|---|---|---|---|---|---|
| 1 | Board identity | Plug the dongle in alone. Read the label/case (ZBDongle-**P**, not -E) | `rom_flash.py --sonoff --info` (enters the ROM boot loader, writes nothing) | USB 10c4:ea60 (CP2102N); chip id / ICEPick id of a CC2652P; flash 352 KB. Recorded with the serial-port id | Not a CP2102N; no ROM boot loader answer (do **not** retry with other tools); not CC2652P |
| 2 | Preserve original firmware | none | `rom_flash.py --sonoff --read zbdongle-p-stock-<date>.bin`, twice | Both reads byte-identical and CRC-checked by the tool; SHA-256 recorded; copies kept in two places (never overwritten: distinct names) | Reads differ |
| 3 | Validate bench firmware | Approve the flash | Build `zbdongle-p-bench.bin` from `cb6da60` (record the SHA-256; compare it with the published sniffer image if obtainable), then `rom_flash.py --sonoff <image>` (CRC-verified write) | `info`: `bench=1 sniffer=13 dev=cc2652p`. Adapter `identify()` passes. Restore drill: optionally flash the stock image back and forth once | Write or verify error: stop, keep the stock image, report |
| 4 | XN297 enhanced reception, known source | IRX4 with **production V13** (normal firmware, not an experiment) binding to the aircraft as usual; dongle 0.3–1 m away | `f35_observe.py bind` setup (`xn 1 1 0 0 1`, `xaddr c7953cbba5`, `ch 28`, `rx 9`), then a second run with `rx 9 fixed` | A0 payloads decode with `crc=ok` and match the known identity of RX 50 (2F 00 6A). Count the aircraft acks (len 0) and the A1 burst. Compare acks heard with `rx 9` vs `rx 9 fixed` (the re-arm question). Then flight: one run per hop channel (21, 68, 52, 36) | No `crc=ok` packets: check trim/foff; do not change any firmware |
| 5 | Passive capture of the stock F35 transmitter | Stock TX + aircraft, bind as normal; IRX4 off | Same bind setup. After the identity is captured, the four flight channel setups from `f35_observe.py flight <A0>` | Bind exchange recorded; flight packets on each hop channel with `crc=ok` | The stock TX not heard at all: the real XN297 differs from the emulation (a finding, not a failure to work around) |
| 6 | Independent reconstruction | none (analysis) | Offline from stage 5 logs | Each item derived from captures alone and compared with prior HOPDIAG evidence: <br>• bind address and channel <br>• identity <br>• flight address with its CRC8 <br>• hop channels and order <br>• packet period <br>• per-channel pair spacing <br>• A0 cadence (15.91 ms in V13) <br>• A1 count <br>• ack timing <br>Every value is labelled measured, derived or not observed | — |
| 7 | Stock vs V13 | Same placement, alternate stock TX and IRX4/V13 on the same aircraft | Stages 4–5 setups, identical durations | Table of differences, each marked as observed / not observed / not covered: <br>• payload fields <br>• periods <br>• order <br>• acks <br>• RSSI <br>• foff | — |
| 8 | Simultaneous active + passive | Only with a separately approved HOPDIAG experiment on the IRX4 (e.g. one already preregistered) | Dongle parked on one channel with the passive guard, IRX4 running the approved HOPDIAG run; clock map fitted from F35 packet counters (`clockmap.py`) | Merged timeline with: <br>• clock map rate (ppm) <br>• residual RMS / max <br>• matched / unmatched counts <br>• observations missing because of channel coverage or resets, stated as missing | Any dongle transmit attempt (guard log) — there should be none |

Each stage records:

- the raw logs (JSON lines with the verbatim bench lines);
- the instrument capability file;
- the mpm-v2 commit;
- the image SHA-256;
- the dongle identity;
- distances;
- the operator's notes.

Results are labelled *hardware-measured on our dongle*, distinct from upstream claims and from simulation.

Open questions this plan answers:

1. Does a real (stock) XN297 decode as the MPM emulation does?
2. Are acks right after a TX packet heard, with variable-length or fixed RX?
3. What residual does a packet-matched clock map reach between the IRX4 and the dongle?
4. Does the stock transmitter's timing match V13's model-derived values?

The last one is a measurement of the stock TX, not a claim about the aircraft.
