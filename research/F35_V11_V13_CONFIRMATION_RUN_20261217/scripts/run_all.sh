#!/bin/sh
# Rebuild every derived file of the 17 Dec confirmation run from the raw log and the bridge result.
# Run from this package's root: sh scripts/run_all.sh   (Python 3, standard library only)
set -e
cd "$(dirname "$0")/.."
mkdir -p derived
python3 -I scripts/f35sr_gapscan.py raw/hdagent_lab/raw_20261217_230707.log --after 2026-12-18T04:13:50 --csv derived/gapscan_stage2.csv > derived/gapscan_stage2_stdout.txt
cd scripts
python3 f35b_trials.py ../derived/gapscan_stage2.csv ../raw/hdagent_lab/raw_20261217_230707.log ../bridge/result_S2_main.json schedule_stage2.csv \
  --utc-offset-h -5 --out ../derived/trials_stage2.csv --sessions-out ../derived/sessions_stage2.csv > ../derived/trials_stage2_stdout.txt
python3 f35b_report.py ../derived/trials_stage2.csv > ../derived/report_stage2.json
python3 explore_clock_penalty.py ../derived/trials_stage2.csv ../../F35_V11_V13_RECOVERY_REANALYSIS_20261217/derived/retain_one_trials_rebuilt.csv > ../derived/exploratory_clock_penalty.json
echo done
