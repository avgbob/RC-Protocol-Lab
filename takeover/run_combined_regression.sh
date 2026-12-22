#!/bin/sh
# Combined offline regression for the takeover branch: firmware control, host layer, GUI/P51, Grok's HOPDIAG log
# analysis, browser flows and extracted packages. No serial port, no hardware, no RF.
#   GCC_BIN=<xpack bin> BOARD=<STM32F1/1.3.1> sh takeover/run_combined_regression.sh [LOGDIR]
# Exit status is non-zero if any suite fails; every suite still runs, and each has its own log in LOGDIR.
ROOT=$(cd "$(dirname "$0")/.." && pwd); cd "$ROOT"
# Default LOGDIR is outside the tree: repository scans (the hopdiag differential) must not see these logs.
LOG=${1:-${TMPDIR:-/tmp}/rc-lab-regression}; mkdir -p "$LOG"; FAIL=0; : > "$LOG/SUMMARY.txt"
run() { name=$1; shift
  if "$@" > "$LOG/$name.log" 2>&1; then r=PASS; else r=FAIL; FAIL=1; fi
  printf '%-34s %s  %s\n' "$name" "$r" "$(grep -E '^Ran [0-9]+|PASSED|FAILED|ALL OFFLINE' "$LOG/$name.log" | tail -1)" | tee -a "$LOG/SUMMARY.txt"; }
P="python3 -W ignore"
if [ -n "$GCC_BIN" ] && [ -n "$BOARD" ]; then run usb_audit_run_all sh hopdiag-usb-audit/run_all.sh
else echo "usb_audit_run_all                  SKIPPED (set GCC_BIN and BOARD)" | tee -a "$LOG/SUMMARY.txt"; FAIL=1; fi
run c3x_core_corpus         env FWCTL_VARIANT=c3x $P hopdiag-usb-audit/tests/test_p51ctl_firmware.py
run c3x_differential        env FWCTL_VARIANT=c3x $P hopdiag-usb-audit/tests/test_model_vs_firmware.py
run restart_invariant        $P takeover/verification/test_restart_invariant.py
run c4_core_corpus           env FWCTL_VARIANT=c4 $P hopdiag-usb-audit/tests/test_p51ctl_firmware.py
run c4r3_core_corpus         env FWCTL_VARIANT=c4r3 $P hopdiag-usb-audit/tests/test_p51ctl_firmware.py
run usbctl3_matrix_stored    $P takeover/verification/test_usbctl3_matrix.py --from-json takeover/verification/results/usbctl3/matrix_final.json
if [ -n "$GCC_BIN" ]; then
  xz -dkc hopdiag-usb-audit/fw/images/ctl-on-c2/firmware.elf.xz > "$LOG/usbctl2.elf"
  xz -dkc hopdiag-usb-audit/fw/images/experimental/ctl3x/firmware.elf.xz > "$LOG/ctl3x_r1.elf"
  xz -dkc hopdiag-usb-audit/fw/images/experimental/ctl3x-r4/firmware.elf.xz > "$LOG/ctl3x_r4.elf"
  xz -dkc hopdiag-usb-audit/fw/images/experimental/ctl3x-r5/firmware.elf.xz > "$LOG/ctl3x.elf"
  run dtr_race               $P takeover/verification/test_dtr_race.py --elf "$LOG/usbctl2.elf" --nm "$GCC_BIN/arm-none-eabi-nm"
  run reconnect_latch_c3x    $P takeover/verification/test_reconnect_latch_c3x.py --elf "$LOG/ctl3x.elf" --c2 "$LOG/usbctl2.elf" --nm "$GCC_BIN/arm-none-eabi-nm"
  run c3x_adversarial        $P takeover/verification/test_c3x_adversarial.py --elf "$LOG/ctl3x.elf" --r1 "$LOG/ctl3x_r1.elf" --r4 "$LOG/ctl3x_r4.elf" --nm "$GCC_BIN/arm-none-eabi-nm"
  xz -dkc hopdiag-usb-audit/fw/images/ctl-on-c4/firmware.elf.xz > "$LOG/usbctl3.elf"
  run reconnect_latch_c4     $P takeover/verification/test_reconnect_latch_c3x.py --elf "$LOG/usbctl3.elf" --c2 "$LOG/usbctl2.elf" --nm "$GCC_BIN/arm-none-eabi-nm" --fw p51r2c4
  # c4 r3: RA-01/RA-02 on the compiled USB transmit driver. The interrupt sweeps (RA01b, RA01c, RA01g) take over an hour
  # and are run per image, not here: takeover/verification/results/usbctl3-c4r3/.
  xz -dkc hopdiag-usb-audit/fw/images/ctl-on-c4r3/firmware.elf.xz > "$LOG/usbctl3r3.elf"
  run reconnect_latch_c4r3   $P takeover/verification/test_reconnect_latch_c3x.py --elf "$LOG/usbctl3r3.elf" --c2 "$LOG/usbctl2.elf" --nm "$GCC_BIN/arm-none-eabi-nm" --fw p51r2c4r3
  run usbctl3_r3             env NM="$GCC_BIN/arm-none-eabi-nm" $P takeover/verification/test_usbctl3_r3.py --fw "$LOG/usbctl3r3.elf" --cases RA01a RA01d RA01e RA01f RA01h RA01i RA01j RA02
  # Milestone E rebuild (fw=p51r2e2, development): its own suite, and every c4 r3 connection and release case on it
  xz -dkc hopdiag-usb-audit/fw/images/development/e2/firmware.elf.xz > "$LOG/e2.elf"
  run milestone_e            env NM="$GCC_BIN/arm-none-eabi-nm" $P milestone-e/tests/test_milestone_e.py
  run workbench_backend      env NM="$GCC_BIN/arm-none-eabi-nm" $P milestone-e/tests/test_workbench_backend.py
  run reconnect_latch_e2     $P takeover/verification/test_reconnect_latch_c3x.py --elf "$LOG/e2.elf" --c2 "$LOG/usbctl2.elf" --nm "$GCC_BIN/arm-none-eabi-nm" --fw p51r2e2
  run usbctl3_r3_on_e2       env NM="$GCC_BIN/arm-none-eabi-nm" $P takeover/verification/test_usbctl3_r3.py --image e2 --cases RA01a RA01d RA01e RA01f RA01h RA01i RA01j RA02
  # R-01 and the USBCTL3 boundary/ownership cases re-executed on EVERY image (historical failures listed in
  # takeover/verification/usbctl3_expected_failures.json; anything else, or a candidate failure, fails this suite)
  run usbctl3_matrix_all_images env NM="$GCC_BIN/arm-none-eabi-nm" $P takeover/verification/test_usbctl3_matrix.py --jobs 2 --cases \
      B1_r01_cap_rate0_STOP B1_r01_cap_rate8_STOP B1_r01_cap_rate64_STOP B2_r01_session10_rate64 B7_inflight_stop \
      B4_between_calls_STOP B6_host_stops_resumes C1_reset_after_latch C4_lifecycle D2_autobind_arm B8_bind_without_restart
