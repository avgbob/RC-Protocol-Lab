#!/usr/bin/env python3
"""f35cal4_bridge: file-driven runner for the f35cal 4 console (bench only; EDF/motor physically disconnected).

  py f35cal4_bridge.py COM4 [--bridge DIR]

Watches DIR\\requests\\ for request files (JSON). Each request runs short interleaved blocks of named conditions,
writes every run to DIR\\results\\<id>\\, restores and verifies the V13 production defaults after every run and after
every failure, and moves the request file to DIR\\done\\. A file named STOP in DIR cancels the current request
(defaults are restored). Operator steps (aircraft power, USB cable) are asked in THIS window and answered here only.

Request schema (see plan\\*.json):
  {"id": "...", "purpose": "...", "role": "exploratory|confirmatory", "seed": 1,
   "bind": "08 00 92",                          optional USB identity bind first (operator power-cycles the aircraft)
   "operator_before": "text", "operator_after": "text",
   "kind": "flight" | "acq" | "detached",
   "conditions": {"BASE": {}, "W505": {"W": 505}, "CHAT": {"_chatter": 0.05}},
   "rounds": 6, "slots": 2000, "order": "random" | "fixed",
   "stop_on_invalid": false}
Condition keys are console parameters (W P D R F J T O K E G L V U I); "_chatter" adds host traffic (seconds).
"""
import argparse, datetime, json, os, random, shutil, sys, time, traceback, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import f35cal4
from f35cal4 import Console, F35Error, Cancelled, now

BRIDGE_SCHEMA = 'f35cal4-bridge/1'


