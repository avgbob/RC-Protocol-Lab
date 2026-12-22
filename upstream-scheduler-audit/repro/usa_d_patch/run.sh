#!/bin/sh
# usage: run.sh <DIY-Multiprotocol-TX-Module checkout at bcf063c>   needs g++, python3, valgrind
# Extracts the XN297 functions from the checkout and tests them as they are. Run again after applying the patch.
set -eu
M="$1/Multiprotocol"; H=$(cd "$(dirname "$0")" && pwd); W=$(mktemp -d); cp "$H/test.cpp" "$W"
python3 -I "$H/extract.py" "$M/XN297_EMU.ino" "$M/Multiprotocol.ino" > "$W/fn.inc"
sed -n '/^static void __attribute__((unused)) crc16_update/,/^}/p;/^static uint8_t __attribute__((unused)) bit_reverse/,/^}/p' "$M/Multiprotocol.ino" | tr -d '\r' > "$W/util.inc"
cd "$W"; D='-w -g -O1 -DXN297_SCRAMBLE_SEED=0xE3B14BE0u -DINC="fn.inc"'
g++ $D -o p test.cpp; g++ $D -fsanitize=address,undefined -o a test.cpp
echo "== frames that fit";                 ./p fit
echo "== OMP frame, length field 16 -> 17"; ./p omp
echo "== valid 9-byte frame, len 8 (valgrind)"; valgrind ./p frame 9 8 2>&1 | grep -E '^ret|ERROR SUMMARY'
for q in 28 29 32; do echo "== length field $q, len 16 (ASan)"; ./a pcf $q 16 2>&1 | grep -E '^ret|ERROR: Addr' | cut -c1-70 || true; done
echo "== every length field above len";    ./p over
