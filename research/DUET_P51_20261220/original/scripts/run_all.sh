#!/bin/sh
# Reproduce every result in P51_DIAGNOSTIC_FORENSIC_REPORT.md (offline; read-only clones; no build, no RF).
# usage: sh run_all.sh WORK_DIR OUT_DIR
#   WORK_DIR receives the clones; OUT_DIR receives data/ and logs/ (one log file per step).
set -eu
W=$1; O=$2; S=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$W" "$O/logs" "$O/data/firmware"
cd "$W"
[ -d rcpl-irx4 ] || GIT_LFS_SKIP_SMUDGE=1 git clone -q --depth 1 -b research/hopdiag-ng-irx4-beta https://github.com/avgbob/rc-protocol-lab rcpl-irx4
[ -d diy.git ] || git clone -q --bare --filter=blob:none https://github.com/avgbob/diy-multiprotocol-tx-module diy.git
git -C rcpl-irx4 rev-parse HEAD > "$O/logs/00_revisions.txt"; git -C diy.git rev-parse sayzon-f35-v13-experimental >> "$O/logs/00_revisions.txt"
H=$W/rcpl-irx4/hopdiag-ng; F=$H/tests/fixtures/c1_hw_20261219
STOCK="P51-R1-20261220-100101 P51-R2-20261220-105630 P051-20261220-053251 P052-20261220-071813"
git -C diy.git show 0030585a9302fcad39c986c70af89b88bbd3eb58:Multiprotocol/SGF22_nrf24l01.ino > "$O/data/firmware/SGF22_nrf24l01.v13_0030585a.ino"
cd /tmp
python3 "$H/host/tests/test_c1_hw_p51.py" > "$O/logs/01_existing_test_c1_hw_p51.log" 2>&1
python3 -I "$S/p51_decode_corpus.py" "$H" "$F" "$O/data" $STOCK P050-20261220-042747 > "$O/logs/02_decode_corpus.log" 2>&1
python3 -I "$S/p51_bind_state.py" "$O/data" $STOCK > "$O/logs/03_bind_state.log" 2>&1
python3 -I "$S/p51_pid_flight.py" "$O/data" $STOCK > "$O/logs/04_pid_flight.log" 2>&1
python3 -I "$S/p51_firmware_variants.py" "$W/diy.git" "$O/data/firmware/sgf22_variants.json" > "$O/logs/05_firmware_variants.log" 2>&1
python3 -I "$S/p51_cadence.py" "$O/data" $STOCK > "$O/logs/06_cadence.log" 2>&1
python3 -I "$S/p51_compare.py" "$O/data" "$O/data/firmware/SGF22_nrf24l01.v13_0030585a.ino" > "$O/logs/07_compare.log" 2>&1
echo done
