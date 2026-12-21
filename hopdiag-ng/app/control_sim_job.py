"""Background, durable SIMULATED USB-control experiment for the Collections GUI (protocol 1 via p51ctl_link)."""
from __future__ import annotations

import json
import sys
import threading
from pathlib import Path

HOST = Path(__file__).resolve().parents[1] / 'host'
sys.path.insert(0, str(HOST))
from p51ctl_experiment import simulate  # noqa: E402  (was p51-v13/control_experiment.py, P51_CTRL_1: TAKEOVER-D2)


class SimJob(threading.Thread):
    def __init__(self, collection, baseline_s, capture_s, confirmations, preset=1):
        super().__init__(daemon=True)
        self.session = collection.new_session('p51-control-sim', {'kind': 'simulated-p51-control'},
                                              {'baseline_seconds': baseline_s, 'capture_seconds': capture_s,
                                               'provenance': 'SIMULATED', 'protocol': 1, 'preset': preset,
                                               'confirmations': sorted(k for k, v in confirmations.items() if v)})
        self.baseline_s, self.capture_s = baseline_s, capture_s
        self.confirmations, self.preset = dict(confirmations), preset
        self.cancelled = threading.Event()
        self.result = {'status': 'starting', 'provenance': 'SIMULATED'}
        self.path = Path(self.session.dir)/'job_status.json'
        self._save()

    def _save(self):
        tmp = self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(self.result, indent=2) + '\n', encoding='utf-8')
        tmp.replace(self.path)

    def run(self):
        self.session.set_status('running')
        self.result['status'] = 'running'
        self._save()
        try:
            summary = simulate(Path(self.session.dir)/'recording', confirmations=self.confirmations,
                               preset=self.preset, baseline_s=self.baseline_s, capture_s=self.capture_s,
                               cancel=self.cancelled.is_set)
            self.result = {'status': summary['status'], 'provenance': 'SIMULATED',
                           'summary': summary, 'collection': self.session.coll.id, 'session': self.session.id}
            self.session.set_status('finished', integrity=summary['integrity'])
        except Exception as exc:
            self.result = {'status': 'cancelled' if self.cancelled.is_set() else 'error',
                           'provenance': 'SIMULATED', 'error': f'{type(exc).__name__}: {exc}',
                           'collection': self.session.coll.id, 'session': self.session.id}
            self.session.set_status(self.result['status'], error=self.result['error'])
        finally:
            self._save()

    def view(self):
        return dict(self.result, active=self.is_alive())
