#!/usr/bin/env python3
"""Reconstruct factory traversal constraints from XN297Dump AUTO phase-3 timing (stock TX captures only).
Direct observations (timing samples) -> inferred slot positions -> compatible directed cyclic orders.
No use of MultiProtocol arrays. Frozen hypothesis is NOT consulted here (see validate_frozen_mod4.py).
Usage: reconstruct_traversal.py <capture_root>   (run from research/UPSTREAM_MOD4_CENSUS)"""
import sys, os, csv, itertools, statistics, json
sys.path.insert(0, os.path.dirname(__file__))
from xn297dump_order_parser import parse, analyse
ROOT = sys.argv[1] if len(sys.argv) > 1 else 'NEWLY_RECOVERED_PRIMARY_CAPTURES'
# product, identity (raw bytes as printed in payload/address), channel set (from phase-2 'identified' line and
# the stock payload), nominal slot (us) and its source, file, provenance
CAPS = [
 ("SG_F22 TX#1","1F 61","21,36,52,68",11950,"MP SGF22_PACKET_PERIOD; capture 21->21 = 44768+2*1550 = 47.9 ms/4","in_family_stock/1097_19523986_TX+airplane+VV.txt","#1097 c2764358369 rdba2k"),
 ("KF700 J20","00 0B","15,30,45,61",12040,"capture 15->15 = 45099+2*1550 = 48.2 ms/4","in_family_stock/1097_19524056_J20TX+Plane+6v.txt","#1097 c2764365218 rdba2k"),
 ("FMS T28 (Dump5)","0D B6","12,27,42,57",12130,"capture 12->12 = 45441+2*1549 = 48.5 ms/4","in_family_stock/655_31069818_Dump.5.-.only.TX.powered.on.txt","#655 c5293004645 wiilover22"),
 ("FMS T28 (Dump3)","0D B6","12,27,42,57",12130,"as Dump5","in_family_stock/655_31052922_Dump.3.-.all.controls.moved.once.Id.txt","#655 c5288818025 wiilover22"),
 ("Cheerson CX-10 red (TX A)","4C D7","55,60,66,71",12800,"capture 55->55 = 42.8 ms gap + 2*4.16 ms = 51.2 ms/4","in_family_stock/542_hexwell_GiornoMessed_AUTO_dump.txt","#542 c2891963251 hexwell (paste.c-net.org/GiornoMessed)"),
 ("SAYZON F35 TX1","08 00 92","24,39,55,71",7950,"capture 24->24 3964 us pair spacing; 31.8 ms cycle/4","user_own_f35_public_attachments/1231_36495742_TX1_080092_XN297Dump_AUTO_2026-10-02.1.txt","PR #1231 c7804768840 avgbob"),
 ("SAYZON F35 TX2","08 00 B1","12,27,42,57",7960,"capture 12->12 31830 us cycle/4","user_own_f35_public_attachments/1231_36495741_TX2_0800B1_XN297Dump_AUTO_2026-12-16.1.txt","PR #1231 c7804768840 avgbob"),
]
def ranks(order, chset):
    s = sorted(chset); r = [s.index(c)+1 for c in order]
    i = r.index(1); r = r[i:]+r[:i]
    return ''.join(map(str, r))
rows=[]; timing=[]
for prod, ident, chs, slot, slotsrc, rel, prov in CAPS:
    f = os.path.join(ROOT, rel); raw = open(f,'rb').read()
    p = parse(raw.decode('utf-8','replace')); res, om = analyse(p)
    chset = [int(x) for x in chs.split(',')]
    blocks = [b for b in res if b['ref'] in chset and b['tgt'] in chset and b['ref'] != b['tgt'] and b['median_rest'] is not None]
    for b in res:
        timing.append(dict(product=prod, file=rel, ref=b['ref'], tgt=b['tgt'], n=b['n'], first_sample_us=b['first'], min_us=b['min'], median_excl_first_us=b['median_rest'], samples_us=' '.join(map(str,b['samples']))))
    if not blocks:
        continue
    ref = blocks[0]['ref']
    pos = {}; stable = True
    for b in blocks:
        k = round(b['median_rest']/slot)
        ks = {round(b['median_rest']/(slot*s)) for s in (0.95,1.0,1.05)}
        if len(ks) > 1: stable = False
        pos[b['tgt']] = k % 4
    others = [c for c in chset if c != ref]
    compat = []
    for perm in itertools.permutations(others):
        order = [ref]+list(perm)
        if all(order.index(c) == k for c,k in pos.items()):
            compat.append(order)
    uniq = sorted({ranks(o, chset) for o in compat})
    observed = sorted(pos)
    missing = [c for c in others if c not in pos]
    cert = 'uniquely established' if len(uniq)==1 and not missing else ('uniquely established by exclusion (one channel untimed; one-visit-per-cycle assumption)' if len(uniq)==1 else ('constrained' if len(uniq) < 6 else 'unresolved'))
    rows.append(dict(product=prod, identity_raw=ident, channel_set=chs, file=rel, sha256_prefix=__import__('hashlib').sha256(raw).hexdigest()[:16], provenance=prov,
        reference_channel=ref, timed_targets=' '.join(f"{c}@{pos[c]}slot" for c in observed), untimed_channels=' '.join(map(str,missing)) or '-',
        nominal_slot_us=slot, slot_source=slotsrc, slot_assignment_stable_pm5pct=stable,
        xn297dump_printed_summary=' '.join(f"{c}:{t}" for c,t in next((s for s in p['summaries'] if s and s[0][0]==ref), [])),
        compatible_directed_cycles=' | '.join('->'.join(map(str,o)) for o in compat), compatible_rank_classes=' '.join(uniq) if uniq else 'none', certainty=cert))
os.makedirs('data', exist_ok=True)
with open('data/raw_phase3_timing_tables.csv','w',newline='') as fh:
    w=csv.DictWriter(fh, fieldnames=list(timing[0])); w.writeheader(); w.writerows(timing)
with open('data/reconstructed_constraints_from_timing.json','w') as fh: json.dump(rows, fh, indent=1)
for r in rows: print(r['product'], r['identity_raw'], '|', r['timed_targets'], '| untimed', r['untimed_channels'], '|', r['compatible_rank_classes'], '|', r['certainty'], '| stable', r['slot_assignment_stable_pm5pct'], '| summary', r['xn297dump_printed_summary'])
