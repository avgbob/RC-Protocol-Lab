#!/bin/sh
# Runs every offline check of this audit. Paths are relative to the repository (or package) root, the parent of this
# directory. Needs python3, g++ and the xPack arm-none-eabi-gcc 8.3.1-1.4 bin directory (GCC_BIN).
# Usage: GCC_BIN=/path/to/xpack/bin sh hopdiag-usb-audit/run_all.sh
set -e
HERE=$(cd "$(dirname "$0")" && pwd); ROOT=$(dirname "$HERE"); : "${GCC_BIN:?set GCC_BIN to the xPack gcc bin directory}"
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
T=$HERE/third_party/hopdiag341
mkdir -p "$W/tools/hopdiag_sim" "$W/Multiprotocol"
cp "$T/tools/hopdiag_sim/sim.cpp" "$W/tools/hopdiag_sim/"; cp "$T/Multiprotocol/F35_hopdiag_core.h" "$W/Multiprotocol/"
g++ -O2 -shared -fPIC -o "$W/libhdsim.so" "$W/tools/hopdiag_sim/sim.cpp"
python3 -W ignore "$HERE/tests/test_hopdiag_host_protocol.py" --lib "$W/libhdsim.so" --glue "$T/Multiprotocol/SGF22_nrf24l01.ino" --sim "$T/tools/hopdiag_sim/sim.cpp"
python3 -W ignore "$HERE/tests/test_binary_inspection.py" --gcc "$GCC_BIN"
python3 -W ignore "$HERE/tests/test_historical_overruns.py" --tar "$ROOT/research/F35_SGF22_FINAL_20261217/raw/f35bridge_tree_20261217.tar.xz"
python3 -W ignore "$HERE/tests/test_p51ctl_model.py"
echo "ALL OFFLINE CHECKS PASSED"
