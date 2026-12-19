#!/bin/bash
# Builds the IRX4 receive-only capture firmware. OFFLINE BUILD ONLY: this script never flashes anything.
# Pinned tools: arduino-cli 0.32.2, multi4in1:STM32F1 1.3.1 (board package of DIY-Multiprotocol-TX-Module),
# xpack-arm-none-eabi-gcc 8.3.1-1.4. Board option "Native USB Debugging": native USB serial, image for the USB bootloader.
# usage: build_irx4_rx.sh [OUT_DIR]
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
CLI=${ARDUINO_CLI:-arduino-cli}
OUT=${1:-$HERE/bin}
T=$(mktemp -d)
mkdir -p "$T/irx4_rx" "$OUT"
cp "$HERE/irx4_rx.ino" "$HERE/hdrx.c" "$HERE/hdrx.h" "$T/irx4_rx/"
"$CLI" compile -b multi4in1:STM32F1:multistm32f103cb:debug_option=native --build-path "$T/build" "$T/irx4_rx/irx4_rx.ino" > "$T/compile.log" 2>&1 \
  || { tail -30 "$T/compile.log" >&2; exit 1; }
grep -E "Sketch uses|Global variables" "$T/compile.log"
V=$(sed -n 's/.*HDRX_VERSION "\(.*\)".*/\1/p' "$HERE/hdrx.h")
cp "$T/build/irx4_rx.ino.bin" "$OUT/hdng-rx-irx4plus-$V-UNTESTED.bin"
(cd "$OUT" && sha256sum "hdng-rx-irx4plus-$V-UNTESTED.bin" | tee "hdng-rx-irx4plus-$V-UNTESTED.bin.sha256")
rm -rf "$T"
