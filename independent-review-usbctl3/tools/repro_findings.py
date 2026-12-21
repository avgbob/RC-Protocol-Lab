#!/usr/bin/env python3
"""Minimal reproductions of the acceptance findings. Exit 1 if a required contract statement does not hold.
    python3 repro_findings.py --elf c4.elf --repo <repo root> --nm <arm-none-eabi-nm>"""
import argparse, sys
from pathlib import Path
ap = argparse.ArgumentParser(); ap.add_argument('--elf', required=True); ap.add_argument('--repo', required=True); ap.add_argument('--nm', required=True); A = ap.parse_args()
sys.path[:0] = [str(Path(__file__).parent), A.repo+'/takeover/verification', A.repo+'/hopdiag-ng/host']
from rv_emu import FW, frame
bad = 0
def show(i, holds, **o):
    global bad; bad += holds is False; print({True: 'HOLDS   ', False: 'VIOLATED', None: 'NOTE    '}[holds], i, o)
def ck(l): b, _, c = l.rpartition('*'); x = 0; [x := x ^ ord(k) for k in b]; return c == f'{x:02X}'
fw = lambda: FW(A.elf)

# RA-01: a reply of an earlier connection is delivered to a later one (3.2.4, checklist C4)
f = fw(); f.cmd('1 HELLO', k=6); f.host_reads = False                    # host A stops reading ...
f.write(frame('2 STATUS')); f.idle(3)                                    # ... its STATUS is answered into the USB TX ring
f.line_state(0); f.idle(2); f.line_state(1)                              # A closes the port (seen by the loop), B opens it
f.host.clear(); i = len(f.lines); f.host_reads = True; f.idle(4)         # B has sent NOTHING
old = [l for l in f.lines[i:] if l.startswith('Z,2,')]
show('RA-01a reopen, real USB driver code', not old, new_host_sent=0, received=f.lines[i:], checksum_valid=[ck(l) for l in old])

# RA-01, author's own emulator, its 'ring' TX model (the C4 test uses 'cap', where nothing can be in a TX ring)
import usbctl3_emu as U
try:
    import inspect; import test_usbctl3_matrix as T
    r, _ = T.mk('c4'); r.handshake(); r.b.tx_model = 'ring'; r.b.rate = 0
    r.b.host_write(frame('50 STATUS')); r.run(2); r.b.line_state(False); r.run(1); r.b.line_state(True); r.b.host_in.clear(); n = len(r.lines); r.b.rate = 64; r.run(6)
    got = [l for l in r.lines[n:] if T.Radio.seq(l) == 50]
    show('RA-01b reopen, author emulator with tx_model=ring', not got, received=got)
except Exception as e: show('RA-01b could not run: '+repr(e), None)

# Consequence for the project's own host library (hopdiag-ng/host/p51ctl_link.py): host A dies right after its HELLO, host B opens
from p51ctl_link import Link
class T1:
    def __init__(s, f): s.f = f
    def now(s): return s.f.t/1000
    def idle(s): s.f.idle(1)
    def write(s, b): s.f.write(b)
    def read(s): b = bytes(s.f.raw); s.f.raw.clear(); return b
f = fw(); f.raw = bytearray(); take = f.take
def tap(): f.raw.extend(f.host); f.host.clear()
f.cmd('1 HELLO', k=6); f.take = tap; f.host_reads = False; f.write(frame('1 HELLO')+frame('2 CAPS')); f.idle(4); f.line_state(0); f.idle(2); f.line_state(1); f.raw.clear(); f.host.clear(); f.host_reads = True
L = Link(T1(f), expect_fw='p51r2c4'); o = L.open(); hello = [r for r in L.replies if r.seq == 1]
show('RA-01 host library open() after it', None, hello_replies_seen=[(r.code, 's='+str(r.session)) for r in hello], accepted_first=str(hello[0].session), session_in_force=o['session'])

# RA-01c: a bus reset that interrupts usb_cdcacm_tx leaves the interrupted reply in the ring
def probe(k):
    g = fw(); q = g.arm(); g.write(frame(f'{q} VERBS')); g.usb(); g.service(inject=(k, lambda: g.isr('usbReset'))); g.configure(); g.line_state(1); g.host.clear(); i = len(g.lines); g.idle(4); return [l for l in g.lines[i:] if 'REVOKED' not in l], bytes(g.host)
f = fw(); q = f.arm(); f.write(frame(f'{q} VERBS')); f.usb(); N = f.service(); hits = [(k,)+probe(k) for k in range(1, N, max(1, N//120))]; hits = [h for h in hits if h[1] or b'Z,' in h[2]]
show('RA-01c reset inside the TX copy', not hits, positions=len(range(1, N, max(1, N//120))), leaking=len(hits), example=hits[:1], checksum_valid=[ck(l) for h in hits for l in h[1]][:9])

# RA-02: with \r\n line ends, input that arrives after APPLY executed postpones release (3.2.2 items 2, 5, 6; checklist B5)
for end in ('\n', '\r\n'):
    f = fw(); q = f.arm(); r = f.restarts; f.write(frame(f'{q} APPLY {f.h}', end)); f.usb(); f.service()    # APPLY executed, snapshot taken
    f.write(b'77 STA'); n = 0                                                                                # later, incomplete input
    while f.restarts == r and n < 400: f.idle(1); n += 1
    show(f'RA-02 release bound, line end {end!r}', f.restarts > r and n <= 3, idle_passes_to_commit=n if f.restarts > r else None, ms_waited=n*4)
f = fw(); q = f.arm(); r = f.restarts; f.write(frame(f'{q} APPLY {f.h}')); f.usb(); f.service(); f.write(b'77 STA'); f.idle(700)
show('RA-02 end state if the line never ends', None, restarts=f.restarts-r, replies=f.codes()[-2:])
f = fw(); q = f.arm(); r = f.restarts; f.write(frame(f'{q} APPLY {f.h}')); f.usb(); f.service(); f.write(b'77 STA'); f.idle(450); a = f.restarts-r; f.write(b'TUS*00\r\n'); f.idle(3)
show('RA-02 late commit', None, restarts_after_1800ms=a, restarts_after_line_end=f.restarts-r, act=f.status()['act'])

# RA-03: a revert restart already raised is not withdrawn when a bind is then flagged without its own restart
f = fw(); q = f.arm(); f.cmd(f'{q} APPLY {f.h}', k=6); f.write(frame(f'{q+1} STOP')); f.usb(); f.service(); up = f.r('protocol_flags') & 2; f.fl(off=0x80); f.service()
show('RA-03 revert flag raised, then bind flagged without a restart (unreachable through Update_All)', None, flag_before=bool(up), flag_during_bind=bool(f.r('protocol_flags') & 2))
sys.exit(bool(bad))
