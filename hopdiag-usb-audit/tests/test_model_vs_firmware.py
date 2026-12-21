#!/usr/bin/env python3
"""Differential test: the firmware control core (compiled for the PC) against tools/p51ctl_model.py, on random
command streams with environment changes. Every reply byte and the restart/state outputs must agree.
    python3 test_model_vs_firmware.py [--streams N]"""
import random, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import p51ctl_model as M  # noqa: E402
from fwctl import FW, VARIANT  # noqa: E402
C3X = VARIANT == "c3x"

STREAMS = 300
VERBS = ["PING", "CAPS", "VERBS", "STATUS", "STOP", "HELLO", "DISARM", "VALIDATE", "BIND 1", "LOG 1", "FOO",
         "ARM n1 60 PMRF", "ARM n1 5 PMRF", "ARM x 200 PMRF", "ARM n1 60 PMR", "ARM toolongnonce 60 PMRF", "ARM n1 6x PMRF",
         "RENEW n1 30", "RENEW zz 30", "RENEW n1 0", "SET preset RX04", "SET preset 3", "SET preset RX10", "SET preset", "SET x 1",
         "APPLY", "APPLY 00000000", "APPLY 1 2 3 4"]


def gen(rng, model_hash):
    seq = 1; t = 1000; ops = []
    for _ in range(rng.randint(20, 120)):
        r = rng.random()
        if C3X and rng.random() < 0.05:                                # c3x: a new connection (DTR rise), often mid-line
            if rng.random() < 0.5:
                ops.append(("feed", M.frame(f"{seq} {rng.choice(VERBS)}")[:rng.randint(1, 12)])); seq += 1
            ops.append(("rise",))
            if rng.random() < 0.5: ops.append(("feed", "\r\n" + M.frame("1 HELLO") + "\n")); seq = 2
            ops.append(("svc",))
            continue
        if rng.random() < 0.06:                                         # c2: scripted APPLY + same-chunk revocation
            pr = rng.randrange(10); rv = rng.choice(["STOP", "DISARM", "HELLO", "PING"])
            for v in ("ARM n1 60 PMRF", f"SET preset RX{pr:02d}", "VALIDATE"):
                ops.append(("feed", M.frame(f"{seq} {v}") + "\n")); seq += 1; ops.append(("svc",))
            ops.append(("feed", M.frame(f"{seq} APPLY {model_hash(pr)}") + "\n" + M.frame(f"{seq + 1} {rv}") + "\n")); seq += 2
            ops.append(("pass",)); ops.append(("pass",))
            continue
        if r < 0.62:
            v = rng.choice(VERBS + ["APPLY*"] * 3)
            if v == "APPLY*": v = "APPLY " + model_hash(rng.randrange(10))
            s = seq if rng.random() > 0.08 else max(1, seq - 1)          # occasional reuse
            if rng.random() < 0.05: s = rng.choice([0, 70000])
            body = f"{s} {v}"
            line = M.frame(body)
            q = rng.random()
            if q < 0.04: line = body + "*00"
            elif q < 0.06: line = body
            elif q < 0.07: line = body + " " + "Q" * 70 + "*00"
            end = rng.choice(["\n", "\r\n"])
            if rng.random() < 0.10:                                      # c2: two commands in one USB chunk (IV-F001)
                seq += 1; line += end + M.frame(f"{seq} {rng.choice(['STOP', 'DISARM', 'HELLO', 'PING'])}")
            ops.append(("feed", line + end)); seq += 1
        elif r < 0.75: t += rng.choice([1, 100, 499, 1500, 2100, 6000, 61000]); ops.append(("time", t))
        elif r < 0.80: ops.append(("env", dict(option=rng.choice([0, 1, 2, 2, 2]))))
        elif r < 0.83: ops.append(("env", dict(tx=rng.choice([0, 0, 1, 4]))))
        elif r < 0.86: ops.append(("env", dict(bind=rng.random() < 0.3)))
        elif r < 0.89: ops.append(("env", dict(host=rng.random() < 0.8)))
        elif r < 0.91: ops.append(("env", dict(scope=rng.random() < 0.7)))   # c2: radio selects another protocol
        elif r < 0.93: ops.append(("pass",))                               # loop(): two service calls, then restart
        elif r < 0.95: ops.append(("init",))
        else: ops.append(("svc",))
        ops.append(("svc",))
    return ops


class Differential(unittest.TestCase):
    def test_random_streams(self):
        rng = random.Random(51)
        total = 0
        for k in range(STREAMS):
            fw, m = FW(), M.Module("c3x" if C3X else "c2")
            env = dict(option=2, tx=0, bind=False, host=True, scope=True)
            for op in gen(rng, lambda i: f"{M.cfg_hash(i):08x}"):
                if op[0] == "feed": fw.L.h_feed(op[1].encode(), len(op[1])); m.feed(op[1])
                elif op[0] == "rise":
                    fw.L.h_dtr_rise(); m.dtr_rise()
                    self.assertEqual(fw.L.h_stale_left(), m.stale_left(), (k, "rise"))
                elif op[0] == "time": fw.at(op[1]); m.now = op[1]
                elif op[0] == "env":
                    env.update(op[1]); fw.set(env["option"], env["tx"], int(env["bind"]), int(env["host"]), int(env["scope"]))
                    m.option, m.edgetx, m.binding, m.host, m.in_scope = env["option"], env["tx"], env["bind"], env["host"], env["scope"]
                elif op[0] == "init":
                    if fw.L.h_flag(): self.assertEqual(fw.init(), -1 if (r := m.protocol_init()) is None else r, (k, op))
                elif op[0] == "pass":
                    for _ in range(2):
                        a, b = fw.service(), m.service(); total += 1; self.assertEqual(a, b, (k, op))
                    self.assertEqual(fw.L.h_flag(), int(m.flag), (k, "pass"))
                    if fw.L.h_flag(): self.assertEqual(fw.init(), -1 if (r := m.protocol_init()) is None else r, (k, op))
                else:
                    a, b = fw.service(), m.service(); total += 1
                    self.assertEqual(a, b, (k, op))
                    self.assertEqual(fw.L.h_flag(), int(m.flag), k)
                    self.assertEqual((fw.st("armed"), fw.st("effective"), fw.st("active")), (int(m.armed), m.effective(), m.active), k)
        print(f"\n{STREAMS} streams, {total} service calls compared")


if __name__ == "__main__":
    if "--streams" in sys.argv:
        i = sys.argv.index("--streams"); STREAMS = int(sys.argv[i + 1]); del sys.argv[i:i + 2]
    unittest.main(verbosity=1)
