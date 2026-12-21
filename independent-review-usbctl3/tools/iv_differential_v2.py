#!/usr/bin/env python3
"""The pinned IV differential (7cb16db) against its spec model plus ONLY the two rules the c4 contract adds after that model
was written. The pinned files are imported unchanged. Unlike the original, every disagreement is counted, not one per kind.
  R-A (3.2.5)  an observed absence of the host sets need_hello: until HELLO, every verb except HELLO, PING, CAPS, VERBS,
               STATUS, STOP answers NEED_HELLO.
  R-B (3.2.3.6) a bind in progress revokes a held control at the start of the next poll; the revert waits for the bind (3.2.6).
    python3 iv_differential_v2.py --iv <independent-verification/tools> --elf E [--streams N --seed S] [--rules AB|A|B|none]"""
import argparse, collections, json, random, sys
ap = argparse.ArgumentParser(); ap.add_argument('--iv', required=True); ap.add_argument('--elf', required=True); ap.add_argument('--streams', type=int, default=1000); ap.add_argument('--seed', type=int, default=11); ap.add_argument('--rules', default='AB'); ap.add_argument('--out'); A = ap.parse_args()
sys.path.insert(0, A.iv); import iv_differential as D; from iv_spec_model import Spec
class Spec4(Spec):
    need = False
    def periodic(self, now):
        if 'A' in A.rules and not self.host: self.need = True; self.last = None
        held = self.armed or self.req is not None or self.pend is not None or self.applied is not None
        if 'B' in A.rules and self.host and self.option == 2 and self.sgf22_f35 and held and self.binding: self.revoke('BIND', True); return
        super().periodic(now)
    def verb(self, t, now):
        if t[0] == 'HELLO': self.need = False
        if self.need and t[0] not in ('HELLO', 'PING', 'CAPS', 'VERBS', 'STATUS', 'STOP'): return (False, 'NEED_HELLO')
        return super().verb(t, now)
    @property
    def restart_owed(self): return self.ctl_owed and not ('B' in A.rules and self.binding)
D.Spec = Spec4
rng = random.Random(A.seed); n = collections.Counter(); first = collections.Counter(); ex = {}; bad = 0
for i in range(A.streams):
    ops = D.gen(rng); iss = D.run(ops, A.elf); bad += bool(iss)
    key = lambda x: x['kind'] + (f"|{x['line'].split(' ')[1]}|spec={x['spec'][1]}|fw={x['fw'][1]}" if x['kind'] == 'reply_differs' else '')
    for j, x in enumerate(iss):
        n[key(x)] += 1
        if j == 0:
            first[key(x)] += 1
            if key(x) not in ex or x['at'] < ex[key(x)]['at']: ex[key(x)] = dict(at=x['at'], issue=x, ops=ops[:x['at']+1])
print(json.dumps(dict(rules=A.rules, streams=A.streams, seed=A.seed, streams_with_disagreement=bad, first=first, all=n), indent=1))
if A.out: json.dump(ex, open(A.out, 'w'), indent=1)
