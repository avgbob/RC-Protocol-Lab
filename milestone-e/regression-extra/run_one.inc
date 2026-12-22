# Sourced by the checks beside it. The combined regression gives SOURCE, NM, E1_ELF and E1_IMAGE.
set -eu
: "${SOURCE:?start this through takeover/combined_regression.sh --extra-checks}"
export PYTHONDONTWRITEBYTECODE=1        # WORKBENCH_FIRMWARE_ELF stays unset: test_final_image checks the default image
PY=${PYTHON:-python3}
one() { echo "== $*"; ( cd "$SOURCE" && "$PY" -W ignore "$@" ); }
