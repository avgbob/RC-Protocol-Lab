"""Check Panchip documents from https://wiki.panchip.com/download/ID/ saved as ID."""
from pathlib import Path
import hashlib,sys,zipfile
base=Path(sys.argv[1])
for name,digest in [
 ('871','306ecd1b41cb19ba9b7d05ebbe6ed56243ee39d4747db76f4bfcdd887be40314'),
 ('1836','0d37e50427b01150536a2a1a27db8d7b75bdbf6b4a31bf2b83375a64f3e86324'),
 ('875','94a1273d532673e25e5bd33885f2fac493073157ed3492107eb12ff6c3d82ac2')]:
    assert hashlib.sha256((base/name).read_bytes()).hexdigest()==digest
    print(name,digest)
z=zipfile.ZipFile(base/'875')
src='XN297L_SDK_V1.0.6/01_SDK/2M_1M/3_LINE_SPI/enchanced_mode/src/rx/rf.c'
print(src)
for i,line in enumerate(z.read(src).decode('gbk',errors='replace').splitlines(),1):
    if any(key in line for key in ['BB_cal_data','EN_AA,','EN_ACK_PAYLOAD']):print(i,line.strip())
print('303.5 literal in C/headers',[n for n in z.namelist() if n.lower().endswith(('.c','.h')) and b'303.5' in z.read(n)])
