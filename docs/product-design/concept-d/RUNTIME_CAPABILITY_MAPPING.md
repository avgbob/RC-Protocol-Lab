# Runtime parameter capability mapping

Every value on this page was recovered from the repository at `claude/unified-protocol-lab-takeover` @ `d1b3e9a`. None was invented for the prototype.

| Source | What it gives |
|---|---|
| `hopdiag-usb-audit/fw/control4-src/Multiprotocol/SGF22_nrf24l01.ino` | The 10 preset rows (`p51_configs[]`, line 27); identity derivation (`F35_initialize_identity`, `F35_set_hops`, `SGF22_set_hops`); the `IDENT` log record (line 965) |
| `hopdiag-usb-audit/CONTROL_PROTOCOL.md` | Protocol 1 verbs, STATUS fields, configuration hash (§4), the c4 commit point (§3.2), planned verbs (§6), research parameters (§7) |
| `p51-v13/computer-control-bench/PARAMETER_ROADMAP.json` | The 11 planned parameters: ranges, R2 defaults by preset, incompatibility rules, hop and apply semantics. Status: **"design only"** |
| `hopdiag-ng/host/p51ctl_link.py` | `control_state()` (BR-3), the `CONFIRMATIONS` P/M/R/F, the accepted firmware id |
| `review-packages/usbctl3/MANIFEST.json`, image files | Image hashes |

## 1. Headline

1. **Protocol 1 can select one of 10 fixed preset rows, RX00–RX09. Nothing else.**
   - `CAPS;p=1;pr=0-9`.
   - `SET preset RXnn` → `VALIDATE` → `APPLY <hash>`.
   - `PARAM`, `BIND`, `EXP` and `LOG` are reserved and answer `ERR,UNSUPPORTED`.
   - USBCTL3 (c4) adds no parameter. Its changes are transport and ownership rules.
2. **There are only 3 distinct identities among the presets:** `080014`, `090013` and `41000F`. **Two hop rows are used:** 3 and 0, both in table order. Arbitrary identities need firmware work.
3. **A computer-applied preset never runs a bind.**
   - `APPLY` raises an ordinary protocol restart.
   - With no bind in progress, `F35_init` goes straight to `F35_start_flight()`.
   - A bind started at the radio **revokes** control (`REVOKED_BIND`) and runs the **EdgeTX** receiver-number preset (`init_preset`).
   - So, under protocol 1, the A0/A1 bind-path parameters (`a1_count`, listen, grid, power-down) are exercised only by **radio-selected** runs (EdgeTX receiver number + Bind). A computer-selected run exercises identity and hops in **flight start without bind**.
4. **`STOP` is not an RF off switch.** `STOP`/`DISARM` revoke control and revert to the EdgeTX preset through one restart. RF stops only when EdgeTX turns External RF off or the radio is powered off. Protocol 1 has no RF-off verb, and its §6 excludes "any USB-only RF start". The superseded P51_CTRL_1 path had an RF stop command; it is disabled (UX-23, TAKEOVER-D2).
5. **Firmware readback exists for both the preset and the derived identity.**
   - STATUS gives `act`/`eff`/`rst` (plus `stg` on c4), and every reply carries `cfg=<hash>` of the running preset.
   - The diagnostic logger writes `IDENT,<id>,<crc>,<hops>` at every protocol init.
   - So the GUI can verify identity, CRC and all four hop channels against the candidate, not just the preset number.

## 2. Firmware images and what each can do

| Image | fw id | SHA-256 | Review status | How a preset is chosen | Readback |
|---|---|---|---|---|---|
| R2 reference | (logger only) | `e41004b8…652e4` | reference | EdgeTX receiver number | IDENT log only |
| USBCTL1 (c1) | `p51r2c1` | `510b8ec1…d1cc` | **SUPERSEDED FOR HARDWARE**; hosts refuse it by name | — | — |
| USBCTL2 (c2) | `p51r2c2` | `5a45c491…66e2` | candidate, **not independently accepted** | EdgeTX, or protocol 1 `SET preset` | STATUS + cfg + IDENT |
| USBCTL3 (c4 r2) | `p51r2c4` | `1fa0363e…af8a` | **under independent acceptance, not accepted** | as c2 | as c2, plus `stg=` |
| (planned) | — | — | does not exist | `PARAM` (CONTROL_PROTOCOL §6/§7) | to be designed: roadmap says "ACK only after effective readback and an EXPERIMENT record with firmware id, experiment id, full config and SHA-256 config hash" |

All images are HW-UNVALIDATED. This design flashes nothing and transmits nothing.

## 3. Parameters × capability

Legend:
- **VIA PRESET**: settable only by choosing a preset row whose value it is.
- **FIXED (R2)**: the same in every preset, so not adjustable.
- **PLANNED**: in the roadmap only.

| Parameter | Range (roadmap) | R2 / c2 / c4 | Planned PARAM | Notes |
|---|---|---|---|---|
| `bind_identity` | six hex digits | VIA PRESET (3 values; id1 always `00`) | yes; **needs safety review** | Derives address, CRC, hop row, hop order |
| `a1_count` | 1–40 | VIA PRESET (14, 28; 0 in reconnect) | yes | Bind path only |
| `a1_listen_window_us` | 0–1500 | VIA PRESET (0 or 700) | yes | Bind path only |
| `post_ack_extra_a0` | 0–4 | VIA PRESET (0 or 2) | yes | Bind path only |
| `a1_on_a0_grid` | 0/1 | VIA PRESET | yes | Bind path only |
| `inter_a1_power_down` | 0/1 | VIA PRESET (RX09 only) | yes | Rejected together with listen > 0 |
| `op_counter_start` | 0–119 | FIXED 0 | yes | |
| `op_first_hop_index` | 0–3 | FIXED 0 | yes | Offset semantics in roadmap `hop_semantics` |
| `op_seq_flag_initial` | 0/1 | FIXED 1 | yes | |
| `op_start_delay_us` | 0–50000 | FIXED 15910 (bind); none in reconnect | yes | |
| `op_slot_us` | 3960–3990 | FIXED 3970 | yes; **needs safety review** | Changes hop timing |
| receiver/transmitter identity (separate) | — | not separable | not in roadmap | The SGF22/F35 path has one 3-byte identity |
| hop table / hop row | — | derived from identity | not a parameter | Row = (id0+id1+id2) mod 5; order = sum & 3 |
| address CRC | — | derived (CRC-8, poly 0x07, over `55 id0 id1 id2`) | not a parameter | |
| packet timing | — | see `op_slot_us`, `op_start_delay_us` | yes | |
| diagnostic settings | — | radio Option 0/1 (logging on/off) | `LOG 0|1` planned | |

