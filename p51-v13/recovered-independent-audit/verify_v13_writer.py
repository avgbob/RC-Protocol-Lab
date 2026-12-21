"""Compile the actual V13 XN297 writer with mocked TX FIFO and compare bytes."""
import json
import subprocess
import tempfile
from pathlib import Path
from a1_rf_compare import generate

root=Path(__file__).resolve().parents[2]/'DIY-Multiprotocol-TX-Module'
src=(root/'Multiprotocol/XN297_EMU.ino').read_text()
assert subprocess.check_output(['git','-C',str(root),'rev-parse','0030585a:Multiprotocol/XN297_EMU.ino']).decode().strip()==subprocess.check_output(['git','-C',str(root),'hash-object',str(root/'Multiprotocol/XN297_EMU.ino')]).decode().strip()
def function(start,end):
    return src[src.index(start):src.index(end,src.index(start))]
body=function('static uint8_t __attribute__((unused)) XN297_scramble_byte()', '// XN297 CRC:')
body+=function('static uint8_t __attribute__((unused)) XN297_crc_scramble(', '// Returns the unscrambled byte')
body+=function('static void __attribute__((unused)) XN297_WriteEnhancedPayload(', 'static bool __attribute__((unused)) XN297_IsRX()')
head='''#include <cstdint>\n#include <cstdio>\n#include <cstring>\n#include <vector>\n+using namespace std;\nstatic uint32_t xn297_lfsr; static bool xn297_scramble_enabled=true, xn297_crc=true, xn297_rf=true;\n+static uint8_t xn297_addr_len=5, xn297_tx_addr[5]={0xc7,0x95,0x3c,0xbb,0xa5};\n+static uint16_t crc, crc16_polynomial=0x1021; static vector<uint8_t> fifo;\n+#define XN297_NRF 1\n#define XN297_SCRAMBLE_SEED 0xE3B14BE0\n+static uint8_t bit_reverse(uint8_t b){uint8_t o=0;for(int i=0;i<8;i++){o=(o<<1)|(b&1);b>>=1;}return o;}\n+static void crc16_update(uint8_t a,uint8_t bits){crc^=a<<8;while(bits--)crc=(crc<<1)^((crc&0x8000)?crc16_polynomial:0);}\n+static void XN297_SendPayload(uint8_t* p,uint8_t n){fifo.assign(p,p+n);}\n+'''
main='''int main(){const uint8_t ids[3][3]={{8,0,0xb1},{8,0,0x14},{0x41,0,0x0f}};for(int z=0;z<3;z++)for(int kind=0;kind<2;kind++){uint8_t p[8]={0};p[0]=kind?0xa1:0xa0;if(!kind){p[1]=9;p[2]=11;p[3]=0x81;}memcpy(p+5,ids[z],3);for(int pid=0;pid<4;pid++){XN297_WriteEnhancedPayload(p,8,0);printf("%02x%02x%02x %s %d ",ids[z][0],ids[z][1],ids[z][2],kind?"A1":"A0",pid);for(auto b:fifo)printf("%02x",b);puts("");}}}\n'''
with tempfile.TemporaryDirectory() as t:
    head=head.replace('\n+','\n')
    cpp=Path(t)/'writer.cpp'; exe=Path(t)/'writer'
    cpp.write_text(head+body+main)
    subprocess.run(['g++','-std=c++17','-O0',str(cpp),'-o',str(exe)],check=True)
    rows=[]
    for line in subprocess.check_output([str(exe)],text=True).splitlines():
        ident,kind,pid,actual=line.split()
        payload=('a100000000' if kind=='A1' else 'a0090b8100')+ident
        raw,stop=generate('c7953cbba5',payload,int(pid))
        expected_bytes=bytearray(raw.to_bytes(32,'big')[:len(actual)//2])
        expected_bytes[-1] &= 0xc0
        expected=expected_bytes.hex()
        # Final FIFO byte includes only two CRC bits; its low unused six bits are zero.
        equal=actual==expected
        rows.append({'identity':ident,'kind':kind,'pid':int(pid),'actual_fifo':actual,'python_fifo':expected,'equal':equal})
    if not all(r['equal'] for r in rows):
        print(next(r for r in rows if not r['equal']),file=__import__('sys').stderr)
    assert len(rows)==24 and all(r['equal'] for r in rows)
    print(json.dumps({'v13_writer_blob':'9cea671f7239826e25d68b141897a5302b5dda6e','cases':rows},indent=2))
