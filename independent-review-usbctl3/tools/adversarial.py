#!/usr/bin/env python3
"""Reviewer's adversarial suite for USBCTL3 c4 r2.  NM=... python3 adversarial.py [--elf-dir /tmp/el] [--quick]
HELD = the stated guarantee held; BROKEN = counterexample. Exit 0 = ran to completion. Seeds fixed."""
import argparse, json, random, sys, traceback
from collections import Counter
from pathlib import Path
from rv_emu import *
ap = argparse.ArgumentParser(); ap.add_argument('--elf-dir', default='/tmp/el'); ap.add_argument('--quick', action='store_true'); ap.add_argument('--only'); ap.add_argument('--out', default=str(Path(__file__).resolve().parents[1]/'results/adversarial.json')); A = ap.parse_args()
OUT = []; COST = {}
def fw(im='c4', **k): f = FW(f'{A.elf_dir}/{im}.elf', **k); f.im = im; ALL.append(f); return f
ALL = []
def rec(cid, im, guarantee, held, **kw):
    OUT.append(dict(case=cid, image=im, guarantee=guarantee, result='HELD' if held else 'BROKEN', observed=kw)); print(('HELD  ' if held else 'BROKEN'), im, cid, json.dumps(kw, default=str)[:330], flush=True)
def snap(f): return dict(restarts=f.restarts, tx=f.r('RX_num'), rf=f.rf, max_instr=f.maxn)
def safe(f):
    """after everything settles: disarmed control runs the radio's preset"""
    st = f.status(); return st, bool(st and (st['arm'] == '1' or st['act'] == st['tx']) and f.rf)

