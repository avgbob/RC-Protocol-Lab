import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import computer_control_runner as runner


class FakePort:
    def __init__(self):
        self.now = 0.0
        self.output = bytearray()
        self.mode = self.run = self.auth = 0
        self.rx, self.opt = 8, 0
        self.commands = []

    def read(self, count):
        self.now += .1
        result = bytes(self.output[:count])
        del self.output[:count]
        return result

    def write(self, data):
        body, check = data.strip().split(b"*")
        assert runner.checksum(body) == int(check, 16)
        seq, command = body.decode().split(" ", 1)
        self.commands.append(command)
        if command == "PING": detail = "P51_CTRL_1"
        elif command == "STATUS":
            detail = f"mode={self.mode},edge_rx=8,edge_opt=0,rx={self.rx},opt={self.opt},run={self.run},auth={self.auth}"
        elif command == "ENTER": self.mode, self.run, detail = 1, 0, "ENTERED_RF_OFF"
        elif command.startswith("SET RX "): self.rx, detail = int(command[7:]), "SET_APPLIED_RF_OFF"
        elif command.startswith("SET OPT "): self.opt, detail = int(command[8:]), "SET_APPLIED_RF_OFF"
        elif command == "AUTHORIZE": self.auth, detail = 1, "ONE_RUN_30S"
        elif command.startswith("RUN "): self.run, self.auth, detail = 1, 0, "BIND_REQUESTED"
        elif command == "STOP": self.run, detail = 0, "RF_OFF"
        elif command == "RELEASE": self.mode, detail = 0, "RELEASED"
        else: raise AssertionError(command)
        reply = f"Z,0,{seq},OK,{detail}".encode()
        self.output.extend(reply + f"*{runner.checksum(reply):02X}\n".encode())


class RunnerTests(unittest.TestCase):
    def test_sequence_and_capture_filter(self):
        port = FakePort(); raw = io.BytesIO(); journal = io.StringIO()
        link = runner.ControlLink(port, raw, journal, clock=lambda: port.now)
        port.output.extend(b"P,1,10,SESSION,0,0,0,*6A\n")
        self.assertEqual(link.command("PING"), "P51_CTRL_1")
        self.assertEqual(raw.getvalue(), b"P,1,10,SESSION,0,0,0,*6A\n")
        self.assertEqual(link.status()["edge_rx"], 8)
        self.assertNotIn(b"Z,", raw.getvalue())

    def test_full_aircraft_off_sequence(self):
        port = FakePort(); link = runner.ControlLink(port, io.BytesIO(), io.StringIO(), clock=lambda: port.now)
        result = runner.run_aircraft_off(link, 1, 1, clock=lambda: port.now)
        self.assertEqual([x["option"] for x in result], [1, 0])
        self.assertEqual(port.run, 0)
        self.assertEqual(port.mode, 1)  # remain under control, RF off until explicit RELEASE
        self.assertEqual(port.commands.count("RUN 1"), 2)
        self.assertIn("STOP", port.commands)
        self.assertEqual(port.commands[-1], "STOP")

    def test_set_requires_readback_match(self):
        port = FakePort(); link = runner.ControlLink(port, io.BytesIO(), io.StringIO(), clock=lambda: port.now)
        link.command("ENTER")
        original = port.write
        def wrong_set(data):
            if b"SET RX" in data:
                original(data)
                port.rx = 8
            else: original(data)
        port.write = wrong_set
        with self.assertRaises(runner.ControlError):
            link.set_verified("RX", 0)

    def test_emergency_cancel_stops_and_keeps_control(self):
        port = FakePort(); link = runner.ControlLink(port, io.BytesIO(), io.StringIO(), clock=lambda: port.now)
        with self.assertRaisesRegex(runner.ControlError, "emergency stop"):
            runner.run_aircraft_off(link, 2, 2, clock=lambda: port.now, cancel=lambda: port.run == 1)
        self.assertEqual(port.run, 0)
        self.assertEqual(port.mode, 1)
        self.assertEqual(port.commands[-1], "STOP")


if __name__ == "__main__":
    unittest.main()
