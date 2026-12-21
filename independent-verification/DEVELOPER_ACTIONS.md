# DEVELOPER_ACTIONS (for the development session on `claude/unified-protocol-lab-takeover`)

**Status 2026-12-21 (after takeover `f93d5fa`; SELF-CHECK, see SELFCHECK_USBCTL2_20261221.md):**
- Done in takeover, by its own design: D-1 (USBCTL2 `5a45c491`), D-2, D-3, D-4a (validation U3b), D-4c (blank line + HELLO), D-5 (plan criteria now use the 1.5 ms guard), D-6 (`Reply.replay`), D-12.
- Partly done: D-4b (STATUS every 100 ms under bind load, U4).
- Open: D-7, D-8, D-11, D-13.
- **D-10 (instrumented timing builds):** awaiting an operator decision.


Affected commits: `ac04210` (origin) and its merge `757e9ca` on the takeover branch. Re-checked against takeover head `878127c`. The original image is blocked for hardware (`blocked/USBCTL1_510b8ec1_BLOCKED.md`). Acceptance of a replacement: `ELF=<candidate> sh run_regression.sh` (standalone; REPRODUCTION.md).

| ID | Action | Finding | Priority |
|---|---|---|---|
| D-1 | Review and integrate `independent-verification/patches/IV-F001-F003_usbctl1.patch`, or an equivalent fix, into `hopdiag-usb-audit/fw/control-src`. Rebuild USBCTL1. Run `tests/test_iv_usbctl1_findings.py --elf <new elf> --fixed` and `tools/iv_differential.py` | IV-F001, F002, F003 | High; before any USBCTL1 hardware session |
| D-2 | Update `test_p51ctl_firmware.py::test_retransmission_replays_without_reexecution` and `test_vectors_current` (IV-F013). CONTROL_PROTOCOL.md: add `NOT_P51` and `REVOKED_SCOPE`; replace the "replay identical" wording with the `;rep=1` rule; keep the §3 cancellation guarantee only once D-1 is in. Regenerate `fw_vectors.json` and update `tools/p51ctl_model.py` (the model-vs-firmware differential will flag every change) | IV-F001–F003 | High |
| D-3 | Add to the harness tests the "two `p51_service()` calls per idle pass before `Update_All()`" case | IV-F009 | Medium |
| D-4 | Host tool: add (a) an E-3b step that sends APPLY+STOP in one write and asserts no extra IDENT; (b) a `stress` action (STATUS every 50 ms for N s); (c) a leading `\r\n` before HELLO | IV-F007, F012 | Medium |
| D-5 | FIRST_HARDWARE_TEST.md: replace "about 430 µs" with the TIMING_BUDGET range and the 1.5 ms guard; state what the 25 s test does not establish | IV-F005, F007 | Medium |
| D-6 | The GUI must never update the displayed active configuration from a reply carrying `;rep=1` (after D-1), nor from a reply with a stale `e=` | IV-F003 | Medium |
| D-7 | PARAM design: no independent first-hop field; derived-row reporting for identities; bundle the stock-handshake parameters | Parameter audit | When PARAM starts |
| D-8 | Optional: firmware rejects ARM within 1 s after HELLO unless it is a new line, or requires a session token in ARM | IV-F004 | Low |
| D-9 | Commit the raw `P51-Diagnostic-Export-20261221_093358.zip` (SHA-256 866a73e7…88d5) with a manifest, so the failing-run A0/A1 timing can be analysed (E-0, hypothesis H-T) | Evidence preservation | High (cheap, unblocks offline research) |
| D-10 | Implement the `P51_TIMING_INSTR` option in R2, USBCTL1 (corrected) and TFIX1 alike (HW_TIMING_INSTRUMENTATION.md); off = byte-identical | Timing evidence | High, before the bench session |
| D-11 | PARAM tiers S/X, with physical execution disabled for X until each precondition (EXPERIMENT_RECOMMENDATIONS, revised audit) | Parameter audit | When PARAM starts |
| D-12 | Add the bind-state sentence to CONTROL_PROTOCOL.md §3 (FINDINGS IV-F001) | IV-F001 | With D-2 |
| D-13 | Offer the silicon probe (`silicon-probe/timer_cc1if_probe.ino`) to the operator: any STM32F103 board, no RF | Timer semantics | Medium, cheap |
