"""One aircraft-off control lifecycle for simulated or future validated transports.

The transport is injected. This workflow never opens a serial port and never
initiates RF except through the supplied, explicitly authorized instrument.
"""
from __future__ import annotations

import hashlib
import json
import time
import zipfile
from pathlib import Path

from computer_control_runner import ControlLink, ControlError, run_aircraft_off
from control_simulator import SimControlTransport


def recommend(analysis):
    if not analysis.get('capture_usable'):
        return {'id': 'inspect_capture_integrity', 'why': 'The serial evidence has gaps, corruption or an incomplete tail.',
                'automatic_rf': False}
    exp = analysis.get('experiments', [])
    logged = next((e for e in reversed(exp) if e['acquisition']['a0_sent']), None)
    if not logged:
        return {'id': 'repeat_aircraft_off_a0', 'why': 'No A0 transmissions were observed in the logged window.',
                'automatic_rf': False}
    if any(e['lost_timer_revolutions'] for e in exp):
        return {'id': 'repeat_aircraft_off_a0', 'why': 'A timer anomaly occurred; repeatability needs another separately authorized run.',
                'automatic_rf': False}
    return {'id': 'review_before_aircraft_on',
            'why': 'The aircraft-off A0 window is captured without a detected timer revolution; no aircraft-on run is authorized here.',
            'automatic_rf': False}


def execute(outdir, transport, *, authorized, baseline_s=1, capture_s=1, provenance='SIMULATED', cancel=lambda: False):
    if not authorized:
        raise PermissionError('explicit aircraft-off operator authorization required')
    if provenance not in ('SIMULATED', 'LIVE-UNVALIDATED'):
        raise ValueError('unknown provenance')
    if not 1 <= baseline_s <= 60 or not 1 <= capture_s <= 60:
        raise ValueError('each phase must be 1..60 seconds')
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=False)
    summary = {'format': 'p51-control-experiment/1', 'provenance': provenance, 'authorized': True,
               'baseline_seconds': baseline_s, 'capture_seconds': capture_s, 'status': 'starting'}
    try:
        with (outdir / 'usb.raw').open('wb') as raw, (outdir / 'control.raw').open('w', encoding='ascii') as journal:
            link = ControlLink(transport, raw, journal)
            summary['firmware_identity'] = link.command('PING')
            if provenance == 'SIMULATED':
                summary['capabilities'] = link.command('CAPS')
            else:
                summary['capabilities'] = 'P51_CTRL_1: PING/STATUS/RX/OPT/STOP; no atomic parameter API'
            summary['requested'] = {'rx': 0, 'baseline_option': 1, 'logged_option': 0}
            summary['runs'] = run_aircraft_off(link, baseline_s, capture_s, cancel=cancel)
            summary['effective'] = link.status()
            # Drain the bounded post-STOP tail before declaring the serial record complete.
            end = time.monotonic() + .05
            while time.monotonic() < end:
                link.pump()
            summary['trailing_bytes_hex'] = link.pending.hex()
        from contributor_r2_analysis import analyse
        analysis = analyse(outdir)
        summary['analysis'] = analysis
        summary['integrity'] = {'transport_complete': bool(analysis['capture_usable'] and not summary['trailing_bytes_hex']),
                                'evidence_sufficient_for_a0': any(e['acquisition']['a0_sent'] for e in analysis['experiments'])}
        summary['next'] = recommend(analysis)
        summary['status'] = 'completed' if summary['integrity']['transport_complete'] else 'incomplete_evidence'
    except Exception as exc:
        summary['status'] = 'error'
        summary['error'] = f'{type(exc).__name__}: {exc}'
        raise
    finally:
        (outdir / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
    archive = outdir.with_suffix('.zip')
    files = sorted(outdir.iterdir())
    manifest = '\n'.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}' for p in files) + '\n'
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, p.name)
        z.writestr('SHA256SUMS.txt', manifest)
    summary['archive'] = str(archive)
    summary['archive_sha256'] = hashlib.sha256(archive.read_bytes()).hexdigest()
    return summary


def simulate(outdir, *, authorized, baseline_s=1, capture_s=1, cancel=lambda: False):
    return execute(outdir, SimControlTransport(), authorized=authorized, baseline_s=baseline_s,
                   capture_s=capture_s, provenance='SIMULATED', cancel=cancel)
