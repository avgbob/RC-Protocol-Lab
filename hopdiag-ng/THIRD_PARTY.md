# Third-party work used by HOPDIAG-NG

| Work | Author | Licence | Use | Pinned |
|---|---|---|---|---|
| mpm-v2 (https://github.com/raphaelcoeffic/mpmv2) | Raphaël Coeffic | GPL-3.0 | Radio bench firmware on the Sonoff ZBDongle-P / CC2652 / MPM v2, used **unmodified** as an instrument; `tools/bench/mpm_bench.py` imported as the transport (one reader override, see `host/instruments/mpmv2_bench_adapter.py`); `tools/rom_flash.py` for board identity and firmware backup; `frame.c` planned as a host decoding library; XN297 emulation API as the RF backend contract | cb6da60883eed6183e11b6d31d16efda0027a960 |
| Beyond BLE (38C3), Adam Batori and Robert Pafford | — | see their repository | Credited by mpm-v2 for its RF-core findings; credit kept wherever those findings are reproduced | — |
| DIY-Multiprotocol-TX-Module (Pascal Langer and contributors) | — | GPL-3.0 | Production SGF22/F35 driver as the reference oracle (compiled unmodified on the host); `XN297_*` API | fork avgbob/DIY-Multiprotocol-TX-Module |
| TI driverlib / RF patches (inside mpm-v2 builds only) | Texas Instruments | BSD-3-Clause | indirectly, through mpm-v2 images | via mpm-v2 |
| pyserial | Chris Liechti | BSD-3-Clause | serial transport (as vendored by mpm-v2) | via mpm-v2 |

Binaries of upstream images are distributed only with their pinned commit and build recipe (GPL-3.0 §6).
Changes to upstream files, if any are ever needed, are proposed upstream first and marked where carried.

## mpm-v2 sniffer page recordings (format only)

`host/imports/formats.py` (`mpmv2-sniffer-web`) reads files saved by `tools/sniffer_web/index.html` of
https://github.com/raphaelcoeffic/mpmv2 (GPL-3.0, Raphael Coeffic), inspected at `374a1d4`. No code of the page is
copied; the parser follows the file layout documented in the page's header comment. Comparison and reuse plan:
`docs/upstream/MPM_BENCH_REUSE.md` (also covers `raphaelcoeffic/DIY-Multiprotocol-TX-Module` branch `mpm-bench` @ `cca9d64`).

`firmware/irx4_rx/hdrx.c` (`preset dsmbind`): the CYRF6936 DSM bind data code (PN row 0, column 8) and the receive
register values are taken from `Multiprotocol/DSM.ino` of DIY-Multiprotocol-TX-Module (GPL-3.0), in the selection used by
Raphael Coeffic's `mpm-bench` branch (`preset dsmbind`, commit cca9d64). The transmit-related register writes of the
original are left out; see `docs/upstream/MPM_BENCH_REUSE.md` §4a.
