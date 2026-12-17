# Build flags of arduino-cli 0.32.2 for multi4in1:STM32F1:multistm32f103cb:debug_option=none (core 1.3.1),
# expanded from `arduino-cli compile --show-properties`. ARDUINO_DATA = arduino-cli data directory (default ~/.arduino15).
ARDUINO_DATA=${ARDUINO_DATA:-$HOME/.arduino15}
P=$ARDUINO_DATA/packages/multi4in1/hardware/STM32F1/1.3.1
GCC=$ARDUINO_DATA/packages/multi4in1/tools/xpack-arm-none-eabi-gcc/8.3.1-1.4/bin/arm-none-eabi-
SYS=$P/system
COMMON="-mcpu=cortex-m3 -DF_CPU=72000000L -DARDUINO=10607 -DARDUINO_MULTI_STM32_WITH_BOOT=131 -DARDUINO_ARCH_STM32F1"
EXTRA="-DSERIAL_USB -DGENERIC_BOOTLOADER -DARDUINO_MULTI_DEBUG -DMCU_STM32F103CB -mthumb -march=armv7-m -D__STM32F1__"
LIBC="-I$SYS/libmaple -I$SYS/libmaple/include -I$SYS/libmaple/stm32f1/include -I$SYS/libmaple/usb/stm32f1 -I$SYS/libmaple/usb/usb_lib"
INC="-I$P/cores/maple -I$P/variants/generic_stm32f103c -I$P/libraries/SPI/src -I$P/libraries/EEPROM"
BRD="-DBOARD_generic_stm32f103c -DVECT_TAB_ADDR=0x8002000 -DERROR_LED_PORT=GPIOB -DERROR_LED_PIN=1"
CXXFLAGS="-c -g -Os -w -DDEBUG_LEVEL=DEBUG_NONE -std=gnu++11 -MMD -ffunction-sections -fdata-sections -nostdlib --param max-inline-insns-single=500 -fno-rtti -fno-exceptions $BRD $COMMON $EXTRA $EXTRA $LIBC $INC"
CFLAGS="-c -g -Os -w -DDEBUG_LEVEL=DEBUG_NONE -std=gnu11 -MMD -ffunction-sections -fdata-sections -nostdlib --param max-inline-insns-single=500 $BRD $COMMON $EXTRA $LIBC $INC"
SFLAGS="-c -g -x assembler-with-cpp -MMD $COMMON $EXTRA $EXTRA $LIBC $INC"
