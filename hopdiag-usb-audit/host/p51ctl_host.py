#!/usr/bin/env python3
"""P51 USB-control host tool, protocol 1 (Windows, Linux, macOS; Python 3.8+, pyserial for a real port).

    python p51ctl_host.py --port COM5 probe                 read-only: identity, capabilities, status
    python p51ctl_host.py --port COM5 first-test            the first bench procedure (FIRST_HARDWARE_TEST.md)
    python p51ctl_host.py --selftest first-test             the same procedure against the protocol model, no hardware
    python p51ctl_host.py --port COM5 capture --seconds 600  passive: record the log of ANY R2-family image (R2, TFIX1,
                                                             USBCTL1) and summarise LOG_TIMING / LOG_COUNTS; sends nothing

All protocol handling (framing, parsing, sequence numbers, reply matching, revocations, raw preservation) is the shared
host layer hopdiag-ng/host/p51ctl_link.py (takeover TAKEOVER-D5: one parser for CLI and GUI). Every byte received is
written to p51ctl_capture_<time>.raw before parsing; a timestamped event log (p51ctl_capture_<time>.log) and a JSON
report are written next to it. The tool never sends a command that changes RF configuration without the four
operator confirmations, and it sends STOP on any error or Ctrl-C while armed (or after an unanswered command)."""
import argparse, json, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
for cand in (HERE.parents[1] / "hopdiag-ng" / "host", HERE):
    if (cand / "p51ctl_link.py").is_file():
        sys.path.insert(0, str(cand)); break
import p51ctl_link as L  # noqa: E402

PROTO = L.PROTO
IDENT = {0: 0x080014, 1: 0x090013}      # IDENT record field a for RX00 / RX01 (high<<16 | low)
frame, check = L.frame, L.checksum_ok   # kept for callers of the previous module-level helpers


def wait_ident(link, a, since, s=3.0, keepalive=True):
    """True when an IDENT record with field a arrives after p_lines[since]; PINGs every 0.5 s keep the link alive."""
    end = link.transport.now() + s
    while True:
        for line in link.p_lines[since:]:
            f = line.split(",")
            if len(f) > 4 and f[3] == "IDENT" and f[4].isdigit() and int(f[4]) == a:
                return True
        if link.transport.now() >= end:
            return False
        if keepalive:
            link.command("PING", timeout=0.5)
        link.pump(0.4)


def ping_for(link, s):
    end = link.transport.now() + s
    while link.transport.now() < end:
        link.command("PING", timeout=0.5); link.pump(0.4)


def confirm(prompt, auto):
    if auto: return True
    return input(f"{prompt} Type YES to confirm: ").strip() == "YES"


def _code(r):
    return r.code if r is not None else None


def probe(link):
    info = link.open()
    return {"identity": info, "STATUS": link.status()}


def first_test(link, auto):
    steps = []
    def step(name, ok, detail=""):
        steps.append({"step": name, "pass": bool(ok), "detail": detail}); print(("PASS " if ok else "FAIL ") + name, detail)
        return ok
    try:
        info = link.open()
    except L.ProtocolError as e:
        step("identity", False, str(e)); return steps
    if not step("identity", info["fw"] == L.ACCEPTED_FW and info["caps"]["p"] == PROTO, info["caps"]["raw"]):
        return steps
    st = link.status()
    if not step("option 2 set at the radio", st and st.get("opt") == 2, st): return steps
    if not step("receiver number 00 at the radio", st and st.get("tx") == "RX00", st): return steps
    # Firmware-side refusals. Each is sent as-is to test the FIRMWARE's gate (the host would refuse them itself).
    step("SET refused before ARM", _code(link.command("SET", "preset", "RX01")) == "NOT_ARMED")
    link.uncertain = False                    # answered: nothing is pending
    step("ARM refused without confirmations", _code(link.command("ARM", "t1", 30, "PM")) == "PREREQ_MISSING")
    link.uncertain = False
    s = link.next_seq(); step("reserved verb answered UNSUPPORTED", _code(link.send_raw(L.frame(f"{s} BIND 1"), s)) == "UNSUPPORTED")
    s = link.next_seq(); z = link.send_raw(f"{s} PING*00", s); step("bad checksum rejected with its seq", _code(z) == "BAD_CHECKSUM")
    link.command("PING"); s = link.seq; z = link.send_raw(L.frame(f"{s} CAPS"), s); step("reused seq rejected", _code(z) == "SEQ_REUSED")
    print("\nPhysical prerequisites (aircraft-off bench):")
    conf = {k: confirm(q, auto) for k, q in (("P", "Propellers removed?"), ("M", "Motors disconnected?"),
                                             ("R", "Aircraft restrained (or not powered)?"),
                                             ("F", "Transmitter failsafe checked?"))}
    if not step("operator confirmations", all(conf.values())): return steps
    try:
        z = link.arm("t1", 30, conf); step("ARM 30 s", z is not None and z.ok, _code(z))
        mark = len(link.p_lines); rec = link.apply_preset(1)
        step("SET RX01", rec["set"] == "REQUESTED_RX01", rec["set"])
        step("VALIDATE", bool(rec["validate"]) and rec["validate"].startswith("PENDING_RX01_"), rec["validate"])
        step("APPLY", rec["apply"] == "APPLIED_RX01", rec["apply"])
        step("restart with RX01 identity seen in the log", wait_ident(link, IDENT[1], mark))
        step("STATUS act=RX01 eff=RX01", rec["effective_confirmed"], rec["status"])
        mark = len(link.p_lines); step("STOP", _code(link.stop()) == "STOPPED")
        step("revert to RX00 identity seen in the log", wait_ident(link, IDENT[0], mark))
        # watchdog
        link.arm("t2", 30, conf); mark = len(link.p_lines); link.apply_preset(1)
        step("second apply seen in the log", wait_ident(link, IDENT[1], mark))
        n0 = len(link.revocations); mark = len(link.p_lines); link.pump(3.0)
        step("link watchdog: REVOKED_LINK after 2 s silence", any(r.code == "REVOKED_LINK" for r in link.revocations[n0:]))
        step("watchdog revert to RX00 seen in the log", wait_ident(link, IDENT[0], mark, keepalive=False))
        # lease
        link.arm("t3", 5, conf); n0 = len(link.revocations); ping_for(link, 6.5)
        step("lease expiry: REVOKED_LEASE after 5 s", any(r.code == "REVOKED_LEASE" for r in link.revocations[n0:]))
    finally:
        if link.armed or link.uncertain: link.stop()
    t = [l.split(",") for l in link.p_lines if l.split(",")[3] == "LOG_TIMING"]
    smax = max((int(f[4]) for f in t), default=None)
    step("capture integrity (no bad checksums)", link.bad_lines == 0, f"bad={link.bad_lines}")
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


