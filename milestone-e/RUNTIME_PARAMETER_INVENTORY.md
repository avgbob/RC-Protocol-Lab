# Runtime parameter inventory (Milestone E, E1)

This inventory recovers what the repository already establishes. No new investigation was run.
- Scope: the SGF22 F35 subtype as used by the P-51 diagnostic images (R2 / USBCTL c2 / c4), on one IRX4-class module.
- P-51 and F-35 evidence are kept apart. The two share the firmware path, but nothing below assumes the aircraft share identity rules.

**Classes:**
- **C** confirmed (observed on stock hardware, repeatedly);
- **E** experimentally supported (observed, limited);
- **H** hypothetical;
- **D** derived (computed from other values by a stated rule);
- **O** manually overridable in Milestone E;
- **X** unsupported in the first Milestone E release (planned or not);
- **U** unknown.

## 1. Identity and address

| Parameter | Firmware location (c4 r2) | Value / rule | Class | Evidence | Milestone E |
|---|---|---|---|---|---|
| Identity bytes `id0 id1 id2` (bind packet bytes 5–7, flight address bytes 1–3) | `F35_initialize_identity`; presets `high`, `0`, `low` | any 3 bytes | **operator input** | stock P-51 `08 00 14` (P51 R2 runs); stock F-35 transmitters `08 00 92`, `08 00 B1`, `08 00 97`… (`research/F35_SGF22_FINAL_20261217`) | **O**, the primary candidate field (`id`) |
| `id1` (middle byte) | forced `0` in every P-51 preset | 0 in all known stock identities | **E** (always 0 when observed) | every captured stock identity has `id1 = 00` | operator may set it; flagged "never observed nonzero" |
| Address byte 0 | `rx_tx_addr[0] = 0x55` | constant 0x55 | **C** for the F-35 (flight address captured); **E** for the P-51 | `550800148F` recorded 98× | **O** (`a0`, default 0x55) |
| Address CRC (byte 4) | `crc8` polynomial 0x07, init 0, over bytes 0–3 | D | **C** (F-35: the independent reference agrees with every observation in the evidence matrix: 65 of 65 checks, of which 26 CRC bytes, 25 rows, 2 directly observed stock traversals and 12 receiver-preferred traversals; `milestone-e/reference/check_against_evidence.py`, log `milestone-e/results/reference_vs_evidence.log`. An earlier draft said "78 / 78"; that count could not be reproduced and is withdrawn); **E** (P-51: `08 00 14` → 8F) | `EVIDENCE_MATRIX_FINAL_20261217.md`; `milestone-e/reference` | **D** with override (`crc`) |
| Bind address | `C7 95 3C BB A5` | constant | **C** (stock bind beacon captured: Sonoff 18 Dec fixtures; IRX4 captures) | `tests/fixtures/sonoff_f35_stock_bind_ch28_20261218` | read-only |
| Bind channel | 28 (`SGF22_F35_BIND_RF_CHANNEL`) | constant | **C** | the same captures | read-only |
| Bind A0 payload `A0 09 0B 81 00` + id | `F35_build_bind_packet` | constant header | **C** (F-35 beacon) | Sonoff fixture `a0 09 0b 81 00 08 00 b1` | read-only |

## 2. Hopping

