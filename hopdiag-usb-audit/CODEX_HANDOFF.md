# Handoff to the GUI developer (Codex)

Do not merge this branch into the GUI branch without explicit authorisation. Everything here is offline.

## Safe to reuse
- The line framing `<seq> <VERB> [ARGS]*XX` (XOR checksum, uppercase hex on send).
- The intake limits: 63-character lines, one line per service call.
- The HOPDIAG host-tool parsing of `Z,` ack lines and `J,` status lines (`tools/hopdiag_host/*`) as a starting point.
- R2's log records (`SESSION`, `EPOCH`, window counters) as the GUI's session and epoch source.

## Reuse with changes (see INTEGRATION_DESIGN.md §1)
- Duplicate handling must not assume the HOPDIAG behaviour. A reused seq with different text now gets `ERR,SEQ_REUSED`, not a false OK.
- Framing errors now echo the seq.
- Every ack carries `fw`, `exp`, `cfg`, `s` and `e`. The GUI must check `fw` and `cfg` on every ack.

## Must not reuse
- In-callback service.
- INIT and INIT AUTO.
- Control-surface overrides.
- ROW, SR and TMAP.
- BIND and IDENT3 from USB.
- Any verb that changes throttle, channels, identity or hop order outside the reviewed presets.
- 0x26 or any non-table P-51 parameter.

## Corrections to earlier statements
- Phase 7 said "no receiver model exists". Source-derived **Bayang-family** models (Silverware, LiteSilverware, RX_Bayang_Servo) exist, and their sources are now preserved (`receiver-sources/`). There is still no SGF22/P-51 receiver model.
- The TIMER2 lost compare is not R2-specific. It is compiled into every HOPDIAG image and V11REF, and probably occurred on hardware in HOPDIAG 3.3 (4 events in 110 min).

## Contract and tests
- `tests/vectors.json` holds input and expected ack lines from the reference model.
- The GUI's parser and the future firmware must both reproduce them.
- `tests/test_p51ctl_model.py` documents the behaviour behind every Phase H requirement.

## GUI behaviour required
See INTEGRATION_DESIGN.md §6. In short:
- separate EdgeTX, computer, pending, active and effective values;
- four physical confirmations before ARM;
- PING at least every 500 ms while armed;
- STOP always visible;
- no automatic APPLY retries;
- unknown is not the same as failed.

## Hardware validation
`HARDWARE_VALIDATION_CHECKLIST.md` (nothing executed).
