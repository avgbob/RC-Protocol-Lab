#!/usr/bin/env python3
"""Look-elsewhere check: how many simple 2-bit identity functions are consistent with the
chronological in-family observations (each function is allowed its own best value->order mapping).
This does NOT modify or refit the frozen hypothesis; it quantifies how constraining the existing data is."""
import itertools
OBS = [  # name, id0, id1, id2, observed cyclic order class (ranks), evidence
 ("SGF22_1F61",0x1F,0,0x61,"1324","direct+exclusion"),
 ("SGF22_2ADE",0x2A,0,0xDE,"1324","strong inference"),
 ("J20_000B",0x00,0,0x0B,"1423","direct+exclusion (new) / PID"),
 ("T28_0DB6",0x0D,0,0xB6,"1423","direct"),
 ("CX10_4CD7",0x4C,0,0xD7,"1423","direct (artifact explained)"),
 ("F35_080092",0x08,0x00,0x92,"1234","direct (derivation set)"),
 ("F35_0800B1",0x08,0x00,0xB1,"1432","direct (derivation set)"),
]
funcs = {}
for a,b,c in itertools.product(range(4),repeat=3):
    if (a,b,c)==(0,0,0): continue
    funcs[f"({a}*id0+{b}*id1+{c}*id2)&3"] = (lambda a,b,c: lambda x,y,z: (a*x+b*y+c*z)&3)(a,b,c)
for k in range(7):
    funcs[f"(sum>>{k})&3"] = (lambda k: lambda x,y,z: (((x+y+z)&0xFF)>>k)&3)(k)
    funcs[f"(xor>>{k})&3"] = (lambda k: lambda x,y,z: ((x^y^z)>>k)&3)(k)
    for nm,i in (("id0",0),("id2",2)):
        funcs[f"({nm}>>{k})&3"] = (lambda k,i: lambda x,y,z: ((x,y,z)[i]>>k)&3)(k,i)
funcs["sum%3"] = lambda x,y,z: ((x+y+z)&0xFF)%3
funcs["sum%5"] = lambda x,y,z: ((x+y+z)&0xFF)%5
funcs["popcount(id0^id2)&3"] = lambda x,y,z: bin(x^z).count('1')&3
def consistent(f, obs):
    m={}
    for o in obs:
        v=f(o[1],o[2],o[3])
        if m.setdefault(v,o[4])!=o[4]: return False
    return True
for label,obs in (("all 7",OBS),("excluding F35 (non-derivation subset)",[o for o in OBS if not o[0].startswith("F35")]),("direct only (no SGF22_2ADE)",[o for o in OBS if o[0]!="SGF22_2ADE"])):
    ok=[n for n,f in funcs.items() if consistent(f,obs)]
    print(f"{label}: {len(ok)}/{len(funcs)} candidate functions consistent")
    print("   e.g.", ok[:12])
fz = lambda x,y,z: ((x+y+z)&0xFF)&3
RANK={0:"1324",1:"1432",2:"1234",3:"1423"}
print("frozen predictions:", [(o[0], RANK[fz(o[1],o[2],o[3])], o[4], RANK[fz(o[1],o[2],o[3])]==o[4]) for o in OBS])
