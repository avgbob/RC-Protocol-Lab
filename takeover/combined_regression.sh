#!/usr/bin/env bash
# Offline combined regression. All paths are supplied at invocation time.
set -u
usage() { echo "usage: $0 --source CHECKOUT --expect-commit COMMIT --image BIN --elf ELF --nm ARM_NM --logdir DIR [--board DIR] [--extra-checks DIR] [--length-test RUN_SH] [--original-timeout SEC]" >&2; exit 2; }
SOURCE= IMAGE= ELF= NM= LOGDIR= EXTRA= LENGTH_TEST= BOARD_DIR= ORIGINAL_TIMEOUT= EXPECT=
while [ "$#" -gt 0 ]; do
  case "$1" in
    --source) SOURCE=$2; shift 2;; --image) IMAGE=$2; shift 2;;
    --elf) ELF=$2; shift 2;; --nm) NM=$2; shift 2;;
    --logdir) LOGDIR=$2; shift 2;; --board) BOARD_DIR=$2; shift 2;;
    --extra-checks) EXTRA=$2; shift 2;;
    --length-test) LENGTH_TEST=$2; shift 2;;
    --original-timeout) ORIGINAL_TIMEOUT=$2; shift 2;;
    --expect-commit) EXPECT=$2; shift 2;; *) usage;;
  esac
done
[ -n "$SOURCE" ] && [ -n "$EXPECT" ] && [ -n "$IMAGE" ] && [ -n "$ELF" ] && [ -n "$NM" ] && [ -n "$LOGDIR" ] || usage
mkdir -p "$LOGDIR"
LOGDIR=$(cd "$LOGDIR" && pwd)
SUMMARY=$LOGDIR/SUMMARY.txt
: > "$SUMMARY"
FAIL=0
record() { printf '%-34s %s  %s\n' "$1" "$2" "$3" | tee -a "$SUMMARY"; }
check_path() { [ -e "$1" ] || { record "$2" 'NOT AVAILABLE' "missing $1"; FAIL=1; return 1; }; }
run() {
  local name=$1 image_note=$2; shift 2
  if "$@" > "$LOGDIR/$name.log" 2>&1; then record "$name" PASS "image=$image_note log=$name.log"
  else record "$name" FAIL "image=$image_note exit=$? log=$name.log"; FAIL=1; fi
}
check_path "$SOURCE/takeover/run_combined_regression.sh" original_combined || exit 1
check_path "$IMAGE" image || exit 1
check_path "$ELF" elf || exit 1
check_path "$NM" nm || exit 1
SOURCE=$(cd "$SOURCE" && pwd)
IMAGE=$(readlink -f "$IMAGE")
ELF=$(readlink -f "$ELF")
NM=$(readlink -f "$NM")
GCC_BIN=$(dirname "$NM")
OBJCOPY=$GCC_BIN/$(basename "$NM" | sed 's/nm$/objcopy/')
if [ -n "$BOARD_DIR" ]; then
  check_path "$BOARD_DIR" board || exit 1
  BOARD_DIR=$(readlink -f "$BOARD_DIR")
fi

# The tree is checked before any suite, so files those suites create are not yet present.
if ! git -C "$SOURCE" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  record source FAIL "not a git checkout"; exit 1
fi
HEAD=$(git -C "$SOURCE" rev-parse HEAD)
DIRTY=$(git -C "$SOURCE" status --porcelain)
if [ "$HEAD" != "$EXPECT" ]; then record source FAIL "commit $HEAD is not $EXPECT"; exit 1; fi
if [ -n "$DIRTY" ]; then record source FAIL "changed tree"; printf '%s\n' "$DIRTY" > "$LOGDIR/source-dirty.txt"; exit 1; fi
record source PASS "commit=$HEAD image=none"

record image INFO "sha256=$(sha256sum "$IMAGE" | cut -d' ' -f1) image=supplied-binary"
LOAD=$(mktemp)
TRUNC=$(mktemp)
trap 'rm -f "$LOAD" "$TRUNC"' EXIT
OBJCOPY_OK=0
if "$OBJCOPY" -O binary "$ELF" "$LOAD" 2>"$LOGDIR/objcopy.err"; then
  OBJCOPY_OK=1
  head -c -24 "$IMAGE" > "$TRUNC"
  if cmp -s "$LOAD" "$TRUNC"; then record image_match PASS "elf loadable content matches the binary without its last 24 bytes"
  else record image_match FAIL "elf loadable content differs from the binary"; FAIL=1; fi
