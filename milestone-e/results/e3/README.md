# Author's test runs on the final build `p51r2e3` (DEV, emulation)

Image `22e04745d1647f73c186cbda8ecd6a1efb98f66b64516ce9b9c463ad868cecd0`, ELF `79ba372af542b6e259568263d057104124fd260e685e5befd8601b9f3e8cfdb3`, run from a clean checkout of `1b6b0e3a94554ee07d456dd9a8e3b6bcd12c239a`. Submitted for review, not accepted. One full log per run.

| Log | Command (from the repository root) | Result |
|---|---|---|
| `milestone_e.log` | `milestone-e/tests/test_milestone_e.py -v` | 62 of 62 |
| `host_link.log` | `hopdiag-ng/host/tests/test_p51ctl_link.py -v` | 29 of 29 |
| `r3_cases.log` | `takeover/verification/test_usbctl3_r3.py --image e3 --cases RA01a RA01d RA01e RA01f RA01h RA01i RA01j RA02` | 14 of 14 |
| `RA01g.log` | the same, `--cases RA01g` | pass, 6,426 positions |
| `RA01c.log` | the same, `--cases RA01c` | pass, 6,429 positions |
| `matrix.log` | `takeover/verification/test_usbctl3_matrix.py --images e3 --jobs 1` | 139 of 139 |
| `latch.log` | `takeover/verification/test_reconnect_latch_c3x.py … --fw p51r2e3` | 8 of 8 |
| `equivalence.log` | `milestone-e/tests/equivalence_evidence.py` | equivalent, 20 of 20 |
| `cost_new_commands.log` | `milestone-e/tests/measure_cost.py --mix 24` | at most 13,849 instructions |
| `cost_driver_mix.log` | `takeover/verification/measure_usbctl3_cost.py` | at most 11,712; longest masked run 1,411 |
| `resources.log` | `milestone-e/tests/measure_resources.py` | measured |
| `restart_invariant.log` | `takeover/verification/test_restart_invariant.py -v` | 3 of 3 |
| `workbench_backend.log` | `WORKBENCH_FIRMWARE_ELF=<image's firmware.elf.xz> milestone-e/tests/test_workbench_backend.py -v` | 17 of 17 |

`workbench_backend_attempt1_wrong_path.log` is a first run with a wrong command (an ELF without its binary beside it): 1 error, no result on the image. RA01b was not run: it is superseded by RA01g. The combined regression is open.
