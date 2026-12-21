"""Receive-only live executor shared by guided experiment definitions.

The continuous reader owns the port independently of the browser. Each completed
run is an immutable Collection capture; the journal supports safe restart.
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

import link as L
from experiment_plan import next_run, recommend_next, validate, _step
from frames import decode_line
from guided import GuidedStep, RxConfig
from readerlink import ReaderLink


class LiveExperiment:
    def __init__(self, session, definition, port, open_transport=None, *, now=time.monotonic, reader_clock=time.monotonic):
        self.session, self.definition, self.port = session, validate(definition, L.check_command), port
        self.open_transport = open_transport or (lambda: L.SerialTransport(port))
        self.now = now
        self.reader_clock = reader_clock
        self.path = Path(session.dir) / 'experiment_state.json'
        self.lock = threading.RLock()
        previous = self._load()
        self.state = previous or {'format': 'hdng-live-experiment/1', 'id': definition['id'], 'phase': 'connecting',
                                      'step': 'A', 'runs': [], 'opted_in': [], 'instrument': None, 'error': None}
        if previous and previous.get('phase') in ('connecting', 'awaiting_record', 'awaiting_now', 'recording'):
            self.state['interrupted_phase'] = previous['phase']
            self.state['phase'] = 'paused'
            self.state['error'] = 'previous process ended; incomplete raw evidence retained; repeat this run'
        self.link = None
        self.step = None
        self.timer = None
        self.verified_epoch = None
        self._save()

    def _load(self):
        if self.path.exists():
            return json.loads(self.path.read_text(encoding='utf-8'))
        return None

    def _save(self):
        tmp = self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(self.state, indent=2, sort_keys=True), encoding='utf-8')
        os.replace(tmp, self.path)

    def view(self):
        with self.lock:
            out = dict(self.state)
            out['connected'] = bool(self.link and self.link.reader.connected)
            out['reader_stats'] = dict(self.link.reader.core.stats) if self.link else None
            if out['phase'] == 'recording':
                out['remaining_seconds'] = max(0, out['deadline'] - self.now())
            return out

    def connect(self):
        with self.lock:
            if self.link:
                return self.view()
            try:
                transcript = open(self.session.transcript_path(), 'a', encoding='utf-8')
                try:
                    self.link = ReaderLink(self.open_transport, transcript=transcript,
                                           store_path=os.path.join(self.session.dir, 'raw_store.jsonl'), clock=self.reader_clock)
                    ident = self.link.verify()
                    if not ident.get('chips', {}).get(self.definition['receiver_config']['chip']):
                        raise ValueError('instrument lacks required receive chip')
                    self.verified_epoch = self.link.reader.epoch
                    self.state.update(phase='paused' if self.state.get('interrupted_phase') else 'awaiting_setup',
                                      instrument=ident, error=self.state.get('error'))
                    self.session.set_status('running')
                except Exception:
                    if self.link:
                        self.link.close()
                        self.link = None
                    transcript.close()
                    raise
                self.transcript = transcript
                self._save()
            except Exception as exc:
                self.state.update(phase='error', error=f'{type(exc).__name__}: {exc}')
                self._save()
                self.session.set_status('error', error=self.state['error'])
                raise
            return self.view()

    def choose(self, step_id=None, *, optional=False):
        with self.lock:
            if self.state['phase'] not in ('awaiting_setup', 'paused'):
                raise ValueError('finish or stop the current run first')
            if not self.link or not self.link.reader.connected:
                raise ValueError('instrument disconnected; reconnect before continuing')
            if self.link.reader.epoch != self.verified_epoch:
                ident = self.link.verify()
                if not ident.get('chips', {}).get(self.definition['receiver_config']['chip']):
                    raise ValueError('reconnected instrument lacks required receive chip')
                self.verified_epoch = self.link.reader.epoch
                self.state['instrument'] = ident
            sid = step_id or self.state.get('decision', {}).get('step') or self.state['step']
            if sid not in {x['id'] for x in self.definition['steps']}:
                raise ValueError('unknown experiment step')
            if optional and sid not in self.state.setdefault('opted_in', []):
                self.state['opted_in'].append(sid)
            decision = next_run(self.definition, sid, self.state['runs'], opt_in=sid in self.state['opted_in'])
            if decision['state'] != 'capture':
                self.state.update(step=sid, decision=decision)
                self._save()
                return self.view()
            if len(_step(self.definition, sid)['instruments']) != 1:
                raise ValueError('this step requires independently verified multiple instruments')
            cfg = self.definition['receiver_config']
            self.step = GuidedStep(self.link.reader, RxConfig(decision['channel'], length=cfg['length'],
                                                             sync=cfg['sync'], chip=cfg['chip'],
                                                             preset=cfg['preset'], min_dbm=cfg['min_dbm']))
            self.step.ensure_receiving()
            spec = _step(self.definition, sid)
            self.step.instruction_shown(' '.join(spec.get('operator', [])), step=sid)
            self.state.update(step=sid, assignment=decision, phase='awaiting_record', decision=decision)
            self._save()
            return self.view()

    def record(self):
        with self.lock:
            if self.state['phase'] != 'awaiting_record':
                raise ValueError('run is not ready to record')
            self.step.record_pressed(step=self.state['step'])
            self.state['phase'] = 'awaiting_now'
            self._save()
            return self.view()

    def now_prompt(self):
        with self.lock:
            if self.state['phase'] != 'awaiting_now':
                raise ValueError('press Record first')
            self.step.now_shown(step=self.state['step'])
            max_s = _step(self.definition, self.state['step'])['capture']['max_seconds']
            self.state.update(phase='recording', started=self.now(), deadline=self.now() + max_s)
            self._save()
            self.timer = threading.Timer(max_s, self._automatic_finish)
            self.timer.daemon = True
            self.timer.start()
            return self.view()

    def _automatic_finish(self):
        try:
            self.finish(reason='duration_limit')
        except Exception as exc:
            with self.lock:
                self.state.update(phase='error', error=f'automatic finish: {exc}')
                self._save()

    def finish(self, *, reason='operator_stop'):
        with self.lock:
            if self.state['phase'] != 'recording':
                raise ValueError('no active recording')
            if self.timer:
                self.timer.cancel()
            sid = self.state['step']
            assignment = self.state['assignment']
            duration = max(0.001, min(self.now() - self.state['started'],
                                      _step(self.definition, sid)['capture']['max_seconds']))
            try:
                cap = self.step.finish(action_s=duration, pre_s=2, timeout_s=3)
            except Exception as exc:
                cap = {'ok': False, 'why': f'capture cut failed: {exc}'}
            frames = cap.get('segments', {}).get('action', {}).get('frames', [])
            lines = [f['text'] for f in frames]
            decoded = [decode_line(line) for line in lines]
            segment = cap.get('segments', {}).get('action', {})
            loss = segment.get('loss', {})
            integrity = bool(cap.get('ok') and segment.get('complete') and segment.get('coverage', 0) >= .95 and
                             loss.get('bracketed') and not loss.get('epoch_changed') and
                             not any(loss.get(k, 0) for k in ('usbdrop', 'drop', 'ovf', 'disconnects', 'partials',
                                                              'malformed_records', 'bad_byte_records', 'timestamp_discontinuities')))
            classes = {}
            for d in decoded:
                classes[d['class']] = classes.get(d['class'], 0) + 1
            observed = [d for d in decoded if d['class'] not in ('invalid_crc_or_framing', 'ambiguous', 'malformed')]
            first = observed[0] if observed else None
            # Missing frames are never treated as evidence of absence. A signature is
            # limited to captured classes and first-observed control metadata.
            if sid == 'A':
                signature = {k: classes.get(k, 0) for k in ('bind_a0', 'bind_a1', 'confirmation_50', 'confirmation_51')}
            else:
                payload = first.get('payload', '') if first else ''
                signature = {'first_observed_counter': (int(payload[:2], 16) >> 2) & 15 if payload else None,
                             'first_observed_pair': int(payload[:2], 16) & 1 if payload else None}
            valid = bool(integrity and first and (sid != 'A' or classes.get('bind_a0', 0) or classes.get('bind_a1', 0)))
            rec = {'request': {'kind': 'guided-experiment', 'experiment': self.definition['id'], 'step': sid,
                               'ch': assignment['channel'], 'power_on_order': assignment['order'], 'seconds': duration},
                   'outcome': 'completed' if integrity else 'incomplete_evidence', 'phase': sid,
                   'provenance': 'LIVE-UNVALIDATED', 'quality': {'integrity': integrity, 'evidence_sufficient': valid,
                   'coverage': segment.get('coverage'), 'loss': loss, 'complete': segment.get('complete')},
                   'first_observed': first, 'observed_classes': classes, 'clock': cap.get('clock'),
                   'capture_cut': {'ok': cap.get('ok'), 'why': cap.get('why'), 'uncertainty_s': cap.get('now_uncertainty_s')}}
            entry = self.session.add_capture(rec, lines)
            run = {'step': sid, 'order': assignment['order'], 'capture': entry['id'], 'valid': valid,
                   'signature': json.dumps(signature, sort_keys=True), 'reason': reason}
            self.state['runs'].append(run)
            self.state.update(phase='awaiting_setup', assignment=None,
                              decision=recommend_next(self.definition, sid, self.state['runs']))
            self._save()
            try:
                self.link.cmd('stop')
            except Exception:
                pass
            return self.view()

    def pause(self):
        with self.lock:
            if self.state['phase'] not in ('awaiting_setup', 'awaiting_record', 'awaiting_now'):
                raise ValueError('finish the active recording before pausing')
            if self.link:
                self.link.cmd('stop')
            self.state['phase'] = 'paused'
            self._save()
            return self.view()

    def close(self):
        with self.lock:
            if self.state['phase'] == 'recording':
                self.finish(reason='session_stop')
            if self.timer:
                self.timer.cancel()
            closed_store = self.link.store if self.link else None
            if self.link:
                self.link.close()
                self.link = None
            if getattr(self, 'transcript', None):
                self.transcript.close()
            tails = [r for r in closed_store.records() if r['kind'] == 'partial'] if closed_store else []
            # A partial line discovered at close is retained in raw_store.jsonl and
            # separately reported; it cannot be parsed as a valid RF frame.
            self.state['phase'] = 'stopped'
            self.state['transport_tail_clean'] = not bool(tails)
            self.state['partial_lines'] = len(tails)
            self._save()
            self.session.set_status('stopped', transport_tail_clean=not bool(tails), partial_lines=len(tails))
            return self.view()
