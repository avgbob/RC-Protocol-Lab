#!/bin/bash
# Re-runs the final correctness audit from the preserved package only (no network, no temp paths assumed).
# Usage: analysis/reproduce_audit.sh WORKDIR        (WORKDIR is created; nothing inside the package is modified)
# Requires: bash, tar, xz, python3 (stdlib only), sha256sum. Runtime ~10 min on 2 cores (the v33/v34 analyzer runs dominate).
set -euo pipefail
PKG=$(cd "$(dirname "$0")/.." && pwd); W=$(realpath -m "$1"); mkdir -p "$W/out"
echo "[1] verify package checksums"; (cd "$PKG" && sha256sum -c --quiet SHA256SUMS.txt)
echo "[2] extract raw tree";       tar -C "$W" -xJf "$PKG/raw/f35bridge_tree_20261217.tar.xz"
echo "[3] verify every original file against the per-file manifest"
(cd "$W/f35bridge" && tail -n +2 "$PKG/raw/ORIGINAL_FILES_MANIFEST.tsv" | grep -v EXCLUDED | awk -F'\t' '{print $3"  "$1}' | sha256sum -c --quiet)
B=$W/f35bridge; H=$PKG/analysis/host_tools_r3; A=$PKG/analysis
R2=$B/hopdiag341/host_r2/lab/bench-1217-v341/raw_20261217_160400.log
R3=$B/hopdiag341/host_r3/lab/bench-1217-v341/raw_20261217_165010.log
echo "[4] independent row re-audit from raw logs"
python3 -I $A/reaudit_rows.py $R2 $W/out/R2_sessions.csv
python3 -I $A/reaudit_rows.py $R3 $W/out/F_sessions.csv
RS=$B/hdbridge/results
python3 -I $A/reconcile_bindrows.py $W/out/R2_sessions.csv $RS/r33_B_080292_r2.json $RS/r33_B_080292_r2rev.json $RS/r33c_B_080292_run3.json $RS/r34_C1_080192_r2.json $RS/r35b_C2_080191_retry.json $RS/r36_D_880092_r2.json
python3 -I $A/reconcile_bindrows.py $W/out/F_sessions.csv $RS/r37_F_0802F7.json
echo "[5] analyzer revision check (host_r2 vs host_r3 f35sr_analyze) on every retain-one log"
for L in $B/hopdiag33/lab/bench-1217-v33/raw_20261217_123617.log $B/hopdiag34/lab/bench-1217-v34/raw_20261217_144341.log $R2; do
  b=$(basename $L .log)
  python3 -I $B/hopdiag341/host_r2/f35sr_analyze.py $L --full-ident --csv $W/out/${b}_r2.csv > $W/out/${b}_r2.txt
  python3 -I $H/f35sr_analyze.py $L --full-ident --csv $W/out/${b}_r3.csv > $W/out/${b}_r3.txt
  cmp -s $W/out/${b}_r2.csv $W/out/${b}_r3.csv && echo "  $b: CSV identical" || echo "  $b: CSV differs (expected only for 3.4.1 logs: tx_row/row_derived/row_override labels)"
done
echo "[6] C2 selector and E2 timing re-analysis"
python3 -I $H/f35sr_strat.py $B/results_341/C2_selector_trials.csv 080191 --perm 20000 --cycle 24-71-55-39   # as preserved: p 0.8079, FROZEN p 0.916
python3 -I $H/f35sr_compare.py $B/results_341/C2_selector_trials.csv 080191 --cycle 24-39-55-71 --cycle 24-71-55-39
python3 -I $H/f35sr_gapscan.py $R2 --csv $W/out/gapscan_all.csv > /dev/null
python3 -I - $W/out/gapscan_all.csv $B/results_341/E2_interruptions.csv $W/out/E2_rerun_input.csv <<'PY'
import csv, sys
a = list(csv.DictReader(open(sys.argv[1]))); keep = {r['session'] for r in csv.DictReader(open(sys.argv[2]))}
sel = [r for r in a if r['session'] in keep]
w = csv.DictWriter(open(sys.argv[3], 'w', newline=''), fieldnames=list(a[0])); w.writeheader(); w.writerows(sel)
PY
python3 -I $H/f35sr_e2.py $W/out/E2_rerun_input.csv --cycle 24-39-55-71 | tail -5
echo "[7] evidence matrix arithmetic"
python3 -I $A/build_evidence_matrix.py $W/out/EVIDENCE_MATRIX_rebuilt
cmp -s $W/out/EVIDENCE_MATRIX_rebuilt.csv $PKG/EVIDENCE_MATRIX_FINAL_20261217.csv && echo "  evidence matrix CSV identical"
echo "done: outputs in $W/out"
