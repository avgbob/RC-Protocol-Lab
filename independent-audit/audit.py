"""Run from independent-audit with Python 3.11+ and Git."""
import json
import collections as co, hashlib, itertools, statistics as st, subprocess, tarfile
from pathlib import Path

def pins(file):
    return {ref[11:]:sha for sha,ref in (s.split() for s in Path(file+'.heads').read_text().splitlines())}

def git(*args):
    return subprocess.check_output(['git','-C','..',*args])

# MSB first whitening, then CCITT over address, PCF and data (no byte padding).
bits = list(map(int,'1110001'))
while len(bits)<256:
    bits.append(bits[-7]^bits[-3])
mask=int(''.join(map(str,bits)),2)
def frame(h):
    if len(h)!=64: return
    x=int(h,16)^mask
    addr=x>>216
    if addr not in (0xfdb1000855,0x8f14000855): return
    n=x>>209&127
    if n not in (0,1,9): return
    end=206-8*n
    crc=65535
    for i in range(255,end-1,-1):
        flip=(crc>>15)^(x>>i&1)
        crc=(crc<<1&65535)^(0x1021 if flip else 0)
    if (crc^65535)!=(x>>(end-16)&65535): return
    return n,x>>207&3,x>>206&1,int(f'{x>>(end)&255:08b}'[::-1],2)

root='hopdiag-ng/tests/fixtures/c1_hw_20261219'
rev=pins('lab')['research/hopdiag-ng-irx4-beta']
pairs=[]
for folder in git('ls-tree','--name-only',rev+':'+root).decode().splitlines():
    if not folder.startswith('P'): continue
    base=rev+':'+root+'/'+folder+'/'
    counts=co.Counter()
    for line in git('show',base+'SHA256SUMS.txt').decode().splitlines():
        sha,path=line.split(maxsplit=1)
        if not path.endswith('.lines'):continue
        name=path.split('/')[-1]
        raw=git('show',base+'captures/'+name)
        meta=json.loads(git("show",base+"captures/"+name[:-6]+".json"))
        assert hashlib.sha256(raw).hexdigest()==sha
        counts['files']+=1
        prev=None
        for row in raw.decode().splitlines():
            if not row.startswith('@raw '):continue
            _,t,c,h,*_=row.split()
            counts['raw']+=1
            a=frame(h)
            if a:
                counts[a[0]]+=1
                if prev and h[:10]==prev[3] and a[0]<2 and prev[2][0]==9 and c==prev[1]:
                    assert meta['request']['rate']==1000000 and meta['request']['sync']=='710f55'
                    pairs.append((folder,name,c,int(t)-prev[0],prev[2][1]==a[1],a[0],a[3],int(t),a[2],meta['integrity']['usbdrop_bytes'], 'queued=1' in row or prev[4],prev[2][1],a[1]))
            prev=(int(t),c,a,h[:10],'queued=1' in row) if a else None
    print(folder,counts)
