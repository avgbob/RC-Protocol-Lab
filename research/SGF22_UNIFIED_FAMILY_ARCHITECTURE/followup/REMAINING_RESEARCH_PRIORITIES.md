# Remaining Research Priorities (Ranked Engineering Backlog)

This backlog classifies every remaining open question after the adversarial review into **Do Now**, **Do Next (Only When Hardware Is on Bench)**, and **Explicitly Defer / Do Not Pursue**.

---

## 1. Do Now (High Value, Low Risk, No Hardware Needed)
1. **Keep V13 / Arch A Unchanged for PR #1231:** Do **not** churn PR #1231 or upstream MultiProtocol with an SGF22 rewrite right now. Measured STM32 savings from Arch B are only **44–64 B**, which does not solve T18/T-Lite AIR flash overruns.
2. **File/Note the Upstream `Yuxiang_nrf24l01.ino:204` Telemetry-Off Compile Bug (Observation Only):** Documented during our 30-build matrix: disabling global `TELEMETRY` fails on upstream `MULTI_AIR` because `Yuxiang_nrf24l01.ino:204` references `telemetry_lost` outside `#ifdef TELEMETRY`. (Do not touch upstream without explicit user direction.)

## 2. Do Next (Only When Target Hardware Is Available on the Bench)
1. **Non-F35 `sel ∈ {0, 1, 2}` Traversal Test (Priority #1 Scientific Gap):** Test at least one non-F35 SGF22-family receiver (e.g., P-51D, A160, T28, or F22S) across `sel ∈ {0, 1, 2, 3}` to resolve whether the F35 4-way permutation rule holds family-wide (closing the `p = 0.1667` non-F35 statistical gap).
2. **Second Independent F35 Receiver Unit (Priority #2 Statistical Gap):** Run a 4-ID prospective confirmation on a second physical F35 RX unit to rule out single-unit firmware variation.
3. **Stage 1 Generalized HOPDIAG Refactor (Priority #3 Tooling):** Only build Stage 1 (`hopdiag_engine.h` + `hd_adapter_sgf22.h`) right before the next SGF22-family plane (such as P-51D / A160) hits the bench.

## 3. Explicitly Defer / Do Not Pursue
1. **Do NOT Implement Architecture C (Declarative Profile Engine) in MultiProtocol:** Proven worse on **every single target** (+56 to +72 B STM32 flash, +8 B STM32 RAM, +48 to +102 B AVR flash) AND introduced a silent telemetry-state divergence on `SGF22_CX10`.
2. **Do NOT Replace the 20-Byte `rf_ch[5][4]` ROM LUT with a Formula:** Proven larger (+10 B STM32, +2 to +4 B AVR) and slower (4× more instructions on STM32) than the 20-byte ROM LUT.
3. **Do NOT Speculatively Build Stage 3 Multi-Chip HOPDIAG Adapters:** Wait until an actual non-XN297 target requires it.
4. **Do NOT Chase Single-OEM vs. Reference-SDK Ancestry via Further Literature Speculation:** Only MCU/PCB inspection or firmware dumps could separate H1 from H2, and neither affects MultiProtocol engineering.
