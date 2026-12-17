#!/usr/bin/env python3
"""HOPDIAG3.4.1 new-feature checks in the simulator (simulator only; not hardware verification).
  test341.py LIB OUT.json
Checks: row override (independent of identity and address, no rebind, tour-boundary switch, per-slot channels),
receiver on a different row than the derived one, USB acknowledgements and refusals, wake chunks and resume timing
(with and without wake against a radio power model), throttle interlock counters."""
import ctypes, json, re, sys
sys.path.insert(0, __import__('os').path.dirname(__import__('os').path.abspath(__file__)))
import regress341 as R

L = R.lib(sys.argv[1]); BUF = R.BUF
L.sim_logread.argtypes = [ctypes.c_char_p, ctypes.c_int]
OUT = {}; seqn = [200]


def drain():
    b = ctypes.create_string_buffer(4000000); n = L.sim_logread(b, 4000000); return b.raw[:n].decode(errors='replace').splitlines()


def cmd(c, wait_ms=200):
    seqn[0] += 1; R.host(L, seqn[0], c)
    L.sim_step(wait_ms, 0, 0, 0, 0, BUF, 4096)
    lines = drain(); acks = [x for x in lines if x.startswith('Z,') and f',{seqn[0]},' in x]
    return (acks[0].split(',', 3)[3] if acks else None), lines


def wait_idle(lines, limit_ms=60000):
    t = 0
    while L.sim_state() not in (0, 8, 7) and t < limit_ms:
        L.sim_step(500, 0, 0, 0, 0, BUF, 4096); lines += drain(); t += 500
    return lines


def recs(lines, t): return [x.rsplit('*', 1)[0].split(',') for x in lines if x.startswith(t + ',')]


def check(name, ok, detail): OUT[name] = dict(ok=bool(ok), detail=detail); print(('PASS ' if ok else 'FAIL ') + name, detail)


# --- row override with a receiver that uses H1's row (id1 included): 08 02 92 -> derived row 4, receiver row 1
L.sim_init(11, 15, 0.0, 0.92, 0.0, 0.97, 3, 0.0, 0.0, 0.0); L.sim_drift(0.0); L.sim_memlog(1); L.sim_rxrow(1)
L.sim_step(500, 0, 0, 0, 0, BUF, 4096); drain()
a, _ = cmd('IDENT3 08 02 92'); check('ident3_ack', a and a.startswith('OK,IDENT3 08 02 92 row 4'), a)
a, _ = cmd('ROW 7'); check('row_reject_range', a and a.startswith('ERR,SYNTAX'), a)
a, _ = cmd('ROW x'); check('row_reject_syntax', a and a.startswith('ERR,SYNTAX'), a)
a, _ = cmd('ROW 4'); check('row_ack_inactive', a and 'CUST inactive' in a, a)
a, lines = cmd('BIND 13', 3000)
lines += drain(); lines = wait_idle(lines)
B = recs(lines, 'B'); acks = [b for b in B if b[6] == 'ack']
check('bind_custom_bytes', acks and acks[-1][4:6] == ['08', '92'] and acks[-1][8] == '02', acks[-1] if acks else B)
blocks = []
for r in (4, 1, 4, 1, 'A'):
    a, ls = cmd(f'ROW {r}', 100); L.sim_step(8000, 0, 0, 0, 0, BUF, 4096); ls += drain()
    W = recs(ls, 'W'); F = recs(ls, 'F'); nb = len([b for b in recs(ls, 'B')])
    txs = sorted({int(c) for w in W[2:] for c in w[11].split('/') if c != '0'})
    reps = sum(w[14].count('e') + w[14].count('s') for w in W[2:])
    blocks.append(dict(row=r, ack=a, F=F[-1] if F else None, tx_channels=txs, replies=reps, bind_records=nb, tours=len(W)))
