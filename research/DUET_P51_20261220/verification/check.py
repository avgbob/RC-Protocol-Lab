"""Independent fixed-sync capture analysis. Run from DUET_P51_20261220."""
import itertools, statistics as st, subprocess
from pathlib import Path

def pins(file):
    return {ref[11:]:sha for sha,ref in (s.split() for s in Path(file+'.heads').read_text().splitlines())}

def git(*args):
    return subprocess.check_output(['git','-C','../..',*args])

# MSB first whitening, then CCITT over address, PCF and data (no byte padding).
bits = list(map(int,'1110001'))
while len(bits)<256:
    bits.append(bits[-7]^bits[-3])
mask=int(''.join(map(str,bits)),2)
def frame(h):
    if len(h)!=64: return
    x=int(h,16)^mask
    addr=x>>216
    n=x>>209&127
    if n>23: return
    end=206-8*n
    crc=65535
    for i in range(255,end-1,-1):
        flip=(crc>>15)^(x>>i&1)
        crc=(crc<<1&65535)^(0x1021 if flip else 0)
    if (crc^65535)!=(x>>(end-16)&65535): return
    payload=bytes(int(f"{x>>(198-i*8)&255:08b}"[::-1],2) for i in range(n))
    return addr.to_bytes(5,"little").hex(),x>>207&3,payload.hex()

root='hopdiag-ng/tests/fixtures/c1_hw_20261219'
rev=pins('lab')['research/hopdiag-ng-irx4-beta']

import json
from collections import Counter
for d in sorted(Path('original/data/timelines').glob('*jsonl')):
    session=d.name.split('.')[0]
    base=rev+':'+root+'/'+session+'/captures/'
    recorded=Counter()
    for row in d.read_text().splitlines():
        e=json.loads(row)
        recorded[e['cap'],e['t_dev'],e['ch'],e['addr'],e['pid'],e['payload']]+=1
    found=Counter()
    cadence=[]
    pid=Counter()
    for f in git('ls-tree','--name-only',base[:-1]).decode().splitlines():
        if not f.endswith('.lines'):continue
        cap=f[:-6]
        bind=[]
        for row in git('show',base+f).decode().splitlines():
            if not row.startswith('@raw '):continue
            _,t,ch,h,*_=row.split()
            packet=frame(h)
            if packet is None:continue
            addr,p,pay=packet
            found[cap,int(t),int(ch),addr,p,pay]+=1
            if addr=='c7953cbba5':
                if ch!='28':print('off channel',cap,ch)
                bind.append((int(t),p,pay[:2] or 'empty'))
        tx=[r for r in bind if r[2] in ('a0','a1')]
        for (t,p,a),(u,q,b) in itertools.pairwise(tx):
            dt=(u-t)%2**32
            k=round(dt/15913)
            if 1<=k<=64:pid[(q-p-k)%4]+=1
            if a==b=='a0' and 15000<dt<16800:cadence.append(dt)
        for i,(t,p,a) in enumerate(bind):
            if a in ('empty','50','51'):
                print(cap,a,t,'previous',bind[i-1], 'delta',t-bind[i-1][0])
                if a=='empty':print('next',bind[i+1:i+4])
        if len(tx)>900:
            print(cap,len(tx),'span at 15915',1+round((tx[-1][0]-tx[0][0])/15915))
    print(session,'recorded',recorded.total(),'missing', (recorded-found).total(),'extra',(found-recorded).total())
    assert recorded==found
    if cadence:
        print('PID residuals',pid,'A0 n, median, p05, p95',len(cadence),st.median(cadence),*[sorted(cadence)[len(cadence)*i//20] for i in (1,19)])
# Local projections compared to global episode regression in original tables
for span,k in [(16396,1),(32308,2),(334669,21)]:
    print('interval',span,'slots',k,'residual at 15913,15915,15919',
          [span-k*p for p in (15913,15915,15919)])
print('A1 nominal deadlines',list(range(925,1401,25)))
for path in ('Multiprotocol/Multiprotocol.ino','Multiprotocol/SGF22_nrf24l01.ino'):
    blobs=[subprocess.check_output(['git','-C','../../../DIY-Multiprotocol-TX-Module',
        'rev-parse',r+':'+path]).decode().strip() for r in
        ('0030585a9302fcad39c986c70af89b88bbd3eb58','6a9cb5a7d3ac3492a857e80bd26a43d5c197c3c3')]
    assert blobs[0]==blobs[1]
    print(path,blobs[0])
