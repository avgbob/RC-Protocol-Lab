#!/usr/bin/env python3
"""f35cal4: PC side of the f35cal 4 V13 timing-calibration console (bench only; EDF/motor physically disconnected).

The STM32 does all real-time RF scheduling. This module only configures runs, collects the reports and histograms,
validates them, and restores the V13 production defaults after every experiment and on any error.

  py f35cal4.py COM4 info                     identification, parameters, identity
  py f35cal4.py COM4 run 2000 [KEY=VAL ...]   one run with the given parameters, then defaults (JSON on stdout)
  py f35cal4.py COM4 restore                  K, then verify the defaults

Library use: Console(port).identify(); res = con.measure({'W': 505}, 4000); con.restore_defaults()
"""
import json, os, re, sys, threading, time, datetime
try:
    import serial
except ImportError:
    serial = None

VERSION = 'f35cal 4'
DEFAULTS = dict(W=520, P=95, D=600, R=700, F=125, J=25, T=0, O=0, K=0, E=1, G=0, L=0, V=0, U=1, I=1, C=0)
KEYS = 'WPDRFJTOKEGLVUIC'
HEARTBEAT_S = 1.0
LINE_MAX = 112
SLOT_S = 0.00397


class F35Error(Exception):
    pass


class Cancelled(Exception):
    pass


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='milliseconds')


def check_params(p):
    """Same bounds as the firmware (F35C_valid), so a bad request is refused before anything is sent."""
    q = dict(DEFAULTS); q.update(p)
    W, P, D, R, F, J, U, V = (q[k] for k in 'WPDRFJUV')
    errs = []
    if set(p) - set(KEYS): errs.append(f'unknown keys {sorted(set(p) - set(KEYS))}')
    if not 100 <= W <= 900: errs.append('W 100..900')
    if P != 0 and not 50 <= P <= 200: errs.append('P 0 or 50..200 (P < 50 reached the timer-wrap race on 14 Dec)')
    if not (1 <= U <= 32 and V <= 20 and (U == 1 or V > 0)): errs.append('U 1..32, V 0..20, V > 0 when U > 1')
    if not (W + (U - 1) * V <= D <= 1200): errs.append('W + (U-1)V <= D <= 1200')
    if not 200 <= R <= 1500: errs.append('R 200..1500')
    if D + R + 700 > 3968: errs.append('D + R + 700 <= 3968')
    if not (20 <= F <= 2000 and 20 <= J <= 500): errs.append('F 20..2000, J 20..500')
    for k in 'TOKEGLIC':
        if q[k] not in (0, 1): errs.append(f'{k} 0|1')
    if q['L'] and R < 120: errs.append('L=1 needs R >= 120')
    if q['G'] and not q['I']: errs.append('G=1 needs I=1')
    if errs:
        raise F35Error('parameters out of bounds: ' + '; '.join(errs))
    return q


def parse_kv(text):
    out = {}
    for m in re.finditer(r'(\w+)=(-?\d+)', text):
        out[m.group(1)] = int(m.group(2))
    return out


