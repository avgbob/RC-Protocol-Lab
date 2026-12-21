import unittest
from pathlib import Path
from diagnostic import Progress, encode_event, parse_line


class RecorderTests(unittest.TestCase):
    def test_full_confirmation_payload_and_timestamps(self):
        line = encode_event(7, 123456, "A1_REPLY", 6, 1, 0, b"\x51\x00\x00\x09\x00\x13")
        event, error = parse_line(line)
        self.assertIsNone(error)
        self.assertEqual(event["raw_hex"], "510000090013")
        self.assertEqual(event["firmware_tick_us"], 123456)
        self.assertNotIn("host_arrival_utc", event)

    def test_detects_loss_and_rejects_full_classification(self):
        progress = Progress("configurable")
        progress.feed(encode_event(1, 100, "IDENT", 0x090013))
        progress.feed(encode_event(3, 300, "LOG_OVERFLOW", 2))
        self.assertTrue(progress.data_loss)
        self.assertEqual(progress.summary()["integrity"], "partial")
        self.assertIn("DATA LOSS", progress.stage())

    def test_invalid_six_byte_response_is_rejected(self):
        event, error = parse_line(encode_event(1, 100, "A1_REPLY", 6, raw=b"\x51"))
        self.assertIsNone(event)
        self.assertEqual(error, "format")

    def test_capture_has_no_blocking_operator_input(self):
        launcher = (Path(__file__).parent / "launcher.py").read_text()
        capture = launcher.split("def capture(", 1)[1].split("def export_all(", 1)[0]
        reading = capture.split("while time.monotonic() < deadline:", 1)[1].split("except KeyboardInterrupt:", 1)[0]
        self.assertNotIn("input(", reading)
        self.assertIn("connection.read(256)", capture)
        self.assertNotIn("connection.write(", capture)
        self.assertIn('"host_arrival_utc": utc()', capture)


if __name__ == "__main__":
    unittest.main()
