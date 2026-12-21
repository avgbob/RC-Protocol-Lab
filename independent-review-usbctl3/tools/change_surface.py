#!/usr/bin/env python3
"""Function-level diff of two ELFs from their disassembly, with addresses replaced by symbols, so moved code compares equal.
    python3 change_surface.py <objdump> old.elf new.elf"""
import re, subprocess, sys
def load(e):
    t = subprocess.run([sys.argv[1], '-dC', '--no-show-raw-insn', e], capture_output=True, text=True, check=True).stdout; d = {}
    for b in t.split('\n\n'):
        m = re.match(r'\s*[0-9a-f]+ <(.*)>:\n', b)
        if not m: continue
        L = []
        for l in b[m.end():].splitlines():
            p = l.split('\t', 1)
            if len(p) < 2: continue
            x = p[1]; x = re.sub(r'[0-9a-f]{7,8} <([^>+]*(?:\([^)]*\))?[^>+]*)(\+0x[0-9a-f]+)?>', lambda k: '<'+k[1]+('+' if k[2] else '')+'>', x)
            x = re.sub(r'\[pc, #\d+\].*', '[pc]', x); x = re.sub(r';.*', '', x); x = re.sub(r'^\.(word|short)\s+0x.*', '.lit', x); L.append(re.sub(r'\s+', ' ', x).strip())
        d.setdefault(m[1], []).append([x for x in L if x != '.lit'])
    return d
a, b = load(sys.argv[2]), load(sys.argv[3])
print('removed:', sorted(set(a)-set(b))); print('added:', sorted(set(b)-set(a))); print('changed:', sorted(k for k in set(a) & set(b) if a[k] != b[k])); print('unchanged:', sum(a[k] == b[k] for k in set(a) & set(b)))
