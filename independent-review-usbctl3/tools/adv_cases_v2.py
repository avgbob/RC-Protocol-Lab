#!/usr/bin/env python3
"""adv_cases v2: versioned replacements for reviewer cases A2 and A6 ONLY (originals preserved unchanged at c3da4a9).

  A2: the original also required "PONG" in the replies. No P51 control image has ever had a PONG reply; PING answers
      PING. v2 requires PING. Everything else is as before.
  A6: the originals injected at 0x080035AC / 0x0800351C, the `bl p51ctl_take()` of the read loop and of the stale
      discard in c3x r1. v2 finds those two call sites in the disassembly of whichever image is given; on c3x r1 it
      asserts that they are the original addresses. `fired == 1` is still required.
  Controls: each case is re-run with a fault and must then FAIL: A6a with the DTR fall made invisible; A6b with the
      image's latch hook disabled AND the injected fall invisible ('no_guards'). With only the latch disabled the case still
      passes, because the absent-host purge is a second guard for the same outcome. A2 has its negative control in c3x r1/r5.

    IV_TOOLS=<deps> python3 adv_cases_v2.py --tools <usbctl-review/tools> --objdump <objdump> NAME=ELF ..."""
import argparse, json, re, subprocess, sys
ap = argparse.ArgumentParser(); ap.add_argument('--tools', required=True); ap.add_argument('--objdump', required=True); ap.add_argument('--json'); ap.add_argument('images', nargs='+'); A = ap.parse_args()
sys.path.insert(0, A.tools)
from adv_emu import AdvFw, frame, install_primask_tracker
from iv_spec_model import cfg
OUT = []
def sites(elf):
    t = subprocess.run([A.objdump, '-dC', elf], capture_output=True, text=True, check=True).stdout; b = t[t.index('<p51_service()>:'):]; b = b[:b.index('\n\n')].splitlines(); d = {}
    for i, l in enumerate(b):
        if re.search(r'\bblx?\s.*<p51ctl_take\(\)>', l):
            p = b[max(0, i-9):i]; k = 'read' if any('operator bool' in x for x in p) else 'stale' if any('stale_left' in x or 'cpsid' in x for x in p) else 'absent'; d[k] = int(l.split(':')[0], 16)
    return d
class Img:
    def __init__(s, name, elf): s.n, s.e, s.s = name, elf, sites(elf)
    def fw(s):
        f = install_primask_tracker(AdvFw(s.e)); f.restarts = 0
        return f
def idle(f, n=2):
    if f.restart_pending(): f.protocol_init(); f.restarts += 1
    f.service(n)
codes = lambda f: [r['code'] for r in f.replies()]
def setup(f, p=4):
    for q, b in enumerate(('HELLO', 'ARM n 60 PMRF', f'SET preset RX{p:02d}', 'VALIDATE'), 1): f.send(frame(f'{q} {b}')); idle(f, 3)
    f.replies(); return 4
def rec(c, im, ok, fault, **o): OUT.append(dict(case=c, image=im, fault=fault, result='PASS' if ok else 'FAIL', observed=o)); print('PASS' if ok else 'FAIL', c, im, f'[fault: {fault}]' if fault else '', o)
def a2(I, fault=None):
    f = I.fw(); setup(f); f.send(frame('90 STATUS')*3); f.line_state(False); f.line_state(True); f.usb_reset()
    for _ in range(3): idle(f)
    f.replies(); f.send(frame('1 HELLO')+frame('2 PING'))
    for _ in range(4): idle(f)
    c = codes(f); rec('A2v2_bus_reset_after_latch', I.n, 'SESSION' in c and 'PING' in c, fault, replies=c)
def a6a(I, fault=None):
    for skip in (0, 5, 15):
        f = I.fw(); q = setup(f); f.send(frame(f'{q+1} APPLY {cfg(4)}')); f.irq_line_state_at(I.s['read'], fault == 'fall_invisible', skip); idle(f, 1); fired = f.irq_fired
        for _ in range(2): idle(f)
        f.line_state(True); f.send(frame('1 HELLO'))
        for _ in range(4): idle(f)
        c = codes(f); rec(f'A6av2_fall_in_read_loop_skip{skip}', I.n, fired == 1 and f.restarts == 0 and 'SESSION' in c, fault, fired=fired, site=hex(I.s['read']), restarts=f.restarts, replies=c)
def a6b(I, fault=None):
    for skip in (0, 10, 40):
        f = I.fw(); setup(f)
        if fault in ('no_new_latch', 'no_guards'): f.u.mem_write(f.hook_addr, b'\x70\x47'); f.u.ctl_remove_cache(f.hook_addr, f.hook_addr+4)            # hook returns at once (bx lr): the reopen is never latched
        f.send(frame('70 STATUS')*3); f.line_state(False); f.line_state(True); f.irq_line_state_at(I.s['stale'], fault == 'no_guards', skip); idle(f, 1); fired = f.irq_fired
        idle(f); f.line_state(True); f.send(frame('1 HELLO')+frame('2 PING'))
        for _ in range(5): idle(f)
        c = codes(f); rec(f'A6bv2_fall_in_stale_discard_skip{skip}', I.n, fired == 1 and not any(x.startswith('STATUS') for x in c) and 'SESSION' in c and 'PING' in c, fault, fired=fired, site=hex(I.s['stale']), replies=c)
for x in A.images:
    n, e = x.split('=', 1); I = Img(n, e)
    if n == 'c3xr1': assert (I.s['read'], I.s['stale']) == (0x080035AC, 0x0800351C), I.s
    a2(I); a6a(I); a6b(I); a6a(I, 'fall_invisible'); a6b(I, 'no_new_latch'); a6b(I, 'no_guards')
if A.json: json.dump(OUT, open(A.json, 'w'), indent=1)
print({k: sum(o['result'] == k and not o['fault'] for o in OUT) for k in ('PASS', 'FAIL')}, 'with faults:', {k: sum(o['result'] == k and bool(o['fault']) for o in OUT) for k in ('PASS', 'FAIL')})
