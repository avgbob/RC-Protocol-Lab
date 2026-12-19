# HOPDIAG-NG IRX4 four-chip receive-side discovery audit

Date: 2026-12-19. Read-only source audit. No firmware was flashed, no serial port was opened, nothing was transmitted, and no implementation branch was modified. The sealed acceptance stores were not opened or referenced, so Set 2 stays independent.

## 0. Scope, audited commits, labels

**Question.** For each IRX4 chip (CC2500, NRF24L01+, A7105, CYRF6936), with the Sonoff/CC2652 MPM-v2 bench as an optional instrument, this audit answers:
- what blind discovery is physically possible;
- what existing open-source receivers have demonstrated;
- what needs prior synchronisation or addressing knowledge;
- what HOPDIAG can reuse and what it already implements;
- what is missing, and which limits are hardware and which are software;
- which improvements raise discovery success the most.

| Key | Repository | Ref | Commit |
|---|---|---|---|
| rcpl | avgbob/RC-Protocol-Lab | research/hopdiag-ng-irx4-beta (remote HEAD at audit time; it moved from 0974551) | `23af1fe6bbfa296321a121702c20b5d42d115280` |
| audit | avgbob/RC-Protocol-Lab | research/hopdiag-independent-audit (earlier audits) | `0c3a311b134df31ac0c06f8c405bcead98aff77b` |
| mpm | pascallanger/DIY-Multiprotocol-TX-Module | master (remote HEAD) | `a4c78ca12124577f30b6369b7509590bfd8e283b` |
| bench | raphaelcoeffic/DIY-Multiprotocol-TX-Module | mpm-bench (STM32 bench firmware; the `cca9d64` HOPDIAG cites) | `cca9d649383cbf27cf51d90ca99034e834b5aec2` |
| mpmv2 | raphaelcoeffic/mpmv2 | main (remote HEAD) | `374a1d4efae60e333aa310cce7857b6d252c5fe8` |
| dev | DeviationTX/deviation | master | `330193b9a4185f6a2cdc3af90d654169cd210094` |
| bas | BastilleResearch/nrf-research-firmware | master | `02b84d1c4e59c0fb98263c83b2e7c7f9863a3b93` |
| rfcat | atlas0fd00m/rfcat | master | `061805176ada41b7ac7c4649b140c0911db31251` |

Citations are written `key@short path:Lstart-Lend` and resolve against the commit in this table. Every citation in this file and in `irx4_rx_reuse_matrix.json` was checked to exist at that commit (section 12).

**Epistemic labels.**
- **source-derived**: read in the cited code, or in the register usage and comments of that code. This audit ran none of it. The chip datasheets were not re-read independently. Register facts are cited only where the code encodes them.
- **simulated**: exercised only by HOPDIAG simulation, emulation or replay.
- **hardware-validated (upstream-reported)**: measured on real hardware and reported in the cited upstream document. The key new source is `mpmv2@374a1d4 docs/interop-results.md:L1-L18`. It reports over-the-air tests between a CC2652 and *"the chips of a 4-in-1 MULTI-Module (iRangeX IRX4 Lite with the bench firmware)"*, October 2026. Its "CC2652 -> MPM" columns are receive measurements made on IRX4-class chips. HOPDIAG has not reproduced them.
- **hardware-validated (HOPDIAG)**: no irx4_rx capability is in this class at `23af1fe` (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/irx4_rx.ino:L10-L10`, `rcpl@23af1fe hopdiag-ng/docs/ROADMAP.md:L29-L30`).

**Not repeated.** The following are referenced, not redone:
- STM32/USB/bootloader/build compatibility (`audit@0c3a311 research/HOPDIAG_INDEPENDENT_AUDIT/HOPDIAG_RX_FIRMWARE_COMPATIBILITY_INVESTIGATION.md:L51-L173`).
- The roadmap-delta four-chip obstacle table (`audit@0c3a311 research/HOPDIAG_INDEPENDENT_AUDIT/HOPDIAG_ROADMAP_DELTA_AUDIT.md:L118-L137`).
- The capability-level mpm-bench comparison (`rcpl@23af1fe hopdiag-ng/docs/upstream/MPM_BENCH_REUSE.md:L31-L38`).
- The per-chip status of the roadmap (`rcpl@23af1fe hopdiag-ng/docs/ROADMAP.md:L63-L70`).

This audit adds line-level evidence, upstream hardware measurements of IRX4-class receive, defects visible only at line level, and an implementation-ready reuse matrix.

**Errata to the earlier roadmap-delta audit (0c3a311).**
1. `audit@0c3a311 research/HOPDIAG_INDEPENDENT_AUDIT/HOPDIAG_ROADMAP_DELTA_AUDIT.md:L123-L123` lists CC2500 `rxraw` at "250k/1M/2M". The CC2500 path accepts 1.2–500 kbit/s only (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L182-L182`). 1 and 2 Mbit/s exist only on the nRF24L01+.
2. `audit@0c3a311 research/HOPDIAG_INDEPENDENT_AUDIT/HOPDIAG_ROADMAP_DELTA_AUDIT.md:L126-L126` calls the CYRF6936 "energy survey only". This is superseded by `preset dsmbind` (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L323-L396`).

## 1. Headline findings

1. **Upstream hardware evidence of IRX4-class receive exists for all four chips with known parameters**, on an IRX4 Lite running the mpm-bench firmware (`mpmv2@374a1d4 docs/interop-results.md:L1-L18`):
   - CC2500, 18 PHYs: `mpmv2@374a1d4 docs/interop-results.md:L324-L349`;
   - A7105, 11 setups: `mpmv2@374a1d4 docs/interop-results.md:L402-L430`;
   - CYRF6936, DSM/Devo/J6Pro/WK2x01/Scorpio/Kyosho3/Traxxas/WFLY/MLINK/Losi: `mpmv2@374a1d4 docs/interop-results.md:L537-L565`;
   - nRF24L01 at 1 and 2 Mbit/s with known addresses: `mpmv2@374a1d4 docs/interop-results.md:L20-L56`;
   - XN297 modes: `mpmv2@374a1d4 docs/interop-results.md:L304-L314`.

   This is upstream-reported evidence about the chips and register recipes. It is not evidence about irx4_rx.
2. **Two line-level defects in irx4_rx would corrupt evidence once on hardware** (both P0, effort XS):
   - **RX-03.** The CYRF6936 receives at about 2401.2 + n MHz with `RX_CFG` 0x4A (`mpmv2@374a1d4 docs/interop-results.md:L572-L576`). irx4_rx programs 0x4A and labels the channel 2400 + n (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L371-L372`, `rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L566-L566`).
   - **RX-04.** The A7105 `MODE` register reads as "packet received" for about 100 µs after the RX strobe (`bench@cca9d64 Multiprotocol/_Bench.ino:L96-L96`, `bench@cca9d64 Multiprotocol/_Bench.ino:L724-L737`). irx4_rx reads it immediately after its own re-arm and ignores the CRC flag (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L308-L321`).
3. **CC2500 frequency offset is the largest adaptive-receive gap.** irx4_rx fixes `FSCTRL0` at 0 and never reads `FREQEST` (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L215-L215`, `rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L247-L256`). Upstream, FrSky D8 on an IRX4-Lite CC2500 gets 90–100% with the 35 kHz board offset left uncorrected and 99.6–100% once trimmed (the trim was applied on the CC2652 side; on a receiver-only IRX4, `FSCTRL0` is the matching lever) (`mpmv2@374a1d4 docs/interop-results.md:L332-L355`). MULTI already ships a coarse/fine `FSCTRL0` search (`mpm@a4c78ca Multiprotocol/FrSky_Rx_cc2500.ino:L428-L495`), and the mpm-bench follows `FREQEST` (`bench@cca9d64 Multiprotocol/_Bench.ino:L1140-L1173`). A per-packet `foff` is also a transmitter feature that separates co-channel emitters.
4. **The CYRF6936 is less code-limited than the earlier audits assumed.**
   - DSM data codes follow from the channel (PN row) plus one of 8 SOP columns (`mpm@a4c78ca Multiprotocol/DSM.ino:L110-L137`, `mpm@a4c78ca Multiprotocol/DSM_cyrf6936.ino:L627-L628`). That makes at most 16 hypotheses per channel with RX CRC disabled.
   - Devo has 10 SOP rows with the chip's default data code (`mpm@a4c78ca Multiprotocol/CYRF6936_SPI.ino:L307-L332`, `mpm@a4c78ca Multiprotocol/Devo_cyrf6936.ino:L330-L333`, `mpmv2@374a1d4 docs/interop-results.md:L602-L603`).

   No open-source code was found that runs this as a blind probe. The schedule is source-derived; reception with the right codes is hardware-validated (upstream-reported).