else record image_match FAIL "objcopy could not read the elf"; FAIL=1; fi
if [ "$OBJCOPY_OK" -eq 1 ] && [ "$FAIL" -ne 0 ]; then
  record overall FAIL "supplied binary and elf do not match; remaining suites not run"
  exit 1
fi

PYTHON=${PYTHON:-python3}
EMU_ENV=(env NM="$NM" E1_ELF="$ELF" WORKBENCH_FIRMWARE_ELF="$ELF")
new_python() {
  local name=$1 rel=$2 note=$3; shift 3
  check_path "$SOURCE/$rel" "$name" || return
  run "$name" "$note" "${EMU_ENV[@]}" "$PYTHON" "$SOURCE/$rel" "$@"
}
# Suites that emulate the supplied candidate. A bad ELF has to fail these, so they run even when the match failed.
new_python milestone_e milestone-e/tests/test_milestone_e.py supplied-elf
new_python workbench_backend milestone-e/tests/test_workbench_backend.py supplied-elf
new_python run_continuity milestone-e/tests/test_run_continuity.py supplied-elf
new_python workbench_e2e_backend tools/ux/test_workbench_e2e.py supplied-elf --backend
new_python workbench_e2e_fixture tools/ux/test_workbench_e2e.py fixture-not-firmware
if [ "$FAIL" -ne 0 ]; then
  record overall FAIL "a candidate check failed; remaining suites not run"
  exit 1
fi

if [ -n "$ORIGINAL_TIMEOUT" ]; then
  (cd "$SOURCE" && timeout "$ORIGINAL_TIMEOUT" env GCC_BIN="$GCC_BIN" BOARD="$BOARD_DIR" NM="$NM" E1_ELF="$ELF" sh takeover/run_combined_regression.sh "$LOGDIR/original") > "$LOGDIR/original-run.log" 2>&1
else
  (cd "$SOURCE" && GCC_BIN="$GCC_BIN" BOARD="$BOARD_DIR" NM="$NM" E1_ELF="$ELF" sh takeover/run_combined_regression.sh "$LOGDIR/original") > "$LOGDIR/original-run.log" 2>&1
fi
original_rc=$?
if [ -f "$LOGDIR/original/SUMMARY.txt" ]; then
  while IFS= read -r line; do printf 'original/%s  image=stored-images\n' "$line" >> "$SUMMARY"; done < "$LOGDIR/original/SUMMARY.txt"
else record original_combined FAIL 'image=stored-images no summary produced'; FAIL=1; fi
[ "$original_rc" -eq 0 ] || FAIL=1
if [ "$original_rc" -eq 124 ]; then record original_combined 'INCOMPLETE' "image=stored-images time limit $ORIGINAL_TIMEOUT; unrun suites have no result"; fi

new_python usbctl3_r3 takeover/verification/test_usbctl3_r3.py stored-c4r3-image --cases RA01c RA01g
new_python concept_d tools/ux/test_concept_d.py checkout-not-supplied-image
new_python workbench_identity hopdiag-ng/host/tests/test_workbench_identity.py checkout-not-supplied-image
new_python stage_policy hopdiag-ng/host/tests/test_stage_policy.py checkout-not-supplied-image
if [ -n "$LENGTH_TEST" ]; then
  if check_path "$LENGTH_TEST" xn297_length; then run xn297_length supplied-length-test sh "$LENGTH_TEST"; fi
else record xn297_length 'NOT AVAILABLE' 'image=none pass --length-test'; FAIL=1; fi

if [ -n "$EXTRA" ]; then
  if check_path "$EXTRA" extra_checks; then
    found=0
    for script in "$EXTRA"/*.sh "$EXTRA"/*.py; do
      [ -f "$script" ] || continue
      found=1
      case "$script" in
        *.sh) interpreter=sh;;
        *.py) interpreter=$PYTHON;;
      esac
      run "extra_$(basename "$script" | cut -d. -f1)" supplied-elf env E1_IMAGE="$IMAGE" E1_ELF="$ELF" NM="$NM" SOURCE="$SOURCE" "$interpreter" "$script"
    done
    [ "$found" -eq 1 ] || { record extra_checks 'NOT AVAILABLE' 'image=none no .sh or .py checks'; FAIL=1; }
  fi
fi
record overall "$([ "$FAIL" -eq 0 ] && echo PASS || echo FAIL)" "logdir=$LOGDIR"
exit "$FAIL"
