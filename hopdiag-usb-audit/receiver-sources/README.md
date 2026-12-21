# Receiver source preservation (Phase J)

Pinned upstream receiver sources behind `source-derived-rx-models/` (REPORT.md, rx_models.py), preserved as single-commit git bundles:

| Bundle | Upstream | Commit | Relevant files |
|---|---|---|---|
| BoldClash-BWHOOP-B-03.bundle | github.com/silver13/BoldClash-BWHOOP-B-03 (Silverware) | b07bc63f3cffbc8d68cac4e55459531eadd06b42 | Silverware/src/rx_bayang_protocol.c, rx_nrf24_bayang_telemetry.c |
| LiteSilverware.bundle | github.com/BETAFPV/LiteSilverware | ea17cf7f0d57d3212c89208692b22708dbeeaae5 | Silverware/src/rx_bayang_*.c |
| RX_Bayang_Servo.bundle | github.com/stanekTM/RX_Bayang_Servo | 4f1afd1846926e34cd43a829b7bd74fa6dcb64f3 | RX_Bayang_Servo/Bayang.ino |

Each bundle has one branch, `pinned`.

    git clone -b pinned <name>.bundle <dir>

`git bundle verify` passes for all three, and their checksums are in SHA256SUMS. Each upstream licence is unchanged in its tree.

## Scope
- These are **Bayang-family** receivers. They are not SGF22, F-35 or P-51 receivers.
- `rx_models.py` contains hop-timing models derived from these sources. It is no evidence of how the SAYZON P-51 receiver behaves.
- This narrows the Phase 7 statement "no receiver model exists": there are Bayang-family source-derived models, but there is still **no SGF22/P-51 receiver model**.
