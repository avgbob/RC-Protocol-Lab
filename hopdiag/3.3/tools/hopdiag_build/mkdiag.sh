#!/bin/bash
# usage: mkdiag.sh SRC_CHECKOUT NAME
# F35 hop-order diagnostic build: STM32F103CB (128 KB), AETR, MULTI_AIR, serial (no USB debug), every protocol
# except SGF22 and BAYANG disabled (BAYANG only keeps the FrSky hub user-frame code compiled), F35_HOPDIAG on.
set -e
HERE=$(cd $(dirname $0) && pwd); FW=$HERE/fwbuild; SRC=$(cd $1 && pwd); NAME=$2
D=$FW/sk/$NAME; rm -rf $D; mkdir -p $D; cp -r $SRC/Multiprotocol $D/
{ printf '#define MULTI_AIR\n#undef ENABLE_PPM\n#define F35_HOPDIAG\n'
  grep -v -E '^(BAYANG_NRF24L01_INO|SGF22_NRF24L01_INO)$' $HERE/undef_protocols.txt | sed 's/^/#undef /'; } > $D/Multiprotocol/_MyConfig.h
python3 -I - $D/Multiprotocol/_Config.h <<'PY'
import re, sys
p = sys.argv[1]; s = open(p).read()
s, n = re.subn(r"(?m)^#define (AETR|RETA|TAER|ETAR)\s*$", "#define AETR", s); assert n == 1
s, n = re.subn(r"(?m)^\s*(?://\s*)?#define USE_MY_CONFIG\b[^\n]*", "#define USE_MY_CONFIG", s); assert n == 1
open(p, 'w').write(s)
PY
$FW/build.sh $D $FW/out/$NAME