5. **The A7105 is reachable with a short ID list.** The FlySky/AFHDS2A family uses `0x5475C52A` for bind and data (`mpm@a4c78ca Multiprotocol/A7105_SPI.ino:L408-L417`; no `A7105_WriteID` call in the FlySky or AFHDS2A drivers, see section 12 grep). Hubsan, Height, Pelikan, WFLY2-bind and Kyosho-bind IDs are fixed constants too (`mpm@a4c78ca Multiprotocol/A7105_SPI.ino:L358-L409`, `mpm@a4c78ca Multiprotocol/WFLY2_a7105.ino:L326-L326`, `mpm@a4c78ca Multiprotocol/Kyosho_a7105.ino:L212-L212`). Upstream also measured that with the 90 kHz board offset left uncorrected (upstream applied `trim 90` on the CC2652 side), the IRX4-Lite A7105 loses 25–45% at 500 kbit/s and that ID tolerance ETH 1–3 roughly halves missing packets (`mpmv2@374a1d4 docs/interop-results.md:L438-L441`, `mpmv2@374a1d4 docs/interop-results.md:L491-L493`). irx4_rx uses the FLYSKY table with ETH 0 and has no trim (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L265-L306`).
6. **NRF24L01+ blind 1M/2M exists only in source.** The preamble-address method is the 2-byte address `AA 00` with `SETUP_AW`=0, plus a host CRC search with a 1-bit shift retry (`bas@02b84d1 src/radio.c:L9-L46`, `bas@02b84d1 src/radio.c:L280-L343`, `bas@02b84d1 src/radio.h:L98-L98`). The XN297 variant uses the fixed preamble `0x710F55` (`mpm@a4c78ca Multiprotocol/XN297Dump_nrf24l01.ino:L45-L177`). This is the only IRX4 route to blind 1M/2M. irx4_rx accepts the 16-bit address only as "experimental", and the host refuses it by default (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L133-L142`, `rcpl@23af1fe hopdiag-ng/host/irx4/instrument.py:L16-L19`). The Bastille code targets the nRF24LU1+, which has the same RF core. No examined repository shows the method on an nRF24L01+, so it is source-derived only.
7. **Board limit: one antenna path at a time.** The RF switch connects one chip at a time (`mpm@a4c78ca Multiprotocol/Multiprotocol.ino:L1172-L1186`, `rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/irx4_rx.ino:L64-L71`). Parallel multi-chip scanning on one IRX4 is not a physical option. Use time-multiplexing, and use the CC2652 as the concurrent second receiver.

## 2. Board- and link-level facts (all chips)

| Fact | Evidence | Label |
|---|---|---|
| One RF switch: CC2500 = PE2, nRF = PE1, CYRF = PE1+PE2, A7105 = neither | `mpm@a4c78ca Multiprotocol/Multiprotocol.ino:L1172-L1186`; `rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/irx4_rx.ino:L64-L71` | source-derived |
| irx4_rx polls the radios; the board layer uses no radio IRQ/GDO pins | `rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/irx4_rx.ino:L15-L23`; `rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L599-L614` | source-derived |
| One acquisition at a time (`busy: stop first`) | `rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L475-L475` | source-derived |
| Non-blocking 2 KB USB ring, whole-line drops counted in bytes | `rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/irx4_rx.ino:L77-L99` | simulated (ring HW-proven in HOPDIAG 3.x per `rcpl@23af1fe hopdiag-ng/docs/ROADMAP.md:L55-L55`) |
| Blocking `Serial.write` caused runs of lost packets on the IRX4 Lite bench; fixed upstream with a RAM ring | `mpmv2@374a1d4 docs/interop-results.md:L688-L698` | hardware-validated (upstream-reported) |
| Host maps engine requests to chips and states each limit | `rcpl@23af1fe hopdiag-ng/host/irx4/instrument.py:L1-L24` | simulated |

## 3. CC2500

**3.1 Physically possible.**
- **Modulation and rate.** 2-FSK, GFSK and MSK (MSK sent as 2-FSK) at 1.2–500 kbit/s (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L182-L182`; `mpmv2@374a1d4 src/core/bench.c:L824-L933`; `mpmv2@374a1d4 docs/interop-results.md:L357-L361`).
- **Channel plan.** Any base plus n × spacing (`mpmv2@374a1d4 src/core/bench.c:L1553-L1564`). The channel filter goes up to about 812 kHz (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L192-L196`).
- **Levels and sync.** RSSI comes in 0.5 dB steps (`mpm@a4c78ca Multiprotocol/Scanner_cc2500.ino:L82-L94`). Sync modes are none, carrier-sense, 15/16, 16/16 and 30/32 (`rfcat@0618051 rflib/const.py:L143-L150`). The correlator is 16-bit, or 32-bit with repeated halves (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L208-L212`).
- **FIFO.** 64 bytes, i.e. 61 bytes plus 2 status bytes per capture (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L184-L187`). Longer chip streams need chunked re-sync (`mpmv2@374a1d4 docs/interop-results.md:L395-L400`).
- **Frequency offset.** Per-packet estimate in `FREQEST` and correction in `FSCTRL0` (`bench@cca9d64 Multiprotocol/_Bench.ino:L1144-L1144`, `mpm@a4c78ca Multiprotocol/CC2500_SPI.ino:L167-L174`). One `FSCTRL0` step is FXOSC/2^14, about 1.59 kHz (`mpmv2@374a1d4 src/mpm/multi/cc2500.c:L168-L168`).
- **Optional framing.** Whitening, FEC and CC2400 CRC (`mpmv2@374a1d4 docs/interop-results.md:L363-L373`).

Blind bit-level capture is possible either with carrier-sense and no sync, or with preamble words as sync. Bit alignment, rate, deviation, filter and offset must still be searched.

**3.2 Demonstrated.**
- MULTI FrSky receiver: cycles five PHY formats at an 18 ms dwell with CRC/ID acceptance, sweeps the frequency offset, binds, then follows hops with timeout skips (`mpm@a4c78ca Multiprotocol/FrSky_Rx_cc2500.ino:L121-L160`, `mpm@a4c78ca Multiprotocol/FrSky_Rx_cc2500.ino:L428-L615`). source-derived.
- MULTI scanner: per-channel FSCAL1 pre-calibration and 90 µs lock (`mpm@a4c78ca Multiprotocol/Scanner_cc2500.ino:L20-L146`). source-derived.
- XN297 at 250 kbit/s on the CC2500. The XN297 address becomes SYNC1/SYNC0 plus ADDR (`mpm@a4c78ca Multiprotocol/XN297_EMU.ino:L104-L111`, `mpm@a4c78ca Multiprotocol/XN297_EMU.ino:L152-L160`, `mpm@a4c78ca Multiprotocol/XN297_EMU.ino:L366-L378`). Measured on IRX4 Lite: `mpmv2@374a1d4 docs/interop-results.md:L311-L311` (hardware-validated, upstream-reported).
- XN297Dump's CC2500 sub-mode only uses fixed, known addresses and is not blind (`mpm@a4c78ca Multiprotocol/XN297Dump_nrf24l01.ino:L777-L889`).
- mpm-bench T-FHSS follower: hop following with `FREQEST` AFC, applied only after lock (`bench@cca9d64 Multiprotocol/_Bench.ino:L837-L861`, `bench@cca9d64 Multiprotocol/_Bench.ino:L1131-L1180`). source-derived.
- IRX4-Lite CC2500 receive of 18 PHYs (`mpmv2@374a1d4 docs/interop-results.md:L324-L349`). hardware-validated (upstream-reported).
- Corona V2 register values freeze the AGC so that nothing is received at about −18 dBm (`mpmv2@374a1d4 docs/interop-results.md:L375-L377`). AGC settings are therefore discovery parameters.

**3.3 Needs prior knowledge.** Rate, deviation and filter are searchable (RX-11). A sync word is needed only for exact framing; `sync none` and preamble words avoid it. Frequency offset matters for narrow PHYs (RX-02). The channel plan matters only for following hops (RX-19).

**3.4 Reusable algorithms.**
- `FSCTRL0` coarse/fine/centre search (RX-02) and `FREQEST` follow (RX-01/02).
- Format cycling with CRC acceptance (RX-11).
- FSCAL1 pre-calibration (RX-13).
- lowball ladder and sync identification from preambles (`rfcat@0618051 rflib/chipcon_nic.py:L1244-L1370`, `rfcat@0618051 rflib/bits.py:L146-L146`; RX-12).
- `MARCSTATE`-before-`RXBYTES` ordering (`bench@cca9d64 Multiprotocol/_Bench.ino:L653-L690`; RX-20).
- Chunked re-sync for streams longer than the FIFO (`mpmv2@374a1d4 docs/interop-results.md:L395-L400`).

