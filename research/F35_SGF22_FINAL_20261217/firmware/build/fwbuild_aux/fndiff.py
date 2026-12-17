#!/usr/bin/env python3
"""Function-level comparison of two ELFs: normalized disassembly (addresses and literal pools masked).
Prints functions added, removed, or whose instructions differ."""
import re, subprocess, sys
def funcs(elf):
    d = {}
    for l in subprocess.run(['arm-none-eabi-nm', '-S', '-C', elf], capture_output=True, text=True).stdout.splitlines():
        p = l.split(None, 3)
        if len(p) == 4 and p[2] in 'tTwW':
            d[p[3]] = (int(p[0], 16) & ~1, int(p[1], 16))
    return d
def body(elf, a, n):
    o = subprocess.run(['arm-none-eabi-objdump', '-d', '--no-show-raw-insn', f'--start-address={a:#x}', f'--stop-address={a+n:#x}', elf],
                       capture_output=True, text=True).stdout
    r = []
    for l in o.splitlines():
        m = re.match(r'\s+[0-9a-f]+:\t(.*)', l)
        if m:
            i = re.sub(r'<[^>]*>', '', m.group(1)); i = re.sub(r'\b(0x)?[0-9a-f]{7,8}\b', 'A', i); i = re.sub(r'\s*[;@].*', '', i)
            i = re.sub(r'\.word\s+\S+', '.word L', i); i = re.sub(r'\[pc, #\d+\]', '[pc, #P]', i)
            r.append(i.strip())
    return r
a, b = sys.argv[1], sys.argv[2]
A, B = funcs(a), funcs(b)
out = []
for k in sorted(set(A) | set(B)):
    if k not in A: out.append(f'+ {k} ({B[k][1]} B)')
    elif k not in B: out.append(f'- {k} ({A[k][1]} B)')
    elif body(a, *A[k]) != body(b, *B[k]): out.append(f'~ {k} ({A[k][1]} -> {B[k][1]} B)')
print('\n'.join(out) if out else '(no function differs)')
