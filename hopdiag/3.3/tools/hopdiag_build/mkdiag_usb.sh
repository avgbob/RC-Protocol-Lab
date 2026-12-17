#!/bin/bash
# usage: mkdiag_usb.sh SRC_CHECKOUT NAME BUILD_ID
# F35 hop-order diagnostic, native-USB log variant: as mkdiag.sh (AETR, MULTI_AIR, SGF22 + BAYANG only, F35_HOPDIAG)
# plus F35_HOPDIAG_USB and the board package's Native USB Debugging option (-DSERIAL_USB -DARDUINO_MULTI_DEBUG, core
# built the same way: tagdiag kit core_usb.a). The framework's own debug prints block on USB and are silenced, exactly
# as in the calibration console build (mkcal.sh); the diagnostic writes through its own non-blocking ring.
set -e
HERE=$(cd $(dirname $0) && pwd); FW=$HERE/fwbuild; KIT=/home/claude/tagdiag/kit; SRC=$(cd $1 && pwd); NAME=$2; BID=$3
D=$FW/sk/$NAME; rm -rf $D; mkdir -p $D; cp -r $SRC/Multiprotocol $D/
{ printf '#define MULTI_AIR\n#undef ENABLE_PPM\n#define F35_HOPDIAG\n#define F35_HOPDIAG_USB\n#define F35_HOPDIAG_BUILD "%s"\n' "$BID"
  printf '#undef debug\n#undef debugln\n#undef debug_time\n#undef debugln_time\n#define debug(...) { }\n#define debugln(...) { }\n#define debug_time(...) { }\n#define debugln_time(...) { }\n'
  grep -v -E '^(BAYANG_NRF24L01_INO|SGF22_NRF24L01_INO)$' $HERE/undef_protocols.txt | sed 's/^/#undef /'; } > $D/Multiprotocol/_MyConfig.h
python3 -I - $D/Multiprotocol/_Config.h <<'PY'
import re, sys
p = sys.argv[1]; s = open(p).read()
s, n = re.subn(r"(?m)^#define (AETR|RETA|TAER|ETAR)\s*$", "#define AETR", s); assert n == 1
s, n = re.subn(r"(?m)^\s*(?://\s*)?#define USE_MY_CONFIG\b[^\n]*", "#define USE_MY_CONFIG", s); assert n == 1
open(p, 'w').write(s)
PY
source $KIT/flags.sh
OUT=$(realpath -m $FW/out/$NAME); SK=$D/Multiprotocol
python3 -I $FW/merge.py $SK $OUT.ino.cpp $FW/protos_usb.txt
${GCC}g++ $CXXFLAGS -I$SK $OUT.ino.cpp -o $OUT.ino.o 2> $OUT.err || { grep -m20 "error" $OUT.err; exit 1; }
${GCC}g++ -Os -Wl,--gc-sections -mcpu=cortex-m3 "-T$P/variants/generic_stm32f103c/ld/bootloader_20.ld" "-Wl,-Map,$OUT.map" "-L$P/variants/generic_stm32f103c/ld" -o $OUT.elf -lm -lgcc -mthumb -Wl,--cref -Wl,--check-sections -Wl,--gc-sections -Wl,--unresolved-symbols=report-all -Wl,--warn-common -Wl,--warn-section-align -Wl,--warn-unresolved-symbols -Wl,--start-group $OUT.ino.o $(cd $KIT && realpath $(cat objs_direct.txt)) $KIT/core_usb.a -Wl,--end-group 2> $OUT.lderr || { head -20 $OUT.lderr; exit 1; }
${GCC}objcopy -O binary $OUT.elf $OUT.bin
BP=$OUT.bp; rm -rf $BP; mkdir -p $BP/sketch $BP/preproc
cp $SK/Multiprotocol.h $BP/sketch/
${GCC}g++ $CXXFLAGS -E -I$SK $OUT.ino.cpp -o $BP/preproc/ctags_target_for_gcc_minus_e.cpp 2>/dev/null
cp $OUT.bin $BP/Multiprotocol.ino.bin
(cd $BP && bash $P/tools/linux64/do_version "$BP" Multiprotocol.ino "$SK" MULTI_STM32_WITH_BOOT=131 >/dev/null)
cp $BP/Multiprotocol.ino.bin $OUT.bin
sha256sum $OUT.bin | cut -c1-16