**3.5 HOPDIAG implemented (23af1fe, simulated).**
- Firmware:
  - energy survey (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L554-L569`);
  - burst trace (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L571-L586`);
  - raw capture with a 16 or 32-bit sync, or with carrier-sense when there is no sync (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L178-L262`);
  - sync-time stamp from `PKTSTATUS` (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L242-L245`);
  - overflow re-arm (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L248-L248`).
- Host:
  - energy, airtime, rate and sync stages (`rcpl@23af1fe hopdiag-ng/host/passive/engine.py:L223-L355`);
  - airtime prior (`rcpl@23af1fe hopdiag-ng/host/blindrf/session.py:L164-L191`).

**3.6 Missing.** RX-01 (FREQEST/LQI), RX-02 (offset search), RX-11 (IRX4 rate grid), RX-12 (programmed carrier-sense threshold), RX-13 (fast retune), RX-19 (fractional plan), RX-20 (variable length).

**3.7 Hardware vs software limits.**

| Hardware | Software |
|---|---|
| ≤ 500 kbit/s; ≤ 812 kHz filter; 64-byte FIFO; one 16-bit correlator; FOCCFG pull-in window | No offset trim or AFC; `FREQEST`/LQI not read; carrier-sense threshold not programmed (`AGCCTRL1` = 0x00, `rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L226-L226`); 900 µs retune; MPM-v2-centric rate grid; fixed 1 MHz plan; fixed length only |

**3.8 Greatest gains.** RX-02 together with RX-01, then RX-11, then RX-13.

## 4. NRF24L01+

**4.1 Physically possible.**
- **PHY.** GFSK at 250k/1M/2M only (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L127-L127`; `mpm@a4c78ca Multiprotocol/NRF24l01_SPI.ino:L140-L140`). Channels 0–125 at 1 MHz (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L128-L128`).
- **Addressing.** 3–5-byte addresses. 2 bytes needs `SETUP_AW`=0, which the datasheet calls illegal according to the code comment (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L134-L135`; `bas@02b84d1 src/radio.c:L94-L99`).
- **Payload and status.** Payload window 1–32 bytes, CRC off (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L136-L144`). RPD is a 1-bit flag at about −64 dBm (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L169-L169`). The 3-deep FIFO is visible through the `queued` flag (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L157-L175`).
- **What blind means here.** The only blind route is the preamble-address method. The nRF has no carrier-sense capture and no level reading.

**4.2 Demonstrated.**
- XN297Dump AUTO (`mpm@a4c78ca Multiprotocol/XN297Dump_nrf24l01.ino:L284-L642`):
  - phase 1 sweeps rate × channel;
  - phase 2 locks the address and counts packets per channel, keeping channels with at least 2/3 of the maximum;
  - phase 3 measures the reference-to-channel minimum transit time to get the hop order;
  - phase 4 prints only payloads that change.

  It uses a 0.5 µs TIMER2 with an overflow count (`mpm@a4c78ca Multiprotocol/XN297Dump_nrf24l01.ino:L179-L186`). source-derived. ROADMAP records an operator's physical AUTO session on 19 Dec, but those recordings are not in the repository (`rcpl@23af1fe hopdiag-ng/docs/ROADMAP.md:L8-L14`), so it is not counted here as hardware validation.
- Bastille promiscuous ESB with an `AA 00` address, a CRC check and a 1-bit shift retry (`bas@02b84d1 src/radio.c:L9-L46`, `bas@02b84d1 src/radio.c:L280-L343`). source-derived; written for the nRF24LU1+.
- Deviation XN297 dump: the scan stops on the first valid CRC (`dev@330193b src/protocol/xn297dump_nrf24l01.c:L162-L190`). source-derived.
- MULTI Bayang receiver: zero bind address, then the TX address taken from the bind packet (`mpm@a4c78ca Multiprotocol/Bayang_Rx_nrf24l01.ino:L30-L36`, `mpm@a4c78ca Multiprotocol/Bayang_Rx_nrf24l01.ino:L112-L150`). source-derived.
- IRX4-Lite nRF24L01 receiving known addresses at 1M/2M and XN297 modes (`mpmv2@374a1d4 docs/interop-results.md:L20-L56`, `mpmv2@374a1d4 docs/interop-results.md:L304-L314`). hardware-validated (upstream-reported).

**4.3 Needs prior knowledge.**
- Rate: three options, cheap to sweep.
- At least 2 address bytes: preamble plus one noise or prefix byte (RX-09).
- Format and CRC: searched on the host.
- Payloads longer than the 32-byte window are cut.

**4.4 Reusable algorithms.**
- Preamble-address capture with host CRC/length/scramble/enhanced search (RX-09).
- AUTO channel-set and hop-order primitives (RX-10).
- Bind-address-to-link transition, Bayang style (RX-16).

**4.5 HOPDIAG implemented.**
- `rxraw` with a 24–40-bit sync as address, RPD and queued flags (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L124-L175`).
- XN297 decoding on the host (`rcpl@23af1fe hopdiag-ng/docs/ROADMAP.md:L68-L68`).
- 8/16-bit refusal by default (`rcpl@23af1fe hopdiag-ng/host/irx4/instrument.py:L16-L19`).
- The XN297 family test is refused by the generic engine (`rcpl@23af1fe hopdiag-ng/host/passive/engine.py:L289-L290`).

**4.6 Missing.** RX-09 (blind 1M/2M) and RX-10 (in-firmware channel set and hop order).

**4.7 Hardware vs software limits.**

| Hardware | Software |
|---|---|
| Address ≥ 2 bytes (2 is undocumented); 32-byte payload window; RPD only; three fixed rates | Experimental 2-byte path off; no host ESB/XN297 search on IRX4 captures; no in-firmware AUTO phases |

**4.8 Greatest gains.** RX-09, then RX-10.

## 5. A7105

**5.1 Physically possible.**
- **PHY.** 2-FSK (the A7105 sends without a Gaussian filter, `mpmv2@374a1d4 docs/interop-results.md:L461-L462`) at 500/n kbit/s (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L282-L282`; `mpmv2@374a1d4 docs/interop-results.md:L414-L419`). Channels are 500 kHz `PLL_I` steps (`mpmv2@374a1d4 src/core/bench.c:L807-L808`).
- **Framing.** 32-bit ID correlator with ETH error tolerance (`mpmv2@374a1d4 docs/interop-results.md:L491-L493`). CRC and FEC are selectable in `CODE_I`. The FIFO is 64 bytes (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L284-L287`).
- **Levels and tuning.** RSSI is uncalibrated (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L415-L415`; `mpm@a4c78ca Multiprotocol/AFHDS2A_Rx_a7105.ino:L198-L199`). The crystal is about 90 kHz (37 ppm) off on the measured module (`mpmv2@374a1d4 docs/interop-results.md:L438-L441`).
- **Not available.** Direct/bit-stream mode, because GIO1/GIO2 drive the RF switch (`mpm@a4c78ca Multiprotocol/A7105_SPI.ino:L72-L94`).
- **What blind means here.** Energy only. Packets require an ID from a catalogue, or one derived by another chip.

**5.2 Demonstrated.**
- MULTI AFHDS2A receiver: alternates two bind channels, takes the hop table from bind, reads RSSI (`mpm@a4c78ca Multiprotocol/AFHDS2A_Rx_a7105.ino:L105-L150`). source-derived.
- Hubsan: the ID comes from the bind packet (`mpm@a4c78ca Multiprotocol/Hubsan_a7105.ino:L355-L355`). source-derived.
- IRX4-Lite A7105 receive with the protocols' IDs and tables, plus the effects of trim and ETH (`mpmv2@374a1d4 docs/interop-results.md:L404-L441`, `mpmv2@374a1d4 docs/interop-results.md:L474-L493`, `mpmv2@374a1d4 docs/interop-results.md:L980-L983`). hardware-validated (upstream-reported). Upstream notes that most transmit tables do not receive, so the AFHDS2A table is the receive base (`mpmv2@374a1d4 docs/interop-results.md:L414-L419`).
- mpm-bench A7105 receive: 100 µs settle and CRC from `MODE` (`bench@cca9d64 Multiprotocol/_Bench.ino:L724-L737`). source-derived.

**5.3 Needs prior knowledge.** The 32-bit ID, the rate (from a small set), CRC/FEC settings and the frequency offset.

**5.4 Reusable algorithms.**
- ID catalogue × rate probe with ETH and trim (RX-08).
- Settle guard and CRCF reporting (RX-04).
- Bind-to-link with ID or hop table taken from bind (RX-16).

**5.5 HOPDIAG implemented.**
- Exact-ID `rxraw` with the FLYSKY table (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L264-L321`).
- Second-chip confirmation stage on the host (`rcpl@23af1fe hopdiag-ng/host/passive/extra_stages.py:L116-L160`).

**5.6 Missing.** RX-04, RX-08, and the AFC loop (RX-22, optional).

**5.7 Hardware vs software limits.**

| Hardware | Software |
|---|---|
| No promiscuous mode; 32-bit ID; no direct mode on this board; RSSI uncalibrated | ETH 0; no LO trim; no ID catalogue; no settle guard; CRCF ignored |

**5.8 Greatest gains.** RX-04 (cheap correctness), then RX-08.