def capture(link, seconds):
    """Passive recording; sends nothing. LOG_TIMING: a=service_max_us b=service_p99_us c=late_max_us."""
    link.pump(seconds)
    t = [l.split(",") for l in link.p_lines if l.split(",")[3] == "LOG_TIMING"]
    m = [l.split(",") for l in link.p_lines if l.split(",")[3] == "LOG_METRICS"]
    return {"seconds": seconds, "p_lines": len(link.p_lines), "bad_lines": link.bad_lines, "reports": len(t),
            "service_max_us": max((int(f[4]) for f in t), default=None), "service_p99_us_max": max((int(f[5]) for f in t), default=None),
            "late_max_us": max((int(f[6]) for f in t), default=None), "timer2_wrap_signature": wrap_events(link.p_lines),
            "option_values_seen": sorted({int(f[6]) for f in m})}


class SelftestTransport(L.ModelTransport):
    """The protocol model plus a LOG_TIMING record every second, like R2's logger (offline only)."""

    def _step(self):
        super()._step()
        if int(round(self.t * 100)) % 100 == 0:
            self._plog("LOG_TIMING", 180, 200, 12)


def main():
    ap = argparse.ArgumentParser(); g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--port"); g.add_argument("--selftest", action="store_true")
    ap.add_argument("action", choices=["probe", "first-test", "capture"]); ap.add_argument("--out", default=".")
    ap.add_argument("--seconds", type=float, default=60)
    a = ap.parse_args()
    stamp = time.strftime("%Y%m%d_%H%M%S"); out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    transport = SelftestTransport() if a.selftest else L.SerialTransport(a.port)
    raw = open(out / f"p51ctl_capture_{stamp}.raw", "wb")
    log = open(out / f"p51ctl_capture_{stamp}.log", "w", encoding="latin-1", newline="")
    link = L.Link(transport, raw_sink=raw, journal=log, journal_log_lines=True, legacy_fw=L.ACCEPTED_FW, arm_without_nonce=True)
    try:
        res = probe(link) if a.action == "probe" else capture(link, a.seconds) if a.action == "capture" else first_test(link, auto=a.selftest)
    except KeyboardInterrupt:
        res = {"aborted": True}
    finally:
        link.close(); raw.close(); log.close()
    rep = {"action": a.action, "selftest": a.selftest, "port": a.port, "result": res, "bad_lines": link.bad_lines,
           "overlong_lines": link.asm.overlong, "partial_tail_bytes": len(link.asm.tail),
           "revocations": [r.code for r in link.revocations], "host_layer": "hopdiag-ng/host/p51ctl_link.py",
           "note": "selftest runs against the protocol model and is not a hardware result" if a.selftest else "hardware run"}
    (out / f"p51ctl_report_{stamp}.json").write_text(json.dumps(rep, indent=1, default=str) + "\n")
    if a.action == "first-test":
        fails = [s for s in res if isinstance(s, dict) and s["pass"] is False] if isinstance(res, list) else [1]
        print("\nRESULT:", "ALL STEPS PASSED" if not fails else f"{len(fails)} STEP(S) FAILED")
        sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
