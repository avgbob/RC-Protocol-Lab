#!/bin/sh
# usage: run.sh <DIY-Multiprotocol-TX-Module checkout at bcf063c>   needs git, g++, python3, valgrind
# Extracts the XN297 functions from the checkout and tests them as they are. Run again after applying the patch.
set -eu
# Refuses any source other than bcf063c45aa8204437ae3fbd6a1633e03b2aaad1, with or without the patch.
case "$(git -C "$1" hash-object Multiprotocol/XN297_EMU.ino)" in
	9cea671f7239826e25d68b141897a5302b5dda6e) echo "source: bcf063c, unpatched" ;;
	19360e0501ed6f69d029a500a84eb8a52790bf89) echo "source: bcf063c + xn297-enhanced-rx-length.patch" ;;
	*) echo "XN297_EMU.ino is neither bcf063c nor bcf063c + patch" >&2; exit 2 ;;
esac
[ "$(git -C "$1" hash-object Multiprotocol/Multiprotocol.ino)" = e1bcf2a773b97776dd3fd37e1fc8f4efdca8fff1 ] || { echo "Multiprotocol.ino is not bcf063c" >&2; exit 2; }
M="$1/Multiprotocol"; H=$(cd "$(dirname "$0")" && pwd); W=$(mktemp -d); cp "$H/test.cpp" "$W"
python3 -I "$H/extract.py" "$M/XN297_EMU.ino" "$M/Multiprotocol.ino" > "$W/fn.inc"
sed -n '/^static void __attribute__((unused)) crc16_update/,/^}/p;/^static uint8_t __attribute__((unused)) bit_reverse/,/^}/p' "$M/Multiprotocol.ino" | tr -d '\r' > "$W/util.inc"
cd "$W"; D='-w -g -O1 -DXN297_SCRAMBLE_SEED=0xE3B14BE0u -DINC="fn.inc"'
g++ $D -o p test.cpp; g++ $D -fsanitize=address,undefined -o a test.cpp
echo "== frames that fit";                 ./p fit
echo "== OMP frame, length field 16 -> 17"; ./p omp
echo "== valid 9-byte frame, len 8 (valgrind)"; valgrind ./p frame 9 8 2>&1 | grep -E '^ret|ERROR SUMMARY'
for q in 28 29 31 32; do echo "== length field $q, len 16 (ASan)"; ./a pcf $q 16 2>&1 | grep -E '^ret|ERROR: Addr' | cut -c1-70 || true; done
echo "== every length field above len";    ./p over