## 6. CYRF6936

**6.1 Physically possible.**
- **PHY and framing.** DSSS at 1 Mchip/s with 32/64-chip codes, SDR/8DR, SOP codes, a length field, CRC16 with a seed, and a 16-chip preamble pattern (`mpmv2@374a1d4 docs/interop-results.md:L586-L603`).
- **Channels and buffer.** Channels 0–98 (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L362-L362`). Receive frequency is about 2401.2 + n MHz with `RX_CFG` 0x4A (`mpmv2@374a1d4 docs/interop-results.md:L572-L576`). The buffer is 16 bytes (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L388-L393`).
- **Levels.** 5-bit RSSI (`mpm@a4c78ca Multiprotocol/CYRF6936_SPI.ino:L278-L286`) and an LNA/attenuator ladder (`dev@330193b src/protocol/scanner_cyrf6936.c:L63-L71`).
- **What blind means here.** No packet without the right code, except DSM bind frames, which use a public code (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L323-L330`).

**6.2 Demonstrated.**
- MULTI DSM receiver (`mpm@a4c78ca Multiprotocol/DSM_Rx_cyrf6936.ino:L228-L290`, `mpm@a4c78ca Multiprotocol/DSM_Rx_cyrf6936.ino:L330-L355`):
  - bind frame, then MFG ID;
  - `sop_col` and seed derived from the ID;
  - DSMX hop table, or a DSM2 channel scan.

  source-derived.
- mpm-bench `preset dsm`/`dsmbind` receive (`bench@cca9d64 Multiprotocol/_Bench.ino:L1468-L1492`). source-derived.
- IRX4-Lite CYRF6936 receive of DSM data with other codes, Devo, and eight more framings (`mpmv2@374a1d4 docs/interop-results.md:L539-L565`). hardware-validated (upstream-reported).
- Deviation CYRF scanner: EMA plus peak, randomised sampling, LNA/attenuator (`dev@330193b src/protocol/scanner_cyrf6936.c:L41-L112`). source-derived.

**6.3 Needs prior knowledge.** SOP and data codes, and for CRC also the seed. For DSM, the codes reduce to the channel plus one of 8 columns. For Devo, one of 10 rows (RX-06/07). With RX CRC disabled (`RX_OVERRIDE` 0x14 as in `mpm@a4c78ca Multiprotocol/DSM.ino:L84-L84`), no seed is needed to capture.

**6.4 Reusable algorithms.**
- DSM/Devo code-bank probe (RX-06/07).
- DSM bind-to-data derivation (RX-16).
- RSSI scanner statistics and the gain ladder (RX-14).

**6.5 HOPDIAG implemented.**
- Energy survey and `dsmbind` capture with RXE handling and RXOW before the read (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L323-L396`).
- Host DSM-bind checks (simulated).

**6.6 Missing.** RX-03 (frequency label), RX-06, RX-07.

**6.7 Hardware vs software limits.**

| Hardware | Software |
|---|---|
| A code is needed to correlate; 16-byte buffer (longer frames need streaming); 5-bit RSSI; no demonstrated GFSK receive | No code loader beyond dsmbind; no catalogue probe; 2400 + n labelling; receive errors counted only in aggregate |

**6.8 Greatest gains.** RX-03 (cheap), then RX-06, then RX-07.

## 7. The seven priority areas

| Area | Highest-yield items | Notes |
|---|---|---|
| Adaptive receive settings | RX-02, RX-08 (ETH, trim), RX-12, RX-11 | Upstream shows offset, ETH and AGC values change reception on IRX4-Lite chips |
| Channel discovery | RX-03, RX-13, RX-14, RX-10, RX-17, RX-19 | One antenna path: time-multiplex chips; CC2652 runs concurrently |
| Bitrate detection | RX-11 (CC2500 grid), RX-09 (nRF 3-rate sweep with CRC search) | Keep HOPDIAG's airtime prior (`rcpl@23af1fe hopdiag-ng/host/blindrf/session.py:L164-L191`) and replace its rate list with an IRX4 grid |
| Capture quality | RX-05, RX-04, RX-01, RX-20 | Separate loss causes in-stream; CRC verdicts where chips have them |
| Timing measurement | RX-15, RX-10 | Declare the timestamp reference per chip; heartbeat for wrap and gaps |
| Bind-to-link transitions | RX-16, RX-06, RX-08 | Firmware-side alternation and arm-on-match; family code and ID catalogues |
| Unknown vs known families | RX-18, RX-01 (foff as identity), RX-11 | Signatures as likelihood terms against an explicit open-set null |

## 8. Optional CC2652 (Sonoff / MPM-v2) vs IRX4 coverage

| Need | IRX4 alone | CC2652 adds | Evidence |
|---|---|---|---|
| nRF 2 Mbit/s | Native nRF (known address: upstream-validated; blind: RX-09, source-derived) | BLE 2M PHY receive | `mpmv2@374a1d4 docs/interop-results.md:L20-L31`, `mpmv2@374a1d4 docs/interop-results.md:L147-L160` |
| CYRF DSSS, known codes | Native correlator (RX-06/07) | Software framing of the same formats | `mpmv2@374a1d4 docs/interop-results.md:L539-L565` |
| Preamble-less DSSS, unknown codes | Not possible on the CYRF without a code | Raw-capture despreading and code learning | `mpmv2@374a1d4 src/core/bench_fhss.c:L253-L330` (source-derived) |
| Per-packet frequency offset | CC2500 only, via RX-01 | All PHYs (`foff`), autotrim | `mpmv2@374a1d4 src/core/bench.c:L171-L176`, `mpmv2@374a1d4 src/core/bench.c:L1522-L1540`, `mpmv2@374a1d4 docs/interop-results.md:L944-L990` |
| Timestamps | Polled `micros()` | RF-core timer at sync | `mpmv2@374a1d4 src/core/bench.c:L171-L172` |
| Concurrent reception | One chip at a time | A second, simultaneous receiver; also checks that the IRX4 emits nothing | `rcpl@23af1fe hopdiag-ng/docs/ROADMAP.md:L76-L78` |
| Native A7105 / CC2500 quirks (MSK deviation, CC2400 CRC, ID tolerance) | Native | Emulated framings | `mpmv2@374a1d4 docs/interop-results.md:L357-L373` |

The upstream CC2652 numbers come from a LaunchPad (CC2652R1) and the MPM v2 board (CC2652RB) (`mpmv2@374a1d4 docs/interop-results.md:L17-L18`, `mpmv2@374a1d4 docs/interop-results.md:L659-L664`), not from the ZBDongle-P. The ZBDongle-P has a board port (`mpmv2@374a1d4 src/boards/zbdongle_p/board.h:L1-L1`). Treat the CC2652 claims as upstream-validated on sibling boards only.

## 9. Implementation-ready sketches for the P0 items (receive-only)

