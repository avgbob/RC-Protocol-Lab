#!/usr/bin/env python3
"""Passive recorder for the F35 hop-order diagnostic (native-USB build, HOPDIAG_USB).

Opens the module's USB serial port read-only in practice: it never sends a byte, so it cannot command, time or steer
the investigation. The firmware runs its program autonomously; this only records what the firmware emits.
Transport: f35cal_core.Console (the calibration bridge's serial layer) with identification and heartbeat left off.

Each output line is   <UTC ISO timestamp> <line exactly as received>   in a raw file, plus a per-session split:
  logs/f35hd_<start>.raw        every line, with host receive time
  logs/f35hd_<start>.lines      the firmware lines only (input for f35hd_analyze.py)
The firmware's own checksum (*XX) and sequence numbers let the analyzer detect corruption and gaps.

usage: py f35hd_logger.py COM5 [--dir logs] [--minutes N]
Stop with Ctrl+C at any time; nothing is lost except the line being received.
"""
import argparse, datetime, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import f35cal_core as fc


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('port', help='USB serial port of the module (e.g. COM5), or a pyserial URL')
    ap.add_argument('--dir', default='logs')
    ap.add_argument('--minutes', type=float, default=0, help='stop after N minutes (0 = until Ctrl+C)')
    a = ap.parse_args()
    os.makedirs(a.dir, exist_ok=True)
    stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    base = os.path.join(a.dir, f'f35hd_{stamp}')
    n = 0
    while os.path.exists(base + '.raw') or os.path.exists(base + '.lines'):      # never overwrite an earlier log
        n += 1; base = os.path.join(a.dir, f'f35hd_{stamp} ({n})')
    raw = open(base + '.raw', 'w', buffering=1)
    out = open(base + '.lines', 'w', buffering=1)
    con = fc.Console(a.port, raw)
    con.auto_heartbeat = False          # passive: Console.heartbeat() sends only to an identified console; we never identify
    end = time.monotonic() + a.minutes * 60 if a.minutes else None
    print(f'recording {a.port} -> {base}.lines  (passive, nothing is sent; Ctrl+C to stop)')
    lines = bad = 0; last_seq = None; gaps = 0; t_print = 0
    try:
        while True:
            try:
                for line in con.lines(lambda l: False, 5.0):
                    out.write(line + '\n'); lines += 1
                    star = line.rfind('*')
                    ok = star > 0
                    if ok:
                        x = 0
                        for ch in line[:star]: x ^= ord(ch)
                        ok = line[star + 1:star + 3].upper() == f'{x:02X}'
                    if not ok: bad += 1
                    else:
                        f = line.split(',', 2)
                        try:
                            s = int(f[1])
                            if last_seq is not None and s != (last_seq + 1) % 65536: gaps += 1
                            last_seq = s
                        except (ValueError, IndexError):
                            pass
                    if time.monotonic() - t_print > 10:
                        t_print = time.monotonic()
                        print(f'{datetime.datetime.now():%H:%M:%S} lines {lines}  checksum errors {bad}  sequence gaps {gaps}  last: {line[:60]}')
                    if end and time.monotonic() > end: raise KeyboardInterrupt
            except fc.F35Error as e:
                if 'timeout' not in str(e): raise
                if end and time.monotonic() > end: raise KeyboardInterrupt
                print(f'{datetime.datetime.now():%H:%M:%S} no output for 5 s (module idle, USB unplugged or powered off)')
    except KeyboardInterrupt:
        pass
    finally:
        con.close(); raw.close(); out.close()
        print(f'stopped: {lines} lines, {bad} checksum errors, {gaps} sequence gaps -> {base}.lines')


if __name__ == '__main__':
    main()
