#!/usr/bin/env python3
"""P51 USB-control host tool, protocol 1 (Windows, Linux, macOS; Python 3.8+, pyserial for a real port).

    python p51ctl_host.py --port COM5 probe                 read-only: identity, capabilities, status
    python p51ctl_host.py --port COM5 first-test            the first bench procedure (FIRST_HARDWARE_TEST.md)
    python p51ctl_host.py --selftest first-test             the same procedure against the protocol model, no hardware
    python p51ctl_host.py --port COM5 capture --seconds 600  passive: record the log of ANY R2-family image (R2, TFIX1,
                                                             USBCTL1) and summarise LOG_TIMING / LOG_COUNTS; sends nothing

Every byte received is written to a capture file (p51ctl_capture_<time>.log) and a JSON report is written next to
it. The tool never sends a command that changes RF configuration without the four operator confirmations, and it
sends STOP on any error or Ctrl-C while armed."""
import argparse, json, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROTO = 1
IDENT = {0: 0x080014, 1: 0x090013}      # IDENT record field a for RX00 / RX01 (high<<16 | low)


def frame(body):
    x = 0
    for c in body.encode():
        x ^= c
    return f"{body}*{x:02X}\r\n"


def check(line):
    body, sep, ck = line.rpartition("*")
    if not sep: return False
    x = 0
    for c in body.encode("latin-1"):
        x ^= c
    return ck.upper() == f"{x:02X}"


def parse_z(line):
    f = line.rpartition("*")[0].split(",")
    return {"seq": int(f[1]), "ok": f[2] == "OK", "code": f[3], **dict(kv.split("=", 1) for kv in f[4:] if "=" in kv)}


class SerialPort:
    def __init__(self, name):
        import serial  # pyserial
        self.s = serial.Serial(name, 115200, timeout=0.02)
        self.s.dtr = True
        self.t0 = time.monotonic()

    def write(self, data): self.s.write(data.encode())
    def read(self): return self.s.read(4096)
    def sleep(self, s): time.sleep(s)
    def now(self): return time.monotonic() - self.t0
    def close(self): self.s.close()


class ModelPort:
    """Offline stand-in: the protocol model plus synthetic EPOCH/IDENT records on each protocol restart."""
    def __init__(self):
        sys.path.insert(0, str(HERE.parent / "tools"))
        import p51ctl_model as M
        self.M = M; self.m = M.Module(); self.m.option = 2; self.t = 0.0; self.buf = b""; self.seq = 100

    def write(self, data): self.m.feed(data)

    def _step(self):
        self.m.now = 1000 + int(self.t * 1000)
        out = self.m.service()
        if self.m.flag:
            p = self.m.protocol_init()
            for ev, a in (("EPOCH", self.m.epoch), ("IDENT", self.M.PRESETS[p][0] << 16 | self.M.PRESETS[p][1])):
                body = f"P,{self.seq},{int(self.t * 1e6)},{ev},{a},0,0,"; self.seq += 1
                x = 0
                for c in body.encode(): x ^= c
                self.buf += f"{body}*{x:02X}\n".encode()
        if int(self.t * 10) % 10 == 0:
            body = f"P,{self.seq},{int(self.t * 1e6)},LOG_TIMING,180,200,12,"
            x = 0
            for c in body.encode(): x ^= c
            self.buf += f"{body}*{x:02X}\n".encode()
        self.buf += out.encode()

    def read(self):
        self.t += 0.01; self._step()
        b, self.buf = self.buf, b""
        return b

    def sleep(self, s):
        end = self.t + s
        while self.t < end: self.t += 0.01; self._step()

    def now(self): return self.t
    def close(self): pass


