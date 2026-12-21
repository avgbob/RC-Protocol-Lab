#!/bin/sh
# Runs every offline check of this audit. Paths are relative to the repository (or package) root, the parent of this
# directory. Needs python3 with pyelftools and unicorn (pip install pyelftools unicorn), g++, the xPack
# arm-none-eabi-gcc 8.3.1-1.4 bin directory (GCC_BIN) and the multi4in1 STM32F1 1.3.1 board package (BOARD).
# Usage: GCC_BIN=/path/xpack/bin BOARD=/path/STM32F1/1.3.1 sh hopdiag-usb-audit/run_all.sh
set -e
HERE=$(cd "$(dirname "$0")" && pwd); ROOT=$(dirname "$HERE")
: "${GCC_BIN:?set GCC_BIN to the xPack gcc bin directory}"; : "${BOARD:?set BOARD to the STM32F1 1.3.1 board package}"
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
T=$HERE/third_party/hopdiag341
mkdir -p "$W/tools/hopdiag_sim" "$W/Multiprotocol"
cp "$T/tools/hopdiag_sim/sim.cpp" "$W/tools/hopdiag_sim/"; cp "$T/Multiprotocol/F35_hopdiag_core.h" "$W/Multiprotocol/"
g++ -O2 -shared -fPIC -o "$W/libhdsim.so" "$W/tools/hopdiag_sim/sim.cpp"
echo "== historical HOPDIAG 3.4.1 host protocol"; python3 -W ignore "$HERE/tests/test_hopdiag_host_protocol.py" --lib "$W/libhdsim.so" --glue "$T/Multiprotocol/SGF22_nrf24l01.ino" --sim "$T/tools/hopdiag_sim/sim.cpp"
echo "== compiled images";                   python3 -W ignore "$HERE/tests/test_binary_inspection.py" --gcc "$GCC_BIN"
echo "== historical bench logs";             python3 -W ignore "$HERE/tests/test_historical_overruns.py" --tar "$ROOT/research/F35_SGF22_FINAL_20261217/raw/f35bridge_tree_20261217.tar.xz"
echo "== control core (firmware source)";    python3 -W ignore "$HERE/tests/test_p51ctl_firmware.py"
echo "== model vs firmware";                 python3 -W ignore "$HERE/tests/test_model_vs_firmware.py"
echo "== model fixtures";                    python3 -W ignore "$HERE/tests/test_model_fixtures.py"
echo "== host tool";                         python3 -W ignore "$HERE/tests/test_host_tool.py"
echo "== hardware validation tool (selftest)"; python3 -W ignore "$HERE/tests/test_validation_tool.py"
echo "== shared host layer (model + firmware core)"; python3 -W ignore "$ROOT/hopdiag-ng/host/tests/test_p51ctl_link.py"
echo "== Phase I on compiled images";        python3 -W ignore "$HERE/tests/test_phase_i.py" --board "$BOARD" --gcc "$GCC_BIN"
echo "== TFIX1 on compiled loop()";          python3 -W ignore "$HERE/tests/test_timer_fix.py" --board "$BOARD" --gcc "$GCC_BIN"
echo "== release images reproduce";          python3 -W ignore "$HERE/tests/test_release_images.py" --board "$BOARD" --gcc "$GCC_BIN"
echo "ALL OFFLINE CHECKS PASSED"
