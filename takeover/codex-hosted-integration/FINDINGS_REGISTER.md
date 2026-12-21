# Findings register

| ID | Severity | Affected commit | Reproduction and evidence | Expected / observed | Correction and coverage | Uncertainty |
|---|---|---|---|---|---|---|
| I1 | High | a9ab048 | Historical merge command in HISTORICAL_REPRODUCTION; six files, 16 sections | Clean integration / conflicts | Phase 3 merged cleanly; Git merge | Semantic conflicts require ongoing review |
| I2 | High | a9ab048 | `reproduce_historical.sh` | Integrated UX / missing markers | Phase 3 UX markers and browser tests | Hardware confirmation simulated |
| I3 | Medium | a9ab048 | `reproduce_historical.sh` | Assets load / route absent | Phase 3 hosted API whitelist tests | Reverse proxy untested |
| I4 | Medium | a9ab048 | Prior review and `test_hosted_api.py` | 400 / 500 | Phase 3 negative API test passes | None identified |
| I5 | Medium | a9ab048 | Prior review; cap unproven | Bounded export / unproven | Phase 3 small-cap and cleanup tests | Large real disk workload untested |
| I6 | High | a9ab048 | Prior review; lease API changed | Recovery and isolation / unproven | Phase 3 concurrency and worker tests pass | Power loss untested |
| I7 | Low | a9ab048 | Inspect both Compose files | Separate PG stack / old profile assumption | Phase 3 PG suite passes | Full PG HTTP app not implemented |
| R1 | High | 63b7ffa | Combined regression `host_harness.log.gz`; focused baseline test | All 43 tests pass / one assertion fails on both candidate and takeover baseline | None; inherited failure | Root cause not investigated |
| R2 | Gate | 63b7ffa | `run_combined_regression.sh` | Firmware audit passes / pinned GCC and BOARD absent | None | Must run in pinned toolchain |
| R1-resolution | Medium | takeover baseline and 4511abd | `trace_unusual_reply.py`, baseline/integrated logs | Two-byte air frame yields firmware `OP_REPLY,255`, not length 2 | Corrected host-harness regression distinguishes firmware one-byte path from parser; focused and full harness rerun | Hardware behavior untested |
| R2-resolution | Gate | 4511abd | Pinned archive hashes and `usb-audit-pinned-rerun.log.gz` | Pinned offline audit expected / passed | No source correction | Hardware readiness remains separate |
| C1 | Gate | takeover df0ceca | `python3 tools/build_review_packages.py --check` on untouched takeover and isolated merge | Current review manifest expected / USBCTL comparative manifest stale on both | Primary Claude must rebuild manifest after USBCTL3 updates and rerun | New c4 hardware readiness separate |