for d,g in itertools.groupby(pairs,key=lambda p:p[0]):
    rows=list(g)
    short=[r for r in rows if 350<=r[3]<=650]
    print(d,'adjacent',len(rows),'short',len(short),'channel',co.Counter(r[2] for r in short))
    print('nonmatching PID',sum(not r[4] for r in short),'noack',co.Counter(r[8] for r in short))
    for n in (0,1,2):
        gaps=sorted(r[3]-162 for r in short if r[5]==n or n==2)
        if gaps:
            print('length',n if n!=2 else 'all',len(gaps),'gap p05 median p95',
                  gaps[len(gaps)//20],st.median(gaps),gaps[len(gaps)*19//20],
                  'unique files',len(set(r[1] for r in short if r[5]==n or n==2)))
    print('within-pair (flight slots ~3975)',co.Counter((a[5],b[5]) for a,b in itertools.pairwise(short)
          if a[1:3]==b[1:3] and 3800<=b[7]-a[7]<=4150))
print('BB_CAL timing')
for reg in (0x67ed12,0x674d12,0x474512):
    pa=(reg>>16)&31
    setup=(reg>>11)&31
    trx=(reg>>21)&7
    print(hex(reg),pa,setup,trx,40+16*(pa+setup)+8*trx+7.5)
# Reconstruct W windows from preserved serial stream. No host analyzer dependency.
from functools import reduce
from operator import xor
pkg=Path('../research/F35_SGF22_FINAL_20261217')
archive=pkg/'raw/f35bridge_tree_20261217.tar.xz'
assert hashlib.sha256(archive.read_bytes()).hexdigest() in (pkg/'SHA256SUMS.txt').read_text()
def read_windows(suffix):
    with tarfile.open(archive) as z:
        item,=[n for n in z.getnames() if n.endswith(suffix)]
        stream=z.extractfile(item).read().splitlines()
    windows=[]
    seq=None
    for line in stream:
        if line.startswith(b'#') or not line:continue
        body,h=line.split(b' ',1)[1].rsplit(b'*',1)
        assert reduce(xor,body)==int(h,16)
        p=body.decode().split(',')
        assert seq is None or (int(p[1])-seq)%65536==1
        seq=int(p[1])
        if p[0]=='W':windows.append(p)
    return item,windows
item,windows=read_windows('host_r2/lab/bench-1217-v341/raw_20261217_160400.log')
print(item,len(windows))
def pattern(w):
    return ''.join(v for m,v in zip(w[13],w[14]) if m=='n')
def summary(ws):
    return co.Counter(pattern(w) for w in ws)
groups=co.defaultdict(list)
for keep,ws in itertools.groupby(windows,key=lambda w:w[11] if w[13].count('S')==6 else ''):
    if not keep:continue
    run=list(ws)
    groups[max(map(int,keep.split('/')))].append(run)
for ch,runs in sorted(groups.items()):
    for run in runs:
        print('retain',ch,'trial',run[0][3],'cycles',len(run),summary(run))
for ch,runs in sorted(groups.items()):
    allw=sum(runs,[])
    print('retain',ch,'responding cycles',sum(bool(set(pattern(w))&set('es')) for w in allw),len(allw))
# Adjacent, completely observed pairs only. Avoid crossing session boundaries.
for ch,runs in sorted(groups.items()):
    full=[[''.join(pattern(w)) for w in run] for run in runs]
    valid={'ee','es','se','ss'}
    transitions=co.Counter((a,b) for seq0 in full for a,b in itertools.pairwise(seq0) if a in valid and b in valid)
    print('transitions',ch,transitions)
# Fit pair models on first two runs per channel. Test last run, conditional
# on both reported replies. Fixed order (phase), iid per-slot queue refill,
# previous-pair persistence and a Markov pair model with unit pseudocounts.
import math
states=['ee','es','se','ss']
train=[]
test=[]
for runs in groups.values():
    assert len(runs)==3
    for i,run in enumerate(runs):
        for a,b in itertools.pairwise(run):
            assert (int(b[2])-int(a[2]))%65536==1
            if pattern(a) in states and pattern(b) in states:
                (test if i==2 else train).append((pattern(a),pattern(b)))
print('train/test fully observed transitions',len(train),len(test))
print('train',co.Counter(b for a,b in train),'test',co.Counter(b for a,b in test))
freq=co.Counter(b for a,b in train)
q=(sum(b.count('s') for _,b in train)+1)/(2*len(train)+2)
def probs(a):
    given=co.Counter(y for x,y in train if x==a)
    return {'iid queue':[q**s.count('s')*(1-q)**s.count('e') for s in states],
            'pair frequencies':[(freq[s]+1)/(len(train)+4) for s in states],
            'phase memory':[(given[s]+1)/(given.total()+4) for s in states]}
for model in probs('ee'):
    losses=[-math.log2(probs(a)[model][states.index(b)]) for a,b in test]
    print(model,'test bits/pair',round(st.mean(losses),3))
print('strict alternator violations',sum(b in ('ss','ee') for a,b in test),
      'fixed se violations',sum(b!='se' for a,b in test))
print('all complete pairs',co.Counter(pattern(w) for runs in groups.values() for run in runs for w in run if pattern(w) in states))
# Test prediction that replies require another channel in the preceding cycle.
print('cycles after 10 entirely single-channel cycles, per channel')
for ch,runs in sorted(groups.items()):
    print(ch,[sum(any(x in 'es' for x in pattern(w)) for w in run[10:]) for run in runs])
# A two-entry FIFO. Enumerate possible complete observations with
# no writes during the pair, or zero/one write before each service.
def serve(initial,writes):
    out=''
    for w in writes:
        initial=min(2,initial+w)
        out+='s' if initial else 'e'
        initial=max(0,initial-1)
    return out
for writes in [[(0,0)],list(itertools.product(range(2),repeat=2))]:
    possible=sorted({serve(i,w) for i in range(3) for w in writes})
    print('FIFO allowed',possible,'excluded complete pairs',
          sum(pattern(w) in states and pattern(w) not in possible for runs in groups.values() for run in runs for w in run))
for d,g in itertools.groupby(pairs,key=lambda p:p[0]):
    near=[r[3] for r in g if 0<r[3]<1500]
    print('broad <1500',d,len(near),'gap',st.median(near)-162,
          'within 10 us of 303.5 / 327.5',[sum(abs(t-162-x)<=10 for t in near) for x in (303.5,327.5)])
for d,g in itertools.groupby(pairs,key=lambda p:p[0]):
    clean=[r[3]-162 for r in g if not r[9] and not r[10] and 0<r[3]<1500]
    if clean: print('no reported USB drops, unqueued',d,len(clean),st.median(clean))
# Matched preceding 10 cycles, same nominal slots, at each intervention.
for ch,runs in sorted(groups.items()):
    for run in runs:
        start=windows.index(run[0])
        before=windows[start-10:start]
        assert all(w[13]=='nnnnnnnn' and w[11]==run[0][12] for w in before)
        def hits(ws):
            return sum(any(c==str(ch) and r in 'es' for c,r in zip(w[11].split('/'),w[14])) for w in ws)
        print('matched',ch,run[0][3],'last 10 full / first 10 retained',hits(before),hits(run[:10]))
