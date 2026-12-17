#!/bin/bash
# Native USB Debugging build (multi4in1:STM32F1:multistm32f103cb:debug_option=native): -DSERIAL_USB
# -DGENERIC_BOOTLOADER -DARDUINO_MULTI_DEBUG on sketch and core; core in an archive as arduino-cli links it.
# usage: build_usb.sh SKETCHDIR OUTPREFIX
set -e
HERE=$(cd $(dirname $0) && pwd); source $HERE/flags.sh
mkdir -p $(dirname $2); SK=$(realpath $1)/Multiprotocol; OUT=$(realpath -m $2)
python3 -I $HERE/merge.py $SK $OUT.ino.cpp $HERE/protos.txt
${GCC}g++ $CXXFLAGS -I$SK $OUT.ino.cpp -o $OUT.ino.o 2> $OUT.err || { grep -m20 "error" $OUT.err; exit 1; }
LIBS="$(cat $HERE/objs_direct.txt)"
${GCC}g++ -Os -Wl,--gc-sections -mcpu=cortex-m3 "-T$P/variants/generic_stm32f103c/ld/bootloader_20.ld" "-Wl,-Map,$OUT.map" "-L$P/variants/generic_stm32f103c/ld" -o $OUT.elf -lm -lgcc -mthumb -Wl,--cref -Wl,--check-sections -Wl,--gc-sections -Wl,--unresolved-symbols=report-all -Wl,--warn-common -Wl,--warn-section-align -Wl,--warn-unresolved-symbols -Wl,--start-group $OUT.ino.o $LIBS $HERE/core_usb.a -Wl,--end-group 2> $OUT.lderr || { head -20 $OUT.lderr; exit 1; }
${GCC}objcopy -O binary $OUT.elf $OUT.bin
BP=$OUT.bp; rm -rf $BP; mkdir -p $BP/sketch $BP/preproc
cp $SK/Multiprotocol.h $BP/sketch/
${GCC}g++ $CXXFLAGS -E -I$SK $OUT.ino.cpp -o $BP/preproc/ctags_target_for_gcc_minus_e.cpp 2>/dev/null
cp $OUT.bin $BP/Multiprotocol.ino.bin
(cd $BP && bash $P/tools/linux64/do_version "$BP" Multiprotocol.ino "$SK" MULTI_STM32_WITH_BOOT=131 >/dev/null)
cp $BP/Multiprotocol.ino.bin $OUT.bin
sha256sum $OUT.bin | cut -c1-16
