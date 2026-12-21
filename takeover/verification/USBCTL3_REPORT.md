# USBCTL3 (c4) author report: build, change surface, verification, cost (2026-12-21)

**Author verification only. Not accepted.** No hardware was used, nothing was flashed, no RF. Every time figure is an **emulated estimate**, not a measurement.
- Contract: `hopdiag-usb-audit/CONTROL_PROTOCOL.md` §3.2.
- Reviewer brief: `takeover/REVIEWER_HANDOFF_USBCTL3.md`.

## 1. Identity and reproducible build

| Image | SHA-256 | Bytes | Source commit (tree clean) | Status |
|---|---|---:|---|---|
| **c4 r2** `fw=p51r2c4` | `1fa0363e06946a96c6a09a2798ee4c207bab3c8e5eb6c93fee81717f3007af8a` | 68,964 | `1dd2fd35259627bfbabb0f9f44aad323fb3deb35` | **candidate**, for independent review |
| c4 r1 | `23c1b0783ffb5ac160a08761ea53df2f0e4f77dc50005b893ec45cad6ae2b3de` | 68,948 | `df0ceca247f854be06aa2b7691f808e34ef816bb` | superseded by r2 (§4.3); preserved in `fw/images/experimental/ctl4-r1` |
| `ctl4-off` (control compiled out) | `e41004b8…` = R2 | 63,060 | — | byte-identical to R2 (asserted by `build_variants.py`) |

Each image was rebuilt from its clean commit with xPack 8.3.1-1.4 (tarball `31338c3b…` verified) and board package 1.3.1 (tarball `1b95420a…` verified, `platform.txt` `a82b073a…`), and reproduced the hash above.
- The bin is the ELF's `objcopy -O binary` followed by the 24-byte MULTI signature (checked).
- The archived ELF and a fresh build differ only in the ELF header's `e_shoff`. Loaded code and the symbol table are identical (checked).

Sizes (text / data / bss): c2 64,252 / 3,640 / 4,472; c3x r5 64,860 / 3,640 / 4,504; **c4 r2 65,300 / 3,640 / 4,912**.
- Control state `p51ctl::S` grows from 420 to 836 B: the 384-byte reply queue, the 176-byte formatting buffer that replaces the 176-byte single reply, and the stage fields.
- Flash: +1,048 B against c2, +440 B against c3x r5. 51,844 B headroom remains.

## 2. Change surface (A5, A7)

`hopdiag-usb-audit/tools/elf_fndiff.py` on the linked images:

| Against | Only in c4 | Changed | Unchanged |
|---|---|---|---|
| c3x r5 | `__wrap_SetDeviceAddress`, `p51ctl_stale_left()` | `p51_service()` and `SGF22_init()` (the core and `init_preset` are inlined there), `p51ctl::ack/init/revoke`, `usbReset` (call target only: the wrap) | 451 functions, including `loop()`, `SGF22_callback()`, every timer and RF function; the vector table and init arrays are equal |
| c2 | c3x's latch functions plus the two above | the same, plus `USBSerial::begin()` (c3x's hook wrap) | 447 |

- **The bus-reset wrap is precisely targeted.** `usbReset` calls `__wrap_SetDeviceAddress`; `In0_Process` (`SET_ADDRESS`) still calls the real `SetDeviceAddress`. Checked by disassembly.
- **TFIX1 stays separate.** c4 contains no timer change.

## 3. What c4 changes (summary; the contract governs)

1. **R-01.** APPLY stages; release happens at the input-snapshot bound; the commit point is the `Update_All` restart. Exact outcomes: 0 before the commit point; 2 after it; radio restarts are the radio's. Input is read while replies drain, through a 384-byte FIFO.
2. **R-02 / R-03.** A USB bus reset is a connection boundary through `--wrap=SetDeviceAddress`. The review's stale re-base is kept as a second guard.
3. **R-04.** ARM is refused with `AUTOBIND`. `tick()` revokes on autobind and on bind. The glue never raises a restart under `WAIT_BIND`, autobind or a bind in progress (r2), and never withdraws a radio-held flag.
4. **R-05.** Costs are reported as maxima over states (§5).
5. **R-07.** Last-command-only duplicate memory is documented as a host obligation.

## 4. Verification

### 4.1 USBCTL3 matrix (tests written first: commit `e398296`, before any c4 source)

`takeover/verification/test_usbctl3_matrix.py` runs on the compiled images in Unicorn with `usbctl3_emu.py`.
- **USB model:** libmaple-faithful RX ring with the NAK rule; TX either capped per call or as a ring, at host read rates 0, 1, 8, 16, 32, 48 and 64 B per call.
- **Compiled ISRs:** the image's own DTR hook and bus-reset wrap are executed.
- **Interrupt injection:** symbol-located, PRIMASK-honouring, and every case asserts that it fired.
- **Radio model:** `Update_All` / `protocol_init`, including the `WAIT_FOR_BIND` path.

Results (`results/usbctl3/matrix_final.json`; historical failures per image in `usbctl3_expected_failures.json`):

| Image | PASS / 139 | Recorded historical failures (`usbctl3_expected_failures.json`) | Max instructions per call (passing cases) |
|---|---:|---|---:|
| **c4 r2** `1fa0363e` | **139** | none | 10,556 (C4_lifecycle) |
| c4 r1 `23c1b078` | 138 | `B8_bind_without_restart` (the r1 defect, §4.3) | 10,556 |
| c3x r5 `84c3d567` | 19 | 120: R-01 at **every** read rate (65-byte APPLY reply), B3/B4/B5/B6/B7, D2/D5 (R-04), C1/C2/C3/C4 (bus reset: R-02/R-03) | 9,644 |
| c3x r4 `8ee0df35` | 19 | 120: the same as r5 | 9,644 |
| c3x r1 `27309597` | 19 | 120: the same families | 9,595 |
| c2 `5a45c491` | 47 | 92: R-01 below 64 B/call and at s ≥ 10 or e ≥ 10, B3–B7, D2/D5, C2–C4, C6 (N1) | 9,281 |
| c1 `510b8ec1` | 15 | 124: also F001/F002 (scope) and F003 | 6,521 |

