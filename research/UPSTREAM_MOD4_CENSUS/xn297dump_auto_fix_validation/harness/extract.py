#!/usr/bin/env python3
"""Cut the verbatim Phase 3 code ('case 3:' up to 'case 4:'), the summary do/while
loop and XN297Dump_overflow() out of an XN297Dump_nrf24l01.ino variant, unmodified."""
import sys, re

src, tag = sys.argv[1], sys.argv[2]
L = open(src).read().split('\n')

def idx(pat, start=0):
    for k in range(start, len(L)):
        if re.search(pat, L[k]):
            return k
    raise SystemExit(f'{src}: pattern not found: {pat}')

c3 = idx(r'^\s*case 3:\s*$')
c4 = idx(r'^\s*case 4:\s*$', c3)
open(f'case3_{tag}.inc', 'w').write('\n'.join(L[c3:c4]) + '\n')

o0 = idx(r'static void __attribute__\(\(unused\)\) XN297Dump_overflow\(\)')
o1 = idx(r'^}', o0)
open(f'overflow_{tag}.inc', 'w').write('\n'.join(L[o0:o1 + 1]) + '\n')

s0 = idx(r'^\s*uint8_t i=0;\s*$', idx(r'Channel order:', c3))
s1 = idx(r'^\s*while\(i<rf_ch_num\);\s*$', s0)
open(f'summary_{tag}.inc', 'w').write('\n'.join(L[s0:s1 + 1]) + '\n')
print(f'{tag}: case3 lines {c3+1}-{c4}, summary lines {s0+1}-{s1+1}, overflow {o0+1}-{o1+1}')
