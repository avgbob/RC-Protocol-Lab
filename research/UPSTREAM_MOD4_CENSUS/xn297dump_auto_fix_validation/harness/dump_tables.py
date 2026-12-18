#!/usr/bin/env python3
"""Record the time_rf tables that reproduce_190ebaef_summary_omission.py replays, so the same
tables can be run through the compiled C summary loop (hist.c).
Usage: dump_tables.py OUTDIR   ->  OUTDIR/hist_tables.json, OUTDIR/hist_tables.txt"""
import sys, os, runpy, json, io, contextlib

here = os.path.dirname(os.path.abspath(__file__))
script = os.path.join(here, '..', '..', 'xn297dump_auto_audit', 'reproduce_190ebaef_summary_omission.py')
outdir = sys.argv[1]
sys.argv = [script]
g = runpy.run_path(script, run_name='lib')
orig = g['summary_190ebaef']
rec = []

def wrapped(channels, compare_channel, time_rf, fix=None):
    out = orig(channels, compare_channel, time_rf, fix)
    if fix is None:
        rec.append({'ch': channels, 'cmp': compare_channel,
                    'tr': [0xFFFFFFFF if v is None else v for v in time_rf], 'py_stock': out})
    elif fix == 'restart0':
        rec[-1]['py_fixed'] = out
    return out

g['main'].__globals__['summary_190ebaef'] = wrapped
with contextlib.redirect_stdout(io.StringIO()):
    try:
        g['main']()
    except SystemExit:
        pass
json.dump(rec, open(os.path.join(outdir, 'hist_tables.json'), 'w'))
with open(os.path.join(outdir, 'hist_tables.txt'), 'w') as f:
    for r in rec:
        f.write(' '.join(map(str, [len(r['ch'])] + r['tr'])) + '\n')
