#!/bin/bash
# usage: mkcal4.sh SRC_CHECKOUT OUTDIR NAME [CHANNEL_ORDER]
# f35cal 4: V13 F35 driver + F35_CAL4 bench timing-calibration console, native USB (-DSERIAL_USB -DARDUINO_MULTI_DEBUG),
# MULTI_AIR, SGF22 (+ BAYANG, as the HOPDIAG USB builds) only. The framework's debug prints are silenced: they block on
# USB; the console writes through its own non-blocking ring. Same toolchain and core as HOPDIAG 3.x USB
# (arduino-cli 0.32.2, multi4in1 STM32F1 1.3.1, tagdiag kit core_usb.a). ARDUINO_DATA = arduino-cli data directory.
set -e
HERE=$(cd $(dirname $0) && pwd); KIT=${KIT:-/home/claude/tagdiag/kit}
SRC=$(cd $1 && pwd); OUTDIR=$(realpath -m $2); NAME=$3; ORD=${4:-AETR}
SRCID=$(git -C $SRC rev-parse --short=8 HEAD); [ -z "$(git -C $SRC status --porcelain -- Multiprotocol)" ] || SRCID=$SRCID-dirty
D=$OUTDIR/sk/$NAME; rm -rf "${D:?}"; mkdir -p $D; cp -r $SRC/Multiprotocol $D/
{ printf '#define MULTI_AIR\n#undef ENABLE_PPM\n#define F35_CAL4\n#define F35C_SRC "%s"\n#define F35C_BUILD "%s"\n' "$SRCID" "$NAME"
  printf '#undef debug\n#undef debugln\n#undef debug_time\n#undef debugln_time\n#define debug(...) { }\n#define debugln(...) { }\n#define debug_time(...) { }\n#define debugln_time(...) { }\n'
  grep -v -E '^(BAYANG_NRF24L01_INO|SGF22_NRF24L01_INO)$' $HERE/undef_protocols.txt | sed 's/^/#undef /'; } > $D/Multiprotocol/_MyConfig.h
python3 -I - $D/Multiprotocol/_Config.h $ORD <<'PY'
import re, sys
p, o = sys.argv[1], sys.argv[2]; s = open(p).read()
s, n = re.subn(r"(?m)^#define (AETR|RETA|TAER|ETAR)\s*$", "#define " + o, s); assert n == 1
s, n = re.subn(r"(?m)^\s*(?://\s*)?#define USE_MY_CONFIG\b[^\n]*", "#define USE_MY_CONFIG", s); assert n == 1
open(p, 'w').write(s)
PY
source $KIT/flags.sh
OUT=$OUTDIR/$NAME; SK=$D/Multiprotocol
python3 -I $HERE/merge.py $SK $OUT.ino.cpp $HERE/protos_usb.txt
${GCC}g++ $CXXFLAGS -I$SK $OUT.ino.cpp -o $OUT.ino.o 2> $OUT.err || { grep -m20 -B2 -A3 "error" $OUT.err; exit 1; }
${GCC}g++ -Os -Wl,--gc-sections -mcpu=cortex-m3 "-T$P/variants/generic_stm32f103c/ld/bootloader_20.ld" "-Wl,-Map,$OUT.map" "-L$P/variants/generic_stm32f103c/ld" -o $OUT.elf -lm -lgcc -mthumb -Wl,--cref -Wl,--check-sections -Wl,--gc-sections -Wl,--unresolved-symbols=report-all -Wl,--warn-common -Wl,--warn-section-align -Wl,--warn-unresolved-symbols -Wl,--start-group $OUT.ino.o $(cd $KIT && realpath $(cat objs_direct.txt)) $KIT/core_usb.a -Wl,--end-group 2> $OUT.lderr || { head -20 $OUT.lderr; exit 1; }
${GCC}objcopy -O binary $OUT.elf $OUT.bin
BP=$OUT.bp; rm -rf "${BP:?}"; mkdir -p $BP/sketch $BP/preproc
cp $SK/Multiprotocol.h $BP/sketch/
${GCC}g++ $CXXFLAGS -E -I$SK $OUT.ino.cpp -o $BP/preproc/ctags_target_for_gcc_minus_e.cpp 2>/dev/null
cp $OUT.bin $BP/Multiprotocol.ino.bin
(cd $BP && bash $P/tools/linux64/do_version "$BP" Multiprotocol.ino "$SK" MULTI_STM32_WITH_BOOT=131 >/dev/null)
cp $BP/Multiprotocol.ino.bin $OUT.bin
${GCC}size $OUT.elf | tail -1
sha256sum $OUT.bin
