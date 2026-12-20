"""Focused terminal kit tests with simulated read-only diagnostic USB output."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import diagnostic
import launcher


class FakeSerial:
    def __init__(self, chunks):
        self.chunks = list(chunks)
        self.read_calls = 0

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self, size):
        self.read_calls += 1
        return self.chunks.pop(0) if self.chunks else b""

    # Deliberately no write() method: the launcher must stay receive-only.


def stream(*events):
    return b"".join(diagnostic.encode_event(i, i * 15910, *event) for i, event in enumerate(events))


class DiagnosticTests(unittest.TestCase):
    def test_candidate_progress_and_recommendation(self):
        p = diagnostic.Progress("stock-handshake")
        data = stream(("IDENT", 0x080014, 0x8F, 0x15342444),
                      ("A0_LISTEN", 1, 0, 825), ("ACK_EMPTY", 1, 825, 0),
                      ("A0_CONTINUE", 2, 1, 0), ("A0_POST_ACK", 2, 0, 0),
                      ("A0_POST_ACK", 1, 0, 0), ("A1_SEND", 1, 14, 0),
                      ("FLIGHT_START", 8, 20, 0), ("OP_REPLY", 1, 0xE0, 1))
        for line in data.splitlines(keepends=True):
            self.assertIsNotNone(p.feed(line))
        self.assertEqual(p.recommendation()[0], None)
        self.assertIn("operational replies", p.stage())
        self.assertEqual(p.counts["A0_POST_ACK"], 2)

    def test_fallback_paths_and_generated_confirm_identity(self):
        p = diagnostic.Progress("stock-handshake")
        for line in stream(("IDENT", 0x123456, 0, 0), ("A0_LISTEN", 1, 255, 825)).splitlines(keepends=True):
            p.feed(line)
        self.assertEqual(p.recommendation()[0], "stock-id")
        q = diagnostic.Progress("stock-handshake")
        for line in stream(("IDENT", 0x123456, 0, 0), ("A0_LISTEN", 1, 0, 825),
                           ("ACK_EMPTY", 1, 825, 0), ("A1_SEND", 1, 14, 0),
                           ("FLIGHT_START", 0, 0, 0)).splitlines(keepends=True):
            q.feed(line)
        self.assertEqual(q.recommendation()[0], "confirm-listen")
        confirm = diagnostic.Progress("confirm-listen")
        confirm.feed(diagnostic.encode_event(0, 0, "IDENT", 0x123456, 0, 0))
        confirm.feed(diagnostic.encode_event(1, 1, "A1_REPLY", 6, 0x510000, 0x080014))
        self.assertEqual(confirm.identity, 0x123456)
        self.assertEqual(confirm.confirm_codes[0x51], 1)

    def test_raw_preservation_and_one_export(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "firmware").mkdir()
            for variant in ("stock-handshake",):
                name = launcher.VARIANTS[variant][0]
                shutil.copyfile(Path(__file__).resolve().parents[1] / "dist" / name, root / "firmware" / name)
                shutil.copyfile(Path(__file__).resolve().parents[1] / "dist" / f"{variant}.json", root / "firmware" / f"{variant}.json")
            good = stream(("IDENT", 0x123456, 0, 0), ("A0_LISTEN", 1, 255, 825),
                          ("A0_TX_TIMEOUT", 600, 0, 0))
            bad = b"arbitrary unfiltered text\x00\xff\n"
            payload = good + bad + b"partial"
            fake = FakeSerial([payload[:7], payload[7:31], payload[31:]])
            with patch.object(launcher, "ROOT", root), patch.object(launcher.serial, "Serial", return_value=fake), \
                 patch("builtins.input", return_value="LED blinking"), contextlib.redirect_stdout(io.StringIO()):
                next_variant = launcher.capture("stock-handshake", "COM9", 0.03)
                exported = launcher.export_all()
            self.assertEqual(next_variant, "stock-id")
            session = next((root / "captures").iterdir())
            self.assertEqual((session / "usb.raw").read_bytes(), payload)
            self.assertEqual((session / "trailing_fragment.bin").read_bytes(), b"partial")
            self.assertIn("A0_TX_TIMEOUT", json.loads((session / "summary.json").read_text())["events"])
            with zipfile.ZipFile(exported) as z:
                self.assertEqual(z.read("captures/" + session.name + "/usb.raw"), payload)


if __name__ == "__main__":
    unittest.main()
