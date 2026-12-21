#!/usr/bin/env python3
"""Inspect the historical two-byte simulator case without changing its evidence."""
import sys
import os
from collections import Counter
from pathlib import Path
root = Path(os.environ.get('TRACE_REPO', Path(__file__).resolve().parents[2]))
sys.path[:0] = [str(root / 'p51-v13/host-harness'), str(root / 'p51-v13/contributor-kit')]
import fwsim as f
import diagnostic as d
for size in (1, 2):
    aircraft = f.Aircraft(accepts_identity=(9, 0x13), unusual_reply_len=size)
    sim = f.Sim(rx=7, aircraft=aircraft).run(2_000_000)
    raw = sim.capture()
    replies = [event for line in raw.split(b'\n')[:-1]
               if (event := d.parse_line(line + b'\n', consolidated=True)[0]) and event['event'] == 'OP_REPLY']
    print('size=', size, 'identity=', sim.ident, 'tx=', Counter((x[1], x[3]) for x in sim.tx_log()))
    print('encoded_air_bytes=', f.encode(bytes([0x55, 9, 0, 0x13, f.crc8(bytes([0x55,9,0,0x13]))]), bytes([aircraft.reply_status])*size).hex())
    print('reply_event_lengths=', Counter(e['a'] for e in replies), 'first_raw=', next(line for line in raw.split(b'\n') if b'OP_REPLY' in line).decode())
    p = d.ConsolidatedProgress('configurable', rx_number=7, log_option=0)
    for line in raw.split(b'\n')[:-1]:
        if line: p.feed(line + b'\n')
    m = p.summary()
    print('summary=', {k:m[k] for k in ('unusual_reply_lengths','crc_fail_replies','data_loss')})
