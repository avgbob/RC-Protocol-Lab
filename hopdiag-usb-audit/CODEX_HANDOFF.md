# Handoff to the GUI developer (Codex)

Do not merge this branch into the GUI branch without explicit authorisation. Nothing here has been validated on hardware.

## Build the GUI adapter against one contract
- **Specification:** `CONTROL_PROTOCOL.md`, protocol 1. It covers grammar, verbs, codes, error order, the configuration semantics (tx/req/pend/eff/act), the hash rule, the lifecycle, versions and reserved verbs.
- **Simulator:** `tools/p51ctl_model.py` (`Module`). It is pure Python and has no dependencies. It is a second implementation that agrees byte for byte with the firmware core over 3,000 random streams (`tests/test_model_vs_firmware.py`). Use it as the GUI's offline device; do not write another.
- **Fixtures:** `tests/fw_vectors.json`, generated from the firmware core. Your adapter's parser must reproduce them (`tests/test_model_fixtures.py` shows how).
- **Reference host:** `host/p51ctl_host.py` shows framing, reply matching by seq, unsolicited `Z,0,...` lines, interleaved `P,` log lines, keep-alive and STOP on exit.

## Rules the GUI must follow
- On connect, send HELLO, then CAPS. Refuse to arm if `p` is greater than 1. Ignore unknown `;key=value` and `,key=value` items.
- Check `fw` and `cfg` on every reply.
- Show tx, req, pend, eff and act separately (from STATUS).
- Ask four physical confirmations (P propellers off, M motors disconnected, R restrained, F failsafe checked) before every ARM.
- Send a PING at least every 500 ms while armed: the link watchdog revokes after 2 s.
- Never retry APPLY automatically. A missing reply is "unknown"; read STATUS.
- Keep STOP visible at all times. Send STOP on close, error or loss of focus while armed.
- Treat `Z,0,OK,REVOKED_*` as authoritative and re-read STATUS.
- Option 2 at the radio is required. Moving it off 2 is the transmitter's veto.

## Do not reuse from HOPDIAG
- The in-callback service.
- INIT and INIT AUTO.
- Control-surface overrides.
- ROW, SR and TMAP.
- BIND and IDENT3 from USB.
- Any verb that changes throttle, channels, identity or hop order outside reviewed presets.
- 0x26.

## Coming later (reserved, `ERR,UNSUPPORTED` in protocol 1)
`LOG`, `PARAM` (the 11 research parameters), `EXP` (automated aircraft-off runs) and `BIND START|STOP`. See CONTROL_PROTOCOL.md §6–7. Design the GUI so these appear as capabilities discovered from CAPS/VERBS, not as hard-coded screens.

## Corrections to earlier statements
- Phase 7: Bayang-family receiver models exist (`receiver-sources/`); there is no SGF22/P-51 receiver model.
- The TIMER2 lost compare is compiled into every HOPDIAG image, V11REF and R2. The R2 machine code reproduces it in emulation, and TFIX1 removes it in emulation. Neither has been checked on hardware.
