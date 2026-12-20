"""Shared host-side protocol for the F35 calibration console firmware (f35cal 3).

Used by f35cal.py (command line) and f35bridge.py (shared-folder bridge). Responsibilities:
  - serial transport with raw logging, bounded writes and cooperative cancellation (monotonic clock);
  - application heartbeat ("B" every second while waiting) so the firmware can reclaim a stalled host;
  - firmware identification (version, driver, source, XN297 driver commit, build time, capabilities);
  - strict parameter validation (same bounds as the firmware);
  - measurement runs with field-level and arithmetic report validation and histogram validation;
  - default restoration (K = stop + defaults, verified with G), only ever sent to an identified console;
  - summaries that keep drivers/builds separate, measure reply success per scheduled opportunity (selected pair and
    all positions) and check the scheduler against the absolute SEND deadline.
"""
import datetime, math, re, threading, time

try:
    import serial
except ImportError:          # pragma: no cover
    serial = None

FW_VERSION = 'f35cal 3'
FW_CAP = 'cal3'
DEFAULTS = dict(W=125, P=95, D=600, R=700)
PERIOD, GUARD = 3970, 700
HEARTBEAT_S = 1.0            # firmware reclaims experimental state after 756 slots (~3 s) without a command line
HBIN_US, HBINS = 8, 128
SLACK_MIN_US = 300
REPORT_FIELDS = {
    'R0': 'id slots run W P D R', 'R1': 'ok first to late xchk xmax', 'R2': 'xwait_sum xwait_max',
    'R3': 'n ok1 to min max mean', 'R4': 'n ok1 to min max mean', 'R5': 'sched win E S tq100 lqi',
    **{f'P{i}': 'ch sch win E S bad' for i in range(8)},
    'R14': 'per_min per_max per_off50', 'R15': 'con_max con_sum drops', 'R16': 'n ok to ack min max cmax',
    'R17': 'n max n20 mean', 'R18': 'n max n20 mean', 'R19': 'n max n20 mean',
    'R20': 'slack_min slack_n slack_bad disc hbto sat', 'END': 'id'}
REPORT_TAGS = [t for t in REPORT_FIELDS if t != 'END']


class F35Error(Exception):
    pass


class Cancelled(Exception):
    """Raised from inside any wait when the owner's cancel hook says stop (STOP file, max duration)."""


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def check_params(W, P, D, R):
    """Firmware bounds (F35_cal_valid); raises F35Error with the reason."""
    for k, v in dict(W=W, P=P, D=D, R=R).items():
        if not isinstance(v, int) or isinstance(v, bool):
            raise F35Error(f'{k} must be an integer, got {v!r}')
    if not 100 <= W <= 900: raise F35Error(f'W={W} outside 100..900')
    if not (P == 0 or 20 <= P <= 200): raise F35Error(f'P={P} must be 0 (spin) or 20..200')
    if not W <= D <= 1200: raise F35Error(f'D={D} must be W..1200')
    if not 200 <= R <= 1500: raise F35Error(f'R={R} outside 200..1500')
    if D + R + GUARD > PERIOD: raise F35Error(f'D+R={D + R} leaves less than {GUARD} us before the next SEND')
    return dict(W=W, P=P, D=D, R=R)


def parse_int_list(text):
    """'125,400,450' or '400:550:25' (inclusive) -> list of ints; strict."""
    out = []
    for part in str(text).split(','):
        part = part.strip()
        if re.fullmatch(r'\d{1,5}', part):
            out.append(int(part))
        elif re.fullmatch(r'\d{1,5}:\d{1,5}:\d{1,5}', part):
            a, b, s = map(int, part.split(':'))
            if s <= 0 or b < a or (b - a) // s > 200:
                raise F35Error(f'bad range {part}')
            out.extend(range(a, b + 1, s))
        else:
            raise F35Error(f'bad integer list element {part!r}')
    return out


