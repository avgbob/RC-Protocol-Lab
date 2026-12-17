#!/usr/bin/env python3
"""Minimal, self-contained reproduction of the XN297Dump AUTO 'Channel order:' omission
introduced in commit 190ebaef (2025-01-13) and still present in upstream master 85810ab2.

Read-only with respect to upstream source and to the capture corpus. The summary loop below
is a line-by-line Python translation of the C do/while loop in
Multiprotocol/XN297Dump_nrf24l01.ino (190ebaef lines 520-541; master 85810ab2 lines 520-541).

Usage (from the RC-Protocol-Lab repo root):
    python3 research/UPSTREAM_MOD4_CENSUS/xn297dump_auto_audit/reproduce_190ebaef_summary_omission.py
Optional: --attachments-dir DIR  (or env XN297_ATTACHMENTS_DIR; directory containing
          the downloaded upstream GitHub attachments referenced in corpus_inventory.csv).
          Repo captures and inline issue/comment bodies are read directly from the
          published repository snapshot with no external path required.
Exit status 0 if every check passes, 1 otherwise.
"""
import argparse, csv, gzip, hashlib, json, os, re, sys, zipfile

SENT = 0xFFFFFFFF  # (uint32_t)-1, the "no sample / already printed" marker

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AUDIT_CSV = os.path.join(HERE, 'XN297DUMP_AUTO_DEFECT_AUDIT.csv')


def summary_190ebaef(channels, compare_channel, time_rf, fix=None):
    """Translate the post-190ebaef print loop.

    C source (master 85810ab2):
        debugln("%d:     0us",hopping_frequency[compare_channel]);   // 521
        uint8_t i=0;                                                  // 522
        do {                                                          // 523
            time=time_rf[i];                                          // 525
            if(time!=0xFFFFFFFF) {                                    // 526
                next=i;                                               // 528
                for(uint8_t j=1;j<rf_ch_num;j++)                      // 529
                    if(time>time_rf[j]) { next=j; time=time_rf[j]; }  // 530-534
                time_rf[next]=-1;                                     // 535
                debugln("%d: %5luus",hopping_frequency[next],time);   // 536
                i=0;                                                  // 537
            }                                                         // 538
            i++;                                                      // 539
        } while(i<rf_ch_num);                                         // 541

    fix=None          : stock code.
    fix='restart0'    : proposed correction, 'continue;' after 'i=0;' so the next pass starts at i=0.
    fix='j0'          : rejected alternative, inner loop 'j=0' (shown to be insufficient).
    """
    tr = [SENT if v is None else v for v in time_rf]
    n = len(channels)
    out = [(channels[compare_channel], 0)]
    i = 0
    while True:                                   # do { ... } while (i < rf_ch_num)
        t = tr[i]
        if t != SENT:
            nxt = i
            for j in range(0 if fix == 'j0' else 1, n):
                if t > tr[j]:
                    nxt = j
                    t = tr[j]
            tr[nxt] = SENT
            out.append((channels[nxt], t))
            i = 0
            if fix == 'restart0':
                continue                          # skip 'i++', so the next pass examines index 0
        i = (i + 1) & 0xFF                        # uint8_t i++
        if not i < n:
            break
    return out


def summary_pre_190ebaef(channels, time_rf_by_index):
    """Old layout (86778c59 .. 190ebaef^): reference is always hopping_frequency[0], the loop
    starts at i=1 and the inner search at j=2, so the reset 'i=0' followed by 'i++' correctly
    restarts at the first candidate index 1."""
    tr = [SENT if v is None else v for v in time_rf_by_index]
    n = len(channels)
    out = [(channels[0], 0)]
    i = 1
    while i < n:
        t = tr[i]
        if t != SENT:
            nxt = i
            for j in range(2, n):
                if t > tr[j]:
                    nxt = j
                    t = tr[j]
            tr[nxt] = SENT
            out.append((channels[nxt], t))
            i = 0
        i += 1
    return out


def fmt(seq):
    return '  '.join('%d:%dus' % (c, t) for c, t in seq)


# ---------------------------------------------------------------- corpus parsing (read-only)
_SNAPSHOT_CACHE = None

def _load_snapshot(rel_path):
    global _SNAPSHOT_CACHE
    if _SNAPSHOT_CACHE is None:
        with gzip.open(os.path.join(REPO, rel_path), 'rt', encoding='utf-8') as f:
            docs = json.load(f)
        idx = {}
        for d in docs:
            cid = d['url'].split('issuecomment-')[-1] if 'issuecomment-' in d['url'] else 'body'
            key = f"{d['kind']}:{d['num']}:{cid}:{d['user']}:{d['date'][:10]}"
            idx[key] = (d.get('body') or '').replace('\r', '').encode('utf-8')
        _SNAPSHOT_CACHE = idx
    return _SNAPSHOT_CACHE

