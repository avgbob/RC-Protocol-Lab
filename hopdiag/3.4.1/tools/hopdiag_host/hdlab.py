#!/usr/bin/env python3
"""hdlab: computer-controlled F35 hop diagnostic (HOPDIAG3.2 USB build), for closed-loop experiments.

The STM32 keeps all RF timing and the experiment state machine; this module only sends commands over the module's
native USB serial port and records everything it receives. It does not need the radio script, sensors, GVs or mixes.
The radio must still run the model (it feeds the module's channels, and its throttle stick is the safety interlock).

Layers
  Link        transport (pyserial port, or the simulator), reader thread, raw log of every line, checksummed commands
              with acknowledgement and retransmission (the firmware acknowledges a repeated sequence number again
              without executing it twice).
  HopDiag     the firmware's commands: status, set, start/stop/reset, bind, INIT (with human confirmation), dump.
  Experiment  one bounded, cancellable run: configuration -> start -> wait -> machine-readable result with explicit
              validity, saved with its raw lines under lab/<investigation>/<NNN-name>/.
  Journal     append-only record of every run and every adaptive decision (why this experiment, which models it
              separates, exploratory or confirmatory, the multiplicity budget).
  Selector    picks the next experiment by how many still-plausible receiver models it would separate per minute;
              models are only eliminated by confirmatory runs, never by the exploratory run that suggested them.

Human steps (power cycling the aircraft, confirming motors are disconnected, watching the servos) are requested
through the `ask` callback; nothing proceeds past them without an answer.
"""
import datetime, json, os, queue, re, threading, time

MODES = {'LIVE': 0, 'A': 1, 'B': 2, 'C': 3, 'D': 4, 'E': 5, 'T': 6, 'F': 7, 'X': 8, 'S': 9, 'M': 10, 'P': 11}
ROW_CH = {0: (12, 27, 42, 57), 1: (15, 30, 45, 61), 2: (18, 33, 49, 65), 3: (21, 36, 52, 68), 4: (24, 39, 55, 71)}
ROW_OF = {'92': 4, 'B1': 0, '8E': 0, '94': 1, '95': 2, '91': 3, '97': 4, '93': 0, '8F': 1, '90': 2, '96': 3}   # IDENTITY_MATRIX.md
IDENTS = {'OWN': 0, '92': 1, 'B1': 2, '8E': 3, '94': 4, '95': 5, '91': 6, '97': 7, '93': 8, '8F': 9, '90': 10, '96': 11, 'REFS': 12, 'CUST': 13}   # 3.4: CUST = IDENT3 bytes (12 stays REFS)
VERDICTS = {0: 'NONE', 1: 'A_VALIDATED', 2: 'A_GENERIC', 3: 'A_NOTVAL_EQUIV', 4: 'A_NOTVAL_INCONCL', 5: 'A_INVALID',
            6: 'B_FAV_PARITY', 7: 'B_FAV_ROW', 8: 'B_NEITHER', 9: 'B_INCONCL', 10: 'B_INVALID', 11: 'DIFF', 12: 'EQUIV',
            13: 'INCONCL', 14: 'INVALID', 15: 'X_RESP', 16: 'X_NONE', 17: 'X_INCONCL', 18: 'X_INVALID', 19: 'M_FACTORY',
            20: 'M_CONTRA', 21: 'M_GENERIC', 22: 'M_NOSIG', 23: 'M_INCONCL', 24: 'M_INVALID', 25: 'M_DIR_ASC', 26: 'M_DIR_DESC',
            27: 'S_IDDEP', 28: 'S_GENERIC', 29: 'S_EQUIV', 30: 'S_INCONCL', 31: 'S_INVALID', 32: 'SR_SEE_HOST_ANALYSIS'}
T_FIELDS = ('idx ident kind cond round pass attempt order rot timing ch0 anchor succ lock phchg outage gaps4 pidx pideval lat '
            'chg ovr txto resid reason migr ref_anchor win nE nS nbad supp xt xr xw xrep xbad xoa_w xoa_rep sw srep mode xsup '
            'pay act0 act1 stick_chg ele_chg thr_max hubf').split()
REASON = ['ok', 'OVR', 'TXTO', 'OBS', 'SHARE', 'ABORT', 'MIGR']


class LabError(Exception):
    pass


class Cancelled(LabError):
    pass


def xor_ok(line):
    s = line.rfind('*')
    if s < 0: return False
    x = 0
    for ch in line[:s]: x ^= ord(ch)
    return line[s + 1:s + 3].upper() == f'{x:02X}'


# ------------------------------------------------------------------------------------------------ transport
class SerialPort:
    def __init__(self, port, baud=115200):
        import serial
        self.s = serial.serial_for_url(port, baudrate=baud, timeout=0.05) if '://' in port else serial.Serial(port, baud, timeout=0.05)
    def read(self): return self.s.read(4096)
    def write(self, b): self.s.write(b)
    def now(self): return time.monotonic()
    def sleep(self, t): time.sleep(t)
    def close(self): self.s.close()


