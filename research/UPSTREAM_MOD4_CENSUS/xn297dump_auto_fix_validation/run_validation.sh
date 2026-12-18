#!/usr/bin/env bash
# Source-level validation of the two XN297Dump AUTO fixes (issue #1233).
#
# Usage: ./run_validation.sh MPM_CLONE
#   MPM_CLONE: a DIY-Multiprotocol-TX-Module git clone containing the upstream baseline and the
#              two fix commits, e.g.
#                git clone https://github.com/avgbob/DIY-Multiprotocol-TX-Module mpm
#                git -C mpm fetch origin xn297dump-auto-fixes
#                git -C mpm fetch https://github.com/pascallanger/DIY-Multiprotocol-TX-Module master
# Needs: git, gcc (with AddressSanitizer/UBSan), python3, patch.
# Writes results/ (deterministic: a rerun must reproduce the committed files byte for byte).
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
MPM=$(cd "${1:?path to a DIY-Multiprotocol-TX-Module clone}" && pwd)
BASE=${BASE:-de509f77bb917ed1dbe90b272a9a8b06748c3079}    # upstream master, Dec 18 2026
FIXA=${FIXA:-f02db641e6cff12bf5150384c4cfa3496be2a806}    # commit 1: packet_count reset
FIXAB=${FIXAB:-0a44b6ff98868c017fbf0b0df0f4a7a47d634e8c}   # commit 2: summary loop continue
TRIALS=${TRIALS:-10000}
OUT=${OUT:-$HERE/results}
F=Multiprotocol/XN297Dump_nrf24l01.ino
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
mkdir -p "$OUT"

# Four source variants, taken verbatim from git. fixB = baseline + commit 2 only.
git -C "$MPM" show "$BASE:$F"  > "$W/base.ino"
git -C "$MPM" show "$FIXA:$F"  > "$W/fixA.ino"
git -C "$MPM" show "$FIXAB:$F" > "$W/fixAB.ino"
git -C "$MPM" diff "$FIXA" "$FIXAB" -- "$F" > "$W/fixB.patch"
cp "$W/base.ino" "$W/fixB.ino"; patch -s "$W/fixB.ino" "$W/fixB.patch"
{ echo "baseline $BASE"; echo "fix A    $FIXA"; echo "fix A+B  $FIXAB"
  (cd "$W" && sha256sum base.ino fixA.ino fixB.ino fixAB.ino)
  echo; echo "production diff (baseline..fix A+B):"; git -C "$MPM" diff "$BASE" "$FIXAB" -- "$F"; } > "$OUT/00_variants.txt"

cp "$HERE"/harness/*.c "$HERE"/harness/*.py "$W/"
cd "$W"
CFLAGS="-O2 -g -fsanitize=address,undefined -fno-sanitize-recover=undefined -Wall -Wno-unused-function"
for v in base fixA fixB fixAB; do
  python3 -I extract.py $v.ino $v >> "$W/extract.log"
  D="-DVARIANT=$v -DCASE3_INC=case3_$v.inc -DOVERFLOW_INC=overflow_$v.inc -DSUMMARY_INC=summary_$v.inc"
  gcc $CFLAGS $D harness.c -o h_$v
  gcc $CFLAGS -w $D cx10.c -o cx_$v
  gcc $CFLAGS -w $D hist.c -o hist_$v
done
cp extract.log "$OUT/01_extracted_line_ranges.txt"

# 1. Directed tests, randomized runs, exhaustive summary tables (one file per variant)
for v in base fixA fixB fixAB; do DIFFLOG=diff_$v.txt ./h_$v "$TRIALS" > "$OUT/10_harness_$v.txt"; done
# 2. Differential check on identical runs
python3 -I compare.py diff "$W" > "$OUT/20_differential.txt"
# 3. CX-10 4C D7 (#542) sweep
for v in base fixA fixB fixAB; do ./cx_$v; done > "$OUT/30_cx10_sweep.txt"
# 4. Historical time_rf tables through the compiled summary loops
python3 -I "$HERE/harness/dump_tables.py" "$W"
./hist_base > hist_base.out; ./hist_fixAB > hist_fixAB.out
python3 -I compare.py hist "$W" > "$OUT/40_historical_replay.txt"

grep -h "^== " "$OUT"/10_harness_*.txt | grep ":"
echo "results written to $OUT"
