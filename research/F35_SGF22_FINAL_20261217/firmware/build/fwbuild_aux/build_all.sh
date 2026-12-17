#!/bin/bash
# Rebuild the legacy reference, the baseline and U1-U7 from SRC_CHECKOUT (a git checkout carrying the F35_DIAG patch),
# assert both references reproduce CI byte-for-byte, and verify every variant from its disassembly.
# usage: ARDUINO_DATA=~/.arduino15 ./build_all.sh SRC_CHECKOUT
set -e
HERE=$(cd $(dirname $0) && pwd); SRC=$1
[ -d $HERE/core ] || $HERE/build_core.sh
mkdir -p $HERE/out
expect() { h=$(sha256sum $HERE/out/$1.bin | cut -d' ' -f1); [ "$h" = "$2" ] && echo "$1 $h  REPRODUCES $3" || { echo "$1 $h  MISMATCH (expected $2, $3)"; exit 1; }; }
$HERE/mkvariant.sh $SRC L0 "" cac628697a4935f563d587900c8ae41d4c31b6e6 >/dev/null
expect L0 9e3faf3ab7a1e8c99ef9a573ba542833ad3706337e0914250aa36124e02f6ef5 "28/28 bench binary (artifact 16416489781) = control-legacy"
$HERE/mkvariant.sh $SRC U0 "" >/dev/null
expect U0 73896ffba85d45bdaa2ece7944cdca21e1a2e413a4582102452980c409b544f7 "control-current (artifact 16461395074)"
U0H=$(sha256sum $HERE/out/U0.bin | cut -d' ' -f1)
while IFS='|' read -r n e; do
  $HERE/mkvariant.sh $SRC $n "$e" >/dev/null
  h=$(sha256sum $HERE/out/$n.bin | cut -d' ' -f1)
  grep -q "F35_DIAG_" $HERE/sk/$n/Multiprotocol/_MyConfig.h || { echo "$n: switch missing from _MyConfig.h"; exit 1; }
  [ "$h" != "$U0H" ] || { echo "$n: binary identical to U0 -- the switch had no effect (no-op guard)"; exit 1; }
  echo "$n $h  $(grep F35_DIAG_ $HERE/sk/$n/Multiprotocol/_MyConfig.h | tr '\n' ' ')"
done <<'V'
U1|#define F35_DIAG_STANDBY\n
U2|#define F35_DIAG_TX_BUDGET_US 2000\n
U3|#define F35_DIAG_NO_TELEM_REPORT\n
U4|#define F35_DIAG_POLL_US 95\n
U5|#define F35_DIAG_PREP_LATCH_US 300\n
U6|#define F35_DIAG_POLL_PHASE_US 3\n
U7|#define MULTI_SYNC\n#define F35_DIAG_INPUT_SYNC\n
V
python3 -I $HERE/verify_variants.py $HERE/out
for n in L0 U1 U2 U3 U4 U5 U6 U7; do echo "== $n vs U0"; python3 -I $HERE/fndiff.py $HERE/out/U0.elf $HERE/out/$n.elf; done > $HERE/out/function_diffs.txt
echo "function diffs: out/function_diffs.txt"
