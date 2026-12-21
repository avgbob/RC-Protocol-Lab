"""Behavioral regression cases for the diagnostic option and USB drain gate."""
from collections import deque
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent
RF = (ROOT / "buildsrc/Multiprotocol/SGF22_nrf24l01.ino").read_text()
PROTOS = (ROOT / "buildsrc/Multiprotocol/Multi_Protos.ino").read_text()


class Logger:
    def __init__(self, option=0):
        self.option = option
        self.queue = deque()
        self.pending = b""
        self.dropped = 0
        self.last_metrics = 0
        self.sent = []

    def record(self, name):
        if self.option == 1:
            return
        if len(self.queue) == 63:
            self.dropped += 1
        else:
            self.queue.append(name)

    def service(self, tick):
        if self.option == 1:
            self.queue.clear()
            self.pending = b""
            self.dropped = 0
            return
        if not self.pending:
            if self.queue:
                self.pending = self.queue.popleft().encode()
            elif self.dropped:
                self.pending = f"LOG_OVERFLOW:{self.dropped}".encode()
                self.dropped = 0
            elif tick - self.last_metrics >= 1_000_000:
                self.pending = f"LOG_METRICS:{self.option}".encode()
                self.last_metrics = tick
            else:
                return
        self.sent.append(self.pending[:64])
        self.pending = self.pending[64:]


class OptionLoggingTests(unittest.TestCase):
    def test_source_uses_live_option_and_advertises_control_only_in_diag(self):
        # SOURCE TEXT ONLY.  This passed while images 0d42c629 and 6673e126 were built WITHOUT the
        # Multi_Protos.ino change (defective amalgamation).  Compiled metadata is tested in
        # tools/test_build_fidelity.py (translation unit, preprocessed unit, ELF table, image).
        self.assertIn("return option != 1", RF)
        service = RF[RF.index("void p51_service()"):]
        self.assertLess(service.index("if(!p51_recording())"), service.index("if(!Serial)"))
        self.assertIn("#ifdef P51_DIAG_USB\n\t\t{PROTO_SGF22", PROTOS)
        self.assertIn("6, OPTION_OPTION", PROTOS)
        self.assertIn("6, OPTION_NONE", PROTOS)

    def test_initialization_disabled_and_periodic_metrics(self):
        logger = Logger(option=1)
        logger.record("IDENT")
        for tick in (0, 1_000_000, 2_000_000):
            logger.service(tick)
        self.assertEqual(logger.sent, [])
        logger.option = 0
        logger.service(3_000_000)
        self.assertEqual(logger.sent, [b"LOG_METRICS:0"])

    def test_live_transition_clears_queue_and_pending_line(self):
        logger = Logger()
        logger.record("IDENT")
        logger.pending = b"PARTIAL-RECORD"
        logger.option = 1
        logger.service(1_000_000)
        self.assertEqual((list(logger.queue), logger.pending, logger.sent), ([], b"", []))
        logger.option = 0
        logger.service(1_000_100)
        self.assertEqual(logger.sent, [b"LOG_METRICS:0"])

    def test_deferred_overflow_is_not_emitted_after_disable(self):
        logger = Logger()
        for _ in range(65):
            logger.record("EVENT")
        self.assertEqual(logger.dropped, 2)
        logger.option = 1
        logger.service(1_000_000)
        logger.option = 0
        logger.service(1_000_100)
        self.assertEqual(logger.dropped, 0)
        self.assertNotIn(b"LOG_OVERFLOW:2", logger.sent)

    def test_enabled_overflow_is_emitted_after_queue_drains(self):
        logger = Logger()
        for _ in range(65):
            logger.record("EVENT")
        for tick in range(64):
            logger.service(tick)
        self.assertEqual(logger.sent[-1], b"LOG_OVERFLOW:2")


if __name__ == "__main__":
    unittest.main()
