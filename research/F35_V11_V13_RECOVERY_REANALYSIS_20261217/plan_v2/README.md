# Confirmation plan, revision 2 (pre-registration, committed before any run)

Pre-registration for the V11/V13 recovery confirmation campaign.
- **Approved in principle:** Stages 1 and 2. They run only at operator checkpoints.
- **Stage 3:** not authorised.
- Start with `PLAN_v2.md`, then `PREREG_S1…`, `PREREG_S2…`, `OPERATOR_REQUIREMENTS_v2.md` and `HOPDIAG341_CAPABILITY_CHECK_v2.md`.

**Reproduce the schedule and predictions:** `python3 f35b_schedule.py && python3 make_predictions_v2.py`. Both are deterministic, so the output can be checked against `SHA256SUMS_v2.txt`.

**Simulations:** `python3 f35b_sim.py --help`.

Results will be added in a separate commit after the runs. This commit fixes the analysis before any data exist.
