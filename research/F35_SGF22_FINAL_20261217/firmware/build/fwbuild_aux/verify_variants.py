#!/usr/bin/env python3
"""Assert, from each ELF's disassembly of SGF22_callback (the F35 code), that the intended change compiled.
Usage: verify_variants.py OUTDIR   (expects U0..U7 .elf files)"""
import re, subprocess, sys
D = sys.argv[1]
def sym(elf):
    s = {}
    for l in subprocess.run(['arm-none-eabi-nm', '-S', '-C', elf], capture_output=True, text=True).stdout.splitlines():
        p = l.split(None, 3)
        if len(p) == 4: s[p[3]] = (int(p[0], 16), int(p[1], 16))
        elif len(p) == 3: s[p[2]] = (int(p[0], 16), 0)
    return s
def cb(elf):
    s = sym(elf); a, n = s['SGF22_callback()']; a &= ~1
    o = subprocess.run(['arm-none-eabi-objdump', '-d', '-C', f'--start-address={a:#x}', f'--stop-address={a+n:#x}', elf], capture_output=True, text=True).stdout
    lines = [l for l in o.splitlines() if re.match(r'\s+[0-9a-f]+:', l)]
    # literal pool words that hold the address of telemetry_link
    tl = s.get('telemetry_link', (None,))[0]
    return s, lines, tl
def calls_with_r0(lines, fn):
    """(r0 immediate before each bl fn)"""
    out = []
    for i, l in enumerate(lines):
        if 'bl' in l and fn in l:
            imm = None
            for k in range(i - 1, max(0, i - 6), -1):
                m = re.search(r'movs?\s+r0, #(\d+)', lines[k])
                if m: imm = int(m.group(1)); break
            out.append(imm)
    return out
def consts(lines):
    return {int(x, 16) if x.startswith('0x') else int(x) for l in lines for x in re.findall(r'#(0x[0-9a-f]+|\d+)', l)}
def tl_refs(lines, tl):
    return sum(1 for l in lines if re.search(r'\.word\s+0x%08x' % tl, l)) if tl else None
res = {}
base_s, base_l, base_tl = cb(f'{D}/U0.elf')
B = dict(txrx=calls_with_r0(base_l, 'XN297_SetTxRxMode'), consts=consts(base_l), tl=tl_refs(base_l, base_tl),
         upd=sum('Update_All' in l for l in base_l), sync=sum('telemetry_set_input_sync' in l for l in base_l))
print('U0 baseline: SetTxRxMode r0 args', B['txrx'], '| telemetry_link literal refs', B['tl'], '| Update_All calls', B['upd'])
checks = []
for n in ['U1', 'U2', 'U3', 'U4', 'U5', 'U6', 'U7']:
    s, l, tl = cb(f'{D}/{n}.elf')
    txrx = calls_with_r0(l, 'XN297_SetTxRxMode'); c = consts(l); refs = tl_refs(l, tl)
    upd = sum('Update_All' in x for x in l); sync = sum('telemetry_set_input_sync' in x for x in l)
    if n == 'U1': ok = txrx.count(0) == B['txrx'].count(0) - 1 and txrx.count(1) == B['txrx'].count(1) + 1; why = f'one TXRX_OFF(0) call became TX_EN(1): {B["txrx"]} -> {txrx}'
    if n == 'U2': ok = 2000 in c and 2000 not in B['consts']; why = 'constant 2000 (TX budget) present, absent in U0'
    if n == 'U3': ok = (refs or 0) < (B['tl'] or 0); why = f'references to telemetry_link in F35 code {B["tl"]} -> {refs}'
    if n == 'U4': ok = 95 in c and 95 not in B['consts']; why = 'constant 95 (poll interval) present, absent in U0'
    if n == 'U5': ok = upd == B['upd'] + 1 and 300 in c; why = f'Update_All calls in F35 code {B["upd"]} -> {upd}; constant 300 present'
    if n == 'U6':
        m125 = lambda L: sum(bool(re.search(r'movs?\s+r\d+, #125\b', x)) for x in L); m128 = lambda L: sum(bool(re.search(r'movs?\s+r\d+, #128\b', x)) for x in L)
        ok = m125(l) == m125(base_l) - 1 and m128(l) == m128(base_l) + 1; why = f'flight first-poll immediate 125 -> 128: mov #125 {m125(base_l)}->{m125(l)}, mov #128 {m128(base_l)}->{m128(l)}'
    if n == 'U7': ok = sync >= B['sync'] + 1 and 7940 in c; why = f'telemetry_set_input_sync calls {B["sync"]} -> {sync}; constant 7940 present'
    print(f'{n}: {"PASS" if ok else "FAIL"}  {why}')
    checks.append(ok)
sys.exit(0 if all(checks) else 1)