class SimPort:
    """The firmware core in the host simulator (tools/hopdiag_sim/libhdsim.so), driven like the real port. Simulated time
    advances 20 ms per read; now() is simulated time, so bounded waits behave as on the bench but run fast."""
    def __init__(self, lib_path, seed=1, model=0, effect=0.0, p_base=0.81):
        import ctypes
        self.ct = ctypes
        L = self.L = ctypes.CDLL(lib_path)
        L.sim_init.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double,
                               ctypes.c_int, ctypes.c_double, ctypes.c_double, ctypes.c_double]
        L.sim_step.argtypes = [ctypes.c_int, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16, ctypes.POINTER(ctypes.c_uint32), ctypes.c_int]
        L.sim_host.argtypes = [ctypes.c_char_p, ctypes.c_int]
        L.sim_init(seed, model, effect, p_base, 0.0, 0.97, 60, 0.0, 0.0, 0.0)
        L.sim_memlog(1)
        self.buf = (ctypes.c_uint32 * 4096)(); self.out = ctypes.create_string_buffer(1 << 20); self.t = 0.0
        self.thr = 204; self.lock = threading.Lock()
    def read(self):
        with self.lock:
            self.L.sim_step(20, 1024, 1024, 1024, self.thr, self.buf, 4096); self.t += 0.02
            n = self.L.sim_logread(self.out, len(self.out))
            return self.out.raw[:n]
    def write(self, b):
        with self.lock: self.L.sim_host(b, len(b))
    def now(self): return self.t
    def sleep(self, t):
        end = self.t + t
        while self.t < end: time.sleep(0.0005)
    def close(self): pass


# ------------------------------------------------------------------------------------------------ link
class Link:
    def __init__(self, port, raw_path):
        self.p = port; self.raw = open(raw_path, 'a', buffering=1)
        self.lines = queue.Queue(); self.subs = []; self.stop = False
        self.seq = int(time.time()) % 50000 + 1; self.acks = {}; self.ack_cv = threading.Condition()
        self.stats = {'lines': 0, 'bad_checksum': 0, 'seq_gaps': 0}; self._last = None
        self.th = threading.Thread(target=self._reader, daemon=True); self.th.start()

    def _reader(self):
        buf = b''
        while not self.stop:
            try: chunk = self.p.read()
            except Exception as e:
                self.raw.write(f'# {datetime.datetime.utcnow().isoformat()} read error {e}\n'); time.sleep(0.2); continue
            if not chunk: continue
            buf += chunk
            while b'\n' in buf:
                raw, buf = buf.split(b'\n', 1)
                line = raw.decode('ascii', 'replace').strip()
                if not line: continue
                self.raw.write(f'{datetime.datetime.utcnow().isoformat()} {line}\n')
                self.stats['lines'] += 1
                if not xor_ok(line): self.stats['bad_checksum'] += 1; continue
                f = line[:line.rfind('*')].split(',')
                try:
                    s = int(f[1])
                    if self._last is not None and s != (self._last + 1) % 65536: self.stats['seq_gaps'] += 1
                    self._last = s
                except (ValueError, IndexError): pass
                if f[0] == 'Z' and len(f) >= 4:
                    with self.ack_cv:
                        self.acks[int(f[2])] = (f[3] == 'OK', ','.join(f[4:])); self.ack_cv.notify_all()
                for q in list(self.subs): q.put(f)

    def subscribe(self):
        q = queue.Queue(); self.subs.append(q); return q

    def unsubscribe(self, q):
        if q in self.subs: self.subs.remove(q)

    def command(self, text, timeout=2.0, retries=3):
        """send '<seq> TEXT*XX', wait for the acknowledgement; retransmit the same seq on timeout (executed once)"""
        if not re.fullmatch(r'[A-Z_0-9]+( [A-Za-z0-9_]+){0,4}', text): raise LabError(f'malformed command {text!r}')
        self.seq = self.seq % 65535 + 1; seq = self.seq
        body = f'{seq} {text}'; x = 0
        for ch in body: x ^= ord(ch)
        msg = f'{body}*{x:02X}\n'.encode()
        for attempt in range(retries + 1):
            self.raw.write(f'# {datetime.datetime.utcnow().isoformat()} > {msg.decode().strip()}\n')
            self.p.write(msg)
            end = self.p.now() + timeout
            while self.p.now() < end:
                with self.ack_cv:
                    if seq in self.acks: return self.acks.pop(seq)
                self.p.sleep(0.01)
        raise LabError(f'no acknowledgement for {text!r} after {retries + 1} attempts')

    def close(self):
        self.stop = True; self.th.join(1); self.p.close(); self.raw.close()


