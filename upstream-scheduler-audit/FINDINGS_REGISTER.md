# Findings register

Stable ids for this audit. Inherited ids are leads that were re-checked, not adopted.

| ID | Verdict | One line |
|---|---|---|
| USA-A | **CONFIRMED CONDITIONAL DEFECT** | Stock order clears `CC1IF` after publishing the compare, and `diff == 0` waits. Under edge semantics that wait is one revolution (32.768 ms). Under level semantics it is not. Silicon not measured |
| USA-B | **CONFIRMED CONDITIONAL DEFECT** | The `0x8000` guard is intentional. An overrun of a period ≥ 32768 ticks then waits one revolution, in both flag models. TFIX1 does not fix it. No stock protocol shown to overrun |
| USA-C | **CONFIRMED UPSTREAM DEFECT** | `(uint16_t)(us << 1)` cannot represent a request ≥ 32768 µs. Introduced as a full-value shift by `9b499ab7` (2019-10-31); before that, long returns were chunked. FrSky V bind 53460→20692 µs, Ansluta 65535→32767 µs, NanoRF 40000→7232 µs. No link failure demonstrated. History in `USA-C_PROVENANCE.md` |
| USA-D | **CONFIRMED UPSTREAM DEFECT** | `XN297_ReadEnhancedPayload` CRC-reads `buffer[pcf_size+3]` past the copied prefix when `pcf_size > len`. Same defect as `HARNESS_UB_FINDING.md` (`3c617d0`). HOPDIAG `F35_hd_read` rejects `pcf_size > 1` before that read and does not patch the shared function |

## Inherited leads

| Lead | What this audit did with it |
|---|---|
| IV-F006 (loss depends on the compare model) | Agreed, and re-derived on a different model (`scheduler_host`), not on the Unicorn grid. The 34/288 figure is not reused. Verdict is USA-A |
| IV-F008 (four HOPDIAG 3.3 events) | Log re-read. The four sums 32767/32768 and the four 64.20 ms tours reproduce. The post-hoc 323–328 µs p-value is not reused. One "tour under 20 ms" did not reproduce in file order. Mechanism stays an inference. See `HISTORICAL_HARDWARE_EVIDENCE.md` |
| IV-F010 (periods ≥ 16.384 ms) | Agreed that the guard disables late detection, including on TFIX1. Classified as USA-B: real hole, conditional on an overrun, guard kept |
| Phase-5 "152 wraps" and "34/288" | Not re-measured. R2's ELF does contain the stock sequence. Those counts stay someone else's model-and-grid results |

## Explicit non-findings

- The scheduler bug was not introduced by SAYZON, F-35, P51, HOPDIAG or USB control. Provenance is `f557609` (2016) for the clear-after-add order and `9b499ab7` (2019-10-31) for the guard, both still at upstream `bcf063c`.
- No upstream protocol is declared broken.
- Emulator loss counts are not hardware rates.
- TFIX1 is a candidate for USA-A only. It is not an upstream fix and it does not close USA-B or USA-C.
