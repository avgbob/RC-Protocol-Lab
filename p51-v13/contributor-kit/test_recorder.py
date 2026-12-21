import unittest
from pathlib import Path
from diagnostic import Progress, encode_event, parse_line


class RecorderTests(unittest.TestCase):
    def test_exact_v13_baseline_does_not_require_tx_done(self):
        for rx in (0, 1, 2, 5):
            p=Progress("configurable", rx_number=rx)
            for seq,name in enumerate(("IDENT","A0_LISTEN","ACK_EMPTY","A1_SEND","FLIGHT_START"),1):
                p.feed(encode_event(seq,seq*100,name,0x080014 if name=="IDENT" else 1))
            self.assertEqual(p.summary()["a1_tx_completion"],"deliberately_unobserved")
            self.assertIn("deliberately not observed",p.stage())
            self.assertEqual(p.summary()["aircraft_binding"],"not_determined_by_usb_log")

    def test_instrumented_missing_completion_is_not_a_clean_failure(self):
        p=Progress("configurable",rx_number=3)
        for seq,name in enumerate(("IDENT","A0_LISTEN","ACK_EMPTY","A1_SEND","FLIGHT_START"),1):
            p.feed(encode_event(seq,seq*100,name,0x090013 if name=="IDENT" else 1))
        self.assertIn("unverified",p.stage())
        self.assertEqual(p.summary()["a1_tx_completion"],"timeout_or_incomplete")

    def test_reconnect_presets_never_recommend_binding(self):
        for rx in (7, 8):
            for replies in (0, 3):
                p = Progress("configurable", rx_number=rx)
                p.feed(encode_event(1, 10, "IDENT", 0x090013 if rx == 7 else 0x080014))
                p.feed(encode_event(2, 20, "RECONNECT", rx))
                p.feed(encode_event(3, 30, "FLIGHT_START"))
                for n in range(replies):
                    p.feed(encode_event(4+n, 40+n, "OP_REPLY", 1, 0xD0))
                self.assertIn("reconnect", p.stage().lower())
                self.assertEqual(p.recommendation()[0], None)
                self.assertNotIn("bind", p.recommendation()[1].lower().replace("binding", ""))

    def test_reconnect_incomplete_and_unexpected_bind(self):
        p = Progress("configurable", rx_number=7)
        p.feed(encode_event(1, 10, "IDENT", 0x090013))
        self.assertIn("incomplete", p.stage())
        p.feed(encode_event(2, 20, "A0_SEND", 1))
        self.assertIn("Unexpected bind", p.stage())

    def test_echo_mismatch_is_valid_rf_observation(self):
        p = Progress("configurable")
        p.feed(encode_event(1, 10, "IDENT", 0x090013))
        p.feed(encode_event(2, 20, "A1_ECHO_BAD"))
        self.assertFalse(p.data_loss)
        self.assertEqual(p.echo_failures, 1)

    def test_disabled_and_no_data(self):
        self.assertEqual(Progress("configurable", log_option=1).summary()["integrity"], "logging_disabled")
        self.assertEqual(Progress("configurable").summary()["integrity"], "no_diagnostic_data")

    def test_option_one_with_metrics_is_unexpected_logging(self):
        p = Progress("configurable", rx_number=7, log_option=1)
        for n in range(30):
            p.feed(encode_event(n, n * 1_000_000, "LOG_METRICS", 2, 0, 0))
        self.assertEqual(p.summary()["integrity"], "unexpected_logging_while_disabled")
        self.assertFalse(p.data_loss)
        self.assertIn("Unexpected diagnostic", p.stage())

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
        self.assertEqual(progress.summary()["integrity"], "corrupt_or_overflow")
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
