"""Background, durable SIMULATED USB-control experiment for the Collections GUI."""
from __future__ import annotations

import json
import sys
import threading
from pathlib import Path

P51 = Path(__file__).resolve().parents[2] / 'p51-v13'
sys.path.insert(0, str(P51))
from control_experiment import simulate  # noqa: E402


class SimJob(threading.Thread):
    def __init__(self, collection, baseline_s, capture_s):
        super().__init__(daemon=True)
        self.session = collection.new_session('p51-control-sim', {'kind': 'simulated-p51-control'},
                                              {'baseline_seconds': baseline_s, 'capture_seconds': capture_s,
                                               'provenance': 'SIMULATED'})
        self.baseline_s, self.capture_s = baseline_s, capture_s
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
            summary = simulate(Path(self.session.dir)/'recording', authorized=True,
                               baseline_s=self.baseline_s, capture_s=self.capture_s,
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
