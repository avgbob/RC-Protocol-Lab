#!/bin/bash
# usage: mkvariant.sh SRC_CHECKOUT NAME "LINES_APPENDED_TO_MyConfig" [COMMIT_FOR_XN297_EMU]
# Applies the same configuration as CI run 48655965499 (f35-diagnostic-isolation.yml): MULTI_AIR, no PPM/CFLIE/MJXQ,
# AETR, USE_MY_CONFIG; then appends the diagnostic switch for this build.
set -e
HERE=$(cd $(dirname $0) && pwd); SRC=$(cd $1 && pwd); NAME=$2; EXTRA=$3; EMU=$4
D=$HERE/sk/$NAME; rm -rf $D; mkdir -p $D; cp -r $SRC/Multiprotocol $D/
printf '#define MULTI_AIR\n#undef ENABLE_PPM\n#undef CFLIE_NRF24L01_INO\n#undef MJXQ_CCNRF_INO\n' > $D/Multiprotocol/_MyConfig.h
[ -n "$EXTRA" ] && printf "$EXTRA" >> $D/Multiprotocol/_MyConfig.h
python3 -I - $D/Multiprotocol/_Config.h <<'PY'
import re, sys
p = sys.argv[1]; s = open(p).read()
s, n = re.subn(r"(?m)^#define (AETR|RETA|TAER|ETAR)\s*$", "#define AETR", s); assert n == 1
s, n = re.subn(r"(?m)^\s*(?://\s*)?#define USE_MY_CONFIG\b[^\n]*", "#define USE_MY_CONFIG", s); assert n == 1
open(p, 'w').write(s)
PY
[ -n "$EMU" ] && git -C $SRC show $EMU:Multiprotocol/XN297_EMU.ino > $D/Multiprotocol/XN297_EMU.ino
$HERE/build.sh $D $HERE/out/$NAME
