# 07 — Evidence Provenance Matrix

Machine-readable companion: `data/provenance_matrix.csv`. Every protocol claim, mathematical relationship, device identity, timing statistic, and unresolved item in this handoff package is linked below to its exact git commit SHA, capture evidence, SHA-256 hash, packet count, and verification JSON inside `research/HOPDIAG_PROTOCOL_FINGERPRINT_DB/`.

---

## 1. Claim-by-Claim Provenance Table

| Claim ID | Domain | Claim Summary | Status | Commit | Capture Evidence / SHA-256 | Packets | Verification Artifact |
|---|---|---|---|---|---|---:|---|
| `CLM-001` | PHY | `250 kbps` 2-FSK, `2400 + CH` MHz, `SYNC_5B = E6E7E7E7E7`, `>=1B 0xAA` preamble | `MEASURED` | `b802bcb6` | `AUTO_SCAN_01(20261218-164213).log` | `71,743` | `validation/implementation_test_vectors.json` |
| `CLM-002` | CODING | `15B -> K=3(7,5) FEC (0 term) -> 4×4 interleave -> bit-rev CC2500 PN9 -> 30B` | `DERIVED` | `b802bcb6` | 8/8 real-log byte-exact vectors (`SHA-256 f97d0a22...`) | `38,446` | `validation/implementation_test_vectors.json` |
| `CLM-003` | CRC | Outer `CRC-16/CCITT` over `SYNC_5B || pt[0:13]` in `pt[13:15]` (all TX & RX frames) | `DERIVED` | `ff96ed7f` | All Units 1–3 verified captures | `>50,000` | `validation/e2_rx3_solo_blind_verification.json` |
| `CLM-004` | CRC | Inner `CRC-16/MODBUS` over `pt[5:12]` in `pt[1]` (HI) & `pt[12]` (LO) on TX frames only | `DERIVED` | `b802bcb6` | `AUTO_SCAN_01` + `rxtxbeacon.zip` + `hdng-passive/1` | `43,879` | `validation/implementation_test_vectors.json` |
| `CLM-005` | SPLIT_BIND | Split-frequency bind: TX on CH50 (2450 MHz), RX on CH51 (2451 MHz) across Units 1–3 | `MEASURED` | `ff96ed7f` | CH51 sweep + `rxtxbeacon.zip` + `RX_ID_ISOLATION` + `A017` + `E2_RX3_SOLO` | `>15,700` | `validation/channel_confidence_corpus.json` |
| `CLM-006` | IDENTITY | `TX1 = 22E456`, hop table `[52, 55, 77, 81]` | `MEASURED` | `b802bcb6` | `AUTO_SCAN_01(20261218-164213).log` & `FRESH_BIND_VALIDATION` | `2,608` | `validation/implementation_test_vectors.json` |
| `CLM-007` | IDENTITY | `TX2 = 43446B`, hop table `[51, 54, 76, 80]` (offsets `[+0,+3,+25,+29]` preserved) | `MEASURED` | `18c36f53` | `rxtxbeacon.zip` (`SHA-256 086844ac...`, `03_CH50` & `07_CH50`) | `5,253` | `validation/tx2_rx2_beacon_verification.json` |
| `CLM-008` | IDENTITY | `TX3 = 1AFD28`, hop table `[52, 55, 77, 81]`, unpaired `EDEDED` beacon | `MEASURED` | `4f392f92` | `hdng-passive/1` (`SHA-256 cd3a077a...`, `A010` & `A017`) | `304` | `validation/tx3_opid_and_frozen_rx3_prediction.json` |
| `CLM-009` | IDENTITY | `RX1` (Aircraft A) = `63E1E7`, `pt[6]=D3`, `CCITT=3EA0` (power-cycle persistent) | `MEASURED` | `530e5a1f` | `RX_ID_ISOLATION_20261218-150504.zip` (`SHA-256 919033cc...`) | `4,059` | `validation/rx_id_isolation_verification.json` |
| `CLM-010` | IDENTITY | `RX2` (Aircraft B) = `7825AB`, `pt[6]=F0`, `CCITT=7C25` (corrects Amendment 1; power-cycle persistent) | `MEASURED` | `530e5a1f` | `RX_ID_ISOLATION_20261218-150504.zip` (`SHA-256 919033cc...`) | `3,716` | `validation/rx_id_isolation_verification.json` |
| `CLM-011` | IDENTITY | `RX3` (Aircraft C) = `FDB451`, `pt[6]=AA`, `CCITT=9826` (blind 6/6 PASS vs frozen `9902f33b...`) | `MEASURED` | `ff96ed7f` | `E2_RX3_SOLO` CH51 log (`SHA-256 f7dfb3f3...`, `322/323` valid) | `322` | `validation/e2_rx3_solo_blind_verification.json` |
| `CLM-012` | MATH | `OP_ID[i] = (TX_ID[i] + RX_ID[i]) & 0xFF` (Unit 1 `85C53D` & Unit 3 wrap-around `17B179`; falsifies carry24/XOR/RX-only) | `DERIVED` | `ff96ed7f` | `AUTO_SCAN_01` + `A022/A023` + `E2_RX3_SOLO` (`9902f33b...`) | `35,910` | `validation/e2_rx3_solo_blind_verification.json` |
| `CLM-013` | MATH | RX byte-6 checksum `pt[6] = sum(pt[1:6]) & 0xFF` verified 3/3 (`D3`, `F0`, blind `AA`) | `DERIVED` | `ff96ed7f` | `RX_ID_ISOLATION` + `E2_RX3_SOLO` (`f7dfb3f3...`) | `8,097` | `validation/e2_rx3_solo_blind_verification.json` |
| `CLM-014` | TIMING | TX bind slot `5,319..5,359 µs`; operational dup tail `+329 bits = 1,316 µs` (`A022`/`A023`) | `MEASURED` | `4f392f92` | `AUTO_SCAN_01` + `rxtxbeacon.zip` + `hdng-passive/1` | `5,584` | `validation/tx3_opid_and_frozen_rx3_prediction.json` |
| `CLM-015` | TIMING | RX CH51 schedule (`6.38–6.41 ms` / `38.8–39.0 ms` / `109.6–110.2 ms`); osc ppm `-800` & `+3,365..+5,802`; `R(102.4ms)=0.021..0.031` | `MEASURED` | `ff96ed7f` | `RX_ID_ISOLATION` + `E2_RX3_SOLO` | `8,097` | `validation/e2_rx3_solo_blind_verification.json` |
| `CLM-016` | HARDWARE | CC2500 hardware FEC/PN9/CRC cannot natively reproduce wire format; nRF24/BK2425 or CC2500 raw FIFO can emit pre-encoded 30B | `DERIVED` | `b802bcb6` | TI SWRS040C/DN504 vs real wire format | `0` | `CC2500_HARDWARE_AND_VERIFICATION_AUDIT.md` |
| `CLM-017` | UNRESOLVED | Base-channel selection rule (`52` for TX1/TX3 vs `51` for TX2) | `UNRESOLVED` | `ff96ed7f` | Units 1–3 hop tables | `0` | `multi_device_discovery/AMENDMENT_20261218_V4_POSTERIOR_AND_EIG.csv` |
| `CLM-018` | UNRESOLVED | `TX_ID` power-cycle persistence, solo boot state, and `TX2` CH51 collision | `UNRESOLVED` | `ff96ed7f` | Pending `E6_TX2_RESTART` & `E7_PAIR_TX2_RX2` | `0` | `multi_device_discovery/AMENDMENT_20261218_V4_POSTERIOR_AND_EIG.csv` |
| `CLM-019` | UNRESOLVED | Hop visit order, full `pt[9..11]` switch/gyro bit map, `102.4 ms` gating cause | `UNRESOLVED` | `ff96ed7f` | Pending multi-channel & single-control captures | `0` | `CUMULATIVE_RF_SCHEDULE_AND_PREDICTIONS.md` |

---

## 2. Cryptographic Integrity Anchors (`MEASURED`)

- `research/HOPDIAG_PROTOCOL_FINGERPRINT_DB/validation/implementation_test_vectors.json`: `f97d0a22898fd263e0406dec98b9622583c9dafd51d36997857af524fce52d1d`
- `rxtxbeacon.zip`: `086844ac1ba6e5d4fc6ea1b61b4b8872fdf14b309f194a64bbfed6e591b1eb74`
- `RX_ID_ISOLATION_20261218-150504.zip`: `919033cc952d137257dbd737fdc98a10150bcbd051c9ab3ceadaf74927a13d4b`
- `hdng-passive/1` archive (`TX3` `A010`/`A017`/`A022`/`A023`): `cd3a077a39ce010276ce7aad87eb4181ea5f4d5f2b7b20bfc8c767edc5168c29`
- Frozen `RX3` prediction bundle (commit `4f392f92`): `9902f33b593209fa49bfba7d228eb579fc31300d9b8c94597cb52c5d677bf0a1`
- `E2_RX3_SOLO` CH51 capture log (UTF-8): `f7dfb3f3c3de817a80dfff24b5c3d3fa159c6e71dfaff0a6193d16265dd8e9d7`