class Console:
    def __init__(self, port, rawlog=None, timeout=0.2, write_timeout=1.0):
        if serial is None:
            raise F35Error('pyserial is required: py -m pip install pyserial')
        self.port = port
        kw = dict(baudrate=115200, timeout=timeout, write_timeout=write_timeout)
        try:
            self.s = serial.serial_for_url(port, **kw) if '://' in port else serial.Serial(port, **kw)
        except (serial.SerialException, OSError) as e:
            raise F35Error(f'cannot open {port}: {e}')
        self.raw = rawlog
        self.buf = b''
        self.ident = None
        self.cancel = None            # callable raising Cancelled, checked on every read
        self.lock = threading.Lock()
        self.last_tx = 0.0
        self.chatter = 0.0            # > 0: extra host traffic (a 'G' every chatter seconds) during runs
        self.last_chatter = 0.0

    def close(self):
        try:
            self.s.close()
        except Exception:
            pass

    def _log(self, text):
        if self.raw:
            try:
                self.raw.write(f'{now()} {text}\n'); self.raw.flush()
            except ValueError:
                pass

    def send(self, cmd):
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9 =]{0,98}', cmd):
            raise F35Error(f'refusing malformed console command {cmd!r}')
        with self.lock:
            self._log(f'> {cmd}')
            try:
                self.s.write((cmd + '\n').encode('ascii'))
            except (serial.SerialTimeoutException, serial.SerialException, OSError) as e:
                raise F35Error(f'write to {self.port} failed: {e}')
            self.last_tx = time.monotonic()

    def _tick(self):
        t = time.monotonic()
        if self.ident and t - self.last_tx >= HEARTBEAT_S:
            self.send('B')
        if self.ident and self.chatter and t - self.last_chatter >= self.chatter:
            self.last_chatter = t; self.send('G')            # host-activity condition: a query with a reply

    def _split(self):
        while b'\n' in self.buf:
            raw, self.buf = self.buf.split(b'\n', 1)
            line = raw.decode('ascii', 'replace').strip()
            if line:
                self._log(line)
                yield line

    def lines(self, until, timeout):
        end = time.monotonic() + timeout
        for line in self._split():
            yield line
            if until(line):
                return
        while True:
            if self.cancel:
                self.cancel()
            self._tick()
            if time.monotonic() >= end:
                raise F35Error(f'timeout ({timeout:.0f} s) waiting for the console')
            try:
                chunk = self.s.read(512)
            except (serial.SerialException, OSError) as e:
                raise F35Error(f'read from {self.port} failed: {e}')
            if not chunk:
                continue
            self.buf += chunk
            if len(self.buf) > 8192 and b'\n' not in self.buf:
                raise F35Error('no line structure in console output')
            for line in self._split():
                yield line
                if until(line):
                    return

    def wait(self, seconds):
        try:
            for _ in self.lines(lambda l: False, seconds):
                pass
        except F35Error as e:
            if 'timeout' not in str(e):
                raise

    def expect(self, cmd, prefix, timeout=5.0):
        self.send(cmd)
        for line in self.lines(lambda l: l.startswith(prefix) or l.startswith('@ERR'), timeout):
            if line.startswith('@ERR'):
                raise F35Error(f'{cmd!r} rejected by firmware: {line}')
            if line.startswith(prefix):
                return line

    # ---- identification and parameters
    def identify(self, timeout=35.0):
        """Strict: only an f35cal 4 console (capability cal4) is accepted; nothing but V, C, G, N is sent before."""
        self.ident = None
        end = time.monotonic() + timeout
        ver = None
        while ver is None:
            try:
                ver = self.expect('V', '@VER', timeout=3.0)
            except F35Error:
                if time.monotonic() > end:
                    raise
        if not ver.startswith(f'@VER {VERSION} base=V13 '):
            raise F35Error(f'not an f35cal 4 console: {ver}')
        cap = self.expect('C', '@CAP')
        if ' cal4 ' not in cap + ' ':
            raise F35Error(f'capability cal4 missing: {cap}')
        par = parse_kv(self.expect('G', '@PAR'))
        ident = self.expect('N', '@ID')
        self.ident = dict(ver=ver, cap=cap, par=par, id=ident)
        return self.ident

    def env(self):
        try:
            return parse_kv(self.expect('U', '@ENV', 3.0))
        except F35Error as e:
            return dict(error=str(e))

    def params(self):
        return parse_kv(self.expect('G', '@PAR'))

    def apply(self, p, timeout=3.0):
        """Stage parameters (full set, so nothing is inherited) and wait until they are in force (stg=0)."""
        q = check_params(p)
        self.expect('S ' + ' '.join(f'{k}={q[k]}' for k in KEYS), '@OK staged')
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            cur = self.params()
            if cur.get('stg') == 0 and all(cur.get(k) == q[k] for k in KEYS):
                return cur
            self.wait(0.05)
        raise F35Error(f'parameters not applied: {cur}')

    def restore_defaults(self, timeout=5.0):
        """Not cancellable: K, then verify every default and that no run or change is pending."""
        if not self.ident:
            raise F35Error('refusing to restore an unidentified device')
        saved, self.cancel = self.cancel, None
        try:
            self.expect('K', '@OK stopped', timeout)
            end = time.monotonic() + timeout
            while time.monotonic() < end:
                cur = self.params()
                if cur.get('stg') == 0 and cur.get('run') == 0 and all(cur.get(k) == DEFAULTS[k] for k in KEYS):
                    return cur
                self.wait(0.05)
            raise F35Error(f'defaults not verified: {cur}')
        finally:
            self.cancel = saved

    def bind(self, id3, timeout=40.0):
        """USB identity bind: the aircraft must be power-cycled while the module sends A0 (operator step)."""
        if not re.fullmatch(r'[0-9A-Fa-f]{2} [0-9A-Fa-f]{2} [0-9A-Fa-f]{2}', id3):
            raise F35Error(f'identity must be "hh hh hh": {id3!r}')
        self.expect(f'I {id3}', '@OK bind', 3.0)
        res = None
        for line in self.lines(lambda l: l.startswith('@ID'), timeout):
            if line.startswith('@BIND'):
                res = line
        return dict(result=res, ok=bool(res and res.startswith('@BIND ok')), id=self.expect('N', '@ID'))

    # ---- runs
    def measure(self, p, n, acq=False, detached=False, timeout=None, settle_s=0.3):
        """One run (flight M or acquisition A) with parameters p; returns the parsed, validated result.
        The caller restores defaults afterwards (the bridge does so after every request)."""
        q = self.apply(p)
        # settle before measuring (as f35cal 3's settle_slots=64): a traversal change waits for a tour boundary, a power-state
        # change (K) for the next LISTEN, and the first slot after any change is not representative
        self.wait(settle_s)
        cmd = ('A ' if acq else 'M ') + str(n) + (' d' if detached else '')
        self.send(cmd)
        res = dict(params=q, n=n, kind='acq' if acq else 'flight', start=now(), stream=[], lines=[])
        timeout = timeout or (n * (0.016 if acq else SLOT_S) * 1.6 + 30)
        state = {'run': None}

        def until(l):
            return l.startswith('@HEND') or l.startswith('@ERR')

        for line in self.lines(until, timeout):
            if line.startswith('~'):
                res['stream'].append(line)
            else:
                res['lines'].append(line)
            if line.startswith('@RUN'):
                state['run'] = parse_kv(line).get('id')
            if line.startswith('@ERR'):
                raise F35Error(f'{cmd!r} rejected: {line}')
        res['end'] = now()
        parse_result(res)
        res['validity'] = validate(res)
        res['valid'] = not res['validity']
        return res


