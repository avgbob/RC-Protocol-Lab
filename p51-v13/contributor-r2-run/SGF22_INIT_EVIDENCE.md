# SGF22-family operational initialisation: evidence matrix

**Scope.** This answers what 0x26 means in upstream SGF22, and whether anything shows how the F-35 or P-51 start their operational counter and hop. Offline only. No firmware was built, and R2 is unchanged. **Nothing here implies that the P-51 uses 0x26.**

**Classes:**
- **M**: direct measurement on hardware.
- **S**: source-derived (behaviour of MULTI code, not of a stock transmitter).
- **F**: family or cross-protocol analogy.
- **U**: unresolved hypothesis.

Upstream sources are cited as `fork:<commit>` (avgbob/DIY-Multiprotocol-TX-Module).

## Matrix

| # | Question | Finding | Class | Source |
|---|---|---|---|---|
| 1 | Where does 0x26 come from? | `packet_sent = packet_count = 0x26; // TX2:26 TX3:26` in `SGF22_init`. Introduced in the protocol's first commit, **fork:31a9f68** (2024-02-15, pascallanger, "New protocol SGF22 – Only 1 ID!"). The value is unchanged in every later commit. The dumps themselves are **not** in the repository; only the comment cites two stock transmitters (TX2, TX3) | S (comment citing unpreserved stock dumps) | fork:31a9f68; `SGF22_nrf24l01.ino` 617 at 0030585a |
| 2 | Is 0x26 a transmitted value or internal state? | **Both.** `packet_count` is transmitted as byte 1 ("sequence") of **bind and data** packets. `packet_sent` is the internal 0–0x7B cycle that selects the hop (`XN297_Hopping(packet_sent & 3)`); it is copied into `packet_count` when `packet_sent & 3 == 2`. Because `packet_count` is preset before binding, every bind packet also carries 0x26. So the dump note "26" may describe the bind packets, the first data packet, or both: **not determinable** | S, U (what the dumps showed) | `SGF22_send_packet`, fork:31a9f68 |
| 3 | Relationship to the first hop | First data packet: `packet_sent = 0x26`, so hop index **2**, sequence 0x26; then hop indices 3, 0, 1. The author states the hop/sequence alignment is **not** established: "from the dumps I can't really say how hop and seq are sync, there could be an offset (0,1,2,3)" | S, U | fork:31a9f68 comment |
| 4 | Fresh bind, reconnect, power-on | Upstream SGF22 is autobind: `BIND_IN_PROGRESS` and the 0x26 preset on every init, so the MULTI start is identical in all three cases. Stock behaviour for each case: **no evidence** | S, U | `SGF22_init` |
| 5 | F-35/P-51 counter in V13 | V13 F35 uses a different counter: `packet_count` 0–119, byte 0 = `0x80\|((c>>1)&0x3C)\|(c&1)`, hop `(c>>1)&3`. It starts at **0**, so its first hop is index 0 (ch 21 for row 3). That is a V13 design choice, not a stock observation | S | `SGF22_nrf24l01.ino` 130–159, 206 (0030585a) |
| 6 | Stock P-51 counter format | Byte 0 has the V13 layout (tour counter in bits 2–5 stepping +4 per visit, pair bit 0, flag in bit 7), and bytes 1–8 match V13. The initial value and first hop are **not observed** (P51_TRANSITION_STUDY.md) | M (format); U (initial value) | ctrl_bytes.json (duet-p51-forensics); C1 fixtures |
| 7 | F-35 captures with a continuous bind→operation transition | **None.** Bind recordings are on ch 28, which is not an F-35 hop channel. Two contain sporadic weak (`rpd=0`) control frames that leaked onto ch 28 (P051 A051 from +321.8 ms after the last bind frame, P052 A049 from +238.3 ms), with gaps of 4–700 ms between frames. First tour values seen: P051 `9c` (tour 7) then `80`; P052 `80`, `85`, `ac`… The first visible frame is not the first transmitted, and bind frames are themselves missing in those recordings (P052 A049: 0 A1 logged), so the initial counter or hop **cannot** be established | M (frames); U (initial values) | c1_hw_20261219 P051/P052; bind_state_table.csv |
| 8 | Other protocols with a nonzero start | SLT6: hopping starts at index 1 ("verified from captures"). JIABAILE: hop index 7. Several protocols preset `packet_count` to nonzero values, many of which are timeouts, not counters. None is SGF22-family | F (cross-protocol) | `SLT_ccnrf.ino` 418, `JIABAILE_nrf24l01.ino` 448 (0030585a) |
| 9 | Receiver-side requirements in existing models | **No receiver model exists** for SGF22/F35/P51 in MULTI (no RX protocol) or in HOPDIAG-NG. `family_models.py` and `sgf22_family.json` model only identity→address and channel **membership**, not order, start or synchronisation | S (absence of a model) | `hopdiag-ng/host/hypotheses/family_models.py`; `autodiscover/signatures/sgf22_family.json` |
| 10 | Can a wrong initial counter prevent acquisition? | **Measured bound:** V13's counter-0 start controlled the P-51 with its stored identity (STOCK_ID run: 2,002 replies, "bound, motor and surfaces work"), and binds the F-35 including novel identities. So whatever the stock start is, a counter-0 start did **not** prevent operation in those cases. **Unresolved:** whether a receiver committing a **new** identity depends on the first operational counter or hop (for example, by expecting the first packet on a particular hop or with a particular counter) | M (bound); U (new-identity case) | INVENTORY.md (66e4365); P51_CAUSAL_HYPOTHESIS_MATRIX.md |

