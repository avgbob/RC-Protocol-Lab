#!/usr/bin/env python3
"""Generic XN297Dump AUTO-mode phase-3 ('Identifying RF channels order') parser.

Reproducible, no fitting. For each capture it reports:
  * identity packet (first 'Packet detected' line): address, channel, payload
  * channels kept for the order phase
  * every 'Time between CH:a and CH:b' sample list
  * per-target statistics: first sample, min, median of samples[1:] (first sample excluded,
    see XN297DUMP_PHASE3_ARTIFACT note), sample count
  * order by robust median (samples[1:]) and order by XN297Dump's own min-based summary

XN297DUMP_PHASE3_ARTIFACT: In XN297Dump_nrf24l01.ino phase 3 (introduced 86778c59, still present at
85810ab2), packet_count is not reset when the scan moves to the next target channel. If the previous
target block ended by timeout with an odd packet_count, the first packet received on the *reference*
channel in the new block is treated as the target reception, producing a spurious short time. The
printed 'Channel order' uses the minimum sample per target, so one spurious sample can reorder it.
Additionally, the first measurement of every block can start from a later packet of the reference
dwell (shorter by one or two intra-dwell packet intervals). Hence medians of samples[1:] are used.
"""
import re, sys, json, statistics, hashlib

def parse(text):
    out = {}
    m = re.search(r'C=(\d+) S=([YN]) A=((?: ?[0-9A-F]{2})+) P\((\d+)\)=((?: [0-9A-F]{2})+)', text)
    if m:
        out['detect'] = dict(ch=int(m.group(1)), scrambled=m.group(2), addr=m.group(3).split(), plen=int(m.group(4)), payload=m.group(5).split())
    m = re.search(r'Keeping only RF channels with more than (\d+) packets:([^\n]*)', text)
    if m: out['kept'] = m.group(2).strip()
    m = re.search(r'(\d+) RF channels identified:([^\n]*)', text)
    if m: out['identified'] = m.group(2).strip()
    blocks = []
    cur = None
    for line in text.splitlines():
        l = re.sub(r'^\s*\d\d:\d\d:\d\d\.\d+ -> ', '', line).strip()
        mb = re.match(r'Time between CH:(\d+) and CH:(\d+)', l)
        if mb:
            cur = dict(ref=int(mb.group(1)), tgt=int(mb.group(2)), t=[]); blocks.append(cur); continue
        mt = re.match(r'Time:\s*(\d+)us$', l)
        if mt and cur is not None:
            cur['t'].append(int(mt.group(1))); continue
        if l.startswith('Channel order') or l.startswith('RX on channel') or l.startswith('---'):
            cur = None
    out['blocks'] = blocks
    summaries = []
    for m in re.finditer(r'Channel order:\s*\n((?:.*\d+:\s+\d+us\s*\n?)+)', text):
        summ = []
        for l in m.group(1).splitlines():
            mm = re.search(r'(\d+):\s+(\d+)us', l)
            if mm: summ.append((int(mm.group(1)), int(mm.group(2))))
        summaries.append(summ)
    out['summaries'] = summaries
    out['summary_order'] = summaries[-1] if summaries else []
    return out

def analyse(p):
    res = []
    for b in p['blocks']:
        t = b['t']
        r = dict(ref=b['ref'], tgt=b['tgt'], n=len(t), first=t[0] if t else None, min=min(t) if t else None,
                 median_rest=statistics.median(t[1:]) if len(t) > 1 else None, samples=t)
        res.append(r)
    selfb = [r for r in res if r['ref'] == r['tgt']]
    others = [r for r in res if r['ref'] != r['tgt'] and r['median_rest'] is not None]
    order_median = [res[0]['ref']] + [r['tgt'] for r in sorted(others, key=lambda r: r['median_rest'])] if res else []
    return res, order_median

if __name__ == '__main__':
    allres = {}
    for f in sys.argv[1:]:
        raw = open(f, 'rb').read(); text = raw.decode('utf-8', 'replace')
        p = parse(text); res, om = analyse(p)
        allres[f] = dict(sha256=hashlib.sha256(raw).hexdigest(), detect=p.get('detect'), identified=p.get('identified'), kept=p.get('kept'),
                         blocks=res, order_by_median_rest=om, xn297dump_summary=p['summary_order'])
    print(json.dumps(allres, indent=1))