# ------------------------------------------------------------------------------------------------ firmware commands
class HopDiag:
    def __init__(self, link, ask=None, notify=None):
        self.k = link; self.ask = ask or (lambda q: input(q + ' ')); self.notify = notify or (lambda m: print('[notify]', m))

    def _ok(self, text, **kw):
        ok, det = self.k.command(text, **kw)
        if not ok: raise LabError(f'{text}: {det}')
        return det

    def ping(self): return self._ok('PING')

    def status(self, timeout=3.0):
        q = self.k.subscribe()
        try:
            self._ok('STATUS'); end = self.k.p.now() + timeout
            while self.k.p.now() < end:
                try: f = q.get(timeout=0.05)
                except queue.Empty: continue
                if f[0] == 'J':
                    return {kv.split('=', 1)[0]: _num(kv.split('=', 1)[1]) for kv in f[2:] if '=' in kv}
            raise LabError('no status line')
        finally: self.k.unsubscribe(q)

    def set(self, **cfg):
        for k, v in cfg.items():
            if k == 'mode' and isinstance(v, str): v = MODES[v]
            if k == 'ident' and isinstance(v, str): v = IDENTS[v]
            self._ok(f'SET {k} {int(v)}')

    def start(self): return self._ok('START')
    def stop(self): return self._ok('STOP')
    def reset(self): return self._ok('RESET')
    def retry(self): return self._ok('RETRY')
    def own(self): return self._ok('OWN')
    def bind(self, ident): return self._ok(f'BIND {IDENTS[ident] if isinstance(ident, str) else int(ident)}')
    def tours(self, on): return self._ok(f'TOURS {1 if on else 0}')
    def dump(self): return self._ok('DUMP')
    def act(self, yes): return self._ok('ACT YES' if yes else 'ACT NO')
    # 3.4
    def ident3(self, id0, id1, id2):
        self.cust = (id0, id1, id2); return self._ok(f'IDENT3 {id0:02X} {id1:02X} {id2:02X}')
    def sr(self, cutlen=504, phase=0, probe=0, gapms=0): return self._ok(f'SR {int(cutlen)} {int(phase)} {int(probe)} {int(gapms)}')
    def tmap(self, k0, k1, k2, k3): return self._ok(f'TMAP {int(k0)} {int(k1)} {int(k2)} {int(k3)}')
    # 3.4.1: hop-row override for the custom identity (0..4, or 'A' = derived). Identity bytes and address unchanged.
    def row(self, r):
        r = str(r).upper(); det = self._ok(f'ROW {r}')
        self.row_ovr = None if r == 'A' else int(r); return det

    def expected_row(self, name):
        """row the module transmits for this identity: the override for CUST when set, else (id0 + id2) % 5 with the
        sum wrapped to 8 bits as the firmware computes it"""
        if name == 'CUST' and getattr(self, 'cust', None):
            if getattr(self, 'row_ovr', None) is not None: return self.row_ovr
            return ((self.cust[0] + self.cust[2]) & 0xFF) % 5
        return ROW_OF.get(name)

    def bind_identity(self, ident, tries=2, ack_wait=12.0, verify_s=10.0, confirm_throttle=True):
        """select a NEW identity, then have a person power-cycle the aircraft while the module is binding. An A0
        acknowledgement alone is not success: the result needs post-bind replies on the identity's expected hop row
        (replies are only received on that identity's flight address). Activation is reset by the power cycle (the
        firmware logs act=not activated 'bind'). Returns a dict with ok, reasons and the evidence."""
        code = IDENTS[ident] if isinstance(ident, str) else int(ident)
        name = next((k for k, v in IDENTS.items() if v == code), str(code))
        er = self.expected_row(name); exp = set(ROW_CH[er]) if er is not None else None
        out = dict(ident=name, expected_row=sorted(exp) if exp else 'own (from module)', attempts=[])
        try: self.stop()
        except LabError: pass
        # after a bind the firmware acquires and continues with the configured mode: make that a harmless LIVE on the target
        self.set(mode='LIVE', ident=code, comp=1)
        for att in range(1, tries + 1):
            q = self.k.subscribe(); rec = dict(attempt=att)
            try:
                self._ok(f'BIND {code}')
                self.notify(f'module is binding identity {name} (A0 bind packets until the aircraft answers)')
                ans = self.ask(f'IDENTITY {name}: UNPLUG the aircraft battery, wait 5 s, PLUG it back in. The MOTORS must be '
                               f'PHYSICALLY DISCONNECTED (the module will send its own small throttle step to confirm the '
                               f'binding). Do not touch the radio. Type YES and press Enter:')
                if ans.strip().upper() != 'YES':
                    rec['result'] = 'operator did not confirm (no YES)'; out['attempts'].append(rec); break
                t_enter = time.monotonic(); acks = []
                # bind ACKs that arrived before Enter came from the aircraft still running the old identity: rebind once
                while True:
                    try: f = q.get_nowait()
                    except queue.Empty: break
                    if f[0] == 'B' and len(f) >= 7 and f[6] == 'ack': acks.append('before power cycle')
                if acks:
                    rec['stale_ack'] = True
                    while True:                       # drop anything still queued from the first bind
                        try: q.get_nowait()
                        except queue.Empty: break
                    try: self.stop()
                    except LabError: pass
                    self._ok(f'BIND {code}')
                fresh = False; seen_req = not acks; end = time.monotonic() + ack_wait
                while time.monotonic() < end:
                    try: f = q.get(timeout=0.2)
                    except queue.Empty: continue
                    if f[0] == 'B' and len(f) >= 7 and f[6] == 'req': seen_req = True
                    if f[0] == 'B' and len(f) >= 8 and f[6] == 'ack' and seen_req: fresh = True; rec['ack_cycles'] = _num(f[7]); break
                rec['ack_after_power_cycle'] = fresh
                if not fresh: rec['result'] = 'no bind ACK after the power cycle'; out['attempts'].append(rec); continue
                time.sleep(1.0)
                try: self.stop()
                except LabError: pass
                # binding confirmation: module-generated throttle step (3.3 INIT AUTO), motors confirmed disconnected above
                if confirm_throttle and _fw_at_least(self.ping(), 3, 3):
                    self._ok('MOTORS_DISCONNECTED CONFIRMED')
                    ok_i, det_i = self.k.command('INIT AUTO')
                    rec['init_auto'] = det_i if ok_i else f'refused: {det_i}'
                    time.sleep(2.0)
                # verification: neutral LIVE on that identity, replies counted per transmitted channel
                self.set(mode='LIVE', ident=code, comp=1); self.start()
                tx_set = set(); rep = {}; nwin = 0; acq = None; end = time.monotonic() + verify_s
                while time.monotonic() < end:
                    try: f = q.get(timeout=0.2)
                    except queue.Empty: continue
                    if f[0] == 'A' and len(f) >= 10: acq = f[1:]
                    if f[0] == 'W' and len(f) > 18:
                        tx = f[11].split('/'); code_s = f[14]
                        for i in range(min(8, len(tx), len(code_s))):
                            if tx[i] == '0': continue
                            tx_set.add(int(tx[i])); nwin += 1
                            if code_s[i] in 'es': rep[int(tx[i])] = rep.get(int(tx[i]), 0) + 1
                try: self.stop()
                except LabError: pass
                self._ok('SET comp 0')
                nrep = sum(rep.values())
                rec.update(tx_channels=sorted(tx_set), replies_by_channel=rep, windows=nwin, acquisition=acq)
                bad = []
                if exp is not None and tx_set != exp: bad.append(f'transmitted row {sorted(tx_set)} is not the expected {sorted(exp)}')
                if nrep < 30: bad.append(f'only {nrep} post-bind replies in {verify_s:.0f} s (need >= 30)')
                if exp is not None and any(c not in exp for c in rep): bad.append('replies outside the expected row')
                rec['result'] = 'VERIFIED' if not bad else '; '.join(bad)
                out['attempts'].append(rec)
                if not bad:
                    out['ok'] = True
                    out['activation'] = ('power cycle reset it; module throttle step sent (INIT AUTO): binding confirmation, '
                                         'surfaces not checked') if 'init_auto' in rec else 'reset by the power cycle (not activated)'
                    self.notify(f'identity {name} VERIFIED: {nrep} replies on {sorted(rep)}; activation reset')
                    return out
            finally: self.k.unsubscribe(q)
        out['ok'] = False
        self.notify(f'identity {name} NOT verified: ' + '; '.join(a.get('result', '?') for a in out['attempts']))
        return out

    def _live_count(self, q, seconds, row=None):
        """neutral LIVE for `seconds`: transmitted channel set, replies per channel, windows, F records seen. With `row`,
        tours count only after the F record showing that row in force (earlier queued tours are ignored)."""
        while True:
            try: q.get_nowait()
            except queue.Empty: break
        self.start(); tx_set = set(); rep = {}; nwin = 0; frec = []; armed = row is None; end = time.monotonic() + seconds
        while time.monotonic() < end:
            try: f = q.get(timeout=0.2)
            except queue.Empty: continue
            if f[0] == 'F':
                frec.append(f[1:])
                if row is not None and len(f) > 10 and f[10] == str(row): armed = True
            if not armed: continue
            if f[0] == 'W' and len(f) > 18:
                tx = f[11].split('/'); cs = f[14]
                for i in range(min(8, len(tx), len(cs))):
                    if tx[i] == '0': continue
                    tx_set.add(int(tx[i])); nwin += 1
                    if cs[i] in 'es': rep[int(tx[i])] = rep.get(int(tx[i]), 0) + 1
        try: self.stop()
        except LabError: pass
        return dict(tx_channels=sorted(tx_set), replies_by_channel=rep, replies=sum(rep.values()), windows=nwin, F=frec[-1] if frec else None)

    def bind_rows(self, rows, block_s=10.0, cycles=2, ack_wait=12.0, pre_s=6.0):
        """3.4.1 row discrimination for the custom identity (IDENT3 first): ONE bind with ONE aircraft power cycle, then
        blocks alternating the candidate rows (rows[0], rows[1], ... repeated `cycles` times) in the same bound receiver
        state. Each block: ROW r, module throttle step (INIT AUTO; motors confirmed disconnected by the operator at the
        start), neutral LIVE for block_s, replies counted per transmitted channel. No rebind between blocks. A row is
        'responding' when a block on it has >= 30 replies, all on its channels. The procedure decides nothing beyond that."""
        if not getattr(self, 'cust', None): raise LabError('IDENT3 first')
        rows = [int(r) for r in rows]; code = IDENTS['CUST']
        out = dict(identity='%02X %02X %02X' % self.cust, rows=rows, block_s=block_s, cycles=cycles, blocks=[])
        q = self.k.subscribe()
        try:
            try: self.stop()
            except LabError: pass
            self.row(rows[0]); self.set(mode='LIVE', ident=code, comp=1)
            self._ok(f'BIND {code}')
            ans = self.ask(f'IDENTITY {out["identity"]} (row test {rows}): UNPLUG the aircraft battery, wait 5 s, PLUG it back in. '
                           f'MOTORS must be PHYSICALLY DISCONNECTED: the module will send up to {len(rows) * cycles} small throttle '
                           f'steps (one per block). Do not touch the radio. Type YES and press Enter:')
            if ans.strip().upper() != 'YES': out['result'] = 'operator did not confirm'; return out
            acks = []
            while True:
                try: f = q.get_nowait()
                except queue.Empty: break
                if f[0] == 'B' and len(f) >= 7 and f[6] == 'ack': acks.append(f)
            if acks:                                    # ACK from before the power cycle: rebind once
                out['stale_ack'] = True
                try: self.stop()
                except LabError: pass
                self._ok(f'BIND {code}')
            fresh = None; end = time.monotonic() + ack_wait
            while time.monotonic() < end:
                try: f = q.get(timeout=0.2)
                except queue.Empty: continue
                if f[0] == 'B' and len(f) >= 9 and f[6] == 'ack': fresh = f; break
            out['bind_ack'] = bool(fresh)
            if fresh: out['bind_record'] = dict(id0=fresh[4], id1=fresh[8], id2=fresh[5], ack_cycles=_num(fresh[7]))
            if not fresh: out['result'] = 'no bind ACK after the power cycle (says nothing about either row)'; return out
            time.sleep(1.0)
            for c in range(cycles):
                for r in rows:
                    try: self.stop()
                    except LabError: pass
                    blk = dict(cycle=c, row=r, row_ack=self.row(r)); exp = set(ROW_CH[r])
                    # telemetry BEFORE the throttle step (throttle is not assumed necessary), then after it
                    self.set(mode='LIVE', ident=code, comp=1)
                    blk['pre'] = self._live_count(q, pre_s, row=r)
                    try: self.stop()
                    except LabError: pass
                    self._ok('MOTORS_DISCONNECTED CONFIRMED')
                    ok_i, det_i = self.k.command('INIT AUTO'); blk['init_auto'] = det_i if ok_i else f'refused: {det_i}'
                    time.sleep(2.0)
                    self.set(mode='LIVE', ident=code, comp=1)
                    blk['post'] = self._live_count(q, block_s, row=r)
                    for ph in ('pre', 'post'):
                        d = blk[ph]; d['transmitted_row_ok'] = set(d['tx_channels']) == exp
                        d['replies_off_row'] = sum(v for ch, v in d['replies_by_channel'].items() if ch not in exp)
                    blk['valid'] = blk['pre']['transmitted_row_ok'] and blk['post']['transmitted_row_ok']
                    n = blk['pre']['replies'] + blk['post']['replies']
                    blk['responding'] = blk['valid'] and n >= 30 and blk['pre']['replies_off_row'] == 0 and blk['post']['replies_off_row'] == 0
                    blk['silent'] = blk['valid'] and n < 5
                    out['blocks'].append(blk)
                    self.notify(f'row {r}: {blk["pre"]["replies"]} replies before / {blk["post"]["replies"]} after the throttle step')
            # four outcomes; a row counts as responding / silent only if every one of its valid blocks agrees
            def verdict(r):
                b = [x for x in out['blocks'] if x['row'] == r and x['valid']]
                if b and all(x['responding'] for x in b): return 'responds'
                if b and all(x['silent'] for x in b): return 'silent'
                return 'mixed_or_invalid'
            v = {r: verdict(r) for r in rows}; out['row_verdicts'] = v
            if len(rows) == 2:
                ra, rb = rows[0], rows[1]
                if v[ra] == 'responds' and v[rb] == 'silent': out['outcome'] = f'ONLY_A (row {ra})'
                elif v[rb] == 'responds' and v[ra] == 'silent': out['outcome'] = f'ONLY_B (row {rb})'
                elif v[ra] == 'responds' and v[rb] == 'responds': out['outcome'] = 'BOTH'
                elif v[ra] == 'silent' and v[rb] == 'silent': out['outcome'] = 'NEITHER'
                else: out['outcome'] = 'UNRESOLVED (mixed or invalid blocks)'
            else:                                       # 3+ candidate rows (final discriminator)
                resp = [r for r in rows if v[r] == 'responds']; sil = [r for r in rows if v[r] == 'silent']
                if len(resp) == 1 and len(sil) == len(rows) - 1: out['outcome'] = f'ONLY_ROW_{resp[0]}'
                elif len(resp) > 1: out['outcome'] = 'MULTIPLE (rows ' + ','.join(map(str, resp)) + ')'
                elif len(sil) == len(rows): out['outcome'] = 'NEITHER'
                else: out['outcome'] = 'UNRESOLVED (mixed or invalid blocks)'
            out['responding_rows'] = [r for r in rows if v[r] == 'responds']
            out['result'] = out['outcome']
            self._ok('SET comp 0')
            return out
        finally: self.k.unsubscribe(q)

    def init_procedure(self):
        """gated throttle initialisation: a person confirms the motors are physically disconnected, gives the small throttle
        step on the radio by hand, and reports whether the surfaces now move. Nothing here sends throttle by itself."""
        a = self.ask('Are the motors PHYSICALLY DISCONNECTED and the props off? Type YES to continue:')
        if a.strip() != 'YES': return 'cancelled'
        self._ok('MOTORS_DISCONNECTED CONFIRMED')
        ok, det = self.k.command('INIT')
        if not ok: return f'refused: {det}'
        self.notify('INIT window open for 15 s: give the small throttle step on the radio, then back to minimum.')
        self.ask('Press Enter when the throttle is back at minimum:')
        r = self.ask('Move the sticks. Do the control surfaces respond? Type YES or NO:').strip().upper()
        self.act(r == 'YES')
        return 'activated' if r == 'YES' else 'not activated'


