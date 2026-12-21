"""One isolated bench-only build using the preserved manual recipe and objects."""
import hashlib
import json
import subprocess
from pathlib import Path

import build_manual as recipe

here=Path(__file__).resolve().parent
board=Path('/workspace/p51-build/packages/multi4in1/hardware/STM32F1/1.3.1')
gcc=Path('/workspace/p51-build/packages/multi4in1/tools/xpack-arm-none-eabi-gcc/8.3.1-1.4/bin')
out=here/'option-gate-build'
out.mkdir(exist_ok=True)
log=(out/'build.log').open('w')

def run(args):
    args=[str(x) for x in args]
    log.write('$ '+' '.join(args)+'\n'); log.flush()
    result=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    log.write(result.stdout); log.flush()
    if result.returncode: raise RuntimeError(f'command failed: {args[0]} ({result.returncode})')

assert board.is_dir() and gcc.is_dir()
cpp=out/'amalgamated.cpp'
cpp.write_text(recipe.amalgamate())
common=['-std=gnu++11','-mcpu=cortex-m3','-mthumb','-DF_CPU=72000000L',
        '-DARDUINO=10819','-DARDUINO_MULTI_STM32_WITH_BOOT=131','-DARDUINO_ARCH_STM32F1',
        '-DBOARD_generic_stm32f103c','-DVECT_TAB_ADDR=0x8002000','-DMCU_STM32F103CB',
        '-DGENERIC_BOOTLOADER','-DARDUINO_MULTI_DEBUG','-DSERIAL_USB','-D__STM32F1__',
        '-DERROR_LED_PORT=GPIOB','-DERROR_LED_PIN=1']
src=here/'buildsrc/Multiprotocol'
includes=[src,board/'cores/maple',board/'variants/generic_stm32f103c',
          board/'system/libmaple/include',board/'system/libmaple',
          board/'system/libmaple/stm32f1/include',board/'system/libmaple/usb/stm32f1',
          board/'system/libmaple/usb/usb_lib',board/'libraries/SPI/src',board/'libraries/EEPROM']
inc=[x for path in includes for x in ('-I',str(path))]
gpp=gcc/'arm-none-eabi-g++'
run([gpp,'-c','-g','-Os','-ffunction-sections','-fdata-sections','-nostdlib',
     '--param','max-inline-insns-single=500','-fno-rtti','-fno-exceptions',
     *common,*inc,cpp,'-o',out/'sketch.o'])
linker=board/'variants/generic_stm32f103c/ld'
objects=['board.cpp.o','boards.cpp.o','boards_setup.cpp.o','start.S.o',
         'start_c.c.o','EEPROM.cpp.o','flash_stm32.c.o','SPI.cpp.o','core.a']
base=here/'build-base'
run([gpp,'-Os','-Wl,--gc-sections','-Wl,--defsym,end=_end','-mcpu=cortex-m3',
     '-L'+str(linker),'-T'+str(linker/'bootloader_20.ld'),
     '-Wl,-Map,'+str(out/'firmware.map'),'-o',out/'firmware.elf','-mthumb',
     '-Wl,--start-group',out/'sketch.o',*(base/name for name in objects),
     '-lm','-lgcc','-Wl,--end-group'])
raw=out/'firmware.raw.bin'
run([gcc/'arm-none-eabi-objcopy','-O','binary',out/'firmware.elf',raw])
signature=b'multi-x00001b81-01030477'
binary=raw.read_bytes()+signature
assert len(signature)==24 and len(binary)<=120808
image=out/'P51_BENCH_OPTION_GATE_UNVALIDATED_AETR.bin'
image.write_bytes(binary)
compiler=subprocess.check_output([str(gpp),'--version'],text=True).splitlines()[0]
manifest={'label':'BENCH-ONLY UNVALIDATED','source_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=here,text=True).strip(),
          'binary':image.name,'bytes':len(binary),'sha256':hashlib.sha256(binary).hexdigest(),
          'compiler':compiler,'board_package':str(board),'linker':str(linker/'bootloader_20.ld'),
          'pinned_objects':{name:hashlib.sha256((base/name).read_bytes()).hexdigest() for name in objects},
          'source_files':{name:hashlib.sha256((src/name).read_bytes()).hexdigest() for name in ('SGF22_nrf24l01.ino','Multiprotocol.ino','Multi_Protos.ino')},
          'original_binary_sha256':'a6252868aa24b36f5d4e35a26317af4d441df3edb177a3874127e772a621077d',
          'tested_parent_binary_sha256':'7298e090a06c41d558d794a89c7d62c8c59335a1ef7671b48a88bb7579118d99',
          'hardware_validation':'not performed','signature_method':'append 24-byte MULTI signature to linked raw image'}
(out/'BENCH_PROVENANCE.json').write_text(json.dumps(manifest,indent=2)+'\n')
log.close()
print(json.dumps({'path':str(image),'bytes':len(binary),'sha256':manifest['sha256']}))
