# Real Target-Architecture Build Validation (STM32 & AVR)

**Claim Audited:** `ARCHITECTURE_DESIGN.md` in `6d7f3812` benchmarked Architectures A, B, and C only on host `x86_64` GCC (`Arch B = -144 B`, `Arch C = +112 B`).  
**Objective:** Compile Architectures A, B, and C using the **exact pinned MultiProtocol CI toolchains** (`arduino-cli 0.32.2`, `multi4in1:STM32F1@1.3.1` with `arm-none-eabi-gcc 8.3.1-1.4`, `multi4in1:avr@1.1.1` with `avr-gcc 7.3.0-atmel3.6.1-arduino7`) across all 5 requested targets and both telemetry configurations, plus verify isolated object metrics and multi-hundred-step stream equivalence.

---

## 1. Full MultiProtocol Integration Builds (30 Builds) [MEASURED]

Full CSV table: `followup/TARGET_ARCHITECTURE_SIZE_COMPARISON.csv` (raw JSON: `followup/data/real_mpm_build_results.json`).  
Baseline source: `avgbob-mpm-ro` ref `origin/test/f35-v13-integration-20261218` (read-only archive unpacked into disposable `/tmp/mpm-real-builds`).  
Telemetry-OFF disables `SGF22_HUB_TELEMETRY` (MultiProtocol's per-protocol SGF22 telemetry switch; note that disabling global `TELEMETRY` on upstream `MULTI_AIR` fails to compile in unrelated `Yuxiang_nrf24l01.ino:204` due to an upstream missing `#ifdef TELEMETRY` guard around `telemetry_lost`).

| Target | Telemetry | Max Flash | Arch A (Existing V13) | Arch B (Shared Helpers) | **Δ(B−A)** | Arch C (Profile Engine) | **Δ(C−A)** | RAM (A / B / C) | SGF22 Sym Size (A / B / C) | Fits Board? |
|---|---|---:|---:|---:|---:|---:|---:|---|---|---|
| **STM32 4-in-1 AIR** | ON | 120,808 B | 120,444 B | **120,380 B** | **−64 B** | 120,500 B | **+56 B** | 4704 / 4704 / **4712 (+8)** | 2156 / 2106 / 2235 B | **ALL PASS** |
| **STM32 4-in-1 AIR** | OFF | 120,808 B | 120,028 B | **119,980 B** | **−48 B** | 120,084 B | **+56 B** | 4704 / 4704 / 4704 | 1748 / 1703 / 1812 B | **ALL PASS** |
| **STM32 5-in-1 AIR** | ON | 120,808 B | 120,424 B | **120,364 B** | **−60 B** | 120,496 B | **+72 B** | 4664 / 4664 / 4664 | 2156 / 2106 / 2235 B | **ALL PASS** |
| **STM32 5-in-1 AIR** | OFF | 120,808 B | 120,024 B | **119,964 B** | **−60 B** | 120,080 B | **+56 B** | 4656 / 4656 / 4664 (+8) | 1748 / 1703 / 1812 B | **ALL PASS** |
| **T18 5-in-1 AIR** | ON | 120,808 B | 121,388 B (+580 ov) | **121,328 B (+520 ov)** | **−60 B** | 121,448 B (+640 ov) | **+60 B** | 4656 / 4656 / 4664 (+8) | — | **ALL FAIL (+520..+640 B)** |
| **T18 5-in-1 AIR** | OFF | 120,808 B | 120,972 B (+164 ov) | **120,928 B (+120 ov)** | **−44 B** | 121,032 B (+224 ov) | **+60 B** | 4656 / 4656 / 4656 | — | **ALL FAIL (+120..+224 B)** |
| **T-Lite 5-in-1 AIR** | ON | 120,808 B | 121,452 B (+644 ov) | **121,392 B (+584 ov)** | **−60 B** | 121,512 B (+704 ov) | **+60 B** | 4656 / 4656 / 4664 (+8) | — | **ALL FAIL (+584..+704 B)** |
| **T-Lite 5-in-1 AIR** | OFF | 120,808 B | 121,036 B (+228 ov) | **120,992 B (+184 ov)** | **−44 B** | 121,096 B (+288 ov) | **+60 B** | 4656 / 4656 / 4656 | — | **ALL FAIL (+184..+288 B)** |
| **AVR ATmega328P** *(SGF22-only protocol set; base MPM telemetry core overflows 32 KB by ~7.6 KB)* | ON | 32,768 B | +7,614 B ov | **+7,416 B ov** | **−198 B** | +7,716 B ov | **+102 B** | — | — | Linker delta exact |
| **AVR ATmega328P** | OFF | 32,768 B | +7,244 B ov | **+7,066 B ov** | **−178 B** | +7,292 B ov | **+48 B** | — | — | Linker delta exact |

---

## 2. Isolated Target Object Audit (Stack, Instruction Count, Branching, DCE) [MEASURED]

Compiled directly with `arm-none-eabi-gcc -mcpu=cortex-m3 -mthumb -Os -fstack-usage` and `avr-gcc -mmcu=atmega328p -Os -fstack-usage` (`followup/scripts/benchmark_target_objects.py`, raw data in `followup/data/target_object_audit.json`):

| Target | Arch | Total ROM | `.text` | `.rodata` | Static RAM | Max Stack (`.su`) | Total Insns | Callback Insns | Callback Branches |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **STM32 Cortex-M3** | Arch A | 2,124 B | 2,064 B | 60 B | 8 B | 32 B | 739 | 523 | 43 |
| **STM32 Cortex-M3** | **Arch B** | **2,087 B (−37 B)** | 2,030 B | 57 B | **7 B** | 32 B | **717** | 429 | 37 |
| **STM32 Cortex-M3** | Arch C | 2,212 B (+88 B) | 2,056 B | 156 B | 12 B | 24 B | 755 | 281 | 32 |
| **AVR ATmega328P** | Arch A | 2,372 B | 2,312 B | 60 B | 8 B | 10 B | 875 | 557 | 78 |
| **AVR ATmega328P** | **Arch B** | **2,225 B (−147 B)** | 2,168 B | 57 B | **7 B** | **4 B** | **838** | 438 | 70 |
| **AVR ATmega328P** | Arch C | 2,602 B (+230 B) | 2,446 B | 156 B | 10 B | 8 B | 928 | 283 | 42 |

**Inlining / Dead-Code Elimination & Scheduler Timing:**
- In Arch B, extracting `sgf22_setup_rf_channels()`, `sgf22_fill_trea()`, and `sgf22_fill_crc8()` allows Thumb-2 and AVR `-Os` to fold duplicate channel-setup and stick-packing prologues without adding a 96-byte `PROFILES[6]` descriptor table (`.rodata` stays `57 B` vs `156 B` in Arch C).
- In Arch C, the 96-byte `PROFILES[6]` table cannot be dead-code eliminated because `sub_protocol` is runtime-selected, AND the extra indirect field reads add **`+56 to +72 B`** total flash and **`+8 B`** static RAM on STM32.
- Callback scheduler return timings (`SGF22_PACKET_PERIOD = 11300 µs`, `SGF22_F35_PACKET_PERIOD = 10000 µs`, bind intervals) are **100% identical** across A, B, and C.

---

## 3. Packet-Builder Equivalence vs. Transport-State-Machine Equivalence [MEASURED]

Running our extended multi-hundred-step harness (`followup/scripts/test_stream_equivalence.c`, **6,445 events** across all 6 subtypes, dynamic sticks/switches, bind-to-flight transitions, 120-slot and `0x7B` sequence wraps, and simulated RX telemetry/ACK responses):
- **Arch A vs. Arch B:** **6 / 6 subtypes PASS (6,445 / 6,445 events byte-for-byte identical)** — both **packet-builder equivalence** AND **transport/telemetry state-machine equivalence** hold.
- **Arch A vs. Arch C:** **5 / 6 PASS, 1 / 6 DIFF (`sub=3`, `SGF22_CX10`)**:
  - Packet payloads, channels, and TX addresses were 100% identical (**packet-builder equivalence held**).
  - However, at event index 3, `Arch C` diverged in telemetry state (`tlinkA=1, tlostA=0, v1A=255` vs `tlinkC=0, tlostC=1, v1C=0`) because `PROFILES[3]` marked `CX10` as `TELEM_NONE`, whereas existing `Arch A` (and `Arch B`) still execute the `SGF22_HUB_TELEMETRY` RX check inside `SGF22_DATA1`.
  - This concretely proves that **profile-table abstractions can silently break transport/telemetry state-machine equivalence even when single-frame packet builders pass 100% of unit tests**.

---

## 4. Direct Answer: Does Architecture B Solve T18 / T-Lite AIR Flash Overruns?

**NO.** On T18 5-in-1 AIR (`+580 B` overrun, telemetry ON) and T-Lite 5-in-1 AIR (`+644 B` overrun, telemetry ON), Architecture B saves only **`60 B`** (~9–10% of the overrun), leaving T18 **`520 B` over** and T-Lite **`584 B` over** the `120,808 B` board limit. Even with `SGF22_HUB_TELEMETRY` disabled, Arch B saves only `44 B` (leaving T18 `+120 B` over and T-Lite `+184 B` over). Fixing T18/T-Lite AIR flash overruns requires build-matrix protocol selection or broader MultiProtocol flash reduction — **not** SGF22 refactoring.
