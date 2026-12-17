#!/usr/bin/env python3
"""Interactive console for the HOPDIAG3.2 USB build (and the simulator).

  py hdconsole.py COM4                    bench (records everything under lab\\<investigation>\\)
  py hdconsole.py --sim                   simulated firmware, for practice
  options: --lab DIR (default lab), --name INVESTIGATION (default today's date)

Commands (type 'help'):
  status | ping | set KEY VALUE | start | stop | reset | retry | own | bind IDENT | tours on|off | dump
  init                     gated throttle initialisation (asks you to confirm motors disconnected; you move the throttle)
  act yes|no               record what you saw on the surfaces
  run NAME [MINUTES]       run a catalogue experiment (bounded; Ctrl+C cancels and stops the firmware)
  runcfg MINUTES KEY=VAL.. run an ad-hoc configuration (exploratory)
  next                     show which catalogue experiment would separate the most remaining models
  auto [MAXRUNS]           closed-loop investigation (explore, then declared confirmation)
  watch [SECONDS]          print trials, verdicts and events as they arrive
  quit
Identities: OWN 92 B1 8E 94 95 91 97 93 8F 90 96 REFS. Modes: LIVE A B C D E T F X S M P.
"""
import argparse, cmd, datetime, os, queue, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hdlab, hdadaptive


