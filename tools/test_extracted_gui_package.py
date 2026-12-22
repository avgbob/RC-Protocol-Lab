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
    # BR-7 / T-6: every UX asset the pages load, by name, and the Workbench backend with its reference derivation
    names = {name for _, name in entries}
    for needed in ['hopdiag-ng/app/ux/' + f for f in ('tokens.css', 'app.css', 'shell.css', 'transmitter.js', 'instructions.js',
                                                       'guidance.js', 'shell.js', 'workbench.js', 'guide.html')] + \
                  ['hopdiag-ng/app/ui.html', 'hopdiag-ng/app/p51.html', 'hopdiag-ng/app/workbench_gui.py', 'hopdiag-ng/app/stage_policy.py', 'hopdiag-ng/app/stage_policy.example.json', 'hopdiag-ng/app/stage_plan.example.json',
                   'milestone-e/reference/sgf22_f35_reference.py', 'milestone-e/GUI_BACKEND_INTERFACE.md']:
        assert needed in names and (package/needed).is_file(), 'review package lacks ' + needed
    for page in ('hopdiag-ng/app/ui.html', 'hopdiag-ng/app/p51.html', 'hopdiag-ng/app/ux/guide.html'):
        html = (package/page).read_text(encoding='utf-8')
        for ref in __import__('re').findall(r'/ux/([a-z0-9_-]+\.(?:js|css))', html):
            assert (package/'hopdiag-ng/app/ux'/ref).is_file(), page + ' loads a missing asset ' + ref
    subprocess.run(['python3', str(package/'hopdiag-ng/app/hdng_app.py'), '--self-test'],
                   cwd=package, check=True, stdout=subprocess.DEVNULL)
    env = dict(os.environ, HDNG_TEST_ROOT=str(package))
    subprocess.run(['python3', str(ROOT/'tools/test_gui_browser.py')], cwd=package, env=env, check=True)
    print(f'extracted package passed: {len(entries)} authenticated files')