def _fw_at_least(ver, major, minor):
    m = re.search(r'(\d+)\.(\d+)', ver or '')
    return bool(m) and (int(m.group(1)), int(m.group(2))) >= (major, minor)


def _num(v):
    try: return int(v)
    except ValueError: return v


# ------------------------------------------------------------------------------------------------ experiments
class Lab:
    """an investigation: a folder with every run's configuration, raw lines and result, and a decision journal"""
    def __init__(self, hd, root, name):
        self.hd = hd; self.dir = os.path.join(root, name); os.makedirs(self.dir, exist_ok=True)
        self.journal_path = os.path.join(self.dir, 'journal.jsonl')
        self.runs = sorted(d for d in os.listdir(self.dir) if os.path.isdir(os.path.join(self.dir, d)))
        self.cancel = threading.Event()

    def journal(self, kind, **rec):
        rec = dict(time=datetime.datetime.utcnow().isoformat(), kind=kind, **rec)
        with open(self.journal_path, 'a') as f: f.write(json.dumps(rec) + '\n')
        return rec

    def confirmatory_budget(self):
        """multiplicity: confirmatory tests are declared before they run; each is judged at alpha / declared count"""
        decl = [json.loads(l) for l in open(self.journal_path)] if os.path.exists(self.journal_path) else []
        planned = sum(1 for d in decl if d['kind'] == 'declare_confirmatory')
        return planned

    def run(self, name, config, purpose, max_minutes=60.0, role='exploratory', separates=None, decision_rule=None,
            needs_activation=None):
        """one bounded run. role: 'exploratory' (narrows priorities only) or 'confirmatory' (declared beforehand, used for
        claims). Returns a result dict; never raises for an experimental outcome, only for transport failures."""
        idx = len(self.runs) + 1; rdir = os.path.join(self.dir, f'{idx:03d}-{name}'); os.makedirs(rdir)
        self.runs.append(os.path.basename(rdir))
        cfg = dict(config)
        meta = dict(name=name, config=cfg, purpose=purpose, role=role, separates=separates or [], decision_rule=decision_rule,
                    max_minutes=max_minutes, started=datetime.datetime.utcnow().isoformat())
        json.dump(meta, open(os.path.join(rdir, 'config.json'), 'w'), indent=1)
        self.journal('run_start', run=os.path.basename(rdir), **{k: v for k, v in meta.items() if k != 'started'})
        q = self.hd.k.subscribe(); lines = open(os.path.join(rdir, 'lines.txt'), 'w')
        link0 = dict(self.hd.k.stats)   # link errors are judged per run, not since the port was opened
        res = dict(run=os.path.basename(rdir), name=name, role=role, config=cfg, validity=[], trials=[], verdicts=[], contrasts=[],
                   probes=[], cells=[], events=[], state=None, error=None, cancelled=False, timed_out=False)
        try:
            st0 = self.hd.status(); res['status_before'] = st0
            if needs_activation is not None:
                act = st0.get('act'); want = 2 if needs_activation else 1
                if act != want: res['validity'].append(f'activation state {act} (0 unknown, 1 not, 2 activated, 3 unconfirmed) != required {want}')
            if st0.get('state') not in ('IDLE', 'DONE', 'PAUSE'): self.hd.stop()
            self.hd.set(**cfg)
            self.hd.start()
            end = self.hd.k.p.now() + max_minutes * 60; last_poll = 0
            while True:
                if self.cancel.is_set(): res['cancelled'] = True; self.hd.stop(); break
                if self.hd.k.p.now() > end: res['timed_out'] = True; self.hd.stop(); break
                try: f = q.get(timeout=0.05)
                except queue.Empty: f = None
                if f:
                    lines.write(','.join(f) + '\n')
                    if f[0] == 'T': res['trials'].append(_trial(f))
                    elif f[0] == 'V': res['verdicts'].append(f[2:])
                    elif f[0] == 'R': res['contrasts'].append(f[2:])
                    elif f[0] == 'P': res['probes'].append(f[2:])
                    elif f[0] == 'Q': res['cells'].append(f[2:])
                    elif f[0] in ('I', 'B', 'A', 'M', 'O'): res['events'].append(f)
                if self.hd.k.p.now() - last_poll > 5:
                    last_poll = self.hd.k.p.now(); st = self.hd.status(); res['state'] = st['state']
                    if st['state'] in ('DONE', 'PAUSE', 'IDLE') or st['err'] not in ('NONE', 0):
                        if st['state'] == 'DONE' and st['verdict'] == 0 and st['mode'] not in (0, 6): continue   # scoring
                        res['status_after'] = st; break
        finally:
            self.hd.k.unsubscribe(q); lines.close()
        st = res.get('status_after') or self.hd.status(); res['status_after'] = st
        res['verdict'] = VERDICTS.get(st.get('verdict'), st.get('verdict'))
        res['verdict_parts'] = {k: VERDICTS.get(st.get(k), st.get(k)) for k in ('vA', 'vB', 'vX', 'vS', 'vM') if st.get(k)}
        # explicit validity
        if res['cancelled']: res['validity'].append('cancelled by operator or controller')
        if res['timed_out']: res['validity'].append(f'exceeded {max_minutes} min bound')
        if st.get('err') not in ('NONE', 0): res['validity'].append(f'firmware error {st.get("err")}')
        if st.get('state') == 'PAUSE': res['validity'].append('firmware paused (no replies / bind)')
        inv = [t for t in res['trials'] if t['reason'] != 'ok']
        if res['trials'] and len(inv) > len(res['trials']) / 4: res['validity'].append(f'{len(inv)}/{len(res["trials"])} trials invalid')
        if any(t['ovr'] for t in res['trials']): res['validity'].append('scheduler overruns in some trials (those trials are invalid)')
        if any(t.get('stick_chg', 0) > 0 and cfg.get('mode') not in ('LIVE', 'T', 0, 6) for t in res['trials']):
            res['validity'].append('radio sticks moved during an automated run (payload was neutral; noted for the stick-input question)')
        dl = {k: self.hd.k.stats[k] - link0.get(k, 0) for k in ('lines', 'bad_checksum', 'seq_gaps')}
        res['link'] = dl
        if dl['bad_checksum'] or dl['seq_gaps']:
            res['validity'].append(f'link during this run: {dl}')
        res['valid'] = not any(v for v in res['validity'] if not v.startswith('radio sticks'))
        res['ended'] = datetime.datetime.utcnow().isoformat()
        json.dump(res, open(os.path.join(rdir, 'result.json'), 'w'), indent=1, default=str)
        self.journal('run_end', run=res['run'], verdict=res['verdict'], parts=res['verdict_parts'], valid=res['valid'],
                     validity=res['validity'], role=role, n_trials=len(res['trials']))
        self.hd.notify(f'{res["run"]}: {res["verdict"]} {res["verdict_parts"]} valid={res["valid"]}')
        return res


