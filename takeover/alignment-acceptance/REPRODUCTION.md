# Reproduction

Python 3.13 (as run) standard library; Node for the GUI check; headless Chrome for the candidate's own GUI test. No hardware, no serial port, no RF. Run from the repository root on this branch.

```
A=takeover/alignment-acceptance
python3 takeover/alignment-completion/review_probes.py          # original 26 probes on frozen 483d9e2: 5 PASS / 21 FAIL
python3 $A/tests/ported_probes.py                               # 26 ported probes: 26 PASS, plus the new wide-window FAIL
python3 $A/tests/adversarial.py                                 # 37 cases, about 25 s
python3 -W ignore $A/tests/integration.py                       # live experiment with simulated receivers
python3 $A/tests/gui_consumer.py                                # real GUI renderer in Node
python3 $A/tests/real_data.py                                   # real recordings, cross-session pairs
python3 $A/tests/survey_evidence.py                             # search for two-receiver evidence
for t in test_alignment test_alignment_regressions test_bind_alignment test_alignment_gui test_experiment_dual test_experiment_live; do
  python3 -W ignore hopdiag-ng/host/tests/$t.py; done           # candidate's suites: 71 tests
(cd $A && sha256sum -c SHA256SUMS)
```

`adversarial.py` exits 0 when it completes; read HELD/BROKEN in its output. Seeds are fixed. Results are compared with a 1 µs allowance for integer timestamps. No candidate threshold was changed.

| Finding | Case | Fixture |
|---|---|---|
| IA-01 | A1, A2 | `A1_historical_60ms_window_*.json`, `A2_two_channels_*.json` |
| IA-02 | C1, C3 | `C1_alternate_slots_*.json`, `C3_two_bind_sessions.json` |
| IA-03 | B2, B3, `gui_consumer.py` | `B1_offset_at_miss.json` |
| IA-04, IA-05 | `integration.py` L2, L3 | A048 (committed) |
| IA-06 to IA-14 | D3, D5, D6, D4, B5, B7, C7, C4, D9 | generated in the script |