# ---- parsing and validation -----------------------------------------------------------------------------------------------
def parse_result(res):
    rep, hd, h, he = {}, {}, {}, {}
    for l in res['lines']:
        tag = l.split(' ', 1)[0]
        if tag == '@HD':
            _, name, nb, org, w = l.split()
            hd[name] = dict(n=int(nb), origin=int(org), width=int(w)); h[name] = [0] * int(nb)
        elif tag == '@H':
            f = l.split(); name, first = f[1], int(f[2])
            for j, v in enumerate(f[3:11]):
                if first + j < len(h.get(name, [])):
                    h[name][first + j] = int(v)
        elif tag == '@HE':
            _, name, tot = l.split(); he[name] = int(tot)
        elif tag.startswith('@'):
            rep[tag] = parse_kv(l)
            if tag == '@R2':
                m = re.search(r'id=([0-9A-F]{6}).*ch=([\d/]+)', l)
                if m:
                    rep[tag]['id'] = m.group(1); rep[tag]['ch'] = m.group(2)
    res['report'], res['hdef'], res['hist'], res['htot'] = rep, hd, h, he
    res['stream_n'] = len(res['stream'])
    del res['lines']
    return res


def validate(res):
    """Explicit validity list (empty = valid). Nothing is hidden: scheduler, console and safety events invalidate."""
    v, r, h = [], res['report'], res['hist']
    need = lambda c, m: None if c else v.append(m)
    for tag in ['@R0', '@R1', '@R2', '@R3', '@R18', '@R19', '@R20', '@R21', '@R22', '@R23', '@R24', '@R25', '@END']:
        need(tag in r, f'missing {tag}')
    if v:
        return v
    n = res['n']; R0, R3 = r['@R0'], r['@R3']
    need(R0['complete'] == 1, 'run not complete')
    for k in KEYS:
        need(r['@R1'].get(k) == res['params'][k], f'parameter {k} reported {r["@R1"].get(k)} != requested {res["params"][k]}')
    for name, tot in res['htot'].items():
        need(sum(h.get(name, [])) == tot, f'histogram {name} lines do not add up')
    need(set(res['hdef']) == set(res['htot']), 'histogram set incomplete')
    if res['kind'] == 'flight':
        need(R0['slots'] == n, f'slots {R0["slots"]} != {n}')
        need(R3['ok'] + R3['to'] == n, 'ok + to != slots')
        need(sum(r[f'@P{i}']['sch'] for i in range(8)) == n, 'per-position sums')
        if res['params']['I']:
            det = sum(sum(h.get(f'det_{c}', [])) for c in ('c1', 'c2', 'w1', 'w2', 's1', 's2'))
            need(det + r['@R19']['det_lo'] + r['@R19']['det_hi'] == R3['ok'], 'det histogram != detections')
            need(sum(h.get('per', [])) + r['@R18']['per_lo'] + r['@R18']['per_hi'] == n - 1, 'period histogram != slots - 1')
        if res['params']['G']:
            need(res['stream_n'] == n, f'raw stream {res["stream_n"]} lines != {n}')
    else:
        need(r['@R23']['n'] == n, f'A0 attempts {r["@R23"]["n"]} != {n}')
        need(r['@R23']['ok'] + r['@R23']['to'] == n, 'acq ok + to != n')
        need(r['@R23']['ack'] == 0, 'bind ACK during the A test (aircraft was on and in bind mode)')
    s = r['@R22']; c = r['@R21']; z = r['@R25']
    need(s['stall'] == 0, f'scheduler: {s["stall"]} waits > 30 ms (timer-wrap stall)')
    need(c['slack_bad'] == 0 and (c['slack_n'] == 0 or c['slack_min'] >= 300), f'console slack (min {c["slack_min"]}, bad {c["slack_bad"]})')
    need(c['drops'] == 0, f'{c["drops"]} output bytes dropped')
    need(z['sat'] == 0 and z['hbto'] == 0 and z['disc'] == 0, f'safety/saturation events {z}')
    if res['kind'] == 'flight':
        need(r['@R18']['per_gt30'] == 0, f'{r["@R18"]["per_gt30"]} SEND gaps > 30 ms')
    return v


