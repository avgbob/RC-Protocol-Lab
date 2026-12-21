# P51 configurable diagnostic source

This source tree is an isolated diagnostic copy of the F35 V13 Multiprotocol sketch, not a production firmware change. It was recovered from the preserved `p51-v13/buildsrc/Multiprotocol` source in the `codex/p51-configurable-diagnostic` worktree at `d0cac2a917bc8f6701224fcd54adace32d86ba3b`. The preserved V13 source archive is `v13-source.zip`, SHA-256 `15e199627ffb666069fff00558599980e673f6db1bac58da54127889fab4bc7f`. The F35 V13 upstream commit is `0030585a` in `DIY-Multiprotocol-TX-Module`.

Stage 1 selects the nine fixed identity and A1-count configurations using EdgeTX `RX_num`. `verify_stage1.py` checks the firmware table against independently calculated CRC8 and hop vectors. RX03/04/06 confirmation listening, RX04/06 stock-grid timing, and RX07/08 reconnect behavior are configured in the table and implemented in later stages. Do not use an interim build for RF experiments.