def parse_kv(text, numeric=True):
    out = {}
    for w in text.split():
        if '=' in w:
            k, v = w.split('=', 1)
            out[k] = int(v) if numeric and re.fullmatch(r'-?\d+', v) else v
        else:
            out.setdefault('_', []).append(w)
    return out


class Console:
    def __init__(self, port, rawlog, baud=115200, timeout=0.2, write_timeout=1.0):
        if serial is None:
            raise F35Error('pyserial is required: py -m pip install pyserial')
        self.port = port
        kw = dict(baudrate=baud, timeout=timeout, write_timeout=write_timeout)
        try:
            self.s = serial.serial_for_url(port, **kw) if '://' in port else serial.Serial(port, **kw)   # DTR asserted
        except (serial.SerialException, OSError) as e:
            raise F35Error(f'cannot open {port}: {e}')
        self.raw = rawlog
        self.buf = b''
        self.ident = None            # set only after a successful identification; restoration is sent only then
        self.cancel = None           # callable raising Cancelled; checked on every read and wait
        self.lock = threading.Lock()
        self.last_tx = 0.0
        self.auto_heartbeat = True
        self.heartbeat_s = HEARTBEAT_S

    def close(self):
        try:
            self.s.close()
        except Exception:
            pass

    def _log(self, text):
        if self.raw:
            try:
                self.raw.write(f'{now()} {text}\n'); self.raw.flush()
            except ValueError:       # log closed by its owner: never let logging kill a restoration
                pass

    def send(self, cmd):
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9 =]{0,40}', cmd):
            raise F35Error(f'refusing malformed console command {cmd!r}')
        with self.lock:
            self._log(f'> {cmd}')
            try:
                self.s.write((cmd + '\n').encode('ascii'))
            except (serial.SerialTimeoutException, serial.SerialException, OSError) as e:
                raise F35Error(f'write to {self.port} failed or timed out: {e}')
            self.last_tx = time.monotonic()

    def heartbeat(self):
        """Keep the firmware's host watchdog fed; only for an identified console."""
        if self.ident and self.auto_heartbeat and time.monotonic() - self.last_tx >= self.heartbeat_s:
            self.send('B')

    def lines(self, until, timeout):
        end = time.monotonic() + timeout
        while True:
            if self.cancel:
                self.cancel()
            self.heartbeat()
            if time.monotonic() >= end:
                raise F35Error(f'timeout ({timeout:.0f} s) waiting for the calibration console')
            try:
                chunk = self.s.read(256)
            except (serial.SerialException, OSError) as e:
                raise F35Error(f'read from {self.port} failed: {e}')
            if not chunk:
                continue
            self.buf += chunk
            if len(self.buf) > 4096 and b'\n' not in self.buf:
                raise F35Error('no line structure in console output')
            while b'\n' in self.buf:
                raw, self.buf = self.buf.split(b'\n', 1)
                line = raw.decode('ascii', 'replace').strip()
                if not line:
                    continue
                self._log(line)
                yield line
                if until(line):
                    return

    def wait(self, seconds):
        """Cancellable, heart-beating wait (console output is logged and discarded)."""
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

    # ---- identification
    def identify(self, timeout=35.0, strict=True):
        """The module waits up to 30 s for the host after power-up. strict: refuse anything that is not an f35cal 3
        console with a known driver (no command but V, C, G is ever sent to an unidentified device)."""
        self.ident = None
        self.send('V')
        ident = {}
        for line in self.lines(lambda l: l.startswith('@BUILD'), timeout):
            if line.startswith('@VER'):
                kv = parse_kv(line[5:], numeric=False)       # an all-digit commit id must stay a string
                ident.update(version=' '.join(kv.get('_', [])), driver=kv.get('drv'), src=kv.get('src'), emu=kv.get('emu'))
            elif line.startswith('@BUILD'):
                ident['build'] = line[7:]
        if 'version' not in ident:
            raise F35Error(f'no @VER answer: not a calibration console ({ident})')
        if strict and (ident['version'] != FW_VERSION or ident.get('driver') not in ('current', 'legacy')
                       or not re.fullmatch(r'[0-9a-f]{7}', str(ident.get('src'))) or not re.fullmatch(r'[0-9a-f]{7}', str(ident.get('emu')))):
            raise F35Error(f'refusing: not an {FW_VERSION} calibration console with a known driver and source ({ident})')
        cap = self.expect('C', '@CAP')
        ident['caps'] = parse_kv(cap[5:]).get('_', [])
        if strict and FW_CAP not in ident['caps']:
            raise F35Error(f'refusing: capability {FW_CAP} not advertised ({cap})')
        ident['params'] = parse_kv(self.expect('G', '@PAR')[5:])
        ident['port'] = self.port
        ident['identity'] = f"{ident['version']}|{ident.get('driver')}|{ident.get('src')}|{ident.get('emu')}|{ident.get('build')}"
        if strict:
            self.ident = ident
        return ident

    # ---- safety
    def restore_defaults(self, timeout=5.0):
        """K = stop any run/report and stage the validated defaults; verify with G. Never sent to an unidentified device.
        Not cancellable (bounded by its own timeout)."""
        if not self.ident:
            raise F35Error('restoration not sent: device is not an identified calibration console')
        saved, self.cancel = self.cancel, None
        try:
            self.expect('K', '@OK stopped', timeout)
            self.wait(0.05)
            par = parse_kv(self.expect('G', '@PAR', timeout)[5:])
            if any(par.get(k) != v for k, v in DEFAULTS.items()) or par.get('stg') != 0 or par.get('run') != 0:
                raise F35Error(f'defaults not restored: {par}')
            return par
        finally:
            self.cancel = saved

    # ---- measurement
    def measure(self, W, P, D, R, slots, hist=False, settle_slots=64):
        if not self.ident:
            raise F35Error('not an identified calibration console')
        p = check_params(W, P, D, R)
        if not isinstance(slots, int) or isinstance(slots, bool) or not 1 <= slots <= 60000:
            raise F35Error(f'slots={slots} outside 1..60000')
        self.expect(f"S W={p['W']} P={p['P']} D={p['D']} R={p['R']}", '@OK staged')
        self.wait(settle_slots * PERIOD / 1e6)
        run = parse_kv(self.expect(f'M {slots}', '@RUN')[5:])
        rid = run.get('id')
        rep, t0 = {}, time.monotonic()
        for line in self.lines(lambda l: l.startswith('@END'), slots * PERIOD / 1e6 + 30):
            if line.startswith('@WARN'):
                raise F35Error(f'firmware safety event during run {rid}: {line}')
            if line.startswith('@'):
                tag, _, rest = line[1:].partition(' ')
                if tag in REPORT_FIELDS:
                    if tag in rep:
                        raise F35Error(f'duplicate report line @{tag} in run {rid}')
                    rep[tag] = parse_kv(rest)
        validate_report(rep, rid, slots, p)
        out = dict(report=rep, run_id=rid, params=p, slots=slots, seconds=round(time.monotonic() - t0, 2), utc=now(),
                   firmware=self.ident)
        if hist:
            out['hist'] = self.histogram(rid, slots, rep)
        return out

    def histogram(self, rid, slots, rep, timeout=30.0):
        self.send('X')
        h = {'cold': [None] * HBINS, 'warm': [None] * HBINS}
        hb = hend = None
        for line in self.lines(lambda l: l.startswith('@HEND'), timeout):
            if line.startswith('@HB'):
                hb = parse_kv(line[4:])
            elif line.startswith('@HEND'):
                hend = parse_kv(line[6:])
            elif re.match(r'@H[cw]\d', line):
                tag, *vals = line.split()
                cls = 'cold' if tag[2] == 'c' else 'warm'
                base = int(tag[3:])
                if base % 8 or base >= HBINS or len(vals) != 8 or not all(re.fullmatch(r'\d+', v) for v in vals):
                    raise F35Error(f'malformed histogram line {line!r}')
                for i, v in enumerate(vals):
                    if h[cls][base + i] is not None:
                        raise F35Error(f'histogram bin {cls}[{base + i}] reported twice')
                    h[cls][base + i] = int(v)
        if not hb or hb.get('id') != rid or hb.get('slots') != slots or not hend or hend.get('id') != rid:
            raise F35Error(f'histogram does not belong to run {rid} (head {hb}, end {hend})')
        validate_histogram(h, rep)
        return dict(bin_us=HBIN_US, run_id=rid, **h)