def _trial(f):
    d = {}
    for k, v in zip(T_FIELDS, f[2:]):
        d[k] = v if k in ('win', 'nE', 'nS', 'nbad') else _num(v)
    d['reason'] = REASON[d['reason']] if isinstance(d.get('reason'), int) and d['reason'] < 7 else d.get('reason')
    return d


# ------------------------------------------------------------------------------------------------ adaptive selection
# Each candidate experiment lists, for every receiver model, the outcome that model predicts. An experiment is worth
# more the more pairs of still-plausible models it separates, per minute. Predictions are stated here, before any data.
MODELS = ['null', 'parity_rule', 'row_rule', 'factory_next_listener', 'payload_change', 'payload_content', 'activation_gated',
          'nonanchor_processing']
_P0 = dict(null='EQUIV', parity_rule='EQUIV', row_rule='EQUIV', factory_next_listener='EQUIV', payload_change='CHANGE',
           payload_content='CONTENT', nonanchor_processing='NONANCHOR')
CATALOG = {
    'A_refs':        dict(config=dict(mode='A', rounds=12), minutes=7,
                          predicts=dict(null='NOTVAL', parity_rule='VALIDATED', row_rule='VALIDATED', factory_next_listener='NOTVAL',
                                        payload_change='NOTVAL', payload_content='NOTVAL', activation_gated='NOTVAL', nonanchor_processing='NOTVAL')),
    'B_discrim':     dict(config=dict(mode='B', rounds=12), minutes=16,
                          predicts=dict(null='NEITHER', parity_rule='PARITY', row_rule='ROW', factory_next_listener='NEITHER',
                                        payload_change='NEITHER', payload_content='NEITHER', activation_gated='NEITHER', nonanchor_processing='NEITHER')),
    'M_refs':        dict(config=dict(mode='M', ident='REFS', rounds=4, order=2), minutes=7,
                          predicts=dict(null='NOSIG', parity_rule='NOSIG', row_rule='NOSIG', factory_next_listener='FACTORY',
                                        payload_change='NOSIG', payload_content='NOSIG', activation_gated='NOSIG', nonanchor_processing='NOSIG')),
    'P_own':         dict(config=dict(mode='P', ident='OWN', rounds=10, order=2), minutes=5, needs_activation=False,
                          predicts=dict(_P0, activation_gated='EQUIV')),
    'P_own_active':  dict(config=dict(mode='P', ident='OWN', rounds=10, order=2), minutes=5, needs_activation=True,
                          predicts=dict(_P0, activation_gated='CHANGE')),
}


