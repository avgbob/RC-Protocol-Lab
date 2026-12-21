import io
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from computer_control_runner import ControlLink, ControlError, run_aircraft_off, line_for
from control_simulator import SimControlTransport, defaults, config_hash


class SimulatorTest(unittest.TestCase):
    def link(self):
        dev = SimControlTransport()
        return dev, ControlLink(dev, io.BytesIO(), io.StringIO())

    def test_capabilities_atomic_config_and_readback(self):
        dev, link = self.link()
        self.assertIn('SIM_P51_CTRL_2', link.command('CAPS'))
        self.assertEqual(link.command('PING'), 'P51_CTRL_1')
        link.command('ENTER')
        link.set_verified('RX', 0)
        self.assertEqual(link.command('BEGIN EXP01'), 'STAGED')
        link.command('PARAM OP_COUNTER_START 38')
        link.command('PARAM OP_FIRST_HOP_INDEX 3')
        self.assertEqual(link.command('GET OP_COUNTER_START'), 'OP_COUNTER_START=0')
        reply = link.command('COMMIT')
        self.assertIn(config_hash(dev.effective), reply)
        self.assertEqual(dev.effective['op_counter_start'], 38)
        self.assertEqual(dev.effective['op_first_hop_index'], 3)
        self.assertEqual(link.command('GET OP_FIRST_HOP_INDEX'), 'OP_FIRST_HOP_INDEX=3')
        self.assertEqual(link.command('STOP'), 'RF_OFF')
        self.assertEqual(link.command('RELEASE'), 'RELEASED')
        self.assertEqual(link.status()['mode'], 0)

    def test_invalid_and_sequence_replay(self):
        dev, link = self.link()
        link.command('ENTER')
        link.command('BEGIN EXP02')
        link.command('PARAM INTER_A1_POWER_DOWN 1')
        link.command('PARAM A1_LISTEN_WINDOW_US 700')
        with self.assertRaises(ControlError): link.command('COMMIT')
        self.assertEqual(dev.effective, defaults(0))
        old = len(dev.buffer)
        dev.write(line_for(dev.last_seq, 'STOP'))
        self.assertFalse(dev.run)
        self.assertGreater(len(dev.buffer), old)
        dev.write(b'9 STOP*00\n')
        self.assertIn(b'CHECKSUM', dev.read(1024))

    def test_watchdog_emergency_and_authorized_runner(self):
        dev, link = self.link()
        self.assertEqual(link.status()['mode'], 0)
        result = run_aircraft_off(link, 1, 1)
        self.assertEqual([r['option'] for r in result], [1, 0])
        self.assertEqual(link.status()['run'], 0)
        self.assertFalse(dev.run)
        self.assertIn(b'P,', link.raw.getvalue())
        link.command('AUTHORIZE')
        link.command('RUN 1')
        dev.last_heartbeat = time.monotonic() - 3
        dev.advance()
        self.assertFalse(dev.run)
        self.assertEqual(link.command('STOP'), 'RF_OFF')

    def test_disconnect_and_timeout(self):
        dev, link = self.link()
        dev.drop_next_ack = True
        self.assertEqual(link.command('PING', timeout=.01, retries=1), 'P51_CTRL_1')
        dev.disconnected = True
        with self.assertRaises(OSError): link.command('STATUS', timeout=.01, retries=0)


if __name__ == '__main__': unittest.main()
