# Reference verification

The pinned toolchain and board archives matched documented SHA-256 values and the full offline USB audit passed. See `GATE_CLOSURE.md` and `logs/usb-audit-pinned-rerun.log.gz` for exact versions, commands, hashes and output. `python3 tools/build_review_packages.py --check` passed on the integration branch. The audit and manifest checks validate offline references; they do not validate physical hardware readiness.
