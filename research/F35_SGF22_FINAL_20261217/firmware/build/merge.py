#!/usr/bin/env python3
"""Merge a Multiprotocol sketch the way arduino-cli does (main .ino first, others sorted), optional prototype list."""
import sys, os
sk, out = sys.argv[1], sys.argv[2]
protos = open(sys.argv[3]).read() if len(sys.argv) > 3 and os.path.exists(sys.argv[3]) else ''
main = os.path.join(sk, 'Multiprotocol.ino')
others = sorted(f for f in os.listdir(sk) if f.endswith('.ino') and f != 'Multiprotocol.ino')
parts = ['#include <Arduino.h>\n', f'#line 1 "{main}"\n', open(main, encoding='latin-1').read(), '\n']
for f in others:
    p = os.path.join(sk, f)
    parts += [f'#line 1 "{p}"\n', open(p, encoding='latin-1').read(), '\n']
src = ''.join(parts)
if protos:   # insert just before Multiprotocol.ino's first function definition marker
    key = '\nvoid setup()'
    i = src.index(key)
    src = src[:i] + '\n' + protos + '\n' + src[i:]
open(out, 'w', encoding='latin-1').write(src)