| Parameter | Rule | Class | Evidence | Milestone E |
|---|---|---|---|---|
| Selector | `s = (id0 + id1 + id2) mod 256` | **D** | stock F-35 captures (row and order match for every captured identity) | read-only, reported |
| Hop row | `s mod 5` → SGF22 table row (5 × 4) | **C** (F-35); **E** (P-51: `08 00 14` → row 3 = 21/52/36/68, measured by the guided transition study) | §5 | **D** with override (`row` 0–4) |
| Traversal order | `s & 3` → table / descending / ascending / table-reversed | **C** (F-35: order observed per identity, Grok census and retain-one campaign, p ≤ 0.0005) | `EVIDENCE_MATRIX_FINAL` S1/S2/R1–R4 | **D** with override (`order` 0–3) |
| Explicit hop channels | 4 channels | — | for testing table hypotheses | **O** (`hops`: 4 distinct channels, 0–83) |
| Operational counter start, first hop index, sequence flag | V13 starts at 0, flag 1 | **H** (stock start not observed; `SGF22_INIT_EVIDENCE.md` #3–#10) | roadmap `op_counter_start`, `op_first_hop_index`, `op_seq_flag_initial` | **X** (planned E2+; these change the transmitted counter) |

## 3. Bind sequence and timing (P-51 diagnostic behaviour)

| Parameter | c4 r2 field | Range in presets | Class | Evidence | Milestone E |
|---|---|---|---|---|---|
| A1 confirmation count | `a1_count` | 0, 14, 28 | V13 14: **E**; stock count **U** (≥ 9 seen) | `SGF22_INIT_EVIDENCE.md` #47 | **O** (`a1` 0–40; 0 only with `reconnect`) |
| Stock grid (2 extra A0 after the ACK, A1 on the A0 grid) | `stock_grid` | 0/1 | **E** (stock shows 2 extra A0; RX04 reproduces) | `P51_FIRMWARE_SELECTION.md` | **O** (`grid`); the roadmap's split into `post_ack_extra_a0` and `a1_on_a0_grid` is **X** (untested apart) |
| Confirmation listen (700 µs window) | `listen` | 0/1 | **H** (50/51 confirmation) | RX03/RX04 | **O** (`listen`); `a1_listen_window_us` other than 700 is **X** |
| Cold A1 (power-down after each A1) | `cold_a1` | 0/1 | **H**, dropped from first passes (H-D) | RX09 | **O** (`cold`); invalid together with `listen` (roadmap) |
| Reconnect only (flight without bind) | `reconnect` | 0/1 | **E** (stock power-on always binds, §5 of SELECTION) | RX07/RX08 | **O** (`reconnect`); invalid with `a1 > 0`, `grid`, `listen`, `cold` |
| Bind period 15,910 µs; data period 3,970 µs; TX polls | `#define` | fixed | **E** (stock about 15,915 µs measured by the Sonoff; data ~3,980 uncalibrated) | Sonoff fixture; roadmap `op_slot_us` | **X** (timing parameters change the scheduler: excluded by the brief §7 until separately justified) |
| Last A1 → first operational packet | on the A0 grid | — | **H** | `P51_TRANSITION_STUDY.md` | **X** |

## 4. Telemetry and diagnostics

| Parameter | Location | Class | Milestone E |
|---|---|---|---|
| Telemetry status byte (bit 0 low battery, bits 7–4 level) | `F35_telem_decode` | **E** | read-only |
| Over-long status replies | `XN297_ReadEnhancedPayload` | fixed in this image: the decoded length is held to the requested one; the older images read uninitialised stack (`HARNESS_UB_FINDING.md`) | corrected (CF-17) |
| Logging on/off | EdgeTX option 0/1/2 | **C** | unchanged (option 2 = control permitted) |
| Logger records IDENT / A0 / A1 / FLIGHT_START / EPOCH… | P51 logger | **C** (format) | the evidence link: every effective configuration appears in the IDENT record of its epoch |

## 5. Historical presets: immutable reference candidates

| Preset | id | a1 | grid | listen | reconnect | cold | Derived address / row / order / hops | Historical outcome |
|---|---|---:|:-:|:-:|:-:|:-:|---|---|
| RX00 | 08 00 14 | 14 | 0 | 0 | 0 | 0 | 550800148F / 3 / table / 21,52,36,68 | stock P-51 identity: bound, motors and surfaces worked (V13, STOCK_ID run, 2,002 replies) |
| RX01 | 09 00 13 | 14 | 0 | 0 | 0 | 0 | 55090013F1 / 3 / table / 21,52,36,68 | novel identity; one of the runs H-S explains (`P51_FIRMWARE_SELECTION.md`) |
| RX02 | 09 00 13 | 28 | 0 | 0 | 0 | 0 | as RX01 | duration only (H-D); dropped from the first pass |
| RX03 | 09 00 13 | 28 | 0 | 1 | 0 | 0 | as RX01 | listen |
| RX04 | 09 00 13 | 28 | 1 | 1 | 0 | 0 | as RX01 | stock handshake bundle (D-3) |
| RX05 | 41 00 0F | 14 | 0 | 0 | 0 | 0 | 5541000F72 / 0 / table / 12,42,27,57 | **failed three times** on hardware |
| RX06 | 41 00 0F | 28 | 1 | 1 | 0 | 0 | as RX05 | failed (STOCK_HANDSHAKE, confounded with row 0: H-R) |
| RX07 | 09 00 13 | 0 | 0 | 0 | 1 | 0 | as RX01 | reconnect only |
| RX08 | 08 00 14 | 0 | 0 | 0 | 1 | 0 | as RX00 | reconnect only: answers H-S without binding |
| RX09 | 08 00 14 | 14 | 0 | 0 | 0 | 1 | as RX00 | cold A1 (conditional) |

The exact derived values are generated by `milestone-e/reference/sgf22_f35_reference.py` into `milestone-e/fixtures/reference_candidates.json`. The equivalence of each preset through the runtime path is in `REFERENCE_CANDIDATE_EQUIVALENCE.md`.

**Open hypotheses this milestone makes testable without reflashing:**
- **H-S:** the receiver keeps its stored identity.
- **H-C:** a novel identity needs the stock confirmation.
- **H-R:** the row matters.
- Any identity, row, order or CRC derivation alternative.