def read_capture(attachments_dir, prov):
    candidates = [x.strip() for x in prov.split(';') if x.strip()]
    # Prefer tracked repo paths or tracked corpus snapshot before external attachments
    ordered = [p for p in candidates if p.startswith('research/')] + [p for p in candidates if not p.startswith('research/')]
    for p in ordered:
        if '#' in p and p.startswith('research/'):
            rel, frag = p.split('#', 1)
            snap = _load_snapshot(rel)
            if frag in snap:
                return snap[frag]
        elif p.startswith('research/'):
            if '.zip!' in p:
                z, m = p.split('!', 1)
                zp = os.path.join(REPO, z)
                if os.path.exists(zp):
                    return zipfile.ZipFile(zp).read(m)
            else:
                fp = os.path.join(REPO, p)
                if os.path.exists(fp):
                    return open(fp, 'rb').read()
        elif p.startswith('attachments/') and attachments_dir:
            sub = p[len('attachments/'):]
            if '.zip!' in sub:
                z, m = sub.split('!', 1)
                zp = os.path.join(attachments_dir, z)
                if os.path.exists(zp):
                    return zipfile.ZipFile(zp).read(m)
            else:
                fp = os.path.join(attachments_dir, sub)
                if os.path.exists(fp):
                    return open(fp, 'rb').read()
    return None