## Conclusions

- **0x26 is upstream SGF22's preset for its transmitted sequence byte.** The comment says it came from two stock dumps. Those dumps are not preserved, and whether they showed it on bind or data packets is unknown.
- **0x26's hop alignment (index 2) is explicitly a guess by its author.**
- **The F-35/P-51 use a different counter format,** so 0x26 does not transfer numerically.
- **The only transferable idea is that the stock may start mid-sequence.** That is an analogy (F) and a hypothesis (U), not evidence for the P-51.
- **The start counter is not required for operation with a stored identity** (M, item 10). Its role in committing a new identity is untested.

## Parameters for the optional USB-control interface (for Codex; no firmware now)

These should be exposed as **experiment parameters**, defaults equal to V13 and range-checked, so that a later single-flash diagnostic can test the initialisation hypotheses without a new build:

| Parameter | V13 default | Range | Hypothesis served |
|---|---|---|---|
| `op_counter_start` | 0 | 0–119 | Stock may start mid-sequence (#5, #10) |
| `op_first_hop_index` | `(op_counter_start>>1)&3` | 0–3, or derived | First-hop requirement (#3, #10) |
| `op_seq_flag_initial` (byte-0 bit 7) | 1 | 0/1 | Initial flag state |
| `op_start_delay_us` (last A1 → first operational packet) | V13: on the A0 grid at +15,910 µs after the last A1 | 0–50,000 | Transition timing (P51_TRANSITION_STUDY.md) |
| `op_slot_us` | 3,970 | 3,960–3,990 | Stock about 3,980 (uncalibrated) |
| `a1_count` | 14 | 1–40 | Stock A1 count unknown (≥ 9; 2 seen in R1 A047) |
| `post_ack_extra_a0` | 0 | 0–4 | Stock shows 2 |
| `a1_on_a0_grid` | 0 | 0/1 | Stock grid alignment |
| `a1_listen_window_us` | 0 | 0–1,500 | 50/51 confirmation |
| `inter_a1_power_down` | 0 | 0/1 | Cold versus warm A1 (RX09) |
| `bind_identity` (ID0–ID2) | generated | any | Identity hypotheses (RX01/RX05) |

**Safety constraints for the interface:**
- Parameters are accepted **only before** an experiment starts. Each one is echoed in an acknowledged and logged `EXPERIMENT` record.
- No command may start binding or RF transmission. Binding stays tied to the transmitter's Bind switch, and throttle and failsafe handling are unchanged.