for b in blocks: print('   ', b)
ROWCH = {0: [12, 27, 42, 57], 1: [15, 30, 45, 61], 4: [24, 39, 55, 71]}
check('row_channels_per_slot', all(b['tx_channels'] == ROWCH[b['row'] if b['row'] != 'A' else 4] for b in blocks), [b['tx_channels'] for b in blocks])
check('row_F_record', all(b['F'] and b['F'][4:7] == ['08', '02', '92'] and b['F'][8] == '4' and b['F'][10] == str(b['row'] if b['row'] != 'A' else 4) for b in blocks), [b['F'] for b in blocks])
check('row_no_rebind', all(b['bind_records'] == 0 for b in blocks), [b['bind_records'] for b in blocks])
check('receiver_row1_replies_only_on_row1', all((b['replies'] > 0) == (b['row'] == 1) for b in blocks), [(b['row'], b['replies']) for b in blocks])
# address checksum in F matches the stock addresses (55 08 00 92 14, 55 08 00 B1 FD)
a, _ = cmd('IDENT3 08 00 92'); a, ls = cmd('BIND 13', 3000); ls = wait_idle(ls)
F = recs(ls, 'F'); check('crc_08_00_92', F and F[-1][7] == '14', F[-1] if F else None)
a, _ = cmd('IDENT3 08 00 B1'); a, ls = cmd('BIND 13', 3000); ls = wait_idle(ls)
F = recs(ls, 'F'); check('crc_08_00_B1', F and F[-1][7] == 'FD', F[-1] if F else None)
# override ignored for preset identities
a, _ = cmd('ROW 0'); a, ls = cmd('BIND 1', 3000); ls = wait_idle(ls); L.sim_step(3000, 0, 0, 0, 0, BUF, 4096); ls += drain()
W = recs(ls, 'W'); txs = sorted({int(c) for w in W[2:] for c in w[11].split('/') if c != '0'})
check('override_ignored_for_preset', txs == ROWCH[4], txs)
# refused during a measurement session
L.sim_direct(9, 1, 3, 2, 0, 1, 1); L.sim_step(2000, 0, 0, 0, 0, BUF, 4096); drain()
a, _ = cmd('ROW 1'); check('row_refused_busy', a and 'BUSY' in a, a)
a, _ = cmd('STOP', 500); a, _ = cmd('ROW A'); check('row_auto_ack', a and a.startswith('OK,ROW A'), a)
L.sim_memlog(0); L.sim_rxrow(-1)

# --- wake: positive and negative control against the radio power model
for wake in (1, 0):
    L.sim_radio(wake, 1500, 4000)
    r = R.run(L, f'wake{wake}', 9, 1, 3, 2, 0, 2, ['TMAP 8 8 8 8', 'SR 0 0 0 40'], '/tmp')
    OUT[f'frozen40_wake{wake}'] = r; print('   ', r)
L.sim_radio(1, 1500, 4000)
g1, g0 = OUT['frozen40_wake1']['gap'], OUT['frozen40_wake0']['gap']
check('wake_no_post_gap_txto', g1['txto_post_gap'] == 0 and g1['wake_chunks'] == g1['gaps'] > 0, g1)
check('no_wake_reproduces_3.4_defect', g0['txto_post_gap'] == g0['gaps'] > 0, g0)
check('resume_timing_exact', g1['resume_err_max_us'] == 0 and g1['lead_min_us'] == g1['lead_max_us'] == 5000, g1)
check('sequence_frozen', g1['seq_advanced'] == 0, g1)
lg = open('/tmp/wake1.log').read().splitlines()
Ls = [x.rsplit('*', 1)[0].split(',') for x in lg if x.startswith('L,')]
check('L_records', Ls and all(l[3] == '40000' and l[4] == '5000' and l[7] == '1' for l in Ls), Ls[:3])
check('throttle_interlock', L.sim_thr(0) == 0, dict(thr_outside_init=L.sim_thr(0), thr_inside_init=L.sim_thr(1)))
json.dump(OUT, open(sys.argv[2], 'w'), indent=1)
print(sum(v.get('ok', True) for v in OUT.values() if isinstance(v, dict) and 'ok' in v), 'of', sum(1 for v in OUT.values() if 'ok' in v), 'checks passed')