def t_transfer():
    # several commands in one transfer; fragmentation at every byte position
    for im in ('c4', 'c3xr5'):
        f = fw(im); q = f.arm(); r = f.restarts; i = len(f.lines); f.write(frame(f'{q} APPLY {f.h}')+frame(f'{q+1} STOP')); f.idle(12); st, ok = safe(f)
        rec('T1_apply_stop_one_transfer', im, 'STOP in the same transfer cancels APPLY with 0 restarts', f.restarts == r and ok, restarts=f.restarts-r, codes=f.codes(i)[:4])
    bad = []
    f0 = fw(); q = f0.arm(); full = frame(f'{q} APPLY {f0.h}')+frame(f'{q+1} STOP'); n1 = len(frame(f'{q} APPLY {f0.h}')); hist = Counter()
    for cut in range(1, len(full)):
        f = fw(); q = f.arm(); r = f.restarts; f.write(full[:cut]); f.idle(3); mid = f.restarts-r; f.write(full[cut:]); f.idle(10); st, ok = safe(f); d = f.restarts-r
        exp = 0 if cut < n1-1 or n1 < cut < len(full)-1 else None       # STOP partly present, or APPLY not complete
        hist[(('apply_incomplete' if cut < n1-1 else 'apply_only' if cut <= n1 else 'stop_partial'), d)] += 1
        if not ok or (exp == 0 and d) or d not in (0, 2): bad.append((cut, d, st))
    rec('T2_fragment_at_every_byte', 'c4', 'APPLY+STOP split at any byte: 0 restarts if any STOP byte was already in the ring, else exactly 2; always ends on the radio preset', not bad, histogram={str(k): v for k, v in hist.items()}, bad=bad[:4])
    # APPLY and STOP in one host write that spans two USB packets
    for pad in (0, 1, 2):
        f = fw(); q = f.arm(); r = f.restarts; pre = frame(f'{q} VERBS')*pad; msg = pre+frame(f'{q+1} APPLY {f.h}'); fill = 64-len(msg) % 64; body = msg+b'\r\n'*(fill//2)+(b'\n' if fill % 2 else b'')+frame(f'{q+2} STOP')
        f.write(body); f.ms(f.t+4); f.out_packet(); f.service(); f.service(); mid = f.r('protocol_flags') & 2; f.idle(10); st, ok = safe(f)
        rec(f'T3_one_write_two_packets_{pad}', 'c4', 'final state is the radio preset; restarts are 0 or 2 (second packet not yet in the ring is outside the snapshot)', ok and f.restarts-r in (0, 2), restarts=f.restarts-r, released_before_second_packet=bool(mid))
    # CRLF: the \n after APPLY's \r is the snapshot's last byte
    for end in ('\n', '\r\n'):
        f = fw(); q = f.arm(); r = f.restarts; f.write(frame(f'{q} APPLY {f.h}', end)); f.usb(); f.service()          # executes APPLY
        f.write(b'77 STA'); f.usb(); passes = 0                                                                         # newer input: an unfinished line
        while f.restarts == r and passes < 400: f.idle(1); passes += 1
        rec('T4_newer_partial_line_'+('CRLF' if end == '\r\n' else 'LF'), 'c4', 'input that arrives after APPLY executed never postpones release (CONTROL_PROTOCOL 3.2.2 item 6)', f.restarts > r and passes < 5, passes_waited=passes, restarted=f.restarts > r, last=f.codes()[-1:])

def t_irq():
    # an interrupt at every k-th instruction of the service calls around APPLY
    for ev in ('stop_packet', 'bus_reset', 'dtr_cycle'):
        for phase in ('apply_call', 'next_call'):
            f = fw(); q = f.arm(); f.write(frame(f'{q} APPLY {f.h}')); f.usb()
            if phase == 'next_call': f.service()
            N = f.service(); step = max(1, N//(60 if A.quick else 400)); hist = Counter(); bad = []; fired = 0
            for k in range(1, N, step):
                g = fw(); q = g.arm(); r = g.restarts; g.write(frame(f'{q} APPLY {g.h}')); g.usb()
                if phase == 'next_call': g.service()
                def act():
                    if ev == 'stop_packet': g.write(frame(f'{q+1} STOP')); g.out_packet()
                    elif ev == 'bus_reset': g.isr('usbReset')
                    else: g.line_state(0); g.line_state(1)
                g.service(inject=(k, act)); fired += g.fired
                if ev == 'bus_reset': g.configure(); g.line_state(1)
                i = len(g.lines); g.idle(8)
                if ev != 'stop_packet': g.cmd('1 HELLO', k=6)
                st, ok = safe(g); d = g.restarts-r; hist[d] += 1
                if not ok or d not in (0, 2) or st['arm'] == '1': bad.append((k, d, st))
            rec(f'I1_{ev}_in_{phase}', 'c4', 'an interrupt at any instruction leaves control revoked, RF on, the radio preset active, 0 or exactly 2 restarts', not bad and fired > 0, positions=fired, restarts=dict(hist), bad=bad[:3])

def t_stale_tx():
    # replies already handed to libmaple's TX ring, host closes without reading them, another opens
    for im in ('c2', 'c3xr5', 'c4'):
        f = fw(im); q = f.arm(); f.host_reads = False
        for j in range(3): f.write(frame(f'{q+j} PING')); f.idle(3)
        f.line_state(0); f.idle(3); f.line_state(1); i = len(f.lines); f.host_reads = True; f.idle(2); L = [l for l in f.lines[i:] if FW.code(l) != 'REVOKED_USB']; old = [l for l in L if FW.code(l) == 'PING']
        c = f.cmd('1 HELLO', k=6)
        rec('S1_replies_in_usb_ring_cross_reopen', im, 'a reply is never delivered to a later connection (3.2.4)', not old, delivered_to_new_connection=old[:3], n=len(old), then=c[-2:])
    f = fw(); q = f.arm(); f.host_reads = False; f.write(frame(f'{q} PING')); f.idle(3); f.bus_reset(); f.configure(); f.line_state(1); i = len(f.lines); f.host_reads = True; f.idle(3)
    old = [l for l in f.lines[i:] if FW.code(l) == 'PING']; rec('S2_same_after_bus_reset', 'c4', 'a bus reset empties the ring: nothing old is delivered', not old, delivered=old)
    # race: reset while usb_cdcacm_tx is copying
    f = fw(); q = f.arm(); f.write(frame(f'{q} VERBS')); f.usb(); N = f.service(); hit = []; n = 0
    for k in range(1, N, max(1, N//(60 if A.quick else 700))):
        g = fw(); q = g.arm(); g.write(frame(f'{q} VERBS')); g.usb(); g.service(inject=(k, lambda: g.isr('usbReset'))); n += 1; g.configure(); g.line_state(1); g.host.clear(); i = len(g.lines); g.idle(3)
        raw = bytes(g.host).decode('latin-1'); o = [l for l in g.lines[i:] if 'REVOKED_USB' not in l]
        if o or (raw.strip('\0\n') and 'P,' not in raw): hit.append((k, o[:1], raw[:40]))
    rec('S3_bus_reset_during_reply_copy', 'c4', 'no byte of an old reply reaches the next connection when the reset interrupts the send', not hit, positions=n, leaking_positions=len(hit), example=hit[:1])

def t_transactions():
    # second APPLY while a computer preset is running; STOP at each stage
    for where in ('staged', 'released', 'committed'):
        f = fw(); q = f.arm(); f.cmd(f'{q} APPLY {f.h}', k=6); assert f.status()['act'] == 'RX04'
        c = f.cmd(f'{q+1} SET preset RX01', f'{q+2} VALIDATE', k=8); h = c[-1].split('_')[-1]; r = f.restarts; f.write(frame(f'{q+3} APPLY {h}')+(frame(f'{q+4} STOP') if where == 'staged' else b'')); f.usb(); f.service()
        if where != 'staged':
            if where == 'committed': f.idle(3)
            f.write(frame(f'{q+4} STOP')); f.usb(); f.service() if where == 'released' else None
        f.idle(8); st, ok = safe(f); exp = 2 if where == 'committed' else 1
        rec(f'X1_second_apply_stop_{where}', 'c4', 'never runs the second preset before commit; reverts to the radio with the minimum restarts', ok and f.restarts-r == exp, restarts=f.restarts-r, expected=exp, contract_table_says=0 if exp == 1 else 2, final=st)
    # radio events at every point of a transaction
    ev = dict(rx=('model', dict(RX_num=3)), other_protocol=('model', dict(protocol=14, sub_protocol=0)), bind=('bind', None), autobind=('model', dict(autobind=True)), same_rx_model=('model', dict(RX_num=0)), option=('option', 0))
    for n, e in ev.items():
        for w in ('armed', 'staged', 'released', 'applied'):
            f = fw(); q = f.arm(); r = f.restarts; c0 = f.ctl_restarts
            if w != 'armed': f.write(frame(f'{q} APPLY {f.h}')); f.usb(); f.service() if w == 'staged' else f.idle(1) if w == 'released' else f.idle(6)
            if w == 'staged': pass
            f.events.append(e); f.idle(8)
            if n == 'bind': f.events.append(('bind_end', None)); f.idle(4)
            wait = bool(f.r('protocol_flags2') & F2_WAIT)
            if wait: st = None; ok = not f.rf          # radio-owned wait-for-bind: loop() services nothing
            else: st, ok = safe(f)
            armed = st and st['arm'] == '1'
            held = ok and (not armed if n != 'same_rx_model' else True)
            rec(f'X2_radio_{n}_while_{w}', 'c4', 'the radio wins: control revoked, and STATUS act names what is running', held, restarts=f.restarts-r, status=st, radio_wait_for_bind=wait)
    f = fw(); q = f.arm(); f.cmd(f'{q} APPLY {f.h}', k=6); f.events.append(('model', dict(RX_num=0))); f.idle(6); st = f.status()
    rec('X3_model_reselected_same_receiver', 'c4', 'selecting a (different) model with the same receiver number returns control to the radio', st['arm'] == '0' and st['act'] == 'RX00', status=st)

def t_radio_loss():
    # INPUT_SIGNAL_off: loop() spins in Update_All and never calls p51_service
    for w, ms in (('released', 500), ('released', 5000), ('applied', 500), ('applied', 5000), ('applied', 70000)):
        f = fw(); q = f.arm(); r = f.restarts; f.write(frame(f'{q} APPLY {f.h}')); f.usb(); f.service(); f.service()
        if w == 'applied': f.idle(6)
        f.write(frame(f'{q+1} STOP'))
        for _ in range(20): f.ms(f.t+ms//20); f.update_all(); f.usb()
        during = f.ctl_restarts; act = f.u.mem_read(f.S()+0, 1); i = len(f.lines); f.idle(1); first = f.restarts-r; f.idle(6); st, ok = safe(f)
        rec(f'L1_radio_signal_lost_{w}_{ms}ms', 'c4', 'control is revoked no later than the first service after the radio returns', ok and st['arm'] == '0', restarts=f.restarts-r, computer_preset_loaded_during_loss=w == 'released', codes=f.codes(i)[:3], status=st)

def t_pressure():
    # host stops reading; saturate; resume
    f = fw(); q = f.arm(); f.host_reads = False; r = f.restarts; i = len(f.lines)
    for j in range(60): f.write(frame(f'{q+j} STATUS')); f.idle(1)
    full = f.r('p51ctl::S', 4) ; f.host_reads = True; f.idle(150); L = [int(l.split(',')[1]) for l in f.lines[i:] if FW.code(l).startswith('STATUS')]
    rec('P1_saturate_then_resume', 'c4', 'every command read gets exactly one reply, in order, none lost or duplicated', L == list(range(q, q+60)), replies=len(L), expected=60, in_order=L == sorted(set(L)))
    f = fw(); q = f.arm(); f.host_reads = False; r = f.restarts
    for j in range(12): f.write(frame(f'{q+j} STATUS'))
    f.write(frame(f'{q+12} APPLY {f.h}')+frame(f'{q+13} STATUS')); f.idle(700); mid = f.restarts-r; f.host_reads = True; f.idle(150); st, ok = safe(f)
    rec('P2_watchdog_during_backpressure', 'c4', 'link watchdog revokes while the host reads nothing; the late APPLY has no effect', ok and f.restarts == r and st['arm'] == '0', restarts=f.restarts-r, status=st, tail=f.codes()[-5:])
    f = fw(); f.cmd('1 HELLO'); i = len(f.lines); g = random.Random(5); junk = bytes(g.randrange(256) for _ in range(4000)); f.write(junk+b'\r\n'); f.idle(400); f.write(b'\r\n'); f.idle(3); c = f.cmd('9 PING', k=8)
    rec('P3_binary_garbage', 'c4', 'garbage never executes, never crashes; the next line works', c[-1:] == ['PING'] and all(x in ('NO_CHECKSUM', 'BAD_CHECKSUM', 'SYNTAX', 'LINE_TOO_LONG', 'PING') for x in f.codes(i)), codes=dict(Counter(f.codes(i))))
    f = fw(); q = f.arm(); f.cmd(f'{q} APPLY {f.h}', k=6); r = f.restarts
    for _ in range(25): f.bus_reset(); f.ms(f.t+1); f.service(); f.configure(); f.line_state(1); f.idle(1)
    i = len(f.lines); c = f.cmd('1 HELLO', '2 PING', k=8); st, ok = safe(f); rec('P4_25_bus_resets', 'c4', 'repeated resets: one revert, then the next host is served', ok and f.restarts-r == 1 and 'PING' in c, restarts=f.restarts-r, codes=c)
    # stale commands after reconnect: complete APPLY left in the ring
    for how in ('dtr', 'reset'):
        f = fw(); q = f.arm(); r = f.restarts; f.write(frame(f'{q} APPLY {f.h}')+frame(f'{q+1} SET preset RX01')); f.usb()
        if how == 'dtr': f.line_state(0); f.line_state(1)
        else: f.bus_reset(); f.configure(); f.line_state(1)
        i = len(f.lines); f.write(frame('1 HELLO')+frame('2 ARM z 60 PMRF')); f.idle(10); c = f.codes(i); st, ok = safe(f)
        rec(f'P5_stale_after_{how}', 'c4', 'nothing from the old connection executes; the new host arms cleanly', f.restarts == r and not any(x.startswith(('APPLIED', 'REQUESTED')) for x in c) and 'ARMED_60' in c, codes=c)
    # real endpoint threshold
    f2 = fw(); f2.write(b'x'*256); 
    for _ in range(8): f2.out_packet()
    start = None
    n0 = (struct.unpack('<I', f2.u.mem_read(f2.a('rx_head'), 4))[0]-struct.unpack('<I', f2.u.mem_read(f2.a('rx_tail'), 4))[0]) & 255
    while f2.stat(3, True) != 3 and start is None:
        f2.u.reg_write(UC_ARM_REG_R0, 0); f2.isr('usb_cdcacm_rx', 0x20004000, 1); left = (struct.unpack('<I', f2.u.mem_read(f2.a('rx_head'), 4))[0]-struct.unpack('<I', f2.u.mem_read(f2.a('rx_tail'), 4))[0]) & 255
        if f2.stat(3, True) == 3: start = left
    rec('P6_endpoint_reenable_threshold', 'c4', 'the OUT endpoint is re-enabled at 192 unread bytes, as 3.2.1 states', start == 192, full_at=n0, reenabled_at=start)

def t_time():
    f = fw(); f.ms(0xFFFFFFFF-3000); f.cmd('1 HELLO'); f.cmd('2 ARM n 5 PMRF'); t0 = f.t; lease = f.status(3)['lease']; end = None
    for j in range(24):
        f.ms(f.t+300); f.cmd(f'{j+4} PING', k=1)
        if end is None and 'REVOKED_LEASE' in f.codes(): end = f.t-t0
    rec('C1a_lease_ends_on_time_across_wrap', 'c4', 'the lease ends 5 s after ARM although the 32-bit millisecond clock wraps', end is not None and 4900 <= end <= 5500, ended_after_ms=end)
    rec('C1b_status_lease_across_wrap', 'c4', 'STATUS shows the remaining lease', int(lease) > 0, shown=lease)
    f = fw(); q = f.arm(lease=1); r = f.restarts; f.write(frame(f'{q} APPLY {f.h}')); f.ms(f.t+1001); f.usb(); f.service(); f.idle(6); st, ok = safe(f); rec('C2_lease_expires_before_apply_read', 'c4', 'an expired lease refuses APPLY', ok and f.restarts == r and st['arm'] == '0', codes=f.codes()[-4:])

def t_fuzz():
    N = 60 if A.quick else 900; viol = Counter(); ex = None; steps = 0; seen = Counter()
    for seed in range(N):
        g = random.Random(f'usbctl3-{seed}'); f = fw(autobind=False); q = 1; h = None; hist = []; radio_flag = False; bind = False
        try:
            for _ in range(g.randint(15, 45)):
                steps += 1; e = g.random()
                if e < .55:
                    out = b''
                    for _ in range(g.choice([1, 1, 2, 3, 5])):
                        v = g.choice(['HELLO', 'ARM n 60 PMRF', 'ARM n 1 PMRF', 'SET preset RX04', 'SET preset RX01', 'VALIDATE', 'APPLY 8ac7be0a', 'APPLY 09b284ef', 'APPLY 8ac7be0a', 'STOP', 'DISARM', 'STATUS', 'PING', 'RENEW n 60', 'BOGUS', 'SET preset RX00', 'APPLY fb75353a']); q = q % 60000+(g.random() > .06); out += frame(f'{q} {v}', g.choice(['\n', '\r\n'])); hist.append(v); seen[v.split()[0]] += 1
                    cut = g.randrange(len(out)) if g.random() < .3 else 0
                    if cut: f.write(out[:cut]); f.usb(); f.service(); out = out[cut:]
                    f.write(out)
                elif e < .62: x = g.choice([0, 0, 1, 3]); f.events.append(('model', dict(RX_num=x, protocol=g.choice([97, 97, 97, 14]), sub_protocol=5))); hist.append(f'<model {x}>')
                elif e < .67: f.events.append(('bind', None)); bind = True; hist.append('<bind>')
                elif e < .72 and bind: f.events.append(('bind_end', None)); bind = False; hist.append('<bind_end>')
                elif e < .76: f.events.append(('option', g.choice([0, 2, 2, 1]))); hist.append('<option>')
                elif e < .81: f.line_state(0); f.idle(g.choice([0, 1])); f.line_state(1); hist.append('<reopen>')
                elif e < .85: f.bus_reset(); f.configure(); f.line_state(1); hist.append('<reset>')
                elif e < .90: f.host_reads = not f.host_reads; hist.append('<reads>')
                elif e < .95: f.ms(f.t+g.choice([100, 900, 2100])); hist.append('<time>')
                if g.random() < .5:
                    j = g.randrange(1, 9000)
                    f.ms(f.t+3); f.update_all(); f.usb()
                    if g.random() < .5: f.write(frame(f'{q % 60000+1} STOP')); q = q % 60000+1; hist.append('<irq STOP>'); f.service(inject=(j, lambda: f.out_packet()))
                    else: f.service()
                    f.service()
                f.idle(g.choice([0, 1, 1, 2]))
                if f.r('protocol_flags') & F_CHANGE and (f.r('protocol_flags') & F_BINDDONE) == 0 and not f.events: viol['flag_raised_during_bind'] += 1; ex = ex or (seed, 'flag_during_bind', hist[-8:])
                if not f.rf: viol['rf_stopped'] += 1; ex = ex or (seed, 'rf', hist[-8:])
            f.events += [('bind_end', None), ('model', dict(RX_num=2, protocol=97, sub_protocol=5)), ('option', 2)]; f.host_reads = True; f.idle(40); f.line_state(1)
            c = f.cmd('60001 HELLO', k=8); st, ok = safe(f)
            if not ok or st['act'] != 'RX02' or st['arm'] != '0' or 'SESSION' not in c: viol['not_recovered'] += 1; ex = ex or (seed, st, c[-3:], hist[-10:])
            for a, b, t in [z for z in f.log if 0]: pass
        except Exception as z: viol['exception '+type(z).__name__] += 1; ex = ex or (seed, repr(z)[:200], hist[-8:])
    rec('F1_random_interleavings', 'c4', 'random commands, radio, USB and interrupt events: RF never stopped by control, no restart raised during a bind, always recovers to radio control', not viol, sequences=N, steps=steps, verbs=dict(seen), violations=dict(viol), example=ex)

T = dict(transfer=t_transfer, irq=t_irq, stale=t_stale_tx, transactions=t_transactions, loss=t_radio_loss, pressure=t_pressure, time=t_time, fuzz=t_fuzz)
for n, t in T.items():
    if A.only and n not in A.only.split(','): continue
    ALL.clear(); print('==', n)
    try: t()
    except Exception: rec('HARNESS_ERROR_'+n, 'c4', 'suite completes', False, error=traceback.format_exc()[-700:])
    m = max((f.maxn for f in ALL if f.im == 'c4'), default=0); COST[n] = dict(max_instr_per_service_call=m, max_main_stack_bytes=max((SP0-f.minsp for f in ALL if f.im == 'c4'), default=0)); print('  cost', COST[n])
print(Counter(o['result'] for o in OUT)); Path(A.out).write_text(json.dumps(dict(totals=Counter(o['result'] for o in OUT), cost=COST, cases=OUT), indent=1, default=str))