Incompatibility rules (roadmap, enforced by the editor):
- **I-1:** A1 overrides are invalid on the reconnect presets RX07/RX08.
- **I-2:** `inter_a1_power_down` together with `a1_listen_window_us` > 0 is rejected.
- **I-3:** `op_start_delay_us` has no reference in reconnect presets.

## 4. The 10 preset rows (firmware-exact, derived values computed with the firmware algorithm)

| Preset | Row comment (firmware) | bind_identity | Flight address | CRC | Hop row · order | Channels | a1_count | listen µs | extra A0 | A1 grid | power-down | reconnect | cfg hash |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| RX00 | stock identity baseline (V13 A1 path) | `080014` | `55 08 00 14 8F` | 8F | 3 · table order | 21, 52, 36, 68 | 14 | 0 | 0 | 0 | 0 | no | `fb75353a` |
| RX01 | same hop row, new identity | `090013` | `55 09 00 13 F1` | F1 | 3 · table order | 21, 52, 36, 68 | 14 | 0 | 0 | 0 | 0 | no | `09b284ef` |
| RX02 | duration only | `090013` | `55 09 00 13 F1` | F1 | 3 · table order | 21, 52, 36, 68 | 28 | 0 | 0 | 0 | 0 | no | `70b49386` |
| RX03 | confirmation listen | `090013` | `55 09 00 13 F1` | F1 | 3 · table order | 21, 52, 36, 68 | 28 | 700 | 0 | 0 | 0 | no | `0deae992` |
| RX04 | stock grid (2 extra A0 + grid) and listen | `090013` | `55 09 00 13 F1` | F1 | 3 · table order | 21, 52, 36, 68 | 28 | 700 | 2 | 1 | 0 | no | `8ac7be0a` |
| RX05 | generated identity | `41000F` | `55 41 00 0F 72` | 72 | 0 · table order | 12, 42, 27, 57 | 14 | 0 | 0 | 0 | 0 | no | `62a5bb67` |
| RX06 | generated, stock grid | `41000F` | `55 41 00 0F 72` | 72 | 0 · table order | 12, 42, 27, 57 | 28 | 700 | 2 | 1 | 0 | no | `f52c1dd4` |
| RX07 | reconnect only | `090013` | `55 09 00 13 F1` | F1 | 3 · table order | 21, 52, 36, 68 | 0 | 0 | 0 | 0 | 0 | yes | `4cefd9da` |
| RX08 | reconnect only | `080014` | `55 08 00 14 8F` | 8F | 3 · table order | 21, 52, 36, 68 | 0 | 0 | 0 | 0 | 0 | yes | `13f0fa41` |
| RX09 | RX00 with power-down after each A1 (conditional) | `080014` | `55 08 00 14 8F` | 8F | 3 · table order | 21, 52, 36, 68 | 14 | 0 | 0 | 0 | 1 | no | `8219abe4` |

Checks:
- The cfg hashes for RX00, RX01 and RX04 equal the contract's known values.
- RX01's identity, CRC and hops equal the `IDENT` record in `p51-v13/contributor-r2-run/fixtures/syn_rx01_*/usb.raw`: `589843,241,355738692`.
- Code: `concept-d/model.js`.

## 5. What the GUI may claim at each step

| Claim | Evidence required |
|---|---|
| "requested" | the host sent SET/VALIDATE/APPLY |
| "acknowledged" | `APPLIED_RXnn` reply (never "confirmed" from this alone; `;rep=1` replies never update the display) |
| "confirmed" (BR-3) | STATUS `act` = `eff` = requested, `rst=0` |
| "identity verified" | the newest `IDENT` record equals the candidate's derived id, CRC and hops |
| "refused" | an `ERR` reply to SET/VALIDATE/APPLY |
| "unknown" | a command unanswered, or STATUS contradicts the request; read STATUS before anything else |

## 6. What is needed for arbitrary identity candidates (firmware dependencies)

| Need | Firmware work | Notes |
|---|---|---|
| Any `bind_identity` from the computer | `PARAM bind_identity` (planned), validated as a set, hashed into cfg, applied only at restart | Safety review required (handoff Milestone E) |
| Run a computer-chosen candidate **through a bind** | `BIND START|STOP` (planned, §6), or a reviewed change to `init_preset` so a bind does not discard the computer preset | Today a bind revokes control by design ("the transmitter always wins") |
| Bind-path timing parameters from the computer | `PARAM a1_*`, `post_ack_extra_a0`, `inter_a1_power_down` | Only meaningful with the bind capability above |
| Single flash covering more candidates **without any protocol change** | extend `p51_configs[]` to more rows (EdgeTX RX_num reaches higher than 9) | Same contract and hash scheme; still a new image needing build fidelity, review and acceptance. Selectable by EdgeTX or `SET preset` once `pr=` reports the range |
