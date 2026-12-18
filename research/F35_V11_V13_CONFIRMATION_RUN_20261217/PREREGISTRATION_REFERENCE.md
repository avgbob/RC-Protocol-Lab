# Pre-registration

The pre-registration is in this repository at commit `db6193f`, folder `research/F35_V11_V13_RECOVERY_REANALYSIS_20261217/plan_v2/`:
- `PLAN_v2.md`
- `PREREG_S1_production_V13_smoke_v2.md`
- `PREREG_S2_blackout_clock_negctrl_v2.md`
- `PREREG_S3_retain_one_optional_v2.md` (not authorised; not run)
- `OPERATOR_REQUIREMENTS_v2.md`
- `HOPDIAG341_CAPABILITY_CHECK_v2.md`

It was committed before any run.

**Scripts:** `scripts/f35b_*.py` and `scripts/schedule_stage2.csv` here are byte-identical copies of the committed files. `f35sr_gapscan.py` is the unchanged host_r3 harness from the HOPDIAG 3.4.1 package. `explore_clock_penalty.py` is new and **exploratory**; it was written after the run.

**Deviations from the pre-registration:**
1. **Run order:** the S1.0 identity map and Stage 2 ran before Stage 1, as the corrected pre-registration states. There are no other procedural deviations.
2. **Clock estimate:** the analysis script's single "best (T0, D)" point is the first grid point of a flat likelihood plateau. It is reported as such, not as an estimate.
3. **Not pre-registered:** the exploratory D1/D2 analysis.
