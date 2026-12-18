#!/usr/bin/env bash
# Build each configuration from the same tree path with the baseline and the fixed
# XN297Dump_nrf24l01.ino, using upstream's buildroot/bin helpers (CI's own functions).
# Usage: build_matrix.sh MPM_CLONE OUTDIR [BASE] [FIX]
#   arduino-cli 0.32.2 must be on PATH with multi4in1:STM32F1 1.3.1 installed (see TOOLCHAIN.md).
#   MPM_CLONE is switched to a detached checkout of FIX so every other source file is the fixed
#   branch's (= upstream baseline); only XN297Dump_nrf24l01.ino is swapped between the two builds.
set -u
REPO=$(cd "${1:?MPM clone}" && pwd); OUT=$(mkdir -p "${2:?output dir}" && cd "$2" && pwd)
BASE=${3:-de509f77bb917ed1dbe90b272a9a8b06748c3079}; FIX=${4:-0a44b6ff98868c017fbf0b0df0f4a7a47d634e8c}
export PATH=$REPO/buildroot/bin:$PATH GITHUB_WORKSPACE=$REPO
GCCBIN=${ARDUINO15:-$HOME/.arduino15}/packages/multi4in1/tools/xpack-arm-none-eabi-gcc/8.3.1-1.4/bin
SIZE=$GCCBIN/arm-none-eabi-size
NM=$GCCBIN/arm-none-eabi-nm
cd $REPO
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then echo "MPM clone has local changes; aborting" >&2; exit 1; fi
git checkout -q --detach $FIX
mkdir -p $OUT build binaries
cp Multiprotocol/_Config.h $OUT/_Config.h.pristine

configs=(
 "rel-usbdebug|multi4in1:STM32F1:multistm32f103cb:debug_option=native|release"
 "rel-serialdebug|multi4in1:STM32F1:multistm32f103cb:debug_option=ftdi|release"
 "ci-usbdebug|multi4in1:STM32F1:multistm32f103cb:debug_option=native|citrim"
 "ci-serialdebug|multi4in1:STM32F1:multistm32f103cb:debug_option=ftdi|citrim"
 "usbdebug-allnrf|multi4in1:STM32F1:multistm32f103cb:debug_option=native|nrf"
 "cb-nodebug-nrf|multi4in1:STM32F1:multistm32f103cb:debug_option=none|nrf"
 "c8-nodebug-ci|multi4in1:STM32F1:multistm32f103c8:debug_option=none|citrim"
 "t18-nrf|multi4in1:STM32F1:multi5in1t18int|nrf"
)
printf "%-18s %-6s %-6s %8s %6s %6s %8s %s\n" config src status text data bss bin_bytes xn297dump_symbols
chmod +x buildroot/bin/* 2>/dev/null; git config core.fileMode false
for c in "${configs[@]}"; do
  IFS='|' read name BOARD mode <<< "$c"; export BOARD
  for v in base fix; do
    rev=$BASE; [ $v = fix ] && rev=$FIX
    git checkout -q $rev -- Multiprotocol/XN297Dump_nrf24l01.ino
    cp $OUT/_Config.h.pristine Multiprotocol/_Config.h
    source ./buildroot/bin/buildFunctions; getAllProtocols >/dev/null
    case $mode in
      release) opt_disable $ALL_PROTOCOLS; opt_add XN297DUMP_NRF24L01_INO ;;
      citrim)  opt_disable $ALL_PROTOCOLS; opt_enable FRSKYX_CC2500_INO AFHDS2A_A7105_INO MJXQ_NRF24L01_INO DSM_CYRF6936_INO ;;
      nrf)     opt_disable $ALL_PROTOCOLS; opt_enable $NRF24L01_PROTOCOLS ;;
    esac
    rm -rf build; mkdir build
    arduino-cli compile -b $BOARD Multiprotocol/Multiprotocol.ino --build-path $REPO/build > $OUT/$name.$v.log 2>&1; st=$?
    if [ $st -eq 0 ]; then
      cp build/Multiprotocol.ino.bin $OUT/$name.$v.bin; cp build/Multiprotocol.ino.elf $OUT/$name.$v.elf
      read t d b dec hex f < <($SIZE build/Multiprotocol.ino.elf | tail -1)
      sym=$($NM -C build/Multiprotocol.ino.elf | grep -ci xn297dump)
      printf "%-18s %-6s %-6s %8s %6s %6s %8s %s\n" $name $v ok $t $d $b $(stat -c %s build/Multiprotocol.ino.bin) $sym
    else
      printf "%-18s %-6s FAIL   %s\n" $name $v "$(grep -m1 -iE 'error' $OUT/$name.$v.log)"
    fi
  done
  if [ -f $OUT/$name.base.bin ] && [ -f $OUT/$name.fix.bin ]; then
    cmp -s $OUT/$name.base.bin $OUT/$name.fix.bin && echo "  $name: binaries identical" || echo "  $name: binaries differ"
    $NM -S -C $OUT/$name.base.elf | awk '{print $4" "$2}' | sort > $OUT/sym.base; $NM -S -C $OUT/$name.fix.elf | awk '{print $4" "$2}' | sort > $OUT/sym.fix
    ch=$(diff $OUT/sym.base $OUT/sym.fix | grep '^[<>]' | tr '\n' ' '); [ -n "$ch" ] && echo "  $name: symbol size changes: $ch"
  fi
done
cp $OUT/_Config.h.pristine Multiprotocol/_Config.h
git checkout -q $FIX -- Multiprotocol/XN297Dump_nrf24l01.ino
