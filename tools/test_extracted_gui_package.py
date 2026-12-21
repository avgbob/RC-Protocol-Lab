"""Linux smoke test of an independently extracted Windows review ZIP.

Uses system Chromium and Python only; it does not claim Windows validation.
"""
from pathlib import Path
import hashlib
import os
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / 'dist/RC-Protocol-Lab-GUI-review.zip'
with tempfile.TemporaryDirectory() as td:
    with zipfile.ZipFile(ARCHIVE) as z:
        z.extractall(td)
    package = Path(td)/'RC-Protocol-Lab-GUI-review'
    with (package/'SHA256SUMS.txt').open(encoding='utf-8') as f:
        entries = [line.rstrip('\n').split('  ', 1) for line in f]
    for digest, name in entries:
        assert hashlib.sha256((package/name).read_bytes()).hexdigest() == digest, name
    for needed in ('p51-v13/control_simulator.py', 'p51-v13/control_experiment.py',
                   'p51-v13/contributor_r2_analysis.py', 'hopdiag-ng/host/capture_ng/experiment_live.py'):
        assert (package/needed).is_file(), needed
    subprocess.run(['python3', str(package/'hopdiag-ng/app/hdng_app.py'), '--self-test'],
                   cwd=package, check=True, stdout=subprocess.DEVNULL)
    env = dict(os.environ, HDNG_TEST_ROOT=str(package))
    subprocess.run(['python3', str(ROOT/'tools/test_gui_browser.py')], cwd=package, env=env, check=True)
    print(f'extracted package passed: {len(entries)} authenticated files')
