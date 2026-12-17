#!/usr/bin/env python3
"""Recovery-cycle fit: usage f35sr_cycle.py ALL.csv IDENT [IDENT ...]. Fits every directed 4-channel cycle (steps = cycle
positions from the anchor to the kept channel) to the excess recovery latency; p = max-over-cycles statistic under
within-round permutation. Exploratory unless the cycle was declared before the data."""
import csv, itertools, random, sys
rows=list(csv.DictReader(open(sys.argv[1])))
def rk(v):
    s=sorted(range(len(v)),key=lambda i:v[i]); rr=[0]*len(v); i=0
    while i<len(v):
        j=i
        while j+1<len(v) and v[s[j+1]]==v[s[i]]: j+=1
        for kk in range(i,j+1): rr[s[kk]]=(i+j)/2+1
        i=j+1
    return rr
def rho(xs,ys):
    a,b=rk(xs),rk(ys); n=len(a); ma=sum(a)/n; mb=sum(b)/n
    d=((sum((p-ma)**2 for p in a)*sum((q-mb)**2 for q in b))**.5)
    return sum((p-ma)*(q-mb) for p,q in zip(a,b))/d if d else 0
for ident in sys.argv[2:]:
    data=[(int(x['init_anchor']),int(x['kept']),float(x['excess_ms']),(x['order'],x['round'])) for x in rows if x['ident']==ident and x['cond']!='0' and x['excess_ms'] and x['kept']!=x['init_anchor']]
    chans=sorted({k for _,k,_,_ in data})
    cycles=[[chans[0]]+list(p) for p in itertools.permutations(chans[1:])]
    X={tuple(c):[(c.index(k)-c.index(a))%4 for a,k,_,_ in data] for c in cycles}
    ys=[y for _,_,y,_ in data]
    best=max(X,key=lambda c:rho(X[c],ys)); r0=rho(X[best],ys)
    blocks={}
    for i,(_,_,_,b) in enumerate(data): blocks.setdefault(b,[]).append(i)
    random.seed(7); ge=0; N=5000
    for _ in range(N):
        yy=ys[:]
        for idx in blocks.values():
            v=[ys[i] for i in idx]; random.shuffle(v)
            for i,val in zip(idx,v): yy[i]=val
        if max(rho(X[c],yy) for c in X)>=r0: ge+=1
    print(f'{ident}: best cycle {"-".join(map(str,best))} rho {r0:+.3f}; p (max over all 6 cycles, within-round permutation) = {(ge+1)/(N+1):.4g}; n={len(data)} in {len(blocks)} rounds')