class Host:
    def __init__(self, port, capture):
        self.p = port; self.cap = open(capture, "w", encoding="latin-1", newline="")
        self.rx = b""; self.seq = 0; self.z = []; self.p_lines = []; self.bad = 0; self.armed = False

    def pump(self, dur=0.05):
        end = self.p.now() + dur
        while True:
            self.rx += self.p.read()
            while b"\n" in self.rx:
                l, self.rx = self.rx.split(b"\n", 1)
                line = l.decode("latin-1").strip()
                if not line: continue
                self.cap.write(f"{self.p.now():.3f} {line}\n")
                if not check(line): self.bad += 1; continue
                if line.startswith("Z,"): self.z.append(parse_z(line))
                elif line.startswith("P,"): self.p_lines.append(line)
            if self.p.now() >= end: break
            if isinstance(self.p, SerialPort): time.sleep(0.005)

    def cmd(self, body, wait=1.0, raw=None):
        """Send one command (or a raw line whose sequence number the caller chose) and return its reply or None."""
        if raw is None:
            self.seq += 1; raw = frame(f"{self.seq} {body}")
        want = int(raw.split(" ", 1)[0]) if raw.split(" ", 1)[0].isdigit() else 0
        n0 = len(self.z)
        self.p.write(raw)
        end = self.p.now() + wait
        while self.p.now() < end:
            self.pump(0.02)
            for r in self.z[n0:]:
                if r["seq"] == want: return r
        return None

    def ping_for(self, s):
        end = self.p.now() + s
        while self.p.now() < end:
            self.cmd("PING", 0.5); self.pump(0.4)

    def wait_ident(self, a, since, s=3.0, keepalive=True):
        """True when an IDENT record with field a arrives after p_lines[since]; PINGs every 0.5 s keep the link alive."""
        end = self.p.now() + s
        while True:
            for l in self.p_lines[since:]:
                f = l.split(",")
                if f[3] == "IDENT" and int(f[4]) == a: return True
            if self.p.now() >= end: return False
            if keepalive: self.cmd("PING", 0.5)
            self.pump(0.4)


def confirm(prompt, auto):
    if auto: return True
    return input(f"{prompt} Type YES to confirm: ").strip() == "YES"


def probe(h):
    r = {}
    for v in ("HELLO", "CAPS", "VERBS", "STATUS"):
        z = h.cmd(v); r[v] = z
    return r


def first_test(h, auto):
    steps = []
    def step(name, ok, detail=""):
        steps.append({"step": name, "pass": bool(ok), "detail": detail}); print(("PASS " if ok else "FAIL ") + name, detail)
        return ok
    pr = probe(h)
    if not step("identity", pr["HELLO"] and pr["HELLO"]["fw"] == "p51r2c1" and pr["CAPS"]["code"].startswith(f"CAPS;p={PROTO};"), pr.get("CAPS")):
        return steps
    st = pr["STATUS"]["code"]
    if not step("option 2 set at the radio", "opt=2" in st, st): return steps
    if not step("receiver number 00 at the radio", "tx=RX00" in st, st): return steps
    step("SET refused before ARM", h.cmd("SET preset RX01")["code"] == "NOT_ARMED")
    step("ARM refused without confirmations", h.cmd("ARM t1 30 PM")["code"] == "PREREQ_MISSING")
    step("reserved verb answered UNSUPPORTED", h.cmd("BIND 1")["code"] == "UNSUPPORTED")
    h.seq += 1; z = h.cmd(None, raw=f"{h.seq} PING*00\r\n"); step("bad checksum rejected with its seq", z and z["code"] == "BAD_CHECKSUM")
    h.cmd("PING"); s = h.seq; z = h.cmd(None, raw=frame(f"{s} CAPS")); step("reused seq rejected", z and z["code"] == "SEQ_REUSED")
    print("\nPhysical prerequisites (aircraft-off bench):")
    ok = all(confirm(q, auto) for q in ("Propellers removed?", "Motors disconnected?", "Aircraft restrained (or not powered)?",
                                        "Transmitter failsafe checked?"))
    if not step("operator confirmations", ok): return steps
    try:
        z = h.cmd("ARM t1 30 PMRF"); h.armed = bool(z and z["ok"]); step("ARM 30 s", h.armed, z and z["code"])
        step("SET RX01", h.cmd("SET preset RX01")["code"] == "REQUESTED_RX01")
        v = h.cmd("VALIDATE"); step("VALIDATE", v["code"].startswith("PENDING_RX01_"), v["code"])
        mark = len(h.p_lines); a = h.cmd("APPLY " + v["code"].rsplit("_", 1)[1]); step("APPLY", a["code"] == "APPLIED_RX01")
        step("restart with RX01 identity seen in the log", h.wait_ident(IDENT[1], mark))
        st = h.cmd("STATUS")["code"]; step("STATUS act=RX01 eff=RX01", "act=RX01" in st and "eff=RX01" in st, st)
        mark = len(h.p_lines); step("STOP", h.cmd("STOP")["code"] == "STOPPED"); h.armed = False
        step("revert to RX00 identity seen in the log", h.wait_ident(IDENT[0], mark))
        # watchdog
        z = h.cmd("ARM t2 30 PMRF"); h.armed = True
        h.cmd("SET preset RX01"); v = h.cmd("VALIDATE"); mark = len(h.p_lines); h.cmd("APPLY " + v["code"].rsplit("_", 1)[1])
        step("second apply seen in the log", h.wait_ident(IDENT[1], mark))
        n0 = len(h.z); mark = len(h.p_lines); h.pump(3.0)
        step("link watchdog: REVOKED_LINK after 2 s silence", any(r["code"] == "REVOKED_LINK" for r in h.z[n0:]))
        h.armed = False
        step("watchdog revert to RX00 seen in the log", h.wait_ident(IDENT[0], mark, keepalive=False))
        # lease
        h.cmd("ARM t3 5 PMRF"); h.armed = True; n0 = len(h.z); h.ping_for(6.5)
        step("lease expiry: REVOKED_LEASE after 5 s", any(r["code"] == "REVOKED_LEASE" for r in h.z[n0:])); h.armed = False
    finally:
        if h.armed: h.cmd("STOP")
    t = [l.split(",") for l in h.p_lines if l.split(",")[3] == "LOG_TIMING"]
    smax = max((int(f[4]) for f in t), default=None)
    step("capture integrity (no bad checksums)", h.bad == 0, f"bad={h.bad}")
    steps.append({"step": "service_max_us from LOG_TIMING (hardware measurement when run on hardware)", "pass": None, "detail": smax})
    return steps


