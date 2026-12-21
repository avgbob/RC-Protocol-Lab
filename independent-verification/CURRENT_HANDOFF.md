# CURRENT_HANDOFF: independent research and verification

**Read first:** RECOVERY_CHECKPOINT_20261221.md (session recovery, 10:41; independence caveat), then INDEPENDENT_REVIEW_STATUS.md, FINDINGS_REGISTER.md, DEVELOPER_ACTIONS.md.

**State:** round 2 (`7cb16db`) complete; recovery checkpoint `8eed273`; SELF-CHECK of takeover USBCTL2 `5a45c491` passes this branch's full suite (SELFCHECK_USBCTL2_20261221.md). IV-F012 confirmed; IV-F015 added (emulator stub). Two-receiver alignment review restarted and done: IV-F016, IV-F017. **Next:** F-35 historical items and the SGF22 comparison (RESEARCH_PRIORITIES 5-6), then H-R/H-A offline (3). `TWO_RECEIVER_ALIGNMENT_REVIEW.md` was lost in the interruption. Continuation runs in the takeover session: its reviews of the takeover correction are same-author SELF-CHECKs.

**Reproduce everything (Linux):**

```
pip install pyelftools unicorn capstone
cd independent-verification
python3 tools/iv_binary.py --ref ../p51-v13/consolidated-build-r2/firmware.elf:../p51-v13/consolidated-build-r2/P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin \
  --test usbctl1=../hopdiag-usb-audit/fw/images/ctl-on/firmware.elf.xz:../hopdiag-usb-audit/fw/images/ctl-on/P51_R2_USBCTL1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin \
  --test tfix1=../hopdiag-usb-audit/fw/images/tfix/firmware.elf.xz:../hopdiag-usb-audit/fw/images/tfix/P51_R2_TFIX1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin --out /tmp/b.json
python3 tests/test_iv_usbctl1_findings.py                         # 4 expected failures on ac04210 (F001-F003, F012)
python3 tools/iv_differential.py --elf ../hopdiag-usb-audit/fw/images/ctl-on/firmware.elf.xz --streams 300 --seed 11 --out /tmp/c.json
python3 tools/build_patched.py --patch patches/IV-F001-F003_usbctl1.patch --board <STM32F1/1.3.1> --gcc <xpack bin> --out /tmp/p
python3 tests/test_iv_usbctl1_findings.py --elf /tmp/p/firmware.elf --fixed
xz -dc ../hopdiag-usb-audit/fw/images/tfix/firmware.elf.xz > /tmp/tfix1.elf
python3 tools/iv_timer_models.py --elf r2=../p51-v13/consolidated-build-r2/firmware.elf --elf tfix1=/tmp/tfix1.elf --out /tmp/t.json
python3 tools/iv_hist_33.py --tar ../research/F35_SGF22_FINAL_20261217/raw/f35bridge_tree_20261217.tar.xz --out /tmp/h.json
```

**Next steps for the independent track:** RESEARCH_PRIORITIES.md.
