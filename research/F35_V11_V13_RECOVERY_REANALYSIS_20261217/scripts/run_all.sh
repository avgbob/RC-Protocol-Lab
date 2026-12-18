#!/bin/sh
# Rebuild everything from the raw logs committed in research/F35_SGF22_FINAL_20261217/raw/ (one tarball).
# Needs python3 (standard library only). Writes ./derived_rebuilt and ./output_rebuilt next to this script's package.
set -e
HERE=$(cd "$(dirname "$0")/.." && pwd)
RAW="$HERE/../F35_SGF22_FINAL_20261217/raw/f35bridge_tree_20261217.tar.xz"
E2="$HERE/../F35_SGF22_FINAL_20261217/records/results_341/E2_interruptions.csv"
TMP=$(mktemp -d)
tar -xJf "$RAW" -C "$TMP"
L33="$TMP/f35bridge/hopdiag33/lab/bench-1217-v33/raw_20261217_123617.log"
L34="$TMP/f35bridge/hopdiag34/lab/bench-1217-v34/raw_20261217_144341.log"
python3 "$HERE/scripts/parse_ro.py" "$HERE/derived_rebuilt" "$L33" "$L34"
python3 "$HERE/scripts/natural.py" "$HERE/derived_rebuilt" $(find "$TMP/f35bridge" -name 'raw_*.log' | sort)
python3 "$HERE/scripts/analyze.py" "$HERE/derived_rebuilt" "$E2" "$HERE/output_rebuilt"
rm -rf "$TMP"
echo "compare: diff -r $HERE/derived $HERE/derived_rebuilt; diff -r $HERE/output $HERE/output_rebuilt"
