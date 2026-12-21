# Reference verification

`python3 tools/build_review_packages.py --check` passed in the combined regression, covering review-package manifests. Firmware files were not modified in this branch. `hopdiag-usb-audit/run_all.sh` requires pinned `GCC_BIN` and `BOARD`; neither was available in this environment and the gate is **not passed**. `p51-v13/verify_stage6.py` initially failed because its pinned MultiProtocol checkout was absent. After fetching `0030585a9302fcad39c986c70af89b88bbd3eb58`, it passed; see `logs/verify_stage6-rerun.log`.