- **G1 holds.** Every new test fails on c2 and c3x r4/r5 where the defect exists, with an exact value, and passes on c4 r2.
- Every historical failure is an assertion failure; there is no harness error.
- The connection-boundary failures were traced per event. c3x r5 holds the boundary for DTR fall/rise, observed absence and unconfigured, and leaks only at a bus reset. c2 also leaks at a fast DTR fall/rise (its documented N1). c4 holds all four.
- Full run: ~2 h 10 min on 2 cores, `--jobs 2`.
- The combined regression re-executes a fast subset on every image (`usbctl3_matrix_all_images`) and re-classifies the stored full run (`usbctl3_matrix_stored`, `--from-json`).

### 4.2 Existing gates on c4 r2

| Gate | Result |
|---|---|
| PC-harness corpus `FWCTL_VARIANT=c4` (44 tests; the c4 harness sends ≤ `min(64, rate)` per call) | OK. Four expectations differ from c2, each marked `c4` in the test with its §3.2 rule. The c2 fixture comparison differs only by identity and `stg=` |
| c2 and c3x corpora, model-vs-firmware differential and fixtures | OK, unchanged |
| `test_restart_invariant.py` (c2, c3x, c4; protocol_init early returns, D4) | OK |
| `repro_usbctl1.py` (IV-F001 STOP/DISARM/HELLO, F002, F003, F012) | every `contract_holds` true (`results/usbctl3/repro_usbctl1_c4r2.*`) |
| `test_reconnect_latch_c3x.py --fw p51r2c4` (bootloader B1/B2 identical to c2; latch L0–L5) | 8 OK |
| IV `run_regression.sh` at the reviewer's pinned `7cb16db`, `ELF=c4 r2` | findings `--fixed` OK; **336-combination scope sweep OK**; differential: see §4.3 |
| Reviewer's `run_review.sh` with c4 in both roles (G4) | A1 ×4, A3 ×2, A4, A5, A7 ×2, A8 ×2 PASS. A2 and A6 ×5 FAIL for reviewer-side reasons (`REVIEWER_HANDOFF_USBCTL3.md` §4) |

### 4.3 IV differential (pinned `7cb16db`): every difference class explained

The IV specification model encodes c1/c2 semantics.

| Class | c3x r5 | c4 r1 | c4 r2 | Explanation |
|---|---|---|---|---|
| `reply_differs` → `NEED_HELLO` | yes | yes | yes | c3x connection rule, kept in c4 (§3.2.5) |
| `reply_differs` → `NOT_ARMED` / `BIND_ACTIVE` after a bind | — | yes | yes | §3.2.3 item 6: a radio bind revokes control |
| `restart_not_allowed_by_spec` | — | **yes** | — | **r1 defect:** the revert restart raised *during* a radio bind flagged without its restart. Fixed in r2 |
| `restart_missing` | — | — | yes | r2 rule (§3.2.6): no control restart during a bind. The model owes the revert at once; r2 raises it when the bind ends |

- The IV harness toggles "bind in progress" with no restart. In `Multiprotocol.ino` every bind start raises and consumes a restart in the same `Update_All`, where `init_preset` cancels the override and no revert is owed. So the last two classes arise only in that model state.
- c4 r2 makes radio ownership independent of that ordering.
- Raw data: `results/usbctl3/iv_differential_c4r2.json` and `iv_differential_c3x_r5.json`.

## 5. Cost (R-05). Estimates only

| Image | Max instructions per `p51_service()` call | Where | Source |
|---|---:|---|---|
| c2 | 9,315 | STATUS duplicate | reviewer `adv_cost.py` (reproduced ±0) |
| c3x r1 | 9,643 | STATUS duplicate | reviewer `adv_cost.py` (reproduced ±0) |
| c3x r4/r5 | 9,696 | STATUS duplicate | reviewer `adv_cost.py` |
| **c4 r2** | **10,123** | STATUS duplicate | reviewer `adv_cost.py` |
| **c4 r2**, over every USBCTL3 matrix case | **10,556** | C4_lifecycle (a boundary: revocation notice, queue drop, STATUS) | `matrix_final.json` (`max_instr_per_call`) |

Against c2's figure, +808 instructions (+8.7 %) on the reviewer's mix; the matrix maximum is 10,556. The causes are the `stg=` STATUS field, the reply-queue append (`memmove` of at most 384 B) and the release check.

At 72 MHz and CPI 1–2 the matrix maximum of 10,556 is an **estimated** 147–293 µs: inside the < 500 µs per-call criterion (E4), with the 1,500 µs start guard in `loop()` unchanged. Flash wait states and interrupt load on silicon are not measured: bench step T3, after review.

## 6. Not established

- No silicon timing.
- The order in which `usbReset` calls the wrap and empties the rings is taken from the libmaple source and modelled. The wrap itself is verified in the image.
- Host-driver DTR at enumeration (U-4) is no longer relied on, because a replug is a bus reset.
- The reference firmware's `XN297_ReadEnhancedPayload` reads uninitialised stack bytes for a longer-than-requested reply (`takeover/codex-hosted-integration/HARNESS_UB_FINDING.md`). This is outside the control code and not changed here.
