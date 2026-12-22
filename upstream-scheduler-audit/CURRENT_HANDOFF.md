# CURRENT_HANDOFF: upstream scheduler audit

Branch: `research/upstream-scheduler-audit` (from `claude/independent-research-verification` at `76b12e5c87b70c7d1948c9e7c1a802a4f2d4d9c5`). That checkpoint was read and then re-tested. It is not the conclusion of this audit.

Upstream: `pascallanger/DIY-Multiprotocol-TX-Module` `bcf063c45aa8204437ae3fbd6a1633e03b2aaad1` (2026-12-21, "H36/Aurora").

## What is decided

| ID | Subject | Verdict |
|---|---|---|
| USA-A | Missed compare after `CCR += period` then clear `CC1IF`, when `diff == 0` | **CONFIRMED CONDITIONAL DEFECT** |
| USA-B | `!(next_callback & 0x8000)` hides an overrun of a period ≥ 16.384 ms | **CONFIRMED CONDITIONAL DEFECT** |
| USA-C | `uint16_t` tick conversion drops intervals ≥ 32.768 ms | **CONFIRMED UPSTREAM DEFECT** (encoding). No protocol failure demonstrated. Full-value shift is `9b499ab7` (2019-10-31), not the 2016 remainder multiply |
| USA-D | `XN297_ReadEnhancedPayload` uses `pcf_size` as a bound when `pcf_size > len` | **CONFIRMED UPSTREAM DEFECT**. Introduced `9356e765` (2021-08-25). PCF 29..32 is an ASan stack read. `len` is a maximum: SGF22/REALACC/XERALL need a shorter success. HOPDIAG's 1-byte reject is not the general fix |

USA-A is conditional on counter-edge compare semantics. A level model that reasserts `CC1IF` while `CNT == CCR` does not lose the compare. RM0008 does not decide. USA-B does not depend on that question. TFIX1 fixes A under the edge model and leaves B unchanged.

Our SAYZON / F-35 / P51 / HOPDIAG / USB changes did not introduce the scheduler. The same store-then-clear order is in upstream source and in 14 historical images (12 HOPDIAG, V11REF, R2).

## Do not

Do not flash, transmit, open an upstream issue, or push to Pascal. Do not edit development branches. The elapsed-overrun candidate has not been compiled for STM32 (no `arm-none-eabi-gcc` in the environment that produced this branch).

## Reproduce

```
cd upstream-scheduler-audit/repro
sh run_all.sh
```

`scheduler_host` and `usa_d_xn297` must each print `failures 0`. Pins: `pyelftools==0.32`, `capstone==5.0.6`, host gcc 12.2.0 with libasan. The HOPDIAG log and ELFs are already in this checkout under `research/F35_SGF22_FINAL_20261217/`. Upstream source was read from a separate clone of `bcf063c`.

## Where to read

1. `FINAL_VERDICT.md`
2. `FINDINGS_REGISTER.md`
3. `UPSTREAM_PROVENANCE.md` and `MISSED_COMPARE_ANALYSIS.md`
4. `LONG_PERIOD_ANALYSIS.md`, `TIMER_SEMANTICS.md`
5. `HISTORICAL_HARDWARE_EVIDENCE.md`, `AFFECTED_PROTOCOLS.md`
6. `CORRECTIVE_CANDIDATES.md`, `REGRESSION_RESULTS.md`, `HARDWARE_VALIDATION_PLAN.md`
7. `UPSTREAM_REPORT_DRAFT.md` is the earlier three-finding draft. It has not been sent.
8. `USA-C_PROVENANCE.md` and `USA-C_UPSTREAM_REPORT.md` are the interval history and the note that would go to Pascal. Not sent.
9. `USA-D_XN297_BOUNDED_RX.md` is the earlier index comparison. `USA-D_DECODER.md` is the decoder investigation (callers, contract, introduction, ASan). `USA-D_CALLERS.md`, `USA-D_COMPATIBILITY.md`, `USA-D_UPSTREAM_REPORT.md` (not sent). `repro/usa_d_xn297.c`, `logs/usa_d_xn297.txt`.
10. `USA-C_CHUNKED_INTERACTION.md` is why the pre-2019 wait should not be restored. Provenance itself is still `USA-C_PROVENANCE.md`.

## If resuming

The open item that changes the USA-A verdict is a silicon answer to "does `CC1IF` come back if software clears it while `CNT == CCR1`?". The minimum experiment is in `HARDWARE_VALIDATION_PLAN.md`. It was not run. Do not treat `logs/scheduler_host.txt` loss counts as hardware rates.

USA-C is closed as an encoding defect. Do not widen `<< 1` and do not restore the 0.5 ms chunk loop as the only scheduler. The chunk loop also serviced serial and telemetry and aborted on a protocol change; HEAD polls `Update_All` and does not abort. An opt-in has to keep a service call. NanoRF and Ansluta have only ever been shipped wrapped, and FrSky V bind has been wrapped since 1.3.0.43.

USA-D's proposed fix is `repro/usa_d_patch/xn297-enhanced-rx-length.patch`: store at most `len` bytes, then return 255 if `pcf_size > len`. It supersedes `XN297_ReadEnhancedPayload_cand` in `repro/usa_d_xn297.c`, which rejected before any store and could leave OMP's voltage salvage reading the previous packet. It was not applied to any firmware. Test: `repro/usa_d_patch/run.sh <upstream checkout>`. Do not replace it with `pcf_size > 1`. Do not open an upstream issue for either finding.
