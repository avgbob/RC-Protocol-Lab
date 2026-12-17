#!/usr/bin/env python3
"""Iteratively add prototypes (taken verbatim from each function's definition header) until the sketch compiles."""
import re, subprocess, sys
sk, out = sys.argv[1], sys.argv[2]
protos = ['void Mprotocol_serial_init( uint8_t boot );', 'void Mprotocol_serial_init();']
for it in range(60):
    open('protos.txt', 'w').write('\n'.join(protos) + '\n')
    r = subprocess.run(['./build.sh', sk, out], capture_output=True, text=True)
    err = open(out + '.err').read() if True else ''
    names = sorted(set(re.findall(r"error: '(\w+)' was not declared in this scope", err)))
    if r.returncode == 0:
        print('OK after', it, 'iterations,', len(protos), 'prototypes:', r.stdout.strip()); break
    if not names:
        print(err[:3000]); print(r.stdout[-2000:]); break
    src = open(out + '.ino.cpp', encoding='latin-1').read()
    added = 0
    for n in names:
        m = re.search(r'(?m)^[ \t]*((?:static\s+|inline\s+)*[A-Za-z_][\w\s\*&:<>,]*?\b' + n + r'\s*\([^;{]*?\))\s*\{', src)
        if not m:
            print('no definition for', n); continue
        p = re.sub(r'\s+', ' ', m.group(1)).strip() + ';'
        if p not in protos:
            protos.append(p); added += 1
    if not added:
        print(err[:3000]); break
