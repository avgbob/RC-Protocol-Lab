"""Cross-platform RX build command and actual image compatibility checks, offline."""
import pathlib
import sys
import tempfile
import unittest.mock as mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import build_irx4_candidate as b
import inspect_irx4_image as image

assert b.inspection_hook('win32').endswith('cmd /c exit 0')
assert b.inspection_hook('linux').endswith('/bin/true')
assert b.inspection_hook('darwin').endswith('/usr/bin/true')
packaged = next((ROOT / 'firmware/irx4_rx/bin').glob('*.bin'))
original = packaged.read_bytes()
assert image.inspect(packaged)['body_bytes'] == 25024
assert image.inspect(packaged)['body_sha256'] == '69a544bbccc2d0f14d101df2f94c3bb8ab90ae8829b70e05ef5e2aba189877e2'
# Mock only the compiler invocation to check the wrapper's artifact, flags, and manifest.
with tempfile.TemporaryDirectory() as directory:
    out = pathlib.Path(directory) / 'inspection'
    def run(command, **kwargs):
        assert command[1] == 'compile' and '--upload' not in command
        assert b.inspection_hook() in command
        build = out / 'build'; build.mkdir()
        (build / 'irx4_rx.ino.bin').write_bytes(original[:-24])
        return mock.Mock(returncode=0, stdout='offline mock', stderr='')
    with mock.patch.object(b.subprocess, 'check_output', side_effect=['mock-cli', '{"platforms":[{"id":"multi4in1:STM32F1","installed_version":"1.3.1"}]}']), mock.patch.object(b.subprocess, 'run', side_effect=run):
        report = b.build(out)
    assert report['image']['signature'] is None and report['flash_authorized'] is False
    assert report['image_body_sha256'] == image.inspect(packaged)['body_sha256']
    assert (out / 'hdng-rx-irx4plus-UNSIGNED-INSPECTION-ONLY.bin').exists()
assert packaged.read_bytes() == original
reference = ROOT.parent / "research/F35_SGF22_FINAL_20261217/firmware/bin/HOPDIAG341_USB.bin"
if reference.is_file():
    a, b = image.inspect(packaged), image.inspect(reference)
    assert a["signature"]["version"] == "00000000" and b["signature"]["channel_order"] == "AETR"
    assert "channel_order" in image.compare(a, b)["signature_differences"] and not a["flash_authorized"]
print('PASS: cross-platform hooks, inspection-only wrapper, packaged body integrity')