def parse_session(lines, keep_line):
    """Return kept channels (with '*' = compare_channel), per-index minimum sample, printed summary."""
    kept_txt = lines[keep_line - 1].split('packets:', 1)[1].split()
    channels = [int(x.rstrip('*')) for x in kept_txt]
    stars = [k for k, x in enumerate(kept_txt) if x.endswith('*')]
    blocks, printed, in_print = [], [], False
    j = keep_line
    while j < len(lines):
        s = lines[j].strip()
        s = re.sub(r'^\d\d:\d\d:\d\d\.\d+ -> ', '', s)
        m = re.match(r'Time between CH:(\d+) and CH:(\d+)', s)
        if m and not in_print:
            blocks.append({'ref': int(m[1]), 'tgt': int(m[2]), 'line': j + 1, 'samples': []})
        m = re.match(r'Time:\s*(\d+)us', s)
        if m and blocks and not in_print:
            blocks[-1]['samples'].append((j + 1, int(m[1])))
        if s == 'Channel order:':
            in_print = True
        elif in_print:
            m = re.match(r'(\d+):\s*(\d+)us', s)
            if m:
                printed.append((int(m[1]), int(m[2])))
            elif 'Identifying Sticks' in s:
                break
        j += 1
    mins = [min(t for _, t in b['samples']) if b['samples'] else None for b in blocks]
    return channels, (stars[0] if stars else None), blocks, mins, printed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--attachments-dir', default=os.environ.get('XN297_ATTACHMENTS_DIR'), help='Directory containing downloaded upstream GitHub attachments (optional; repo-only sessions still run without it).')
    args = ap.parse_args()
    failures = []

    def check(cond, msg):
        print(('  PASS  ' if cond else '  FAIL  ') + msg)
        if not cond:
            failures.append(msg)

    print('=' * 78)
    print('Part 1: minimal synthetic 4-channel input')
    print('=' * 78)
    # Kept channels 10,20*,30,40 -> indices 0..3, compare_channel = 1 (reference 20).
    # Block minima as XN297Dump stores them in time_rf[hopping_frequency_no].
    ch, comp = [10, 20, 30, 40], 1
    tr = [3000, 9000, 1000, 2000]          # index0=10:3000, self 20:9000, 30:1000, 40:2000
    stock = summary_190ebaef(ch, comp, tr)
    fixed = summary_190ebaef(ch, comp, tr, fix='restart0')
    j0 = summary_190ebaef(ch, comp, tr, fix='j0')
    print('  kept channels 10 20* 30 40 ; time_rf minima =', tr)
    print('  stock 190ebaef loop :', fmt(stock))
    print('  proposed fix        :', fmt(fixed))
    print('  alternative j=0 only:', fmt(j0))
    check(10 not in [c for c, _ in stock[1:]], 'stock loop drops index-0 channel 10 although it has samples')
    check([c for c, _ in stock] == [20, 30, 40, 20], 'stock output is 20,30,40,20 (channel 10 missing)')
    check([c for c, _ in fixed] == [20, 30, 40, 10, 20], 'proposed fix restores 20,30,40,10,20 in time order')
    # Same timings in the old layout (reference = index 0): channels 20,10,30,40 with index0 = reference.
    old = summary_pre_190ebaef([20, 10, 30, 40], [None, 3000, 1000, 2000])
    print('  pre-190ebaef layout :', fmt(old))
    check([c for c, _ in old] == [20, 30, 40, 10], 'pre-190ebaef loop prints every timed channel')
    # Index 0 IS printed by the stock loop when it holds the smallest minimum (first pass selects it).
    st2 = summary_190ebaef(ch, comp, [500, 9000, 1000, 2000])
    print('  stock, index0 smallest:', fmt(st2))
    check([c for c, _ in st2] == [20, 10, 30, 40, 20], 'stock loop keeps index 0 only when it is the first timed entry')
    # Two-channel case: shows why 'j=0' alone is not a fix.
    s2 = summary_190ebaef([64, 67], 1, [22150, 1803])
    f2 = summary_190ebaef([64, 67], 1, [22150, 1803], fix='restart0')
    j2 = summary_190ebaef([64, 67], 1, [22150, 1803], fix='j0')
    print('  2-channel 64 67* : stock', fmt(s2), '| j=0 only', fmt(j2), '| fix', fmt(f2))
    check([c for c, _ in j2] == [67, 67], "alternative 'j=0' alone still drops 64 in a 2-channel session")
    check([c for c, _ in f2] == [67, 67, 64], 'proposed fix restores 64')

    print()
    print('=' * 78)
    print('Part 2: real corpus captures (post-190ebaef output layout)')
    print('=' * 78)
    rows = list(csv.DictReader(open(AUDIT_CSV, newline='')))
    n_ok = n_bad = n_skip = 0
    idx0_cases, self_cases = [], []
    for r in rows:
        if not r['tool_layout'].startswith('post-190ebaef'):
            continue
        data = read_capture(args.attachments_dir, r['provenance_paths'])
        if data is None:
            n_skip += 1
            print('  skip  %-12s (external attachment not provided via --attachments-dir)' % r['audit_id'])
            continue
        sha = hashlib.sha256(data).hexdigest()
        lines = data.decode('utf-8', 'replace').replace('\r', '').split('\n')
        ch, comp, blocks, mins, printed = parse_session(lines, int(r['channel_list_line']))
        if not ch or comp is None or not printed or len(blocks) != len(ch) or [b['tgt'] for b in blocks] != ch:
            n_skip += 1
            print('  skip  %-12s (no complete Phase-3 summary: kept=%s blocks=%d printed=%d)' % (r['audit_id'], ch, len(blocks), len(printed)))
            continue
        stock = summary_190ebaef(ch, comp, mins)
        fixed = summary_190ebaef(ch, comp, mins, fix='restart0')
        ok = stock == printed and sha == r['capture_sha256']
        n_ok += ok
        n_bad += (not ok)
        note = ''
        if stock != fixed:
            if comp != 0:
                idx0_cases.append(r['audit_id'])
                note = ' | INDEX-0 CHANNEL %d DROPPED (audit flag %s)' % (ch[0], r['index0_omitted_from_summary'])
            else:
                self_cases.append(r['audit_id'])
                note = ' | reference self-block %d:%dus dropped' % (ch[0], mins[0])
        print('  %-12s #%-4s sha %s kept [%s] stock=%s  fixed=%s%s' % (
            r['audit_id'], r['issue'], 'ok' if sha == r['capture_sha256'] else 'MISMATCH',
            ' '.join('%d%s' % (c, '*' if k == comp else '') for k, c in enumerate(ch)),
            '-'.join(str(c) for c, _ in stock), '-'.join(str(c) for c, _ in fixed), note))
        if not ok:
            print('      printed in log:', printed, ' replayed:', stock)
    print()
    check(n_bad == 0 and n_ok > 0, 'stock-loop replay equals the printed log summary in all %d replayable post-190ebaef sessions (%d skipped)' % (n_ok, n_skip))
    if args.attachments_dir:
        check(len(idx0_cases) == 8, 'index-0 target channel dropped in exactly 8 sessions: %s' % ', '.join(idx0_cases))
        flagged = sorted(r['audit_id'] for r in rows if r['index0_omitted_from_summary'] == 'True')
        check(sorted(idx0_cases) == flagged, 'those 8 sessions are exactly the audit rows flagged index0_omitted_from_summary')
    else:
        print('  NOTE  run without --attachments-dir: checked repo-only subset (%d index-0 omissions seen; pass --attachments-dir for all 8)' % len(idx0_cases))
    print('  additional sessions where index 0 is the reference and its self-block entry is dropped: %d (%s)' % (len(self_cases), ', '.join(self_cases)))

    # Every replayable session: proposed fix yields all timed entries sorted by minimum.
    bad_fix = 0
    for r in rows:
        if not r['tool_layout'].startswith('post-190ebaef'):
            continue
        data = read_capture(args.attachments_dir, r['provenance_paths'])
        if data is None:
            continue
        lines = data.decode('utf-8', 'replace').replace('\r', '').split('\n')
        ch, comp, blocks, mins, printed = parse_session(lines, int(r['channel_list_line']))
        if not ch or comp is None or not printed or len(blocks) != len(ch):
            continue
        fixed = summary_190ebaef(ch, comp, mins, fix='restart0')
        ideal = [(ch[comp], 0)] + sorted([(ch[k], m) for k, m in enumerate(mins) if m is not None], key=lambda x: x[1])
        bad_fix += fixed != ideal
    check(bad_fix == 0, 'proposed fix prints every timed entry in ascending-minimum order in all replayable sessions')

    print()
    print('RESULT:', 'ALL CHECKS PASSED' if not failures else '%d CHECK(S) FAILED' % len(failures))
    return 0 if not failures else 1


if __name__ == '__main__':
    sys.exit(main())