class Console(cmd.Cmd):
    prompt = 'hopdiag> '

    def __init__(self, lab):
        super().__init__(); self.lab = lab; self.hd = lab.hd; self.alive = list(hdlab.MODELS); self.done = set()

    def _do(self, f, *a):
        try: r = f(*a); print('OK', r if r is not None else '')
        except hdlab.LabError as e: print('ERR', e)

    def do_status(self, a):
        try:
            st = self.hd.status()
            for k in ('state', 'mode', 'ident', 'cur_ident', 'bound_ident', 'order', 'rounds', 'comp', 'done', 'total', 'err', 'verdict',
                      'act', 'init_open', 'ref_anchor', 'ovr_total', 'fw', 'build'):
                print(f'  {k:12} {st.get(k)}')
            print(f'  link         {self.hd.k.stats}')
        except hdlab.LabError as e: print('ERR', e)
    def do_ping(self, a): self._do(self.hd.ping)
    def do_set(self, a):
        p = a.split()
        if len(p) != 2: print('usage: set KEY VALUE'); return
        v = p[1]
        if p[0] == 'mode' and v.upper() in hdlab.MODES: v = hdlab.MODES[v.upper()]
        if p[0] == 'ident' and v.upper() in hdlab.IDENTS: v = hdlab.IDENTS[v.upper()]
        self._do(lambda: self.hd.set(**{p[0]: int(v)}))
    def do_start(self, a): self._do(self.hd.start)
    def do_stop(self, a): self._do(self.hd.stop)
    def do_reset(self, a): self._do(self.hd.reset)
    def do_retry(self, a): self._do(self.hd.retry)
    def do_own(self, a): self._do(self.hd.own)
    def do_bind(self, a): self._do(self.hd.bind, a.strip().upper())
    def do_ident3(self, a):
        """ident3 ID0 ID1 ID2 (hex): custom identity for ident CUST (13)"""
        p = a.split()
        if len(p) != 3: print('usage: ident3 ID0 ID1 ID2 (hex)'); return
        self._do(self.hd.ident3, *[int(x, 16) for x in p])
    def do_sr(self, a):
        """sr CUTLEN PHASE PROBE GAPMS: retain-one cut length (slots), phase (slots), probe interval (0 = own slots), frozen gap (ms)"""
        p = a.split()
        if len(p) != 4: print('usage: sr CUTLEN PHASE PROBE GAPMS'); return
        self._do(self.hd.sr, *[int(x) for x in p])
    def do_tmap(self, a):
        """tmap K0 K1 K2 K3: targeted retain (comp 2): kept rank for anchor rank 0..3; 8 none, 9 no cut"""
        p = a.split()
        if len(p) != 4: print('usage: tmap K0 K1 K2 K3'); return
        self._do(self.hd.tmap, *[int(x) for x in p])
    def do_row(self, a):
        """row R: 3.4.1 hop row for the custom identity, 0..4 or A (derived (id0+id2)%5); identity and address unchanged"""
        p = a.split()
        if len(p) != 1: print('usage: row 0..4|A'); return
        self._do(self.hd.row, p[0])
    def do_bindrows(self, a):
        """bindrows R1 R2 [BLOCK_S] [CYCLES] [PRE_S]: telemetry before and after a throttle step per block; one bind + power cycle of the custom identity, then alternate rows R1, R2 ...
        in the same bound state, counting replies per row (3.4.1)"""
        import json
        p = a.split()
        if len(p) < 1 or (len(p) < 2 and ',' not in p[0]): print('usage: bindrows R1 R2 [BLOCK_S] [CYCLES] [PRE_S] | bindrows R1,R2,R3 [BLOCK_S] [CYCLES] [PRE_S]'); return
        if ',' in p[0]: rows = [int(x) for x in p[0].split(',')]; p = [p[0], ''] + p[1:]      # 'bindrows 0,2,1 BLOCK CYC PRE'
        else: rows = [int(p[0]), int(p[1])]
        bs = float(p[2]) if len(p) > 2 else 10.0; cy = int(p[3]) if len(p) > 3 else 2; pre = float(p[4]) if len(p) > 4 else 6.0
        try: print('BINDROWS', json.dumps(self.hd.bind_rows(rows, block_s=bs, cycles=cy, pre_s=pre)))
        except hdlab.LabError as e: print('ERR', e)
    def do_bindid(self, a):
        """bindid IDENT: select a new identity, prompt the aircraft power cycle, verify post-bind telemetry on its row"""
        import json
        try: print('BINDID', json.dumps(self.hd.bind_identity(a.strip().upper())))
        except hdlab.LabError as e: print('ERR', e)
    def do_tours(self, a): self._do(self.hd.tours, a.strip() == 'on')
    def do_dump(self, a): self._do(self.hd.dump)
    def do_init(self, a):
        try: print(self.hd.init_procedure())
        except hdlab.LabError as e: print('ERR', e)
    def do_act(self, a): self._do(self.hd.act, a.strip().lower() == 'yes')
    def do_next(self, a):
        print('models still standing:', self.alive); print('suggested:', hdlab.select_next(self.alive, self.done))
    def do_run(self, a):
        p = a.split()
        if not p or p[0] not in hdlab.CATALOG: print('catalogue:', ', '.join(hdlab.CATALOG)); return
        e = hdlab.CATALOG[p[0]]; mins = float(p[1]) if len(p) > 1 else e['minutes'] * 3
        try:
            r = self.lab.run(p[0], e['config'], purpose='manual', max_minutes=mins, needs_activation=e.get('needs_activation'))
            print(r['run'], r['verdict'], r['verdict_parts'], 'valid' if r['valid'] else f'NOT VALID {r["validity"]}')
        except KeyboardInterrupt:
            self.lab.cancel.set(); print('cancelling...')
        finally: self.lab.cancel.clear()
    def do_runcfg(self, a):
        p = a.split()
        try:
            mins = float(p[0]); cfg = {}
            for kv in p[1:]:
                k, v = kv.split('='); cfg[k] = v.upper() if k in ('mode', 'ident') else int(v)
            r = self.lab.run('adhoc', cfg, purpose='manual ad-hoc (exploratory)', max_minutes=mins)
            print(r['run'], r['verdict'], r['verdict_parts'], 'valid' if r['valid'] else f'NOT VALID {r["validity"]}')
        except (ValueError, IndexError): print('usage: runcfg MINUTES mode=P ident=OWN rounds=10 ...')
        except KeyboardInterrupt: self.lab.cancel.set(); print('cancelling...')
        finally: self.lab.cancel.clear()
    def do_auto(self, a):
        n = int(a) if a.strip() else 8
        try: self.alive, log = hdadaptive.investigate(self.lab, self.alive, max_runs=n); print('standing:', self.alive); print(log)
        except KeyboardInterrupt: self.lab.cancel.set(); print('cancelling...')
        finally: self.lab.cancel.clear()
    def do_watch(self, a):
        secs = float(a) if a.strip() else 30; q = self.hd.k.subscribe(); end = self.hd.k.p.now() + secs
        try:
            while self.hd.k.p.now() < end:
                try: f = q.get(timeout=0.1)
                except queue.Empty: continue
                if f[0] == 'T':
                    t = hdlab._trial(f)
                    print(f"trial {t['idx']:>4} ident {t['ident']} cond {t['cond']} anchor {t['anchor']} success {t['succ'] / 10:5.1f} % "
                          f"outage {t['outage']} gaps {t['gaps4']} pid! {t['pidx']} ovr {t['ovr']} {t['reason']}"
                          + (f" sticks {t['stick_chg']}" if isinstance(t.get('stick_chg'), int) and t['stick_chg'] > 0 else '')
                          + (f" act {t['act0']}" if isinstance(t.get('act0'), int) and t['act0'] >= 0 else ''))
                elif f[0] in ('V', 'I', 'B', 'A', 'M', 'O', 'Z', 'P'): print(','.join(f[:14]))
        except KeyboardInterrupt: pass
        finally: self.hd.k.unsubscribe(q)
    def do_quit(self, a): return True
    do_EOF = do_quit


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('port', nargs='?'); ap.add_argument('--sim', action='store_true')
    ap.add_argument('--lab', default='lab'); ap.add_argument('--name', default=datetime.date.today().isoformat())
    a = ap.parse_args()
    here = os.path.dirname(os.path.abspath(__file__))
    port = hdlab.SimPort(os.path.join(here, '..', 'hopdiag_sim', 'libhdsim.so')) if a.sim else hdlab.SerialPort(a.port)
    os.makedirs(os.path.join(a.lab, a.name), exist_ok=True)
    stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    link = hdlab.Link(port, os.path.join(a.lab, a.name, f'raw_{stamp}.log'))
    lab = hdlab.Lab(hdlab.HopDiag(link), a.lab, a.name)
    print('connected:', lab.hd.ping(), '- all lines recorded in', os.path.join(a.lab, a.name))
    try: Console(lab).cmdloop()
    finally: link.close()


if __name__ == '__main__':
    main()
