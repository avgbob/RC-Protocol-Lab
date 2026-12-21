"""Replay harness output through consolidated-build/bench_recorder.py with a fake serial port.

Checks the recorder's own control flow: drain after --seconds until the tail is verified,
separate output directory, summary contents. The clock is accelerated: each read advances it.
"""
import importlib.util
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path

import fwsim as f

REC = f.ROOT / "consolidated-build" / "bench_recorder.py"


def run_recorder(data, args, per_read_s=0.01, chunk=64):
    stream = {"pos": 0}
    clock = {"t": 0.0}

    class FakeSerial:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n):
            clock["t"] += per_read_s
            p = stream["pos"]
            out = data[p:p + min(n, chunk)]
            stream["pos"] += len(out)
            return out

    fake = types.ModuleType("serial")
    fake.Serial = FakeSerial
    fake.SerialException = OSError
    sys.modules["serial"] = fake
    spec = importlib.util.spec_from_file_location("bench_recorder_under_test", REC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.time.monotonic = lambda: clock["t"]
    out = Path(tempfile.mkdtemp()) / "cap"
    sys.argv = ["bench_recorder.py", "--skip-hash", "--out", str(out), *args]
    mod.main()
    return json.loads((out / "summary.json").read_text()), out


class BenchRecorderReplay(unittest.TestCase):
    def test_drains_until_tail_verified(self):
        s = f.Sim(rx=7, aircraft=f.Aircraft(accepts_identity=(9, 0x13))).run(30_000_000)
        meta, out = run_recorder(s.capture(), ["--rx", "7", "--seconds", "5", "--drain-seconds", "50"])
        self.assertEqual(meta["ended_by"], "tail_verified")
        self.assertTrue(meta["tail_verified"])
        self.assertEqual(meta["integrity"], "complete_capture")
        self.assertEqual(meta["identity_hex"], "090013")
        self.assertTrue((out / "usb.raw").exists() and (out / "chunks.jsonl").exists())

    def test_output_directory_must_be_new(self):
        s = f.Sim(rx=7).run(2_000_000)
        meta, out = run_recorder(s.capture(), ["--rx", "7", "--seconds", "5", "--drain-seconds", "1"])
        with self.assertRaises(FileExistsError):
            sys.argv = ["bench_recorder.py", "--skip-hash", "--out", str(out), "--rx", "7"]
            spec = importlib.util.spec_from_file_location("bench_recorder_again", REC)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            mod.main()

    def test_logging_disabled_capture(self):
        meta, out = run_recorder(b"", ["--rx", "7", "--option", "1", "--seconds", "5", "--drain-seconds", "1"])
        self.assertEqual(meta["integrity"], "logging_disabled")
        self.assertEqual(meta["ended_by"], "logging_disabled")


if __name__ == "__main__":
    unittest.main()