All of these stay inside the existing transmit guard (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L37-L92`). None needs a transmit register or strobe.

**RX-01: extended @raw line (CC2500).**
```
@raw <t_us> <ch> <hex> rssi=<dBm> lqi=<0..127> crc=<ok|bad|-> foff=<FREQEST as int8> fsctrl0=<int8>
```
Read `FREQEST` (0x32 status) before re-arming. The appended LQI byte is `pkt[raw_len+1]` (bit 7 = CRC_OK when CRC is enabled). On the host, add `foff` and `lqi` medians to `family_features` (`rcpl@23af1fe hopdiag-ng/host/passive/emitters.py:L202-L213`). Emitters whose foff medians differ by more than three robust spreads are separate.

**RX-02: offset search (CC2500), after** `mpm@a4c78ca Multiprotocol/FrSky_Rx_cc2500.ino:L428-L495`.
```
for f in -127..127 step 10:  set FSCTRL0=f; dwell D; if accepted(frame): lo_seed=f; break
lo = descend from lo_seed by 1 until not accepted;  hi = ascend by 1 until not accepted
trim = (lo+hi)/2; report window [lo,hi]; then optional follow: trim8 += 2*FREQEST; trim=(trim8+4)>>3 (only after lock)
accepted = CRC ok, or a host-declared structure test (fixed header/length) when CRC is unknown
```
Choose dwell D from the measured burst period (`rssitrace`), at least two periods.

**RX-03: frequency label.** Emit `freq_khz` per line from a per-chip map: CC2500 2400000 + 999.75·n (CHANNR = 3n); nRF 2400000 + 1000·n; A7105 2400000 + 500·PLL_I; CYRF ≈ 2401200 + 1000·n with `RX_CFG` 0x4A. Keep `ch` as the chip register value. Verify against the CC2500 on one transmitter at M2.

**RX-04: A7105 poll.**
```
if micros()-armed_at < 100: return
mode = rd(0x00); if mode & 0x01: return
emit @raw ... crc=(mode&0x20 ? bad : ok) lvl=<0x1D>; re-arm; armed_at = micros()
```

**RX-05: quality lines.** Every 250 ms, and at `stop`:
```
@stat <t_us> seq=<line seq> raw=<n> below=<n> timeout=<n> rxerr=<n> crcbad=<n> ovf=<n> usbdrop_lines=<n> usbdrop_bytes=<n>
```
Number every output line, so the host can count gaps without counter arithmetic.

**RX-06: DSM code probe (CYRF6936), after** `mpm@a4c78ca Multiprotocol/DSM.ino:L110-L137`.
```
for ch in energy candidates (CYRF channel numbers):
  for dsmx in (0,1):
    row = dsmx ? (ch-2)%5 : ch%5          # DSM_get_pn_row
    for col in 0..7:
      SOP  = DSM_read_code(row, col)       # same row convention as DSM_read_code (row-1, row 0 -> 4)
      DATA = DSM_read_code(row, 7-col) ++ DSM_read_code(row, 8-col)
      load DSM_data_vals framing (SOP on, length on) with RX CRC disabled; dwell >= 2 x measured revisit interval
      keep hypotheses whose frames have consistent length and stable header bytes; then confirm with CRC seed from frame ID
```
At most 16 hypotheses per channel. The firmware needs one new receive-only command, `cyrf <sop16hex> <data32hex> [sdr] [len] [crc] [seed]`, with the existing guard on registers 0x01/0x02/0x20/0x0F.

**RX-08: A7105 ID probe.**
```
ids   = [5475C52A, 55201041, 25A53C45, 06230623, 50FFFFFE, AF00FF00]
rates = family rates of each id (500k, 250k, 100k; 125k Pelikan option)
for id, rate: load AFHDS2A RX table + DATA_RATE + CODE_I(crc,fec) + ETH=1..3; for trim in (0,+35,+70,+90 kHz): dwell; accept on CRC
```
Report `crc`, the trim window and `lvl`.

**RX-09: nRF preamble-address capture.** Set `SETUP_AW`=0 with the 2-byte address of `bas@02b84d1 src/radio.h:L98-L98`, in the byte order of `bas@02b84d1 src/radio.c:L94-L99`. irx4_rx writes `sync[n-1]` first (`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L138-L140`), so the host hex must be byte-reversed. Check this in simulation first. Use a 32-byte payload and no CRC, at each of 250k/1M/2M. The host runs the ESB check (`bas@02b84d1 src/radio.c:L297-L343`) and the XN297 check (`mpm@a4c78ca Multiprotocol/XN297Dump_nrf24l01.ino:L73-L177`) on each capture, at bit offsets 0 and 1. A hit gives the address and length; the next step is an exact-address `rxraw`.

**Reference checks (simulated, before hardware).**
1. The A7105 model returns `MODE` bit 0 = 0 for 100 µs after the strobe. Expect zero @raw lines with no packet (RX-04).
2. With DSM frames synthesised for `(row, col)`, only the matching hypothesis yields frames (RX-06).
3. With ESB frames at a random bit phase, the host search recovers the address, length and payload (RX-09).
4. The CYRF label of channel n is 2401.2 + n MHz (RX-03).

## 10. Not found in the examined open source (stated plainly)

- A CYRF6936 GFSK (non-DSSS) receiver. The MULTI GFSK1M path is transmit-only (`mpm@a4c78ca Multiprotocol/CYRF6936_SPI.ino:L348-L387`).
- A blind SOP/data-code search running on a CYRF6936. Only fixed presets and catalogue tables exist. The probe in RX-06/07 is a schedule built from those tables.
- An A7105 promiscuous or ID-less receive.
- nRF24L01+ capture with less than a 2-byte address. Also no in-repo demonstration of the 2-byte method on an nRF24L01+ (as opposed to the nRF24LU1+).
- In-firmware automatic CC2500 rate detection beyond MULTI's FrSky format cycling.
- Simultaneous multi-chip reception on a 4-in-1 module.

## 11. Prioritised reuse matrix

The machine-readable version is `irx4_rx_reuse_matrix.json` (same rows, same citations).

| ID | Pri | Chip(s) | Capability / algorithm | Source reference | HOPDIAG current status (23af1fe) | Hardware vs software limit | Expected discovery impact & effort | Epistemic status |
|---|---|---|---|---|---|---|---|---|
| RX-01 | P0 | CC2500 | Per-packet modem metadata on every @raw line: FREQEST (frequency offset), LQI and the status byte already appended by PKTCTRL1 APPEND_STATUS, in addition to RSSI. | `bench@cca9d64 Multiprotocol/_Bench.ino:L1140-L1173`<br>`bench@cca9d64 Multiprotocol/_Bench.ino:L842-L845`<br>`mpmv2@374a1d4 src/core/bench.c:L171-L176`<br>`mpmv2@374a1d4 src/core/bench.c:L532-L532` | Partial: RSSI from the appended status is emitted; LQI byte read but discarded; FREQEST never read. Emitter features are timing, RSSI and validity only.<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L247-L256`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L149-L155`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L213-L213`<br>`rcpl@23af1fe hopdiag-ng/host/passive/emitters.py:L202-L213` | **HW:** None for the metadata (registers exist; one extra SPI read per packet).<br>**SW:** Not read, not emitted, not used as an emitter or PHY-match feature. | High: a per-emitter crystal-offset feature separates co-channel transmitters (the 033809 failure class) and feeds RX-02; LQI scores rate/deviation hypotheses. Effort XS-S. | source-derived<br>HOPDIAG: simulated (RSSI path only) |
| RX-02 | P0 | CC2500 | Frequency-offset search and tracking: FSCTRL0 coarse sweep (+10 steps) -> fine low/high edge search (+-1) -> centre, accepted on CRC or structure; then FREQEST follow (one quarter of each estimate) once locked. | `mpm@a4c78ca Multiprotocol/FrSky_Rx_cc2500.ino:L428-L495`<br>`mpm@a4c78ca Multiprotocol/CC2500_SPI.ino:L167-L174`<br>`bench@cca9d64 Multiprotocol/_Bench.ino:L1165-L1173`<br>`mpmv2@374a1d4 docs/interop-results.md:L330-L355`<br>`mpmv2@374a1d4 docs/interop-results.md:L960-L988` | Missing: FSCTRL0 fixed at 0, FOCCFG fixed, no trim or AFC command.<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L215-L215`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L225-L225`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L468-L551` | **HW:** FOCCFG pull-in is bounded (about +-BW/4 per the bench comment); narrow filters (FrSky D8 ~135 kHz) need explicit trim.<br>**SW:** No trim parameter, no search, no tracking. | High for narrow CC2500 PHYs: upstream IRX4-Lite measurements show FrSky D8 90-100% vs 99.6-100% and FrSky X LBT 92.5% vs 100% when the 35 kHz offset between the boards is removed (the trim was applied on the CC2652 side; the CC2500's FSCTRL0 fine tune exists for exactly this). Effort S. | hardware-validated (upstream-reported); source-derived<br>HOPDIAG: missing |
| RX-03 | P0 | CYRF6936, Multi-Chip / Host | Per-chip frequency labelling: with RX_CFG 0x4A (FAST_TURN_EN, bit 4 clear) the CYRF6936 receives at about 2401.2 + n MHz (2402 + n with other RX_CFG values); irx4_rx labels every chip's channel n as 2400 + n MHz. | `mpmv2@374a1d4 docs/interop-results.md:L572-L576`<br>`mpmv2@374a1d4 src/core/bench.c:L803-L810` | Defect (source-level): energy survey and dsmbind both program RX_CFG 0x4A, and the survey line prints 2400 + ch for the CYRF6936.<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L371-L372`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L337-L337`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L566-L566`<br>`rcpl@23af1fe hopdiag-ng/host/irx4/instrument.py:L143-L156` | **HW:** The ~1.2 MHz receive offset is chip behaviour (measured upstream).<br>**SW:** Wrong frequency label; cross-chip and cross-instrument channel joins shift by one channel. | High correctness value for hop maps, cross-chip confirmation and Sonoff/IRX4 joins. Effort XS (report freq_khz per chip; host map). | hardware-validated (upstream-reported)<br>HOPDIAG: simulated (label never checked on hardware) |
| RX-04 | P0 | A7105 | RX settle guard (MODE is not valid for ~100 us after the RX strobe and looks like a received packet) and CRC flag from MODE bit 5 (CRCF) on every frame. | `bench@cca9d64 Multiprotocol/_Bench.ino:L96-L96`<br>`bench@cca9d64 Multiprotocol/_Bench.ino:L724-L737` | Defect (source-level): a71_poll reads MODE immediately, including right after its own re-arm; CRCF not reported.<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L308-L321`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L265-L270` | **HW:** None.<br>**SW:** Possible spurious @raw frames (stale FIFO) and no CRC verdict for A7105 frames. | High for capture integrity: spurious frames inflate 'structured yield' and can cause false acceptance. Effort XS. | source-derived<br>HOPDIAG: simulated |
| RX-05 | P0 | Multi-Chip / Host | In-stream capture-quality accounting: distinct counters for below-threshold, timeout/incomplete, CRC or RX error, FIFO overflow and USB-dropped lines; periodic @stat lines with device time and a line sequence number; CRC verdict per frame where the chip has one. | `bench@cca9d64 Multiprotocol/_Bench.ino:L664-L690`<br>`bench@cca9d64 Multiprotocol/_Bench.ino:L704-L720`<br>`bench@cca9d64 Multiprotocol/_Bench.ino:L765-L771`<br>`bench@cca9d64 Multiprotocol/_Bench.ino:L821-L832`<br>`mpmv2@374a1d4 src/core/bench.c:L171-L176`<br>`mpmv2@374a1d4 docs/interop-results.md:L688-L698` | Partial: counters exist but are reported only by 'info'/'stop'; n_drop mixes below-threshold, timeout and CYRF receive errors; usbdrop counts bytes.<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L170-L171`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L248-L260`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L386-L386`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L456-L466`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L473-L473`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/irx4_rx.ino:L87-L92` | **HW:** None.<br>**SW:** Loss is not attributable to cause or to a time window inside a recording. | High for instrument-limitation recognition and repeat decisions (validator dimension D6/D9). Effort S. | source-derived; hardware-validated (upstream-reported)<br>HOPDIAG: simulated |
| RX-06 | P0 | CYRF6936 | DSM2/DSMX data-phase code probing without bind: per channel the PN row follows from the channel (DSM2: ch % 5, DSMX: (ch - 2) % 5) and only the SOP column (0..7, from the transmitter's MFG ID) is unknown, so <= 16 SOP/data-code hypotheses per channel with RX CRC disabled; generic receive-only 'cyrf <sop> <data> [sdr] [len] [crc]' loader. | `mpm@a4c78ca Multiprotocol/DSM.ino:L110-L137`<br>`mpm@a4c78ca Multiprotocol/DSM.ino:L57-L64`<br>`mpm@a4c78ca Multiprotocol/DSM.ino:L87-L95`<br>`mpm@a4c78ca Multiprotocol/DSM_cyrf6936.ino:L627-L628`<br>`mpm@a4c78ca Multiprotocol/DSM_Rx_cyrf6936.ino:L330-L355`<br>`bench@cca9d64 Multiprotocol/_Bench.ino:L1468-L1492`<br>`mpmv2@374a1d4 src/core/bench.c:L74-L83`<br>`mpmv2@374a1d4 docs/interop-results.md:L542-L546` | Missing: packet capture refused except 'preset dsmbind'.<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L323-L344`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L357-L376`<br>`rcpl@23af1fe hopdiag-ng/docs/ROADMAP.md:L70-L70` | **HW:** The DSSS correlator needs a SOP/data code; no unsynchronised receive.<br>**SW:** Code space for DSM is small and enumerable; nothing loads it. | Very high: turns the CYRF6936 from bind-only into DSM2/DSMX data capture on any channel without catching bind. Effort M. | hardware-validated (upstream-reported) for reception with the right codes; source-derived for the probe schedule (no blind probe found in open source)<br>HOPDIAG: missing |
| RX-08 | P0 | A7105 | Known-family 32-bit ID probe list (0x5475C52A FlySky/AFHDS2A/Bugs/Kyosho/WFLY2/Joysway family, 0x55201041 Hubsan, 0x25A53C45 Height, 0x06230623 Pelikan, 0x50FFFFFE WFLY2 bind, 0xAF00FF00 Kyosho bind) x family rates (500k/250k/100k), with ID error tolerance ETH 1..3 and an LO trim sweep. | `mpm@a4c78ca Multiprotocol/A7105_SPI.ino:L358-L409`<br>`mpm@a4c78ca Multiprotocol/WFLY2_a7105.ino:L326-L326`<br>`mpm@a4c78ca Multiprotocol/Kyosho_a7105.ino:L212-L212`<br>`mpm@a4c78ca Multiprotocol/A7105_SPI.ino:L174-L174`<br>`mpmv2@374a1d4 src/core/bench.c:L892-L918`<br>`mpmv2@374a1d4 docs/interop-results.md:L404-L441`<br>`mpmv2@374a1d4 docs/interop-results.md:L474-L493`<br>`mpmv2@374a1d4 docs/interop-results.md:L980-L983` | Partial: rxraw with an exact 32-bit ID supplied by the host; FLYSKY register table with CODE_II 0x13 (ETH 0); no LO trim; the engine uses the A7105 only to confirm a sync already found on the CC2500.<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L265-L270`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L279-L306`<br>`rcpl@23af1fe hopdiag-ng/host/passive/extra_stages.py:L116-L160`<br>`rcpl@23af1fe hopdiag-ng/docs/ROADMAP.md:L69-L69` | **HW:** 32-bit ID correlator only; no promiscuous mode; uncalibrated RSSI.<br>**SW:** No catalogue, no ETH, no trim (upstream: with the 90 kHz offset between the boards left uncorrected (upstream trimmed the CC2652 side), the IRX4-Lite A7105 lost 25-45% at 500 kbit/s; ETH 1..3 about halves missing packets). | Very high for the A7105 population: FlySky/AFHDS2A keep the family ID in data packets (the TX drivers never call A7105_WriteID), so a handful of IDs covers bind and data. Effort S-M. | hardware-validated (upstream-reported) for reception with these IDs/tables; source-derived for the probe schedule<br>HOPDIAG: simulated (exact-ID path) |
| RX-09 | P0 | NRF24L01+ | Blind 250k/1M/2M capture with a 2-byte preamble address (SETUP_AW=0, address 0xAA 0x00, or prefix byte + 0xAA/0x55) and host-side ESB / XN297 CRC, length, scrambling and enhanced-mode search with a 1-bit shift retry; XN297-family route with the fixed 3-byte XN297 preamble 0x710F55 as address. | `bas@02b84d1 src/radio.c:L9-L46`<br>`bas@02b84d1 src/radio.c:L280-L343`<br>`bas@02b84d1 src/radio.h:L98-L98`<br>`mpm@a4c78ca Multiprotocol/XN297Dump_nrf24l01.ino:L45-L71`<br>`mpm@a4c78ca Multiprotocol/XN297Dump_nrf24l01.ino:L73-L177`<br>`dev@330193b src/protocol/xn297dump_nrf24l01.c:L171-L190` | Partial: firmware accepts a 16-bit address as 'experimental'; host refuses 8/16-bit preamble syncs on the nRF24 unless experimental=True; the engine refuses the XN297 family test; ROADMAP lists blind 1M/2M as missing.<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L133-L142`<br>`rcpl@23af1fe hopdiag-ng/host/irx4/instrument.py:L16-L19`<br>`rcpl@23af1fe hopdiag-ng/host/passive/engine.py:L289-L290`<br>`rcpl@23af1fe hopdiag-ng/docs/ROADMAP.md:L68-L68` | **HW:** No correlator shorter than 2 bytes (and 2 bytes is an undocumented setting); 32-byte payload window; RPD is 1-bit; no CRC/length without knowing the format.<br>**SW:** Host-side ESB/XN297 search not wired to IRX4 captures; experimental path off. | Very high: the only IRX4 route to blind 1M/2M discovery (the 2M case is otherwise energy-only). Effort S (host search reuses XN297Dump/Bastille logic; firmware change XS). | source-derived (Bastille code targets the nRF24LU1+, same RF core; not shown on an nRF24L01+ in any examined repo); hardware-validated (upstream-reported) for known-address XN297/nRF reception on an IRX4 Lite (mpmv2 docs/interop-results.md:L20-L56, L304-L314)<br>HOPDIAG: simulated / experimental |
| RX-07 | P1 | CYRF6936 | Further CYRF6936 code catalogues: Devo/J6Pro SOP table (10 + 10 rows; Devo picks row (id-derived) % 10, data code = chip default), and the framings of J6Pro, WK2x01, Scorpio, Kyosho3, Traxxas, WFLY, MLINK, Losi. | `mpm@a4c78ca Multiprotocol/CYRF6936_SPI.ino:L307-L332`<br>`mpm@a4c78ca Multiprotocol/Devo_cyrf6936.ino:L330-L333`<br>`mpmv2@374a1d4 src/core/bench.c:L818-L822`<br>`mpmv2@374a1d4 docs/interop-results.md:L548-L565`<br>`mpmv2@374a1d4 docs/interop-results.md:L577-L603` | Missing.<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L360-L360` | **HW:** As RX-06.<br>**SW:** Catalogue and schedule absent. | High for Walkera and other CYRF families once RX-06 exists. Effort S. | hardware-validated (upstream-reported) for reception; source-derived for the schedule<br>HOPDIAG: missing |
| RX-10 | P1 | NRF24L01+, Multi-Chip / Host | XN297Dump AUTO channel-set and hop-order primitives: per-channel packet counts with a >= 2/3-of-max keep rule, stop after N packets, and reference-channel ping-pong that measures the minimum transit time to every other channel (hop order) inside the firmware loop. | `mpm@a4c78ca Multiprotocol/XN297Dump_nrf24l01.ino:L284-L391`<br>`mpm@a4c78ca Multiprotocol/XN297Dump_nrf24l01.ino:L392-L511`<br>`mpm@a4c78ca Multiprotocol/XN297Dump_nrf24l01.ino:L512-L612`<br>`mpm@a4c78ca Multiprotocol/XN297Dump_nrf24l01.ino:L613-L642` | Missing in firmware: one acquisition at a time, every follow-up is a host round trip; host timing stage exists.<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L475-L475`<br>`rcpl@23af1fe hopdiag-ng/host/passive/engine.py:L1087-L1186`<br>`rcpl@23af1fe hopdiag-ng/docs/ROADMAP.md:L89-L91` | **HW:** One correlator per chip; nRF retune ~200 us in irx4_rx.<br>**SW:** No in-firmware alternation; host latency sits inside the measurement. | High for hop-order and channel-set recovery with a single receiver. Effort M. | source-derived<br>HOPDIAG: missing |
| RX-11 | P1 | CC2500 | IRX4-specific RC PHY grid for rate/deviation/filter hypotheses (about 10k, 27k, 31k, 38k, 50k, 70k, 77k, 100k, 125k, 128k, 229k, 250k, 384k, 500k with their deviations, filters, bases and spacings; MSK sent as 2-FSK needs more than rate/4 deviation on the CC2500), plus format cycling with CRC acceptance. | `mpmv2@374a1d4 src/core/bench.c:L824-L933`<br>`mpmv2@374a1d4 docs/interop-results.md:L326-L361`<br>`mpm@a4c78ca Multiprotocol/FrSky_Rx_cc2500.ino:L121-L160`<br>`mpm@a4c78ca Multiprotocol/FrSky_Rx_cc2500.ino:L443-L448` | Partial: seven-rate grid defined around MPM-v2 presets; on the IRX4 the CC2500 clamps to <= 500 kbit/s and the default deviation is rate/2.<br>`rcpl@23af1fe hopdiag-ng/host/blindrf/session.py:L36-L46`<br>`rcpl@23af1fe hopdiag-ng/host/irx4/instrument.py:L146-L147`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L182-L182`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L493-L498` | **HW:** CC2500 <= 500 kbit/s, 812 kHz maximum filter.<br>**SW:** Grid misses most RC PHYs the CC2500 demonstrably receives. | High for CC2500 families (FrSky, Futaba, Hitec, HoTT, Corona, Redpine, RadioLink). Effort S (data + planner prior). | hardware-validated (upstream-reported)<br>HOPDIAG: simulated |
| RX-12 | P1 | CC2500 | Carrier-sense threshold programmed from the requested level (AGCCTRL1 carrier-sense thresholds) for 'sync none', and a lowball ladder (no sync / carrier / 15-of-16 / 16-of-16) with preamble-based sync-word identification on raw bursts. | `rfcat@0618051 rflib/chipcon_nic.py:L1342-L1370`<br>`rfcat@0618051 rflib/chipcon_nic.py:L1244-L1339`<br>`rfcat@0618051 rflib/bits.py:L146-L146`<br>`rfcat@0618051 rflib/const.py:L143-L150` | Partial: SYNC_MODE 4 used for 'sync none' but AGCCTRL1 = 0x00 (threshold not tied to the request); level filter applied after capture; host derives sync from constant prefixes.<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L219-L221`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L226-L226`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L255-L255`<br>`rcpl@23af1fe hopdiag-ng/host/passive/engine.py:L327-L355` | **HW:** 64-byte FIFO, bit alignment unknown without sync.<br>**SW:** Threshold not programmed; no ladder. | Medium-high: fewer noise-triggered captures per dwell and more bursts captured from their start. Effort S. | source-derived (rfcat targets the CC1111 modem of the same family)<br>HOPDIAG: simulated |
| RX-13 | P1 | CC2500, CYRF6936 | Pre-calibrated fast retune: one SCAL per channel at start, FSCAL1 table, then CHANNR + FSCAL1 + SRX with ~90 us settling (CC2500); CYRF 270 us settle with RX_CTRL re-arm and dummy RSSI read. | `mpm@a4c78ca Multiprotocol/Scanner_cc2500.ino:L20-L24`<br>`mpm@a4c78ca Multiprotocol/Scanner_cc2500.ino:L61-L80`<br>`mpm@a4c78ca Multiprotocol/FrSky_Rx_cc2500.ino:L162-L182`<br>`mpm@a4c78ca Multiprotocol/CYRF6936_SPI.ino:L278-L286` | Partial: every CC2500 tune does SIDLE/SCAL/SRX and waits 900 us.<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L399-L407`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L554-L569` | **HW:** Synthesizer settling.<br>**SW:** Recalibration on every hop. | High for survey throughput and for following hops (about 10x shorter CC2500 retune). Effort S. | source-derived<br>HOPDIAG: simulated |
| RX-14 | P1 | Multi-Chip / Host | RSSI survey statistics: max-hold over contiguous 128 us windows and busy fraction per window (no fixed sleep between reads), EMA + peak with randomised sampling to avoid aliasing with periodic transmitters, CYRF LNA/attenuator ladder for strong signals. | `mpmv2@374a1d4 src/core/bench.c:L2812-L2832`<br>`dev@330193b src/protocol/scanner_cyrf6936.c:L63-L71`<br>`dev@330193b src/protocol/scanner_cyrf6936.c:L101-L109` | Partial: per-sample busy count with an 80 us sleep between reads; LNA fixed.<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L554-L569`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L410-L418` | **HW:** RSSI resolution: nRF24 1-bit RPD, CYRF 5-bit, A7105 uncalibrated.<br>**SW:** Sampling pattern and gain ladder. | Medium: fewer missed short bursts, comparable busy statistics across IRX4 and CC2652. Effort XS. | source-derived<br>HOPDIAG: simulated |
| RX-15 | P1 | Multi-Chip / Host | Timing semantics per chip: declare the timestamp reference (sync detect, end-of-packet, poll time), correct for the full airtime (preamble + address + payload + CRC), add a periodic device-clock heartbeat for 32-bit wrap and gap detection; optional sub-microsecond timer as XN297Dump (TIMER2 0.5 us + overflow count). | `mpm@a4c78ca Multiprotocol/XN297Dump_nrf24l01.ino:L179-L186`<br>`mpm@a4c78ca Multiprotocol/XN297Dump_nrf24l01.ino:L229-L242`<br>`mpmv2@374a1d4 src/core/bench.c:L171-L172`<br>`bench@cca9d64 Multiprotocol/_Bench.ino:L844-L845` | Partial: CC2500 time at sync detect (PKTSTATUS poll) or back-dated by FIFO bytes; nRF24/A7105 back-dated by payload airtime only; CYRF flagged t=end; host unwraps 32-bit time; no heartbeat; no radio IRQ/GDO lines in the board layer.<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L163-L163`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L242-L245`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L313-L313`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L385-L394`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/irx4_rx.ino:L15-L23`<br>`rcpl@23af1fe hopdiag-ng/host/blindrf/session.py:L51-L62`<br>`rcpl@23af1fe hopdiag-ng/docs/ROADMAP.md:L58-L58` | **HW:** Polling only (no capture interrupt wired in irx4_rx); micros() resolution.<br>**SW:** Mixed timestamp references across chips; no heartbeat. | High for packet-period vs channel-revisit inference and cross-chip alignment. Effort S. | source-derived<br>HOPDIAG: simulated; jitter checks pending hardware (ROADMAP H4-H9) |
| RX-16 | P1 | Multi-Chip / Host | Bind-to-link primitives without a host round trip: alternate two receive configurations at a set dwell ('rxalt'), and arm-on-match (after k matches on configuration A, switch to B with parameters taken from the matched frame by a host-supplied byte map). Upstream receivers show the patterns: DSM bind -> codes and hop table, AFHDS2A alternating bind channels -> hop table, FrSky bind -> data with timeout hop, Bayang zero bind address -> TX address, Hubsan ID from the bind packet, T-FHSS lock. | `mpm@a4c78ca Multiprotocol/DSM_Rx_cyrf6936.ino:L228-L290`<br>`mpm@a4c78ca Multiprotocol/DSM_Rx_cyrf6936.ino:L330-L355`<br>`mpm@a4c78ca Multiprotocol/AFHDS2A_Rx_a7105.ino:L105-L150`<br>`mpm@a4c78ca Multiprotocol/FrSky_Rx_cc2500.ino:L496-L540`<br>`mpm@a4c78ca Multiprotocol/FrSky_Rx_cc2500.ino:L555-L615`<br>`mpm@a4c78ca Multiprotocol/Bayang_Rx_nrf24l01.ino:L112-L150`<br>`mpm@a4c78ca Multiprotocol/Hubsan_a7105.ino:L355-L355`<br>`bench@cca9d64 Multiprotocol/_Bench.ino:L1116-L1180` | Missing in firmware (single configuration; 'busy: stop first'); host-side identity rules and engine phases exist; ROADMAP marks identity changes as 'Partly'.<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L475-L475`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L519-L528`<br>`rcpl@23af1fe hopdiag-ng/docs/ROADMAP.md:L101-L101` | **HW:** One correlator per chip (CC2500 one sync word, CYRF one SOP).<br>**SW:** No alternation, no auto-switch. | High for startup and bind captures, which are the cheapest identity evidence. Effort M. | source-derived<br>HOPDIAG: missing |
| RX-17 | P1 | Multi-Chip / Host | Single RF switch: one chip has the antenna at a time (CC2500 PE2, nRF PE1, CYRF PE1+PE2, A7105 neither). Simultaneous multi-chip reception is not a design option; use time-multiplexed chip alternation and the CC2652 as the concurrent second receiver. | `mpm@a4c78ca Multiprotocol/Multiprotocol.ino:L1172-L1186` | Consistent: the antenna follows the configured chip; energy work defaults to the CC2500.<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/irx4_rx.ino:L64-L71`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L423-L434`<br>`rcpl@23af1fe hopdiag-ng/host/irx4/instrument.py:L135-L139` | **HW:** RF switch topology.<br>**SW:** Chip alternation not implemented. | Constraint: prevents planning parallel IRX4 scans that the board cannot do. Effort XS (document) / M (alternation). | source-derived<br>HOPDIAG: simulated |
| RX-18 | P1 | Multi-Chip / Host | Known-family signatures as likelihood terms with an explicit open-set null: XN297 scrambling and CRC xorout, ESB packet control field and CRC, CC2500 CRC / CC2400 CRC / PN9 whitening / FEC, A7105 CRC-16 CCITT from 0x1D0F and Hamming(7,4) FEC, CYRF6936 on-air structure, FrSky L chip stream, and the PHY catalogue. | `mpm@a4c78ca Multiprotocol/XN297_EMU.ino:L14-L69`<br>`bas@02b84d1 src/radio.c:L297-L343`<br>`mpmv2@374a1d4 docs/interop-results.md:L363-L373`<br>`mpmv2@374a1d4 docs/interop-results.md:L443-L447`<br>`mpmv2@374a1d4 docs/interop-results.md:L586-L603`<br>`mpmv2@374a1d4 docs/interop-results.md:L379-L400`<br>`mpmv2@374a1d4 src/core/bench.c:L824-L933` | Partial: hypothesis layer abstains conservatively; the published open-set reference defines the decision rule; family checks for CC2500/A7105/CYRF framings are not wired.<br>`rcpl@23af1fe hopdiag-ng/docs/ROADMAP.md:L87-L88`<br>`audit@0c3a311 research/HOPDIAG_INDEPENDENT_AUDIT/math_spec_reference/hierarchical_open_set.py:L1-L13` | **HW:** None.<br>**SW:** Signature tests absent for non-XN297 families. | High: positive identification without F35-specific assumptions; unfamiliar protocols stay 'unknown', not rejected. Effort M. | hardware-validated (upstream-reported) (bit-exact on-air formats measured upstream); source-derived<br>HOPDIAG: simulated / corpus |
| RX-23 | P1 | Optional CC2652 | Concurrent second receiver where IRX4 is weak: nRF 2 Mbit/s via the BLE 2M PHY, software DSSS despreading and code learning from raw captures of preamble-less DSSS (Sanwa FHSS-1), per-packet foff with autotrim, sync-time RF-core timestamps. | `mpmv2@374a1d4 docs/interop-results.md:L20-L31`<br>`mpmv2@374a1d4 docs/interop-results.md:L147-L160`<br>`mpmv2@374a1d4 src/core/bench_fhss.c:L253-L330`<br>`mpmv2@374a1d4 src/core/bench.c:L1522-L1540`<br>`mpmv2@374a1d4 docs/interop-results.md:L944-L990`<br>`mpmv2@374a1d4 src/core/bench.c:L171-L172` | Adapter exists (receive commands only); hardware run through HOPDIAG pending.<br>`rcpl@23af1fe hopdiag-ng/docs/ROADMAP.md:L76-L78` | **HW:** No 2 Mbit/s proprietary RX; no hardware DSSS correlator (software despread only); upstream numbers are for LaunchPad and MPM v2 boards, not the ZBDongle-P.<br>**SW:** Clock mapping and fusion exist in host; not exercised on hardware. | High as a parallel, independent receiver (also checks that the IRX4 emits nothing). Effort S (integration exists). | hardware-validated (upstream-reported) on CC2652 LaunchPad / MPM v2 boards<br>HOPDIAG: emulator/simulated |
| RX-19 | P2 | CC2500 | Fractional channel plans (base + n x spacing, e.g. FrSky 2403.999848 MHz + n x 299.927 kHz). Already identified in the earlier audit; listed for completeness. | `mpmv2@374a1d4 src/core/bench.c:L803-L810`<br>`mpmv2@374a1d4 src/core/bench.c:L1553-L1564` | Missing: 'chplan' accepts only 2400 MHz / 1 MHz.<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L504-L507`<br>`rcpl@23af1fe hopdiag-ng/docs/ROADMAP.md:L67-L67`<br>`audit@0c3a311 research/HOPDIAG_INDEPENDENT_AUDIT/HOPDIAG_ROADMAP_DELTA_AUDIT.md:L123-L123` | **HW:** None (FREQ/CHANSPC programmable).<br>**SW:** Fixed plan. | Medium (required for following FrSky/Futaba hops, not for first detection). Effort S. | hardware-validated (upstream-reported)<br>HOPDIAG: missing |
| RX-20 | P2 | CC2500 | Read MARCSTATE before RXBYTES (a packet ending between the reads was taken as complete with the earlier count) and variable-length (length byte) capture with RXOFF_MODE=IDLE. | `bench@cca9d64 Multiprotocol/_Bench.ino:L653-L690` | Fixed-length only; RXOFF_MODE stays in RX.<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L223-L223`<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L239-L262` | **HW:** None.<br>**SW:** Variable-length framing not supported. | Medium for CC2500 families with a length byte. Effort XS-S. | source-derived<br>HOPDIAG: simulated |
| RX-21 | P2 | CYRF6936 | GFSK (non-DSSS) 1 Mbit/s receive on the CYRF6936: no open-source receive implementation found; the MULTI GFSK1M path is transmit-only. Leave 1 Mbit/s GFSK to the nRF24L01+ (RX-09) and the CC2652. | `mpm@a4c78ca Multiprotocol/CYRF6936_SPI.ino:L348-L387`<br>`mpmv2@374a1d4 docs/interop-results.md:L618-L632` | Not implemented (correctly).<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L357-L376` | **HW:** Unknown for receive (not demonstrated).<br>**SW:** n/a | Low. Research only. | not demonstrated in examined open source<br>HOPDIAG: n/a |
| RX-22 | P2 | A7105 | Direct (bit-stream) mode and on-chip AFC are not usable as-is: GIO1/GIO2 drive the RF switch, and the RX AFC (register 0x18 FC) needs the MCU to read AC and write the PLL back, which no MULTI protocol does. | `mpm@a4c78ca Multiprotocol/A7105_SPI.ino:L72-L94`<br>`mpmv2@374a1d4 docs/interop-results.md:L484-L496` | Consistent: GIO set as RX switch.<br>`rcpl@23af1fe hopdiag-ng/firmware/irx4_rx/hdrx.c:L301-L301` | **HW:** Board wiring (GIO = RF switch).<br>**SW:** AFC loop possible but unproven. | Low-medium (use RX-08 trim sweep instead). Effort M for AFC. | hardware-validated (upstream-reported) (observed FC behaviour); source-derived<br>HOPDIAG: n/a |


## 12. Verification and reproducibility

1. **Citation verification.** All 341 citations in this document (across 43 files) and all 167 citations in `irx4_rx_reuse_matrix.json` (across 38 files) were verified against the exact commits in section 0: every path exists at the cited SHA and its line count is at least the cited end line.
2. **FlySky/AFHDS2A ID check.** `git grep A7105_WriteID` across `Multiprotocol/FlySky_a7105.ino`, `Multiprotocol/AFHDS2A_a7105.ino` and `Multiprotocol/AFHDS2A_Rx_a7105.ino` at `mpm@a4c78ca` returns zero matches; the ID `0x5475C52A` set in `A7105_Init()` (`A7105_SPI.ino:L408`) stays active for bind and data.
3. **Hygiene check.** Both staged files were checked for environment paths, sealed-store names, personal names in prose, emails, Windows paths and COM ports. The only username-like strings present are the GitHub repository owner slugs required for the commit citations (`avgbob`, `pascallanger`, `raphaelcoeffic`, `atlas0fd00m`).