def validate_report(rep, rid, slots, params):
    """Every line present with every field; arithmetic consistency of the counters. Raises F35Error listing problems."""
    errs = []
    for tag, fields in REPORT_FIELDS.items():
        if tag not in rep:
            errs.append(f'missing @{tag}')
            continue
        for f in fields.split():
            if not isinstance(rep[tag].get(f), int):
                errs.append(f'@{tag} lacks integer field {f}')
    if errs:
        raise F35Error(f'incomplete report for run {rid}: ' + '; '.join(errs))
    r = lambda t, f: rep[t][f]
    def need(cond, msg):
        if not cond: errs.append(msg)
    need(r('END', 'id') == rid and r('R0', 'id') == rid, f"report ids {r('R0', 'id')}/{r('END', 'id')} != run {rid}")
    need(r('R0', 'slots') == slots, f"slots {r('R0', 'slots')} != requested {slots}")
    need(r('R0', 'run') == 0, 'run not complete')
    for k in 'WPDR':
        need(r('R0', k) == params[k], f"firmware ran {k}={r('R0', k)}, requested {params[k]}")
    ok, to, first = r('R1', 'ok'), r('R1', 'to'), r('R1', 'first')
    need(ok + to == slots, f'ok {ok} + to {to} != slots {slots}')
    need(first <= ok, f'first {first} > ok {ok}')
    need(r('R1', 'late') <= to, 'late completions exceed timeouts')
    need(r('R1', 'xmax') <= r('R1', 'xchk') and (r('R1', 'xchk') > 0 or r('R1', 'xmax') == 0), 'extra-check max/sum inconsistent')
    need(r('R2', 'xwait_max') <= r('R2', 'xwait_sum') or r('R2', 'xwait_sum') == 0 == r('R2', 'xwait_max'), 'extra-wait max/sum inconsistent')
    c, w = rep['R3'], rep['R4']
    need(c['n'] + w['n'] == slots, f"cold n {c['n']} + warm n {w['n']} != slots")
    need(c['ok1'] + w['ok1'] == first, 'class first-check successes != first')
    need(c['to'] + w['to'] == to, 'class timeouts != timeouts')
    for name, k in (('cold', c), ('warm', w)):
        done = k['n'] - k['to']
        need(0 <= k['ok1'] <= done, f'{name}: ok1 {k["ok1"]} outside 0..{done}')
        if done:
            need(k['min'] <= k['mean'] <= k['max'], f'{name}: min/mean/max {k["min"]}/{k["mean"]}/{k["max"]} inconsistent')
    pos = [rep[f'P{i}'] for i in range(8)]
    s5 = rep['R5']
    need(s5['sched'] == slots == sum(p['sch'] for p in pos), f"scheduled opportunities {s5['sched']} / sum {sum(p['sch'] for p in pos)} != slots")
    need(s5['win'] == ok == sum(p['win'] for p in pos), f"windows {s5['win']} / sum {sum(p['win'] for p in pos)} != completions {ok}")
    need(s5['E'] == sum(p['E'] for p in pos) and s5['S'] == sum(p['S'] for p in pos), 'reply totals != per-position sums')
    need(s5['tq100'] == ((s5['E'] + s5['S']) * 100 // s5['sched'] if s5['sched'] else 0), 'tq100 inconsistent')
    for i, p in enumerate(pos):
        need(abs(p['sch'] - slots / 8) <= 1, f"P{i}: {p['sch']} scheduled, expected {slots / 8:.1f}")
        need(p['E'] + p['S'] <= p['win'] <= p['sch'], f'P{i}: replies {p["E"] + p["S"]} / windows {p["win"]} / scheduled {p["sch"]} inconsistent')
    if slots > 1:
        need(r('R14', 'per_min') <= r('R14', 'per_max'), 'period min > max')
    need(r('R14', 'per_off50') <= slots, 'period outliers exceed slots')
    for t in ('R17', 'R18', 'R19'):
        need(r(t, 'n20') <= r(t, 'n') and (r(t, 'n') == 0 or r(t, 'mean') <= r(t, 'max')), f'@{t} lateness inconsistent')
    need(r('R17', 'n') <= slots + 1, 'more SEND lateness samples than slots')
    need(r('R18', 'n') <= slots + r('R1', 'xchk'), 'more poll callbacks than checks')
    need(r('R20', 'slack_n') <= slots + 1, 'more console services than slots')
    need(r('R20', 'slack_bad') <= r('R20', 'slack_n'), 'slack failures exceed services')
    need(r('R20', 'sat') == 0, f"counter saturation/format flag {r('R20', 'sat')}")
    need(r('R20', 'disc') == 0 and r('R20', 'hbto') == 0, 'host-loss or heartbeat safety fired during the run')
    if errs:
        raise F35Error(f'inconsistent report for run {rid}: ' + '; '.join(errs))


def validate_histogram(h, rep):
    errs = []
    for cls, tag in (('cold', 'R3'), ('warm', 'R4')):
        bins = h[cls]
        missing = [i for i, v in enumerate(bins) if v is None]
        if missing:
            errs.append(f'{cls}: bins {missing[:5]}{"..." if len(missing) > 5 else ""} missing')
            continue
        k = rep[tag]
        done = k['n'] - k['to']
        if sum(bins) != done:
            errs.append(f'{cls}: histogram sum {sum(bins)} != completions {done}')
        nz = [i for i, v in enumerate(bins) if v]
        if done and nz:
            lo, hi = min(k['min'] // HBIN_US, HBINS - 1), min(k['max'] // HBIN_US, HBINS - 1)
            if nz[0] != lo or nz[-1] != hi:
                errs.append(f'{cls}: occupied bins {nz[0]}..{nz[-1]} != min/max bins {lo}..{hi}')
    if errs:
        raise F35Error('inconsistent histogram: ' + '; '.join(errs))


def summarize(res):
    rep = res['report']
    slots = rep['R0']['slots']
    pos = [rep[f'P{i}'] for i in range(8)]
    valid = [p['E'] + p['S'] for p in pos]
    best = max(range(0, 8, 2), key=lambda i: valid[i] + valid[i + 1])
    pair_sched = pos[best]['sch'] + pos[best + 1]['sch']
    pair_win = pos[best]['win'] + pos[best + 1]['win']
    pair_ok = valid[best] + valid[best + 1]
    total_ok = sum(valid)
    cls = {}
    for name, tag in (('cold', 'R3'), ('warm', 'R4')):
        c = rep[tag]
        done = c['n'] - c['to']
        cls[name] = dict(n=c['n'], first_ok=c['ok1'], timeouts=c['to'], first_rate=round(c['ok1'] / c['n'], 4) if c['n'] else None,
                         det_min=c['min'] if done else None, det_max=c['max'] if done else None, det_mean=c['mean'] if done else None)
    late = {n: rep[t] for n, t in (('send', 'R17'), ('poll', 'R18'), ('listen', 'R19'))}
    fw = res.get('firmware') or {}
    return dict(identity=fw.get('identity'), driver=fw.get('driver'), **res['params'], slots=slots,
                first_rate=round(rep['R1']['first'] / slots, 4), first_ok=rep['R1']['first'], timeouts=rep['R1']['to'],
                late_tx=rep['R1']['late'], extra_checks=rep['R1']['xchk'], max_extra=rep['R1']['xmax'],
                cold=cls['cold'], warm=cls['warm'], tq100=rep['R5']['tq100'], sched=rep['R5']['sched'], windows=rep['R5']['win'],
                # all positions: total valid replies per scheduled slot (what TQly sees), and where they came from
                valid_total=total_ok, valid_per_sched=round(total_ok / rep['R5']['sched'], 4),
                valid_by_position=valid, bad_by_position=[p['bad'] for p in pos], channel_by_position=[p['ch'] for p in pos],
                # selected pair (the pair with most replies in this run): rate per scheduled opportunity, and what it omits
                tel_positions=[best, best + 1], tel_sched=pair_sched, tel_windows=pair_win, tel_valid=pair_ok,
                tel_success=round(pair_ok / pair_sched, 4) if pair_sched else None,
                tel_success_per_window=round(pair_ok / pair_win, 4) if pair_win else None,
                valid_outside_pair=total_ok - pair_ok,
                period=[rep['R14']['per_min'], rep['R14']['per_max']], period_off50=rep['R14']['per_off50'],
                console_max_us=rep['R15']['con_max'], drops=rep['R15']['drops'],
                slack_min=rep['R20']['slack_min'], slack_n=rep['R20']['slack_n'], slack_bad=rep['R20']['slack_bad'],
                disc=rep['R20']['disc'], hbto=rep['R20']['hbto'], lateness=late)


def scheduler_ok(s, max_send_late=30):
    """The calibration interface must not disturb the scheduler. Slack is measured by the firmware against the absolute
    next-SEND deadline (SEND lateness included); no sample, a non-positive sample or < 300 us is a failure."""
    problems = []
    if s['period_off50']: problems.append(f"{s['period_off50']} SEND periods off by >50 us")
    if s['slots'] > 1 and (s['period'][0] < PERIOD - 50 or s['period'][1] > PERIOD + 50): problems.append(f"period {s['period']}")
    if s['lateness']['send']['max'] > max_send_late: problems.append(f"SEND late by {s['lateness']['send']['max']} us")
    if s['slack_n'] == 0: problems.append('no console slack samples')
    if s['slack_bad']: problems.append(f"{s['slack_bad']} console services ended at/after the next SEND deadline")
    if s['slack_n'] and s['slack_min'] < SLACK_MIN_US: problems.append(f"slack {s['slack_min']} us before the SEND deadline")
    if s['drops']: problems.append(f"{s['drops']} console bytes dropped")
    return problems


def wilson_low(k, n, z=1.96):
    if not n:
        return 0.0
    p = k / n
    return (p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (1 + z * z / n)


def analyze(results, min_class=30, out=print):
    """Group by (firmware identity, W, P, D, R); drivers and builds are never pooled."""
    groups = {}
    for res in results:
        s = summarize(res)
        key = (s['identity'], s['W'], s['P'], s['D'], s['R'])
        g = groups.setdefault(key, dict(runs=0, slots=0, first=0, to=0, sched=0, valid=0, pair_sched=0, pair_ok=0, outside=0,
                                        pairs=set(), cold_n=0, cold_ok=0, warm_n=0, warm_ok=0, det_min=None, det_max=None,
                                        sched_problems=[]))
        g['runs'] += 1; g['slots'] += s['slots']; g['first'] += s['first_ok']; g['to'] += s['timeouts']
        g['sched'] += s['sched']; g['valid'] += s['valid_total']; g['pair_sched'] += s['tel_sched']; g['pair_ok'] += s['tel_valid']
        g['outside'] += s['valid_outside_pair']; g['pairs'].add(tuple(s['tel_positions']))
        g['cold_n'] += s['cold']['n']; g['cold_ok'] += s['cold']['first_ok']; g['warm_n'] += s['warm']['n']; g['warm_ok'] += s['warm']['first_ok']
        for c in ('cold', 'warm'):
            if s[c]['det_min'] is not None:
                g['det_min'] = s[c]['det_min'] if g['det_min'] is None else min(g['det_min'], s[c]['det_min'])
                g['det_max'] = s[c]['det_max'] if g['det_max'] is None else max(g['det_max'], s[c]['det_max'])
        g['sched_problems'] += scheduler_ok(s)
    verdicts = {}
    for ident in sorted({k[0] for k in groups}):
        out(f'\n=== firmware {ident}')
        out('W    P   D    R    runs slots  first  cold_first(n)     warm_first(n)    to    valid/sched (95% low)  pair/sched  outside  pairs   detect     scheduler')
        rows = []
        for key in sorted(k for k in groups if k[0] == ident):
            g = groups[key]
            vr = g['valid'] / g['sched'] if g['sched'] else 0.0
            pr = g['pair_ok'] / g['pair_sched'] if g['pair_sched'] else 0.0
            cf = f"{g['cold_ok'] / g['cold_n']:.4f}({g['cold_n']})" if g['cold_n'] >= min_class else f"-({g['cold_n']})"
            wf = f"{g['warm_ok'] / g['warm_n']:.4f}({g['warm_n']})" if g['warm_n'] >= min_class else f"-({g['warm_n']})"
            row = dict(key=key, first=g['first'] / g['slots'], cold=(g['cold_ok'], g['cold_n']), warm=(g['warm_ok'], g['warm_n']),
                       to=g['to'] / g['slots'], vr=vr, vrl=wilson_low(g['valid'], g['sched']), g=g)
            rows.append(row)
            pairs = ','.join(f'{a}{b}' for a, b in sorted(g['pairs']))
            out(f"{key[1]:<4} {key[2]:<3} {key[3]:<4} {key[4]:<4} {g['runs']:<4} {g['slots']:<6} {row['first']:.4f} {cf:<17} {wf:<16} "
                f"{g['to']:<5} {vr:.4f} ({row['vrl']:.4f})       {pr:.4f}      {g['outside']:<7}  {pairs:<7} {g['det_min']}..{g['det_max']}  "
                f"{'OK' if not g['sched_problems'] else 'PROBLEM: ' + '; '.join(sorted(set(g['sched_problems'])))[:60]}")
            if len(g['pairs']) > 1 or g['outside']:
                out(f"     note: replies at more than one position pair ({pairs}; {g['outside']} outside the selected pair) - check for channel changes")
        ref = next((r for r in rows if r['key'][1:] == tuple(DEFAULTS.values())), None)
        if ref is None:
            out('no validated-default reference runs for this firmware: no recommendation')
            continue
        se = math.sqrt(max(ref['vr'] * (1 - ref['vr']), 1e-9) / max(1, ref['g']['sched']))

        def acceptable(r):
            co, cn = r['cold']; wo, wn = r['warm']
            class_ok = (cn < min_class or co / cn >= 0.999) and (wn < min_class or wo / wn >= 0.999)
            return (r['key'][2] != 0 and r['first'] >= 0.999 and class_ok and r['to'] <= ref['to'] + 0.001
                    and r['vr'] >= ref['vr'] - 2 * se and not r['g']['sched_problems'])
        cands = [r for r in rows if acceptable(r)]
        out(f"reference (defaults): {ref['vr']:.4f} valid replies per scheduled slot over {ref['g']['sched']} slots, timeout rate {ref['to']:.4f}")
        if cands:
            best = min(cands, key=lambda r: (r['key'][1], r['key'][2]))
            verdicts[ident] = dict(W=best['key'][1], P=best['key'][2], D=best['key'][3], R=best['key'][4])
            out(f"shortest first-check wait meeting first-check >= 0.999 overall and per class (n >= {min_class}), no extra timeouts, "
                f"total valid replies per scheduled slot within 2 sigma of the reference and a clean scheduler: W={best['key'][1]} "
                f"(P={best['key'][2]} D={best['key'][3]} R={best['key'][4]})")
        else:
            out('no configuration met all criteria')
        for r in rows:
            if r['key'][2] == 0:
                out(f"spin W={r['key'][1]}: detection (~completion) {r['g']['det_min']}..{r['g']['det_max']} us after SEND")
    return verdicts
