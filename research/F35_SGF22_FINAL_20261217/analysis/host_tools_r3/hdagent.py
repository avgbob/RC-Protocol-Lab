#!/usr/bin/env python3
"""File-driven operator agent for the HOPDIAG3.2 console: lets a remote assistant run console commands while a person
stays at the bench.

  py hdagent.py COM4 --name bench-1217-agent [--bridge ..\\..\\hdbridge]

It watches <bridge>\\requests\\ for JSON files {"id": "...", "commands": ["status", "runcfg 15 mode=P ...", ...]},
runs the commands in order through the normal console, and writes <bridge>\\results\\<id>.json (output text, timing,
per-command status) plus <bridge>\\status.json (heartbeat, current command). A file named STOP in requests\\ cancels
the running experiment (the firmware is told to STOP).

Safety stays local:
  - questions for a person (motors physically disconnected, throttle step, do the surfaces respond, power cycling)
    are asked in THIS window and only answered by typing here; a request file cannot answer them;
  - the firmware's own interlocks are unchanged (radio throttle low, 20 % cap, 15 s window, idle-only INIT);
  - only console verbs are accepted (no shell, no file access).
Everything the firmware sends is recorded under lab\\<name>\\ as with hdconsole.
"""
import argparse, contextlib, datetime, io, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hdlab, hdconsole

ALLOWED = {'status', 'ping', 'set', 'start', 'stop', 'reset', 'retry', 'own', 'bind', 'bindid', 'bindrows', 'row', 'ident3', 'sr', 'tmap', 'tours', 'dump', 'init', 'act', 'run',
           'runcfg', 'next', 'auto', 'watch', 'say', 'wait'}


class Tee(io.TextIOBase):
    def __init__(self, *s): self.s = s
    def write(self, t):
        for x in self.s: x.write(t)
        return len(t)
    def flush(self):
        for x in self.s: x.flush()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('port', nargs='?'); ap.add_argument('--sim', action='store_true')
    ap.add_argument('--lab', default='lab'); ap.add_argument('--name', default='agent-' + datetime.date.today().isoformat())
    ap.add_argument('--bridge', default=os.path.join('..', '..', 'hdbridge'))
    a = ap.parse_args()
    here = os.path.dirname(os.path.abspath(__file__))
    req, res = os.path.join(a.bridge, 'requests'), os.path.join(a.bridge, 'results')
    done = os.path.join(a.bridge, 'done'); [os.makedirs(d, exist_ok=True) for d in (req, res, done)]
    port = hdlab.SimPort(os.path.join(here, '..', 'hopdiag_sim', 'libhdsim.so')) if a.sim else hdlab.SerialPort(a.port)
    os.makedirs(os.path.join(a.lab, a.name), exist_ok=True)
    link = hdlab.Link(port, os.path.join(a.lab, a.name, f'raw_{datetime.datetime.now():%Y%m%d_%H%M%S}.log'))
    def ask(q):
        print('\n' + '=' * 70 + '\nOPERATOR: ' + q); sys.stdout.flush()
        return input('> ')
    hd = hdlab.HopDiag(link, ask=ask, notify=lambda m: print('[notify]', m))
    lab = hdlab.Lab(hd, a.lab, a.name)
    con = hdconsole.Console(lab)
    print('agent connected:', hd.ping(), '| watching', os.path.abspath(req), '| Ctrl+C to quit')
    import threading
    def stopwatch():
        while True:
            if os.path.exists(os.path.join(req, 'STOP')): lab.cancel.set()
            time.sleep(0.5)
    threading.Thread(target=stopwatch, daemon=True).start()
    # live feed for the remote assistant: the last important lines plus counters, rewritten every 2 s
    feed = link.subscribe(); keep = []; counts = {}
    def live():
        last = 0
        while True:
            try:
                t_end = time.time() + 2.0             # drain for at most 2 s, then write (the stream never pauses)
                while time.time() < t_end:
                    f = feed.get(timeout=0.2); counts[f[0]] = counts.get(f[0], 0) + 1
                    if f[0] in ('T', 'V', 'I', 'Z', 'J', 'A', 'B', 'M', 'O', 'R', 'S', 'C', 'P', 'H', 'Q', 'D', 'F', 'L'):
                        keep.append(datetime.datetime.now().strftime('%H:%M:%S.%f')[:-3] + ' ' + ','.join(f)); del keep[:-400]
            except Exception: pass
            if time.time() - last >= 2:
                last = time.time()
                tmp = os.path.join(a.bridge, 'live.tmp')
                with open(tmp, 'w') as fh:
                    fh.write(f'# {datetime.datetime.now().isoformat()} link {link.stats} line counts {counts}\n')
                    fh.write('\n'.join(keep) + '\n')
                os.replace(tmp, os.path.join(a.bridge, 'live.txt'))
    threading.Thread(target=live, daemon=True).start()
    def beat(cur=None):
        json.dump(dict(time=datetime.datetime.now().isoformat(), running=cur, lab=os.path.join(a.lab, a.name)),
                  open(os.path.join(a.bridge, 'status.json'), 'w'))
    try:
        while True:
            beat()
            if os.path.exists(os.path.join(req, 'STOP')): os.remove(os.path.join(req, 'STOP')); lab.cancel.clear()
            files = sorted(f for f in os.listdir(req) if f.endswith('.json'))
            if not files: time.sleep(1); continue
            path = os.path.join(req, files[0])
            try: r = json.load(open(path))
            except (ValueError, OSError): time.sleep(1); continue
            os.replace(path, os.path.join(done, files[0]))
            rid = str(r.get('id', files[0][:-5])); out = dict(id=rid, started=datetime.datetime.now().isoformat(), commands=[])
            print(f'\n### request {rid}')
            for c in r.get('commands', []):
                verb = c.split()[0].lower() if c.split() else ''
                if verb not in ALLOWED:
                    out['commands'].append(dict(cmd=c, output='REFUSED: not a console command')); continue
                beat(c); buf = io.StringIO(); t0 = time.time()
                print(f'hopdiag(agent)> {c}')
                with contextlib.redirect_stdout(Tee(sys.__stdout__, buf)):
                    if verb == 'say': print('MESSAGE FOR OPERATOR:', c[4:])
                    elif verb == 'wait':
                        if os.path.exists(os.path.join(req, 'STOP')): break
                        time.sleep(min(float(c.split()[1]), 600))
                    else:
                        try: con.onecmd(c)
                        except Exception as e: print('ERROR', e)
                out['commands'].append(dict(cmd=c, seconds=round(time.time() - t0, 1), output=buf.getvalue()))
                json.dump(out, open(os.path.join(res, rid + '.json'), 'w'), indent=1)
            out['ended'] = datetime.datetime.now().isoformat(); out['link'] = link.stats
            json.dump(out, open(os.path.join(res, rid + '.json'), 'w'), indent=1)
            print(f'### request {rid} done')
    except KeyboardInterrupt:
        pass
    finally:
        link.close()


if __name__ == '__main__':
    main()
