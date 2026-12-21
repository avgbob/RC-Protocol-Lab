# SUPERSEDED (takeover, 2026-12-21)

This image (`769b51ad…`, P51_CTRL_1) and its runner and simulator (`p51-v13/computer_control_runner.py`, `control_simulator.py`, `control_experiment.py`) are kept unchanged for provenance. They are **not** an offered control path. The reason is in `takeover/TAKEOVER_AUDIT.md`, TAKEOVER-D2:
- while it holds control, the radio's receiver-number change is ignored;
- there is no lease and no option-2 veto;
- ownership ends only on RELEASE or a power cycle;
- it includes a USB bind.

**Replacement:** protocol 1 (USBCTL1 `510b8ec1…`, `hopdiag-usb-audit/CONTROL_PROTOCOL.md`). The host side is `hopdiag-ng/host/p51ctl_link.py` and `p51ctl_experiment.py`.

**Reproduce this image:** `python3 hopdiag-usb-audit/fw/build_variants.py … --only codex-ctl` (asserts `769b51ad`).

**Re-enable the live GUI path** (only to test the preserved code; never for hardware): `HDNG_ENABLE_SUPERSEDED_P51_CTRL1=1`.