# ---- the 14 Dec calibration console (f35cal 3, binary 733174ff...) for the A-B-A comparison ---------------------------------
LEGACY_VER = os.environ.get('F35CAL4_TEST_LEGACY_VER', '@VER f35cal 3 drv=current src=36d77b8 emu=3538f18')   # override: host simulator tests only
LEGACY_DEFAULTS = dict(W=125, P=95, D=600, R=700)


class LegacyConsole(Console):
    """Drives the unmodified 14 Dec console with its own protocol (S W= P= D= R=, M n, report, X histogram, K)."""

    def identify(self, timeout=35.0):
        self.ident = None
        end = time.monotonic() + timeout; ver = None
        while ver is None:
            try:
                ver = self.expect('V', '@VER', timeout=3.0)
            except F35Error:
                if time.monotonic() > end:
                    raise
        if not ver.startswith(LEGACY_VER):
            raise F35Error(f'not the 14 Dec console: {ver}')
        cap = self.expect('C', '@CAP')
        if ' cal3 ' not in cap + ' ':
            raise F35Error(f'capability cal3 missing: {cap}')
        self.ident = dict(ver=ver, cap=cap, par=parse_kv(self.expect('G', '@PAR')), id='(f35cal 3: identity from the radio RX number)', legacy=True)
        return self.ident

    def apply(self, p, timeout=3.0):
        q = dict(LEGACY_DEFAULTS); q.update({k: v for k, v in p.items() if k in 'WPDR'})
        if set(p) - set('WPDRO'):
            raise F35Error(f'f35cal 3 only takes W P D R: {p}')
        self.expect(f'S W={q["W"]} P={q["P"]} D={q["D"]} R={q["R"]}', '@OK staged')
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            cur = parse_kv(self.expect('G', '@PAR'))
            if cur.get('stg') == 0 and all(cur.get(k) == q[k] for k in 'WPDR'):
                return q
            self.wait(0.05)
        raise F35Error(f'parameters not applied: {cur}')

    def restore_defaults(self, timeout=5.0):
        if not self.ident:
            raise F35Error('refusing to restore an unidentified device')
        saved, self.cancel = self.cancel, None
        try:
            self.expect('K', '@OK stopped', timeout)
            end = time.monotonic() + timeout
            while time.monotonic() < end:
                cur = parse_kv(self.expect('G', '@PAR'))
                if cur.get('stg') == 0 and cur.get('run') == 0 and all(cur.get(k) == LEGACY_DEFAULTS[k] for k in 'WPDR'):
                    return cur
                self.wait(0.05)
            raise F35Error(f'defaults not verified: {cur}')
        finally:
            self.cancel = saved

    def measure(self, p, n, acq=False, detached=False, timeout=None, settle_s=0.3):
        if acq or detached:
            raise F35Error('f35cal 3: flight runs only')
        q = self.apply(p); self.wait(settle_s)
        self.send(f'M {n}')
        res = dict(params=q, n=n, kind='flight', legacy=True, start=now(), stream=[], lines=[])
        for line in self.lines(lambda l: l.startswith('@END') or l.startswith('@ERR'), timeout or n * SLOT_S * 1.6 + 30):
            res['lines'].append(line)
            if line.startswith('@ERR'):
                raise F35Error(f'M rejected: {line}')
        self.send('X')
        for line in self.lines(lambda l: l.startswith('@HEND') or l.startswith('@ERR'), 30):
            res['lines'].append(line)
        res['end'] = now()
        rep, hist = {}, {'c': [0] * 128, 'w': [0] * 128}
        for l in res['lines']:
            tag = l.split(' ', 1)[0]
            m = re.match(r'@H([cw])(\d+) (.*)', l)
            if m:
                vals = [int(x) for x in m.group(3).split()]
                for j, v in enumerate(vals):
                    hist[m.group(1)][int(m.group(2)) + j] = v          # line label = first bin index (bins of 8 us)
            elif tag.startswith('@'):
                rep[tag] = parse_kv(l)
        res['report'], res['hist8'] = rep, hist
        del res['lines']
        v = []
        r1, r0 = rep.get('@R1', {}), rep.get('@R0', {}); r20 = rep.get('@R20', {})
        if r0.get('slots') != n: v.append(f'slots {r0.get("slots")} != {n}')
        if r1.get('ok', 0) + r1.get('to', 0) != n: v.append('ok + to != slots')
        if any(r20.get(k, 1) for k in ('sat', 'hbto', 'disc', 'slack_bad')): v.append(f'safety/slack {r20}')
        if r0.get('W') != q['W']: v.append('W not in force')
        if sum(hist['c']) + sum(hist['w']) != r1.get('ok', -1): v.append('histogram != detections')
        res['validity'] = v; res['valid'] = not v
        return res


def open_console(port, rawlog=None):
    """f35cal 4 if present, else the 14 Dec f35cal 3 console (both strictly identified)."""
    con = Console(port, rawlog)
    try:
        con.identify(); return con
    except F35Error as e:
        if 'not an f35cal 4' not in str(e):
            raise
    con.close()
    con = LegacyConsole(port, rawlog); con.identify(); return con


# ---- CLI ---------------------------------------------------------------------------------------------------------------------
def main(argv):
    if len(argv) < 3:
        print(__doc__); return 2
    port, what = argv[1], argv[2]
    log = open(f'f35cal4_{datetime.datetime.now():%Y%m%d_%H%M%S}.log', 'w')
    con = Console(port, log)
    try:
        print(json.dumps(con.identify(), indent=1))
        if what == 'run':
            p = {k: int(v) for k, v in (a.split('=') for a in argv[4:])}
            try:
                res = con.measure(p, int(argv[3]))
                print(json.dumps({k: res[k] for k in ('params', 'n', 'valid', 'validity', 'report')}, indent=1))
            finally:
                print('restored:', con.restore_defaults())
        elif what == 'restore':
            print('restored:', con.restore_defaults())
    finally:
        con.close(); log.close()
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
