#!/bin/bash
# Compile the core, variant and libraries in the link order recorded in CI's control-current ELF (core_link_order.txt),
# plus the vector table (assembly without debug info, so absent from that list; the linker script places it first).
set -e
HERE=$(cd $(dirname $0) && pwd); source $HERE/flags.sh
mkdir -p $HERE/core; n=0
while read rel; do
  n=$((n+1)); src=$P/$rel; o=$HERE/core/$(printf "%03d" $n)_$(basename $rel).o
  case $src in *.cpp) ${GCC}g++ $CXXFLAGS $src -o $o;; *.c) ${GCC}gcc $CFLAGS $src -o $o;; *.S) ${GCC}gcc $SFLAGS $src -o $o;; esac
done < <(grep -v Multiprotocol.ino.cpp $HERE/core_link_order.txt)
${GCC}gcc $SFLAGS $P/cores/maple/libmaple/stm32f1/performance/vector_table.S -o $HERE/core/028b_vector_table.S.o
echo "core: $(ls $HERE/core/*.o | wc -l) objects"
