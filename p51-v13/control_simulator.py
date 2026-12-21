"""SIMULATED bench-only USB control instrument. No serial port or RF device.

P51_CTRL_1 commands mirror the current optional firmware. CAPS/BEGIN/PARAM/COMMIT/
GET are a proposed future contract implemented only here; live firmware rejects them.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

ROADMAP = json.loads((Path(__file__).parent / 'computer-control-bench' / 'PARAMETER_ROADMAP.json').read_text())
FW = 'SIM_P51_CTRL_2'


def xor_checksum(data):
    v = 0
    for b in data:
        v ^= b
    return v


def framed(body):
    payload = body.encode('ascii')
    return payload + f'*{xor_checksum(payload):02X}\n'.encode('ascii')


def defaults(rx):
    out = {}
    for key, spec in ROADMAP['parameters'].items():
        if 'r2_defaults_by_rx' in spec:
            out[key] = spec['r2_defaults_by_rx'][rx]
        elif 'r2_default' in spec:
            out[key] = spec['r2_default']
        elif rx not in (7, 8):
            out[key] = spec['r2_default_bind']
        else:
            out[key] = spec['r2_default_reconnect']
    return out


def config_hash(config):
    return hashlib.sha256(json.dumps(config, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def validate_config(rx, cfg):
    if set(cfg) != set(ROADMAP['parameters']):
        raise ValueError('INCOMPLETE_CONFIG')
    for key, spec in ROADMAP['parameters'].items():
        val = cfg[key]
        if key == 'bind_identity':
            if not isinstance(val, str) or not re.fullmatch('[0-9A-F]{6}', val):
                raise ValueError('IDENTITY_RANGE')
        elif val is not None and (type(val) is not int or not spec['min'] <= val <= spec['max']):
            raise ValueError('PARAM_RANGE')
    if rx in (7, 8) and (cfg['a1_count'] or cfg['post_ack_extra_a0'] or cfg['a1_on_a0_grid'] or
                         cfg['a1_listen_window_us'] or cfg['inter_a1_power_down'] or cfg['op_start_delay_us'] is not None):
        raise ValueError('RECONNECT_INCOMPATIBLE')
    if rx not in (7, 8) and cfg['op_start_delay_us'] is None:
        raise ValueError('BIND_DELAY_REQUIRED')
    if cfg['inter_a1_power_down'] and cfg['a1_listen_window_us']:
        raise ValueError('RADIO_STRATEGY_UNVALIDATED')
    return cfg


class SimControlTransport:
    """pyserial-shaped byte stream, deterministic enough for host-runner tests.

    `read()` drains serialized responses. `advance()` checks the watchdog and bounded
    run deadline without depending on a host thread. Every P record is labeled
    SIMULATED by its source manifest, never attributed to an aircraft.
    """
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.mode = 0
        self.edge_rx = self.rx = 0
        self.edge_opt = self.opt = 0
        self.run = self.auth = False
        self.last_heartbeat = self.deadline = self.auth_at = 0.0
        self.effective = defaults(0)
        self.pending = None
        self.experiment_id = None
        self.buffer = bytearray()
        self.lines = bytearray()
        self.last_seq = None
        self.last_reply = None
        self.drop_next_ack = False
        self.disconnected = False
        self.seq = 1
        self.tick = 0
        self.a0_count = 0
        self.next_a0 = 0.0

    def _reply(self, seq, ok, detail):
        out = framed(f'Z,0,{seq},{"OK" if ok else "ERR"},{detail}')
        if not self.drop_next_ack:
            self.buffer.extend(out)
        else:
            self.drop_next_ack = False
        if seq:
            self.last_seq, self.last_reply = seq, out

    def _event(self, name, a=0, b=0, c=0, raw=''):
        marker = name in {'SESSION', 'OFF_TIMING', 'OFF_COUNTS', 'LOG_METRICS', 'LOG_TIMING', 'LOG_COUNTS'}
        seq = self.seq
        if not marker:
            self.seq = self.seq % 65535 + 1
        self.tick += 15910
        self.buffer.extend(framed(f'P,{seq},{self.tick},{name},{a},{b},{c},{raw}'))

    def advance(self):
        t = self.clock()
        if self.mode and (self.disconnected or t - self.last_heartbeat > 2 or (self.run and t >= self.deadline)):
            self.run = self.auth = False
        if self.run and self.opt == 0 and t >= self.next_a0:
            self.a0_count += 1
            self._event('A0_SEND', self.a0_count, 0, 0)
            if self.a0_count % 2:
                self._event('A0_TX_TIMEOUT', self.a0_count, 0, 0)
            self.next_a0 = t + .05

    def write(self, wire):
        if self.disconnected:
            raise OSError('simulated disconnect')
        self.advance()
        self.lines.extend(wire)
        while b'\n' in self.lines:
            raw, _, rest = self.lines.partition(b'\n')
            self.lines = bytearray(rest)
            try:
                body, check = raw.rsplit(b'*', 1)
                if len(check) != 2 or int(check, 16) != xor_checksum(body):
                    raise ValueError('CHECKSUM')
                seq_text, command = body.decode('ascii').split(' ', 1)
                seq = int(seq_text)
                if not 1 <= seq <= 65535:
                    raise ValueError('SEQUENCE')
                if seq == self.last_seq:
                    self.buffer.extend(self.last_reply)
                    continue
                ok, detail = self._command(command)
                self._reply(seq, ok, detail)
            except (ValueError, UnicodeDecodeError) as exc:
                self._reply(0, False, str(exc))

    def _command(self, command):
        t = self.clock()
        if command == 'PING':
            if self.mode: self.last_heartbeat = t
            return True, 'P51_CTRL_1'
        if command == 'CAPS':
            return True, 'SIM_P51_CTRL_2,ATOMIC_CONFIG=1,RX=0-9,OPT=0-1,WATCHDOG_MS=2000'
        if command == 'STATUS':
            return True, (f'mode={self.mode},edge_rx={self.edge_rx},edge_opt={self.edge_opt},rx={self.rx},'
                          f'opt={self.opt},run={int(self.run)},auth={int(self.auth)}')
        if command == 'ENTER':
            self.mode, self.run, self.auth = 1, False, False
            self.last_heartbeat = t
            return True, 'ENTERED_RF_OFF'
        if not self.mode: return False, 'NOT_CONTROLLED'
        self.last_heartbeat = t
        if command in ('STOP', 'RESET'):
            self.run = self.auth = False
            self._event('OFF_TIMING', 0, 0, 0)
            self._event('OFF_COUNTS', self.a0_count, 0, 0)
            return True, 'RF_OFF'
        if command == 'RELEASE':
            self.run = self.auth = False
            self.mode = 0
            return True, 'RELEASED'
        if command.startswith('SET ') and not self.run:
            words = command.split()
            if len(words) != 3 or words[1] not in ('RX', 'OPT') or not words[2].isdigit():
                return False, 'SET_SYNTAX'
            val = int(words[2])
            if words[1] == 'RX' and 0 <= val <= 9:
                self.rx = val
                self.effective = defaults(val)
                return True, 'SET_APPLIED_RF_OFF'
            if words[1] == 'OPT' and val in (0, 1):
                self.opt = val
                return True, 'SET_APPLIED_RF_OFF'
            return False, 'SET_RANGE'
        if command == 'AUTHORIZE' and not self.run:
            self.auth, self.auth_at = True, t
            return True, 'ONE_RUN_30S'
        if command.startswith('RUN ') and not self.run:
            words = command.split()
            if len(words) != 2 or not words[1].isdigit() or not 1 <= int(words[1]) <= 60 or not self.auth or t-self.auth_at >= 30:
                return False, 'REFUSED'
            self.auth, self.run = False, True
            self.deadline = t + int(words[1])
            self.next_a0 = t
            self._event('SESSION', 2, 0, 0, '0000000001')
            self._event('EPOCH', 1, self.rx, 0)
            self._event('IDENT', int(self.effective['bind_identity'], 16), 0, 0)
            return True, 'BIND_REQUESTED'
        # Future configuration contract is simulated only, never offered as live firmware.
        if command.startswith('BEGIN ') and not self.run:
            eid = command[6:]
            if not re.fullmatch('[A-Z0-9_]{1,24}', eid): return False, 'EXPERIMENT_ID'
            self.pending = dict(self.effective)
            self.experiment_id = eid
            return True, 'STAGED'
        if command.startswith('PARAM ') and self.pending is not None and not self.run:
            words = command.split()
            if len(words) != 3 or words[1].lower() not in self.pending: return False, 'PARAM_SYNTAX'
            key = words[1].lower()
            try: value = words[2] if key == 'bind_identity' else None if words[2] == 'NONE' else int(words[2])
            except ValueError: return False, 'PARAM_RANGE'
            self.pending[key] = value
            return True, 'STAGED'
        if command == 'COMMIT' and self.pending is not None and not self.run:
            try: validate_config(self.rx, self.pending)
            except ValueError as exc: return False, str(exc)
            self.effective = self.pending
            self.pending = None
            h = config_hash(self.effective)
            self._event('EXPERIMENT', self.rx, 0, 0, h[:16])
            return True, f'EXPERIMENT={self.experiment_id},FW={FW},HASH={h}'
        if command.startswith('GET '):
            key = command[4:].lower()
            if key not in self.effective: return False, 'UNKNOWN_PARAM'
            return True, f'{key.upper()}={self.effective[key]}'
        return False, 'REFUSED'

    def read(self, n):
        if self.disconnected: raise OSError('simulated disconnect')
        self.advance()
        if not self.buffer:
            time.sleep(.002)
            return b''
        out = bytes(self.buffer[:n]); del self.buffer[:n]
        return out

    def close(self):
        self.disconnected = True
