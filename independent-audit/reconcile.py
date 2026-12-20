"""Run python3 -B reconcile.py from independent-audit. Uses pinned Git captures."""
import contextlib
import io
import itertools
import math
import statistics as st
from collections import Counter, defaultdict

with contextlib.redirect_stdout(io.StringIO()):
    import audit as a

def airtime(n, rate=1_000_000):
    return (24+40+10+8*n+16)*1e6/rate

def decode(raw):
    v=int.from_bytes(bytes.fromhex(raw),'little')
    pa,setup,trx=(v>>16)&31,(v>>11)&31,(v>>21)&7
    rx,wait=(v>>6)&31,v&63
    stages=[10,30,16*pa,16*setup,8*trx+7.5]
    gap=sum(stages)
    print(raw,'fields',pa,setup,trx,'stages',stages,'gap',gap,
          'start bind/flight',gap+airtime(8),gap+airtime(9))
    print('same BB_CAL at PTX: RX setup, wait, condition 1, condition 2 empty/status',
          rx*16,wait*32,gap-40>rx*16+20,
          [gap-40+airtime(n)<rx*16+wait*32-80 for n in (0,1)])
    return gap

print('airtime E,S,bind,flight',*[airtime(n) for n in (0,1,8,9)])
# First two are mathematical examples only. Retain the SDK's RX fields.
gaps=[decode(raw) for raw in ('1245479c46','124d679c46','12ed679c46')]
assert gaps==[303.5,327.5,647.5]
for gap in gaps:
    solutions=[(p,s,t) for p in range(32) for s in range(32) for t in range(8)
               if 47.5+16*(p+s)+8*t==gap]
    print(gap,'field triples',len(solutions))

stock={}
for session,rows in itertools.groupby(a.pairs,key=lambda r:r[0]):
    # Include the long SDK prediction and both sides of every candidate.
    rows=[r for r in rows if 0<r[3]<1500]
    if not rows:continue
    obs=sorted(r[3] for r in rows)
    files=defaultdict(list)
    for r in rows:files[r[1]].append(r[3])
    medians=[st.median(x) for x in files.values()]
    print(session,len(obs),'start p05/median/p95',obs[len(obs)//20],st.median(obs),
          obs[len(obs)*19//20],'file medians min/median/max',min(medians),
          st.median(medians),max(medians))
    print('median residuals',[st.median(obs)-airtime(9)-g for g in gaps],
          'within 10 us',[sum(abs(t-airtime(9)-g)<=10 for t in obs) for g in gaps])
    stock[session]=['es'[x[5]]+'es'[y[5]] for x,y in itertools.pairwise(rows)
                    if x[1:3]==y[1:3] and 3800<=y[7]-x[7]<=4150]

# Predict second reply given first. Each run is held out once
# across rotations. No fitting on stock captures.
def extract(run):
    return [a.pattern(w) for w in run if a.pattern(w) in a.states]

def fit(pairs):
    c=Counter(pairs)
    def prob(x):
        return (c[x+'s']+1)/(c[x+'s']+c[x+'e']+2)
    u=(c['es']+c['ss']+1)/(len(pairs)+2)
    return {'independent':(u,u),'delayed':(prob('e'),prob('s'))}

def score(pairs,models):
    return {name:round(st.mean(-math.log2(p if y=='s' else 1-p)
        for x,y in pairs for p in [params[x=='s']]),4)
        for name,params in models.items()}

allpairs=[]
for fold in range(3):
    train,test=[],[]
    for runs in a.groups.values():
        for i,run in enumerate(runs):
            (test if i==fold else train).extend(extract(run))
    allpairs.extend(test)
    print('fold',fold,'counts',Counter(test),'bits',score(test,fit(train)))
models=fit(allpairs)
print('F35 fit P(S|E),P(S|S)',models)
for name,pairs in stock.items():
    if pairs:print(name,Counter(pairs),'bits',score(pairs,models))
print('suppression',[(ch,sum(any(c in 'es' for c in a.pattern(w))
       for run in runs for w in run[10:]),sum(len(run)-10 for run in runs))
       for ch,runs in sorted(a.groups.items())])

# One pending payload. If empty at the deadline, a late write may remain
# queued until the next service. A status consumes it. No second write.
after_e,fast=models['delayed']
late=(after_e-fast)/(1-fast)
assert 0<=late<=1
print('on time if queue free',fast,'late conditional on empty',late)
for name,pairs in stock.items():
    if pairs:
        after_s=[p for p in pairs if p[0]=='s']
        print(name,'expected SS given S',round(fast*len(after_s),2),'actual',after_s.count('ss'))

# Transfer to all normal dual-slot pairs in the separate host_r3 log.
_,r3=a.read_windows('host_r3/lab/bench-1217-v341/raw_20261217_165010.log')
normal=[]
for w in r3:
    channels=w[11].split('/')
    if w[13]!='nnnnnnnn' or w[11]!=w[12] or len(set(channels))!=4:continue
    if channels[::2]!=channels[1::2]:continue
    normal.extend(w[14][i:i+2] for i in range(0,8,2) if w[14][i:i+2] in a.states)
print('R3',Counter(normal),'bits',score(normal,models))

# Test carryover across the long silent part of a retained cycle.
# Refit on cross-cycle transitions only. Compare previous-slot memory to a
# four-state previous-pair model, predicting the first reply of the next pair.
for fold in range(3):
    train,test=[],[]
    for runs in a.groups.values():
        for i,run in enumerate(runs):
            seq=list(map(a.pattern,run))
            (test if i==fold else train).extend((p,q[0]) for p,q in itertools.pairwise(seq)
                                                if p in a.states and q in a.states)
    for key in ('last','both'):
        def context(p):
            return p[-1] if key=='last' else p
        table=Counter((context(p),y) for p,y in train)
        def loss(p,y):
            x=context(p)
            return -math.log2((table[x,y]+1)/(table[x,'s']+table[x,'e']+2))
        print('cross-cycle',fold,key,len(test),round(st.mean(loss(p,y) for p,y in test),4))