fi
for t in test_p51ctl_link test_p51ctl_experiment test_p51_workflow test_experiment_api test_experiment_live \
         test_experiment_plan test_experiment_dual test_recorder_lifecycle test_ng_reader \
         test_hopdiag_log_analyze test_hopdiag_log_differential test_hopdiag_log_browser \
         test_transmitter_evidence test_control_state test_single_instrument; do
  run "$t" $P hopdiag-ng/host/tests/$t.py; done
for t in test_control_experiment test_control_simulator test_computer_control_runner; do run "$t" $P p51-v13/tools/$t.py; done
for t in test_hosted_api test_hosted_browser; do run "$t" $P hopdiag-ng/hosted/tests/$t.py; done   # Grok PR #5
run shared_contracts         $P contracts/test_contracts.py
run review_manifests         $P tools/build_review_packages.py --check
run test_scheduler_service   $P p51-v13/test_scheduler_service.py
run test_option_logging      $P p51-v13/test_option_logging.py
run test_p51_decide          $P p51-v13/contributor-r2-run/test_p51_decide.py
run host_harness             sh -c "cd p51-v13/host-harness && python3 -W ignore -m unittest test_firmware_harness test_bench_recorder"
for s in 1 2 3 4 6; do run verify_stage$s sh -c "cd p51-v13 && python3 -W ignore verify_stage$s.py"; done
run ux_workflows             $P tools/ux/test_ux_workflows.py
run app_gui                  $P hopdiag-ng/host/tests/test_app_gui.py
run gui_browser              $P tools/test_gui_browser.py
run extracted_gui_package    $P tools/test_extracted_gui_package.py
echo "overall: $([ $FAIL = 0 ] && echo PASS || echo FAIL)" | tee -a "$LOG/SUMMARY.txt"
exit $FAIL
