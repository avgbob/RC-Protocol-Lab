# Regression checkpoint

On implementation commit `22b5752`, `test_alignment.py` (7), `test_experiment_dual.py` (1), `test_experiment_live.py`, HOPDIAG differential, shared contracts, UX workflows, GUI browser and extracted GUI package passed. `tools/build_review_packages.py --check` fails on the untouched takeover base as well as this branch: `usbctl-comparative: documents changed since the manifest was written; rebuild it`. This is the pre-existing USBCTL3 manifest issue, not counted as a pass. A full combined regression and historical two-receiver positive control have not been completed.
