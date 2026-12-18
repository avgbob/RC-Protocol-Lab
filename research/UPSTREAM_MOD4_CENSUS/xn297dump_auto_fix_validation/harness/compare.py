#!/usr/bin/env python3
"""Post-processing for run_validation.sh.
  compare.py diff WORKDIR   differential check: base vs fix variants on identical randomized runs
  compare.py hist WORKDIR   historical tables: compiled C loops vs Python translation"""
import sys, os, json

mode, w = sys.argv[1], sys.argv[2]

if mode == 'diff':
    def load(v):
        return {int(l.split()[0]): l.split() for l in open(os.path.join(w, f'diff_{v}.txt'))}
    b, a, bb, ab = load('base'), load('fixA'), load('fixB'), load('fixAB')
    # columns: trial odd_count_timeout omitted reference_index output_hash even_nonzero_carry_over
    def report(other, name, cond, carry_note):
        sel = [t for t, r in b.items() if cond(r)]
        same = [t for t in sel if b[t][4] == other[t][4]]
        diff = [t for t in sel if b[t][4] != other[t][4]]
        print(f'base vs {name}: {len(same)}/{len(sel)} identical output')
        if carry_note:
            nz = [t for t in diff if b[t][5] == '1']
            clean = [t for t in sel if b[t][5] == '0']
            print(f'  differing runs explained by an even non-zero carry-over: {len(nz)}/{len(diff)}')
            print(f'  runs with no carry-over at all: {sum(b[t][4] == other[t][4] for t in clean)}/{len(clean)} identical')
    report(a, 'fixA ', lambda r: r[1] == '0', True)
    report(bb, 'fixB ', lambda r: r[2] == '0', False)
    report(ab, 'fixAB', lambda r: r[1] == '0' and r[2] == '0', True)

elif mode == 'hist':
    R = json.load(open(os.path.join(w, 'hist_tables.json')))
    B = [l.split('|')[0].split() for l in open(os.path.join(w, 'hist_base.out'))]
    F = [l.split('|')[0].split() for l in open(os.path.join(w, 'hist_fixAB.out'))]
    ok_b = ok_f = n_f = changed = 0
    lines = []
    for r, bo, fo in zip(R, B, F):
        ch = r['ch']
        pyb = [str(ch.index(c)) for c, _ in r['py_stock'][1:]]
        ok_b += pyb == bo
        if 'py_fixed' in r:
            n_f += 1
            ok_f += [str(ch.index(c)) for c, _ in r['py_fixed'][1:]] == fo
        if bo != fo:
            changed += 1
            lines.append('  reference %d: stock %s -> fixed %s' % (ch[r['cmp']], '-'.join(str(ch[int(x)]) for x in bo),
                                                                   '-'.join(str(ch[int(x)]) for x in fo)))
    print(f'tables replayed: {len(R)} (includes the script\'s synthetic examples)')
    print(f'compiled baseline loop == Python stock translation: {ok_b}/{len(R)}')
    print(f'compiled fixed loop == Python fixed translation: {ok_f}/{n_f} (tables the script also replays with the fix)')
    print(f'tables whose printed summary changes with the fix: {changed}')
    print('\n'.join(lines))
