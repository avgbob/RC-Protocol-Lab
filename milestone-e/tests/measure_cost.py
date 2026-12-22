#!/usr/bin/env python3
"""Cost of one p51_service() call on the Milestone E image with the USB transmit driver EXECUTED: the most expensive call
found for every command line of the runtime contract, directed and then in a seeded random mix.

Each directed line is measured in every combination of: line end; 0 or 64 stale bytes of an earlier connection to discard
in the same call; a full 64-byte reply chunk waiting to be handed over; first execution or retransmission; and with the
module armed, with a candidate requested. Counts are instructions. 18,000 (500 us at 72 MHz and CPI 2) is the limit. The
result is the largest value found, without interrupts; it is not a proven bound.
    E1_ELF=<elf> python3 measure_cost.py [--mix 40] [--json out]"""
import argparse, json, random, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_milestone_e as T                 # noqa: E402
import test_usbctl3_r3 as R3                 # noqa: E402
from usbctl3_emu import Radio, frame         # noqa: E402
LIMIT = 18000
SETS = ["SET id FFFFFF", "SET a0 AA", "SET crc FF", "SET crc auto", "SET row 4", "SET ord 3", "SET hop 53525150", "SET hop auto",
        "SET hop 53525152", "SET a1 40", "SET grid 1", "SET lis 1", "SET cold 1", "SET rc 1", "SET from RX09", "SET preset RX09",
        "SET hop 0A141E54", "SET id 12345G", "SET unknown 1"]
OTHER = ["CFG", "STATUS", "CAPS", "VERBS", "PING", "STOP", "DISARM", "HELLO abcd1234", "RENEW n1 120", "ARM n1 120 PMRF", "VALIDATE",
         "APPLY 00000000", "APPLY 00000000 BIND 30", "APPLY 00000000 BOND 30", "BIND", "FROB"]
LONG = ["CFG " + "x" * 50, "SET id " + "F" * 46, "SET hop " + "5" * 45, "APPLY 00000000 BIND " + "9" * 33, "x" * 57, "A B C D " + "E" * 49, "1 2 3 4 5 6 7 8 " * 3 + "9"]


class Meter:
    def __init__(self): self.top = {}
    def service(self, r, b, tag):
        b.deliver(); n = b.call("p51_service()")
        r.collect()
        if n > self.top.get(tag, (0,))[0]: self.top[tag] = (n,)
        return n


def board(candidate=True, flying=False):
    r, b = R3.drv(); b.read_budget = None; c = T.Ctl(r); c.arm(lease=120)
    x = T.cand("FFFFFF", a0="FF", crc="FF", hops=[83, 82, 81, 80], a1=40, grid=True, listen=True)
    if flying: assert c.candidate(x) == "APPLIED_CU"
    if candidate:
        for l in T.C.wire(x): c(l)
        c("VALIDATE")
    r.run(6); return r, b, c


def directed(m):
    for flying in (False, True):
        r, b, c = board(flying=flying); snap = R3.snapshot(r)
        pend = c("VALIDATE")[-1].rsplit("_", 1)[1]
        R3.restore(r, snap)
        lines = SETS + OTHER + [f"APPLY {pend}", f"APPLY {pend} BIND 30"] + LONG
        for body in lines:
            for end in (b"\n", b"\r\n"):
                for busy in (False, True):
                    for stale in (False, True):
                        R3.restore(r, snap); b.read_budget = None
                        if stale:                       # 64 bytes of an earlier host, then a new connection: discarded first
                            b.host_write(b"5 PING" + b"y" * 58); b.deliver(); b.line_state(False); b.line_state(True)
                        if busy:
                            b.read_budget = 0; b.host_write(frame("64000 STATUS").encode() + b"\n"); m.service(r, b, "busy"); m.service(r, b, "busy")
                            b.read_budget = None
                        f = frame(f"65001 {body}").encode()
                        for rep in (0, 1):
                            b.host_write(f + end)
                            for _ in range(4): m.service(r, b, f"{body[:22]}{' (repeat)' if rep else ''}")


def mix(m, seed, passes=300):
    rnd = random.Random(seed); r, b, c = board(flying=bool(seed & 1)); q = [100]
    def line(x): q[0] += 1; return frame(f"{q[0]} {x}").encode() + rnd.choice((b"\r\n", b"\n", b"\r"))
    for _ in range(passes):
        z = rnd.random()
        if z < 0.5: b.host_write(line(rnd.choice(SETS + OTHER + LONG)))
        elif z < 0.6: b.host_write(b"".join(line(rnd.choice(SETS)) for _ in range(5)))
        elif z < 0.7:
            v = [Radio.code(l) for l in r.lines[-4:] if R3.cs_ok(l) and l.count(",") >= 4 and Radio.code(l).startswith("PENDING_")]
            b.host_write(line(f"APPLY {v[-1].rsplit('_', 1)[1]}{rnd.choice(('', ' BIND 3'))}") if v else line("VALIDATE"))
        elif z < 0.75: b.host_write(bytes(rnd.randrange(32, 127) for _ in range(rnd.randrange(1, 140))) + b"\r\n")
        elif z < 0.79: b.line_state(False); b.line_state(True)
        elif z < 0.80: b.bus_reset(); b.enumerate(); b.line_state(True)
        elif z < 0.84: b.host_write(line("HELLO n1") + line("ARM n1 120 PMRF"))
        b.read_budget = rnd.choice((None, None, 0, 1, 64))
        r.t += 10; b.set_ms(r.t); r.update_all()
        for _ in range(2): m.service(r, b, "random mix")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--mix", type=int, default=40); ap.add_argument("--json"); a = ap.parse_args()
    R3.ELF = T.E1; m = Meter(); directed(m); print("directed", max(v[0] for v in m.top.values()), flush=True)
    for s in range(a.mix): mix(m, s); print("mix", s, m.top["random mix"][0], flush=True)
    rows = sorted(((n, t) for t, (n,) in m.top.items()), reverse=True)
    for n, t in rows[:25]: print(f"{n:6d}  {n / 72:5.0f}-{n / 36:4.0f} us  {t}")
    print(f"MAX {rows[0][0]} of {LIMIT}: {'within' if rows[0][0] < LIMIT else 'OVER'} the limit")
    if a.json: Path(a.json).write_text(json.dumps({"max": rows[0][0], "limit": LIMIT, "rows": rows}, indent=1) + "\n")
    return 0 if rows[0][0] < LIMIT else 1


if __name__ == "__main__":
    sys.exit(main())