def wrap_events(p_lines):
    """Consecutive A0_SEND / A1_SEND records whose spacing exceeds the typical spacing by one TIMER2 period
    (32,768 us +/- 300): the signature of a lost compare. The record tick is micros() (SysTick), independent of TIMER2.
    The late_max_us metric of R2 does not show these (it is computed from the 16-bit timer difference)."""
    out = {}
    for ev in ("A0_SEND", "A1_SEND"):
        ticks = [int(l.split(",")[2]) for l in p_lines if l.split(",")[3] in (ev, "EPOCH")]
        kinds = [l.split(",")[3] for l in p_lines if l.split(",")[3] in (ev, "EPOCH")]
        d = [(b - a) & 0xFFFFFFFF for a, b, ka, kb in zip(ticks, ticks[1:], kinds, kinds[1:]) if ka == ev and kb == ev]
        if not d: out[ev] = {"intervals": 0}; continue
        med = sorted(d)[len(d) // 2]
        out[ev] = {"intervals": len(d), "median_us": med, "one_period_late": sum(1 for x in d if abs(x - med - 32768) <= 300)}
    return out


def capture(h, seconds):
    """Passive recording. LOG_TIMING: a=service_max_us b=service_p99_us c=late_max_us."""
    h.pump(seconds)
    t = [l.split(",") for l in h.p_lines if l.split(",")[3] == "LOG_TIMING"]
    m = [l.split(",") for l in h.p_lines if l.split(",")[3] == "LOG_METRICS"]
    return {"seconds": seconds, "p_lines": len(h.p_lines), "bad_lines": h.bad, "reports": len(t),
            "service_max_us": max((int(f[4]) for f in t), default=None), "service_p99_us_max": max((int(f[5]) for f in t), default=None),
            "late_max_us": max((int(f[6]) for f in t), default=None), "timer2_wrap_signature": wrap_events(h.p_lines),
            "option_values_seen": sorted({int(f[6]) for f in m})}


def main():
    ap = argparse.ArgumentParser(); g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--port"); g.add_argument("--selftest", action="store_true")
    ap.add_argument("action", choices=["probe", "first-test", "capture"]); ap.add_argument("--out", default=".")
    ap.add_argument("--seconds", type=float, default=60)
    a = ap.parse_args()
    stamp = time.strftime("%Y%m%d_%H%M%S"); out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    port = ModelPort() if a.selftest else SerialPort(a.port)
    h = Host(port, out / f"p51ctl_capture_{stamp}.log")
    try:
        res = probe(h) if a.action == "probe" else capture(h, a.seconds) if a.action == "capture" else first_test(h, auto=a.selftest)
    except KeyboardInterrupt:
        res = {"aborted": True}
    finally:
        if h.armed: h.cmd("STOP")
        h.pump(0.2); h.cap.close(); port.close()
    rep = {"action": a.action, "selftest": a.selftest, "port": a.port, "result": res, "bad_lines": h.bad,
           "note": "selftest runs against the protocol model and is not a hardware result" if a.selftest else "hardware run"}
    (out / f"p51ctl_report_{stamp}.json").write_text(json.dumps(rep, indent=1, default=str) + "\n")
    if a.action == "first-test":
        fails = [s for s in res if isinstance(s, dict) and s["pass"] is False] if isinstance(res, list) else [1]
        print("\nRESULT:", "ALL STEPS PASSED" if not fails else f"{len(fails)} STEP(S) FAILED")
        sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
