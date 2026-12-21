# Reproduction procedures for the confirmed USBCTL1 defects

**Stable identifiers:** IV-F001, IV-F002, IV-F003. They will not be renumbered.

**Environment:** Linux, python3 ≥ 3.8, `pip install pyelftools unicorn capstone`. No compiler is needed for reproduction. This directory is standalone: copy `independent-verification/` anywhere and run `sh run_regression.sh` (about 2.5 minutes).

**Images:**
- original: `fixtures/usbctl1_510b8ec1.elf.xz`, the linked ELF of image 510b8ec1. Check it with `fixtures/SHA256SUMS`.
- `tools/iv_binary.py` proves that ELF + signature = image.

## IV-F001: revocation after APPLY still restarts the protocol

1. Load the compiled image in Unicorn (`tools/iv_ctl_emu.py`, `Fw(elf)`): protocol SGF22 (97), sub F35 (5), option 2, RX 0.
2. Send `1 HELLO`, `2 ARM n 60 PMRF`, `3 SET preset RX04`, `4 VALIDATE`, calling `p51_service()` 3 times after each.
3. Send `5 APPLY 8ac7be0a` and `6 STOP` in **one** write.
4. Call `p51_service()` **twice**, as `loop()` does in one idle pass before `Update_All()`.
5. **Observed (defect):** replies `APPLIED_RX04`, `STOPPED`; `protocol_flags` bit 1 (CHANGE_PROTOCOL) still set, so the next `Update_All()` runs `protocol_init()`. The compiled `SGF22_init()` then restarts into RX00.
6. **Expected:** bit 1 clear; no restart.

Automated: `tests/test_iv_usbctl1_findings.py::test_F001_revocation_before_restart_causes_no_restart` (also with DISARM and HELLO).

## IV-F002: USB control acts outside SGF22/F35

1. As above, but write `protocol` = 14 (Bayang) before step 2; option 2.
2. Run steps 2 to 4, then `5 APPLY 8ac7be0a`.
3. **Observed (defect):** `APPLIED_RX04`, and CHANGE_PROTOCOL set, i.e. a restart of the Bayang protocol is requested.
4. **Expected:** `ERR,NOT_P51` and no restart.

Automated:
- `test_F002_no_rf_effect_outside_sgf22_f35`;
- `tests/test_iv_scope.py` sweeps every protocol in the image (14, 30, 63, 97) plus absent ids 0, 1, 255, sub-protocols 0–7 and options {0, 1, 2, 3, 127, 255}: 336 combinations.

## IV-F003: replayed replies carry stale state fields

1. Run steps 1 to 4, then `5 APPLY 8ac7be0a`.
2. Run the restart (compiled `SGF22_init()`).
3. Resend the identical `5 APPLY 8ac7be0a` line.
4. **Observed (defect):** `Z,5,OK,APPLIED_RX04,…,exp=RX00,…,e=1`, while the module runs RX04 in epoch 2.
5. **Expected:** current fields, or an explicit replay marker. The IV proposal does both: `APPLIED_RX04;rep=1,…,exp=RX04,…,e=2`.

Automated: `test_F003_replayed_reply_does_not_carry_stale_state`.

## Whole-behaviour check

`tests/test_iv_differential.py`: 150 random adversarial streams against the independent specification model (`tools/iv_spec_model.py`). On 510b8ec1 it reports the F001 and F002 classes. On a correct image it reports nothing.