def select_next(alive, done, catalog=CATALOG):
    """the catalogue entry that separates the most pairs of still-plausible models per minute (ties: shorter first)"""
    best = None
    for name, e in catalog.items():
        if name in done: continue
        p = [e['predicts'][m] for m in alive]
        pairs = sum(1 for i in range(len(p)) for j in range(i + 1, len(p)) if p[i] != p[j])
        score = pairs / e['minutes']
        if pairs and (best is None or score > best[1] or (score == best[1] and e['minutes'] < catalog[best[0]]['minutes'])):
            best = (name, score, pairs)
    return best


def payload_pattern(res):
    """mode P outcome from its pre-registered contrasts against constant neutral (Holm-adjusted classes from R lines)"""
    sig = set()
    for c in res['contrasts']:
        try: a, b, cls = int(c[3]), int(c[4]), int(c[6])
        except (ValueError, IndexError): continue
        if cls in (1, 2) and a == 0: sig.add(b)
    if 4 in sig: return 'NONANCHOR'
    if 1 in sig: return 'CONTENT'          # alternating payloads are half non-neutral, so content also moves 2 and 3
    if 3 in sig or 2 in sig: return 'CHANGE'
    return 'EQUIV' if res['verdict'] == 'EQUIV' else 'NONE'


def outcome_class(res):
    """reduce a run to the coarse outcome the catalogue predictions use; None when the run is not valid.
    'NONE' = no effect shown but no equivalence either: it removes no model"""
    if not res['valid']: return None
    if res['config'].get('mode') in ('P', 11): return payload_pattern(res)
    v = ' '.join([res['verdict']] + list(res['verdict_parts'].values()))
    for key in ('VALIDATED', 'NOTVAL', 'PARITY', 'ROW', 'NEITHER', 'FACTORY', 'NOSIG', 'DIFF', 'EQUIV'):
        if key in v.replace('FAV_', '').replace('NOTVAL_EQUIV', 'NOTVAL').replace('NOTVAL_INCONCL', 'NOTVAL'): return key
    return 'INCONCLUSIVE'


def update_models(alive, entry, outcome, role):
    """only a valid confirmatory result removes models; an inconclusive one removes nothing"""
    if role != 'confirmatory' or outcome in (None, 'INCONCLUSIVE', 'NONE'): return alive
    return [m for m in alive if entry['predicts'][m] == outcome]
