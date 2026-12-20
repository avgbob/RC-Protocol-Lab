"""Additional predictions using PID and the historical interventions."""
import contextlib, io, itertools
from collections import Counter
with contextlib.redirect_stdout(io.StringIO()):
    import audit as a

def steps(events):
    return Counter((u[0]+v[0],(v[1]-u[1])%4) for u,v in events)

for session,rows in itertools.groupby(a.pairs,key=lambda x:x[0]):
    short=[r for r in rows if 350<=r[3]<=650]
    close=[(x,y) for x,y in itertools.pairwise(short)
           if x[1:3]==y[1:3] and 3800<=y[7]-x[7]<=4150]
    print(session,'adjacent TX steps',Counter((y[11]-x[11])%4 for x,y in close))
    print('reply steps',steps([tuple(('es'[r[5]],r[12]) for r in pair) for pair in close]))

def complete(w,i):
    if w[13][i:i+2]!='nn' or any(c not in 'es' for c in w[14][i:i+2]):return
    return [(w[14][j],int(w[15][j])) for j in (i,i+1)]

def analyze(label,runs):
    inside=[]
    across=[]
    for run in runs:
        for i in range(0,8,2):
            pairs=[complete(w,i) for w in run]
            inside.extend(p for p in pairs if p)
            across.extend((p[-1],q[0]) for p,q in itertools.pairwise(pairs) if p and q)
    print(label,'within',steps(inside),'across',steps(across))
runs=sum(a.groups.values(),[])
analyze('retained',runs)
before=[]
for run in runs:
    j=a.windows.index(run[0])
    before.append(a.windows[j-10:j])
analyze('full',before)

# Between consecutive visible replies, retain only intervals with zero,
# one or two unobserved transmissions. No wrap ambiguity under one-step model.
for label,blocks in [('retained',runs),('full',before)]:
    counts=Counter()
    for block in blocks:
        assert all((int(y[2])-int(x[2]))%65536==1 for x,y in itertools.pairwise(block))
        seen=[]
        tx=0
        for w in block:
            for m,c,p in zip(w[13],w[14],w[15]):
                if m=='S':continue
                assert m=='n'
                tx+=1
                if c in 'es':seen.append((tx,int(p)))
        for (i,p),(j,q) in itertools.pairwise(seen):
            counts[j-i-1,(q-p)%4]+=1
    print(label,'(intervening transmissions, PID delta)',sorted(counts.items())[:18])

# Same retained slot positions, two complete normal cycles, full schedule.
# Select by channel and observed replies without looking at PID values.
def normal_cycles(label,windows):
    steps_by_channel=Counter()
    between=Counter()
    within=Counter()
    for w in windows:
        if w[13]!='nnnnnnnn' or w[11]!=w[12]:continue
        ch=w[11].split('/')
        if len(set(ch))!=4 or ch[::2]!=ch[1::2]:continue
        for i in range(0,8,2):
            pair=complete(w,i)
            if pair:within[(pair[1][1]-pair[0][1])%4]+=1
    for x,y in itertools.pairwise(windows):
        if not (x[13]==y[13]=='nnnnnnnn' and x[11]==x[12]==y[11]==y[12]):continue
        if int(y[2])-int(x[2])!=1 or abs((int(y[10])-int(x[10]))%2**32-31760)>100:continue
        ch=x[11].split('/')
        if len(set(ch))!=4 or ch[::2]!=ch[1::2]:continue
        for i in range(0,8,2):
            p,q=complete(x,i),complete(y,i)
            if not p or not q:continue
            delta=(q[0][1]-p[1][1])%4
            steps_by_channel[ch[i],delta]+=1
            mid=x[14][i+2:]+y[14][:i]
            between[sum(c in 'es' for c in mid),delta]+=1
    print(label,'within',within,'(other visible replies, delta)',between)
    print(label,'(channel, delta)',sorted(steps_by_channel.items()))

normal_cycles('R2',a.windows)
normal_cycles('R3',a.read_windows('host_r3/lab/bench-1217-v341/raw_20261217_165010.log')[1])

missing=Counter()
for run in runs:
    slots=[(c,p) for w in run for m,c,p in zip(w[13],w[14],w[15]) if m=='n']
    for left,mid,right in zip(slots,slots[1:],slots[2:]):
        if left[0] in 'es' and right[0] in 'es' and mid[0] not in 'es':
            missing[mid[0],(int(right[1])-int(left[1]))%4]+=1
print('one missing retained slot (code, delta)',missing)
assert sum(missing.values())==90
