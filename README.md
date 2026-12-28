# RC-Protocol-Lab: SAYZON F-35 / SGF22 receiver research

This repository holds bench research on the SAYZON (Park10) F-35 RC aircraft receiver, which uses an XN297-compatible radio, and its support in the open-source [DIY MultiProtocol TX Module](https://github.com/pascallanger/DIY-Multiprotocol-TX-Module) firmware.

**Status:** research complete (December 2026). The resulting firmware change is experimental and has not been flight-validated.

**Start here:** [`research/F35_SGF22_FINAL_20261217/`](research/F35_SGF22_FINAL_20261217/), which contains the final findings, evidence matrix, correctness audit and the full reproducibility package. See [`RESEARCH_INDEX.md`](RESEARCH_INDEX.md) for what each part is and what was withdrawn.

## Main result

On this receiver, both the RF channel row and the order of that row's four channels come from one 8-bit sum of the three identity bytes:

```c
uint8_t sum      = (uint8_t)(id0 + id1 + id2);  // 8-bit wrap
uint8_t row      = sum % 5;                     // SGF22 hop-table row
uint8_t selector = sum & 3;                     // channel order within the row
// orders as positions in the existing (interleaved) SGF22 table row:
// 0: 0,1,2,3 (table)  1: 0,3,1,2 (descending)  2: 0,2,1,3 (ascending)  3: 0,3,2,1 (table reversed)
```

## How strong the evidence is

| Claim | Evidence | Strength |
|---|---|---|
| Row = 8-bit three-byte sum mod 5 | Direct, preregistered row tests with the hop row overridden while the address and binding stayed fixed. Identities 08 01 92, 08 01 91, 88 00 92 and 08 02 F7 each answered on one row only; 08 02 92 conditionally | Strong |
| Recovery order = `sum & 3` permutation | Fitted on 10 identities, then 4 declared tests passed; 2 identities partial or unresolved, 1 inconclusive | Supported; describes the receiver's recovery behaviour |
| Factory transmitter order | Captured directly on **two** stock transmitters: 08 00 92 ascending, 08 00 B1 descending | Two identities only |
| Other SGF22-family products | Public XN297Dump captures (FMS T28, KF700 J20, SG F22, CX-10 after a tool correction) agree retrospectively; WPL, YuXiang and FX differ | Retrospective corroboration, not prediction |
| Better flight or fewer dropouts | Not demonstrated. Cutting to one channel causes a short dropout even with the stock order | Untested in flight |

## Safety

The HOPDIAG binaries (`research/F35_SGF22_FINAL_20261217/firmware/bin/`) and the diagnostic builds inside the raw bench archive are **bench diagnostics**, to be used only with motors physically disconnected. After an explicit operator confirmation they can command a small throttle step. **They are not flight firmware. Do not fly them.** Their readable source, for every version from 3.0 to 3.4.1, is in [`hopdiag/`](hopdiag/).

The P-51 and Experiment Workbench diagnostic images are collected in [`diagnostic-firmware/`](diagnostic-firmware/README.md), each with its description, test status, hash and source commit. They are bench diagnostics too, under the same conditions.

The raw bench archive also contains earlier A/B builds, kept as evidence only.

The experimental V13 firmware is on [`sayzon-f35-v13-experimental`](https://github.com/avgbob/DIY-Multiprotocol-TX-Module/tree/sayzon-f35-v13-experimental). It has not been flight-tested.

## How this research was produced

All bench hardware was operated by a person, and every experiment was preregistered before its data was collected. AI assistants (Claude, Codex, Grok) wrote much of the tooling, analysis and documentation under human direction. Their output was checked against raw data, and the audit is included.

## History of this repository

The working history of this project, including preservation archives and earlier analyses, is kept privately. This repository holds the published results as a fresh history. Commit IDs cited inside the reports (for example `6e624664`, `8489e750`) refer to that working history; the corresponding content is in the folders below.

- Final findings: [`research/F35_SGF22_FINAL_20261217/`](research/F35_SGF22_FINAL_20261217/)
- Cross-family census and XN297Dump defects: [`research/UPSTREAM_MOD4_CENSUS/`](research/UPSTREAM_MOD4_CENSUS/)
- Timing calibration (TX completion, receive window, constants): [`research/F35_TIMING_CALIBRATION_20261217/`](research/F35_TIMING_CALIBRATION_20261217/)
- V11 vs V13 recovery re-analysis (receiver step timing, retain-one disadvantage): [`research/F35_V11_V13_RECOVERY_REANALYSIS_20261217/`](research/F35_V11_V13_RECOVERY_REANALYSIS_20261217/)

## Also in this repository

Sanwa / Airtronics FHSS-1 on a 92224, after the Step 8 bind test: the next bench bind is chosen in [`research/SANWA_92224_STEP8_NEXT_20261228/`](research/SANWA_92224_STEP8_NEXT_20261228/). That test has not been run. The F-35 result above is unchanged.

## Licence

- Code, firmware source and binaries: GPL-3.0-or-later ([`LICENSE`](LICENSE)).
- Documentation and the author's own data: CC BY 4.0 ([`LICENSE-docs.md`](LICENSE-docs.md)).

Third-party material is cited, not relicensed. See [`NOTICE.md`](NOTICE.md).

## Acknowledgements

Thanks to Pascal Langer and the MultiProtocol contributors for the firmware this work builds on, and to the community members whose public XN297Dump captures are cited in the cross-family analysis.
