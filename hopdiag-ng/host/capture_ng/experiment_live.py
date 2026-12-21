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
import dual_alignment as DA
from guided import GuidedStep, RxConfig
from readerlink import ReaderLink


class LiveExperiment:
    def __init__(self, session, definition, port, open_transport=None, *, secondary_port=None, open_secondary=None,
                 now=time.monotonic, reader_clock=time.monotonic, secondary_clock=time.monotonic):
        self.session, self.definition, self.port = session, validate(definition, L.check_command), port
        self.open_transport = open_transport or (lambda: L.SerialTransport(port))
        self.now = now
        self.reader_clock = reader_clock
        self.secondary_port = secondary_port
        self.open_secondary = open_secondary or (lambda: L.SerialTransport(secondary_port))
        self.secondary_clock = secondary_clock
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
        self.step2 = None
        self.second_link = None
        self.monitor_stop = threading.Event()
        self.monitor_thread = None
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
            out['secondary_connected'] = bool(self.second_link and self.second_link.reader.connected)
            out['reader_stats'] = dict(self.link.reader.core.stats) if self.link else None
            out['secondary_reader_stats'] = dict(self.second_link.reader.core.stats) if self.second_link else None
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
                    if self.secondary_port:
                        self.transcript2 = open(self.session.transcript_path() + '.r2', 'a', encoding='utf-8')
                        self.second_link = ReaderLink(self.open_secondary, transcript=self.transcript2,
                                                      store_path=os.path.join(self.session.dir, 'raw_store_r2.jsonl'),
                                                      clock=self.secondary_clock)
                        ident2 = self.second_link.verify()
                        if not ident2.get('chips', {}).get(self.definition['receiver_config']['chip']):
                            raise ValueError('second instrument lacks required receive chip')
                        self.state['secondary_instrument'] = ident2
                    self.state.update(phase='paused' if self.state.get('interrupted_phase') else 'awaiting_setup',
                                      instrument=ident, error=self.state.get('error'))
                    self.session.set_status('running')
                except Exception:
                    if self.second_link:
                        self.second_link.close()
                        self.second_link = None
                    if getattr(self, 'transcript2', None): self.transcript2.close()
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
            if len(_step(self.definition, sid)['instruments']) != 1 and not self.second_link:
                raise ValueError('this step requires a second verified receive-only instrument')
            cfg = self.definition['receiver_config']
            self.step = GuidedStep(self.link.reader, RxConfig(decision['channel'], length=cfg['length'],
                                                             sync=cfg['sync'], chip=cfg['chip'],
                                                             preset=cfg['preset'], min_dbm=cfg['min_dbm']))
            self.step.ensure_receiving()
            self.step2 = None
            if len(_step(self.definition, sid)['instruments']) == 2:
                if not self.second_link.reader.connected:
                    raise ValueError('second instrument disconnected')
                self.second_link.verify()
                self.step2 = GuidedStep(self.second_link.reader, RxConfig(28, length=cfg['length'], sync=cfg['sync'],
                                                                          chip=cfg['chip'], preset=cfg['preset'],
                                                                          min_dbm=cfg['min_dbm']))
                self.step2.ensure_receiving()
                self.state['retune'] = 'waiting_for_valid_alignment'
                self.state['shared_a0'] = 0
                self.state['monitor_error'] = None
                self.state['alignment'] = None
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
            if self.step2: self.step2.record_pressed(step=self.state['step'])
            self.state['phase'] = 'awaiting_now'
            self._save()
            return self.view()

    def now_prompt(self):
        with self.lock:
            if self.state['phase'] != 'awaiting_now':
                raise ValueError('press Record first')
            self.step.now_shown(step=self.state['step'])
            if self.step2: self.step2.now_shown(step=self.state['step'])
            max_s = _step(self.definition, self.state['step'])['capture']['max_seconds']
            self.state.update(phase='recording', started=self.now(), deadline=self.now() + max_s)
            self._save()
            if self.step2:
                self.monitor_cursor = [len(self.link.store), len(self.second_link.store)]
                self.monitor_stop.clear()
                self.monitor_thread = threading.Thread(target=self._monitor_d, daemon=True)
                self.monitor_thread.start()
            self.timer = threading.Timer(max_s, self._automatic_finish)
            self.timer.daemon = True
            self.timer.start()
            return self.view()

    def _monitor_d(self):
        """Retune receiver 2 only after a VALID alignment with >= 10 paired bind frames, before any observed ACK.

        Alignment comes from dual_alignment.compute (protocol phase order + generic engine); a `conditional`,
        `ambiguous`, `insufficient_evidence`, `invalid` or `stale` result never retunes. Observations are kept in
        bounded rolling windows (unwrapped, per clock epoch). Any monitor failure is shown to the operator and fails
        closed: receiver 2 stays on its channel (AR-08, AR-11)."""
        roll = [DA.Rolling(), DA.Rolling()]
        cursor = list(self.monitor_cursor)
        ack = False
        last_eval = 0.0
        try:
            while not self.monitor_stop.wait(.05):
                with self.lock:
                    if self.state['phase'] != 'recording' or not self.step2:
                        return
                    fresh = False
                    for i, reader in enumerate((self.link.reader, self.second_link.reader)):
                        for rec in reader.store.since(cursor[i]):
                            cursor[i] = rec['seq'] + 1
                            if rec['kind'] != 'line' or rec.get('lk') != 'raw': continue
                            decoded = decode_line(rec['text'])
                            if decoded['class'] == 'bind_ack_empty': ack = True
                            roll[i].add(rec, decoded); fresh = True
                    now = time.monotonic()
                    if not fresh and now - last_eval < 1.0:
                        continue
                    if now - last_eval < .25 and not ack:
                        continue
                    last_eval = now
                    newest = roll[0].recs[-1]['t_us'] if roll[0].recs else None
                    alignment = DA.compute(list(roll[0].recs), list(roll[1].recs), newest_t1_us=newest)
                    alignment['window'] = {'size': DA.WINDOW, 'receiver_1': len(roll[0].recs),
                                           'receiver_2': len(roll[1].recs),
                                           'epoch_resets': [roll[0].resets, roll[1].resets],
                                           'dropped': [roll[0].dropped, roll[1].dropped]}
                    self.state['alignment'] = alignment
                    self.state['shared_a0'] = alignment['anchor_count']
                    if ack:
                        self.state['retune'] = 'ack_before_shared_threshold'
                        self._save()
                        return
                    if alignment['status'] == 'valid' and alignment['anchor_count'] >= 10:
                        cfg = self.definition['receiver_config']
                        target_ch = _step(self.definition, self.state['step'])['instruments'][1]['retune_to']
                        self.step2.cfg = RxConfig(target_ch, length=cfg['length'], sync=cfg['sync'], chip=cfg['chip'],
                                                  preset=cfg['preset'], min_dbm=cfg['min_dbm'])
                        try:
                            self.step2.ensure_receiving()
                            self.state['retune'] = 'r2_on_ch21'
                        except Exception as exc:
                            self.state['retune'] = f'retune_failed: {exc}'
                        self._save()
                        return
                    self.state['retune'] = ('waiting_for_valid_alignment' if alignment['status'] != 'conditional' else
                                            'blocked_conditional_alignment')
                    self._save()
        except Exception as exc:                       # visible, fail closed: no retune after a monitor failure
            with self.lock:
                self.state['monitor_error'] = f'{type(exc).__name__}: {exc}'
                self.state['retune'] = 'monitor_failed_no_retune'
                prev = self.state.get('alignment') or {}
                self.state['alignment'] = {**prev, 'status': 'invalid', 'reason': 'alignment monitor failed: '
                                           f'{type(exc).__name__}: {exc}', 'authorises_automatic_action': False}
                self._save()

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
            self.monitor_stop.set()
            sid = self.state['step']
            assignment = self.state['assignment']
            duration = max(0.001, min(self.now() - self.state['started'],
                                      _step(self.definition, sid)['capture']['max_seconds']))
            try:
                cap = self.step.finish(action_s=duration, pre_s=2, timeout_s=3)
            except Exception as exc:
                cap = {'ok': False, 'why': f'capture cut failed: {exc}'}
            cap2 = None
            if self.step2:
                try:
                    cap2 = self.step2.finish(action_s=duration, pre_s=2, timeout_s=3)
                except Exception as exc:
                    cap2 = {'ok': False, 'why': f'second capture cut failed: {exc}'}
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
                   'alignment': None,
                   'capture_cut': {'ok': cap.get('ok'), 'why': cap.get('why'), 'uncertainty_s': cap.get('now_uncertainty_s')}}
            final = host_diag = None
            if cap2 is not None:
                frames2 = cap2.get('segments', {}).get('action', {}).get('frames', [])
                try:
                    final = DA.post_hoc(frames, frames2)
                    host_diag = DA.host_coarse_diagnostic(frames, frames2) if frames and frames2 else \
                        {'status': 'insufficient_evidence', 'reason': 'a receiver captured no frames'}
                except Exception as exc:                # fail closed and visible
                    final = {'format': 'hdng-alignment/2', 'status': 'invalid', 'authorises_automatic_action': False,
                             'reason': f'post-hoc alignment failed: {type(exc).__name__}: {exc}'}
            rec['alignment'] = final
            entry = self.session.add_capture(rec, lines)
            capture_id = entry['id']
            if cap2 is not None:
                seg2 = cap2.get('segments', {}).get('action', {})
                lines2 = [f['text'] for f in seg2.get('frames', [])]
                loss2 = seg2.get('loss', {})
                integrity2 = bool(cap2.get('ok') and seg2.get('complete') and seg2.get('coverage', 0) >= .95 and
                                  loss2.get('bracketed') and not loss2.get('epoch_changed') and
                                  not any(loss2.get(k, 0) for k in ('usbdrop','drop','ovf','disconnects','partials')))
                entry2 = self.session.add_capture({'request': {'kind': 'guided-experiment', 'experiment': self.definition['id'],
                                            'step': sid, 'role': 'r2', 'ch': self.step2.cfg.ch, 'power_on_order': assignment['order']},
                                            'outcome': 'completed' if integrity2 else 'incomplete_evidence',
                                            'phase': sid, 'provenance': 'LIVE-UNVALIDATED',
                                            'quality': {'integrity': integrity2, 'coverage': seg2.get('coverage'), 'loss': loss2},
                                            'clock': cap2.get('clock'), 'alignment': final,
                                            'first_observed': decode_line(lines2[0]) if lines2 else None}, lines2)
                capture_id += '/' + entry2['id']
                valid = valid and integrity2 and self.state.get('retune') == 'r2_on_ch21' and bool(lines2)
            run = {'step': sid, 'order': assignment['order'], 'capture': capture_id, 'valid': valid,
                   'signature': json.dumps(signature, sort_keys=True), 'reason': reason}
            if cap2 is not None:
                run['alignment_evidence'] = {
                    'format': 'hdng-alignment-evidence/2',
                    'result': final,
                    'live_monitor_result': self.state.get('alignment'),
                    'monitor_error': self.state.get('monitor_error'),
                    'host_time_diagnostic': host_diag,
                    'bounds': {'timestamp_error_us': DA.TIMESTAMP_ERROR, 'drift_bound_ppm': DA.DRIFT_BOUND},
                    'captures': [
                        {'id': entry['id'], 'lines_sha256': entry['lines_sha256']},
                        {'id': entry2['id'], 'lines_sha256': entry2['lines_sha256']},
                    ],
                }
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
            self.monitor_stop.set()
            closed_store = self.link.store if self.link else None
            second_store = self.second_link.store if self.second_link else None
            if self.link:
                self.link.close()
                self.link = None
            if self.second_link:
                self.second_link.close()
                self.second_link = None
            if getattr(self, 'transcript2', None): self.transcript2.close()
            if getattr(self, 'transcript', None):
                self.transcript.close()
            tails = [r for store in (closed_store, second_store) if store for r in store.records() if r['kind'] == 'partial']
            # A partial line discovered at close is retained in raw_store.jsonl and
            # separately reported; it cannot be parsed as a valid RF frame.
            self.state['phase'] = 'stopped'
            self.state['transport_tail_clean'] = not bool(tails)
            self.state['partial_lines'] = len(tails)
            self._save()
            self.session.set_status('stopped', transport_tail_clean=not bool(tails), partial_lines=len(tails))
            return self.view()
