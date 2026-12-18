# 04 — Reference Packet Vectors

All 14 curated reference packet vectors below are `MEASURED` directly from bench captures across Units 1–3 and `DERIVED` bit-exact via `codec/reference_codec.py`. The machine-readable dataset lives in `vectors/reference_packet_vectors.json` and is regression-tested by `tests/test_handoff_codec_and_vectors.py`.

- **Preserved Original Implementation Vectors SHA-256 (`MEASURED`):** `f97d0a22898fd263e0406dec98b9622583c9dafd51d36997857af524fce52d1d` (`research/HOPDIAG_PROTOCOL_FINGERPRINT_DB/validation/implementation_test_vectors.json`, 8 vectors, untouched).
- **Wire Framing Reminder (`DERIVED`):** Full 36-byte air frame = `AA` + `E6E7E7E7E7` + 30-byte `E7`-aligned coded payload. Captures locked on `sync=cfcfcfcf` start 1 bit into coded byte 0 (see `align_cfcfcfcf_to_e7` in `codec/reference_codec.py`).

---

## 1. Unit 1 Original 8 Implementation Test Vectors (`TX1 = 22E456`, `RX1 = 63E1E7`, `OP_ID = 85C53D`)

Source: `AUTO_SCAN_01(20261218-164213).log` (commit `b802bcb6`, all 8/8 `MEASURED` byte-for-byte in real log).

| Vector ID | CH | Family | Plaintext 15B (`pt[0..14]`) | Inner MODBUS | Outer CCITT | Coded 30B (`E7`-aligned) |
|---|---:|---|---|---:|---:|---|
| `u1_bind_beacon_unpaired_ch50` | 50 | `BIND_TX_UNPAIRED` | `205E22E45634374D51EDEDED4B1169` | `5E4B` | `1169` | `99C7EAF048F1BE1B36D7958949FD8116CA8DFD9DFF36147704FFCBBA6819` |
| `u1_bind_beacon_paired_ch50` | 50 | `BIND_TX_PAIRED` | `207222E45634374D5163E1E7AE21F6` | `72AE` | `21F6` | `99C7AFA348F1BE1B36D7958949FD8116CA8D031E5425364776D10D14B6ED` |
| `u1_bind_ack_rx_ch50` | 50* | `BIND_ACK_RX` | `20CADE63E1E7D30000000000003EA0` | *n/a* | `3EA0` | `99C71625A18873A9B5CB202ABB4AE2D82ABEB41BB6B05DF1E69A9760DFEC` |
| `u1_op_neutral_baseline_ch52` | 52 | `OPERATIONAL_TX` | `203685C53D0080808000206035FD8C` | `3635` | `FD8C` | `99C7FF5CE303D0C2B2F2CB14C26926D0E63EB41BD0F07B7DB09E8AA59237` |
| `u1_op_neutral_t0_ch52` | 52 | `OPERATIONAL_TX` | `20F685C53D0180808000206025DF8F` | `F625` | `DF8F` | `99C77310E303D0C2B2F2CB0542E126D0E63EB41BD0F07B7D90F8FDF50B36` |
| `u1_op_thr_half_center_ch52` | 52 | `OPERATIONAL_TX` | `203185C53D7B808080002060FEFB43` | `31FE` | `FB43` | `99C7FE6EEB8BD0C2B2F2EFDFCAE126D0E63EB41BD0F07B7D1EF3830EA469` |
| `u1_op_thr_full_left_ch52` | 52 | `OPERATIONAL_TX` | `202D85C53DFD80800F00206033E8ED` | `2D33` | `E8ED` | `99C7FD1BEB8BD0C2B2F2227C42E126D018ACBC93D0F07B7DB1BD32E13422` |
| `u1_op_thr_full_right_ch52` | 52 | `OPERATIONAL_TX` | `207D85C53DFD8080F30020600380D3` | `7D03` | `80D3` | `99C79DB1EB8BD0C2B2F2227C42E126D0F1D5BC93D0F07B7DF79B274D4007` |

**Note (`MEASURED`): `u1_bind_ack_rx_ch50` was first detected as adjacent-channel bleed on CH50 during `AUTO_SCAN_01`; its true native channel was subsequently confirmed as CH51 (2451 MHz) in `CH51_AIRCRAFT_BIND_SWEEP_ANALYSIS.md` and `RX_ID_ISOLATION_20261218-150504.zip`.*

---

## 2. Multi-Device Verified Vectors (Units 2 & 3, Amendments 1–4)

| Vector ID | CH | Device / Role | Plaintext 15B (`pt[0..14]`) | Inner MODBUS | `pt[6]` / Outer CCITT | Coded 30B (`E7`-aligned) |
|---|---:|---|---|---:|---:|---|
| `u2_tx2_bind_paired_ch50` | 50 | `TX2` (`43446B`, `[51,54,76,80]`) | `205F43446B33364C5063E1E7E57296` | `5FE5` | *n/a* / `7296` | `99C7EAE1EEE4945353F314334164018F4A14839654253647143C743798E9` |
| `u2_rx2_bind_ack_ch51` | 51 | `RX2` Aircraft B (`7825AB`) | `20CADE7825ABF00000000000007C25` | *n/a* | `F0` / `7C25` | `99C71625A18871EE213C43F5CC0BEA502ABEB41BB6B05DF1E69AC6BC8B4E` |
| `u3_tx3_bind_unpaired_ch50` | 50 | `TX3` (`1AFD28`, `[52,55,77,81]`) | `205E1AFD2834374D51EDEDED4B2594` | `5E4B` | *n/a* / `2594` | `99C7EAF03DF7AD4C82B61D8949FD8116CA8DFD9DFF36147704FF9DAF8171` |
| `u3_tx3_op_control_rest_ch52` | 52 | `TX3+RX3` (`OP_ID=17B179`, `THR=04`) | `20F617B179048080800020607050C7` | `F670` | *n/a* / `50C7` | `99C773101EF54E1BE20DDB27C26926D0E63EB41BD0F07B7DE07083EF7052` |
| `u3_tx3_op_control_throttle_half_ch52` | 52 | `TX3+RX3` (`OP_ID=17B179`, `THR=59`) | `203317B17959808080002060FCE483` | `33FC` | *n/a* / `E483` | `99C7EF7E9E7D4E1BE20D988F42E126D0E63EB41BD0F07B7D0FE3197A20AD` |
| `u3_rx3_bind_ack_ch51_blind_pass` | 51 | `RX3` Aircraft C (`FDB451`, Blind PASS) | `20CADEFDB451AA0000000000009826` | *n/a* | `AA` / `9826` | `99C71625A188AD4C4D432B27069162502ABEB41BB6B05DF1E69A3C839A4F` |

Every vector above includes its `cfcfcfcf`-aligned 29-byte prefix, full 36-byte air frame, and capture archive SHA-256 in `vectors/reference_packet_vectors.json`.