class Bridge:
    def __init__(self, port, root):
        self.port, self.root = port, os.path.abspath(root)
        for d in ('requests', 'results', 'done', 'failed'):
            os.makedirs(os.path.join(self.root, d), exist_ok=True)
        self.raw = open(os.path.join(self.root, f'serial_raw_{datetime.datetime.now():%Y%m%d_%H%M%S}.log'), 'a')
        self.con = None
        self.status = dict(schema=BRIDGE_SCHEMA, state='starting', port=port, current=None, last=None, started=now())
        self.motors_ok = False

    def write_status(self, **kw):
        self.status.update(kw); self.status['heartbeat'] = now()
        tmp = os.path.join(self.root, 'status.json.tmp')
        with open(tmp, 'w') as f:
            json.dump(self.status, f, indent=1)
        os.replace(tmp, os.path.join(self.root, 'status.json'))

    def stop_requested(self):
        return os.path.exists(os.path.join(self.root, 'STOP'))

    def cancel_hook(self):
        if self.stop_requested():
            raise Cancelled('STOP file')

    def ask(self, text, expect=None):
        print('\n' + '=' * 72 + '\nOPERATOR: ' + text); sys.stdout.flush()
        while True:
            a = input('> ').strip()
            if expect is None or a.upper() == expect:
                return a
            print(f'please type {expect} (or Ctrl+C to quit)')

    def connect(self):
        if self.con:
            self.con.close()
        self.con = f35cal4.open_console(self.port, self.raw)
        ident = self.con.ident
        self.con.cancel = self.cancel_hook
        self.write_status(state='idle', firmware=ident)
        return ident

    def restore(self):
        try:
            return self.con.restore_defaults()
        except Exception:
            self.connect()
            return self.con.restore_defaults()

    # ---- one request
    def run_request(self, path):
        req = json.load(open(path))
        rid = req['id']
        out = os.path.join(self.root, 'results', rid)
        if os.path.exists(out):
            out = out + datetime.datetime.now().strftime('_%H%M%S')
        os.makedirs(out)
        shutil.copy(path, os.path.join(out, 'request.json'))
        log = open(os.path.join(out, 'runs.jsonl'), 'a')
        summary = dict(id=rid, purpose=req.get('purpose'), role=req.get('role', 'exploratory'), start=now(), runs=0,
                       invalid=0, events=[], firmware=self.con.ident)
        self.write_status(state='running', current=rid)
        print(f'\n--- {rid}: {req.get("purpose", "")}')
        try:
            if req.get('operator_before'):
                self.ask(req['operator_before'] + '  (press Enter when done)')
            if req.get('bind'):
                b = self.bind_identity(req['bind'])
                summary['bind'] = b; summary['events'].append(dict(t=now(), bind=b))
                if not b['ok']:
                    raise F35Error(f'bind failed: {b["reasons"]}')
            kind = req.get('kind', 'flight')
            if not req.get('no_link_check'):
                lk = self.link_check()
                summary['events'].append(dict(t=now(), link=lk))
                if not lk['ok']:
                    raise F35Error(lk['reason'])
            conds = req['conditions']
            rng = random.Random(req.get('seed', 1))
            for rnd in range(req.get('rounds', 1)):
                order = list(conds)
                if req.get('order', 'random') == 'random':
                    rng.shuffle(order)
                for name in order:
                    self.cancel_hook()
                    p = {k: v for k, v in conds[name].items() if not k.startswith('_')}
                    self.con.chatter = conds[name].get('_chatter', 0.0)
                    n = req.get('slots', 2000)
                    t0 = time.monotonic()
                    env0 = self.con.env() if not getattr(self.con, 'ident', {}).get('legacy') else None
                    if kind == 'legacy3' and not self.con.ident.get('legacy'):
                        raise F35Error('request for the 14 Dec console, but f35cal 4 is connected')
                    if kind != 'legacy3' and self.con.ident.get('legacy'):
                        raise F35Error('f35cal 4 request, but the 14 Dec console is connected')
                    try:
                        if kind == 'detached':
                            res = self.detached_run(p, n)
                        else:
                            res = self.con.measure(p, n, acq=(kind == 'acq'))
                    except F35Error as e:
                        res = dict(params=p, n=n, kind=kind, valid=False, validity=[f'run failed: {e}'], error=str(e))
                    finally:
                        self.con.chatter = 0.0
                    res.update(cond=name, round=rnd, request=rid, wall_s=round(time.monotonic() - t0, 2), env_before=env0,
                               firmware=self.con.ident.get('ver'))
                    if (res.get('report', {}).get('@R1' if res.get('legacy') else '@R3') or {}).get('ok', 1) == 0 and kind != 'acq':
                        res['valid'] = False
                        res.setdefault('validity', []).append('no TX_DS in the whole run: the aircraft is not answering (unbound, off or out of range)')
                        lost = True
                    else:
                        lost = False
                    stream = res.pop('stream', [])
                    if stream:
                        with open(os.path.join(out, f'stream_r{rnd:02d}_{name}.txt'), 'w') as f:
                            f.write('\n'.join(stream) + '\n')
                    log.write(json.dumps(res) + '\n'); log.flush()
                    self.write_status(progress=dict(request=rid, round=rnd, cond=name, valid=res.get('valid'),
                                                    done=summary['runs'] + 1, total=req.get('rounds', 1) * len(conds)))
                    summary['runs'] += 1
                    flag = 'ok' if res.get('valid') else 'INVALID ' + '; '.join(res.get('validity', []))[:160]
                    rep = res.get('report', {})
                    okk = rep.get('@R1' if res.get('legacy') else '@R3', {})
                    print(f'  r{rnd} {name:10s} {flag}  ok={okk.get("ok")} first={okk.get("first")} to={okk.get("to")} '
                          f'acq={rep.get("@R23", {}).get("n") if kind == "acq" else "-"}')
                    self.restore()                                   # baseline after every run
                    if not res.get('valid'):
                        summary['invalid'] += 1
                        if req.get('stop_on_invalid'):
                            raise F35Error('stopping on invalid run')
                    if lost:
                        raise F35Error('link lost (a run with no TX_DS): request stopped; it can be re-queued under a new id once the aircraft answers')
            if req.get('operator_after'):
                self.ask(req['operator_after'] + '  (press Enter when done)')
            summary['result'] = 'done'
        except Cancelled as e:
            summary['result'] = f'cancelled: {e}'
        except (F35Error, KeyError, ValueError) as e:
            summary['result'] = f'failed: {e}'; summary['trace'] = traceback.format_exc()
        finally:
            try:
                summary['restored'] = self.restore()
            except Exception as e:
                summary['restored'] = f'RESTORE FAILED: {e}'
                print('!!! could not verify the defaults: power-cycle the module or reflash production firmware')
            summary['end'] = now()
            json.dump(summary, open(os.path.join(out, 'summary.json'), 'w'), indent=1)
            log.close()
            dest = 'done' if summary['result'] == 'done' else 'failed'
            shutil.move(path, os.path.join(self.root, dest, os.path.basename(path)))
            if self.stop_requested() and summary['result'].startswith('cancelled'):
                os.remove(os.path.join(self.root, 'STOP'))
            self.write_status(state='idle', current=None, last=dict(id=rid, result=summary['result'], runs=summary['runs'],
                                                                   invalid=summary['invalid']))
            print(f'--- {rid}: {summary["result"]} ({summary["runs"]} runs, {summary["invalid"]} invalid)')

    ROWS = [(12, 27, 42, 57), (15, 30, 45, 61), (18, 33, 49, 65), (21, 36, 52, 68), (24, 39, 55, 71)]

    def _drain(self, seconds=0.3):
        got = []
        try:
            for line in self.con.lines(lambda l: False, seconds):
                got.append(line)
        except F35Error as e:
            if 'timeout' not in str(e):
                raise
        return got

    def link_check(self, n=250):
        """Before every request: a short run at defaults must get TX_DS (the aircraft's ACK) on most slots. If it does
        not, the HOPDIAG bind routine (bind_identity) is run for the module's own identity and the check repeated."""
        legacy = self.con.ident.get('legacy')
        def chk():
            r = self.con.measure({'W': 520} if legacy else {}, n)
            self.restore()
            rep = r.get('report', {}); ok = (rep.get('@R1' if legacy else '@R3') or {}).get('ok', 0)
            return ok
        ok = chk(); out = dict(slots=n, ok_before=ok)
        if ok >= n // 2:
            out['ok'] = True; return out
        print(f'link check: TX_DS on {ok}/{n} slots: the aircraft is not answering')
        if legacy:
            out.update(ok=False, reason=f'link check failed on the 14 Dec console ({ok}/{n}); bind the aircraft from the radio, then re-queue')
            return out
        m = re.search(r'id=([0-9A-Fa-f]{6})', self.con.ident.get('id', ''))
        if not m:
            out.update(ok=False, reason='link check failed and the module identity is unknown'); return out
        h = m.group(1); id3 = f'{h[0:2]} {h[2:4]} {h[4:6]}'
        b = self.bind_identity(id3); out['bind'] = b
        ok2 = chk() if b['ok'] else 0; out['ok_after'] = ok2
        out['ok'] = ok2 >= n // 2
        if not out['ok']:
            out['reason'] = f'link check failed ({ok}/{n}); rebind {"ok" if b["ok"] else "failed"}; after: {ok2}/{n}'
        return out

    def bind_identity(self, id3, tries=2, ack_wait=45.0, verify_slots=2500):
        """HOPDIAG 3.3 bind_identity, ported: USB bind, operator power cycle, stale-ACK rebind, the module's own gated
        throttle step (binding confirmation), then replies verified on the identity's row. An ACK alone is not success."""
        b = [int(x, 16) for x in id3.split()]
        row = (b[0] + b[1] + b[2]) % 256 % 5; exp = set(self.ROWS[row])
        out = dict(identity=id3, row=row, expected_channels=sorted(exp), attempts=[], ok=False, reasons=[])
        for att in range(1, tries + 1):
            rec = dict(attempt=att)
            self.con.expect(f'I {id3}', '@OK bind', 3.0)
            print(f'module is binding {id3} (A0 bind packets until the aircraft answers)')
            ans = self.ask(f'IDENTITY {id3}: UNPLUG the aircraft battery, wait 5 s, PLUG it back in. The MOTOR must be '
                           f'PHYSICALLY DISCONNECTED (the module sends its own small throttle step, ~12 %, to confirm the '
                           f'binding). Do not touch the radio. Type YES and press Enter:')
            if ans.strip().upper() != 'YES':
                rec['result'] = 'operator did not confirm'; out['attempts'].append(rec); break
            early = [l for l in self._drain(0.3) if l.startswith('@BIND')]
            if any(l.startswith('@BIND ok') for l in early):
                # an ACK before the power cycle came from the aircraft still in its previous state: bind again
                rec['stale_ack'] = True; print('ACK arrived before the power cycle: binding again')
                self.con.expect(f'I {id3}', '@OK bind', 3.0)
            res = None; end = time.monotonic() + ack_wait
            while res is None and time.monotonic() < end:
                for l in self._drain(0.5):
                    if l.startswith('@BIND'):
                        res = l
            rec['bind'] = res
            if not res or not res.startswith('@BIND ok'):
                rec['result'] = f'no bind ACK after the power cycle ({res})'; out['attempts'].append(rec); continue
            print(res); self.con.wait(1.0)
            # binding confirmation: module-generated throttle step, motors confirmed disconnected above
            self.con.expect('X', '@OK motors', 3.0)
            rec['init'] = self.con.expect('T', '@OK init step', 3.0)
            done = [l for l in self._drain(2.5) if l.startswith('@INIT')]
            rec['init_done'] = done[0] if done else None
            # verification: replies on the identity's own row
            chk = self.con.measure({}, verify_slots)
            self.restore()
            rep = chk['report']; tx = {rep[f'@P{i}']['ch'] for i in range(8)}
            byc = {}
            for i in range(8):
                n = rep[f'@P{i}']['E'] + rep[f'@P{i}']['S']
                if n:
                    byc[rep[f'@P{i}']['ch']] = byc.get(rep[f'@P{i}']['ch'], 0) + n
            nrep = sum(byc.values())
            rec.update(tx_channels=sorted(tx), replies_by_channel=byc, replies=nrep)
            bad = []
            if tx != exp: bad.append(f'transmitted {sorted(tx)} != expected row {sorted(exp)}')
            if nrep < 30: bad.append(f'only {nrep} replies in {verify_slots} slots (need >= 30)')
            if any(c not in exp for c in byc): bad.append('replies outside the expected row')
            rec['result'] = 'ok' if not bad else '; '.join(bad)
            out['attempts'].append(rec)
            print(f'bind check: {nrep} replies, by channel {byc} -> {rec["result"]}')
            if not bad:
                out['ok'] = True; return out
        out['reasons'] = [a.get('result') for a in out['attempts']]
        return out

    def detached_run(self, p, n):
        """USB unplugged during the run (defaults only): the firmware keeps the run and reports after reconnection."""
        if p:
            raise F35Error('detached runs use the production defaults only')
        self.con.apply({})
        self.con.send(f'M {n} d')
        dur = n * f35cal4.SLOT_S
        self.ask(f'Unplug the module USB cable NOW (radio stays on). Wait about {dur + 3:.0f} s, then plug it back in.')
        print('reconnecting...'); time.sleep(1.0)
        end = time.monotonic() + 60
        while True:
            try:
                self.connect(); break
            except F35Error:
                if time.monotonic() > end:
                    raise
                time.sleep(1.0)
        self.con.send('Y')
        res = dict(params=f35cal4.check_params({}), n=n, kind='flight', start=now(), stream=[], lines=[])
        for line in self.con.lines(lambda l: l.startswith('@HEND') or l.startswith('@ERR'), 30):
            res['lines'].append(line)
            if line.startswith('@ERR'):
                raise F35Error(f'no detached report: {line}')
        f35cal4.parse_result(res)
        res['validity'] = f35cal4.validate(res)
        if res['report'].get('@R0', {}).get('det') != 1:
            res['validity'].append('report is not from a detached run')
        res['valid'] = not res['validity']
        return res

    def loop(self):
        print('f35cal4 bridge: connecting to', self.port)
        ident = self.connect()
        print('console:', ident['ver'], '|', ident['id'])
        print('restored:', self.restore())
        if not self.motors_ok:
            self.ask('Confirm the EDF/motor is PHYSICALLY DISCONNECTED and the radio throttle is at minimum. Type YES', 'YES')
            self.motors_ok = True
        req = os.path.join(self.root, 'requests')
        print('watching', req, '| STOP file in', self.root, 'cancels | Ctrl+C quits')
        while True:
            self.write_status()
            files = sorted(f for f in os.listdir(req) if f.endswith('.json'))
            if files and not self.stop_requested():
                self.run_request(os.path.join(req, files[0]))
            else:
                try:
                    self.con.wait(1.0)                         # heart-beating idle wait
                except Cancelled:
                    pass


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('port')
    ap.add_argument('--bridge', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'cal4bridge'))
    a = ap.parse_args()
    b = Bridge(a.port, a.bridge)
    try:
        b.loop()
    except KeyboardInterrupt:
        print('\nquitting: restoring defaults')
        try:
            b.restore()
        except Exception as e:
            print('restore failed:', e)


if __name__ == '__main__':
    main()
