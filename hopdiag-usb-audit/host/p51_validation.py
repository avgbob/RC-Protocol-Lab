#!/usr/bin/env python3
"""P51 consolidated hardware validation (takeover Milestone D): every physical check still needed, in one tool and
one evidence package. Procedure, criteria and the reasons nothing else is repeated: HARDWARE_VALIDATION_PLAN.md.

    python p51_validation.py --port COM4 --stage usbctl1 --out .\\validation     (USBCTL1 flashed)
    python p51_validation.py --port COM4 --stage tfix1   --out .\\validation     (TFIX1 flashed)
    python p51_validation.py --selftest --stage all --out .\\validation_selftest  (no hardware: protocol model)

Both stages write into the same --out folder; each run (re)builds P51-validation-evidence.zip from everything there,
so the operator returns one file. Aircraft OFF throughout: P-51 unpowered, propellers removed, motors disconnected.
Transmitter: MULTI, SGF22, subtype F35, AETR, RX 00, Option 2, for both images (Option 2 behaves like 0 on R2-family
images). The tool never sends anything to the TFIX1 image. It uses the shared protocol-1 layer p51ctl_link."""
import argparse, hashlib, json, sys, time, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
for cand in (HERE.parents[1] / "hopdiag-ng" / "host", HERE):
    if (cand / "p51ctl_link.py").is_file():
        sys.path.insert(0, str(cand)); break
for cand in (HERE / "vendor", HERE.parents[1] / "p51-v13" / "contributor-kit" / "vendor"):
    if (cand / "serial").is_dir():          # bundled pyserial is the Windows subset: a fallback, never ahead of an
        sys.path.append(str(cand)); break   # installed pyserial (which Linux/macOS real-port runs need)
import p51ctl_link as L  # noqa: E402
import p51ctl_host as H  # noqa: E402

VERSION = "p51-validation/1"
IMAGES = {"usbctl1": ("P51_R2_USBCTL2_BENCH_ONLY_HW_UNVALIDATED_AETR.bin",          # stage name kept; image is USBCTL2
                      "5a45c491a0625758fe6d90bb1d2376467b9f3ccd165b13ab07f3c938686066e2", 67916),
          "tfix1": ("P51_R2_TFIX1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin",
                    "b3be0d3549e1cc2467e16f4c4c9e8a101b8d378d749ebb320289f8f16557f26b", 63076),
          # instrumented timing builds (takeover/timing/TIMING_INSTRUMENTATION.md): measurement only, never shipped
          "ti-r2": ("P51_R2_TI1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin",
                    "20f286c9062d6b46bb418aa3704d5b833d6866f4074c8b5e5f1aad7a52fe80f9", 63708),
          "ti-tfix1": ("P51_R2_TFIX1_TI1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin",
                       "7a81a75e2d597a916eba26e99acbf7fb8b2278d01cf67e9c56dc03d3ff26c7d0", 63708),
          "ti-usbctl2": ("P51_R2_USBCTL2_TI1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin",
                         "3ab1641f99bcbfee22146f7d73ec077ef14c0c9793fdbeb208f9d63a93fa0fdd", 68564)}
TI_STAGES = ("ti-r2", "ti-tfix1", "ti-usbctl2")
# The passive TI-USBCTL2 stage sends nothing, so the control's command path (parse, execute, format a reply) never
# runs. TI-USBCTL2-LOAD measures it: HELLO, then STATUS (the most expensive reply) every 100 ms under bind load. It is
# gated: it talks to the control interface, so it runs only after a separate reviewer has accepted USBCTL2.
IMAGES["ti-usbctl2-load"] = IMAGES["ti-usbctl2"]
GATED = {"ti-usbctl2-load": "5a45c491a0625758fe6d90bb1d2376467b9f3ccd165b13ab07f3c938686066e2"}
# c3x (experimental successor; takeover/verification/RECONNECT_LATCH_C3X.md). Its stages are gated on a separate
# reviewer's ACCEPT for c3x r5, so the operator never flashes it before review.
C3X_SHA = "84c3d567d5f2d65d088265ed045e1ee43cff72261e61a378a21ba8dcd468b55d"
C3X_FW = "p51r2c3x"
IMAGES["c3x"] = ("P51_R2_USBCTL3X_EXPERIMENTAL_HW_UNVALIDATED_AETR.bin", C3X_SHA, 68524)
IMAGES["ti-c3x"] = ("P51_R2_USBCTL3X_TI1_EXPERIMENTAL_HW_UNVALIDATED_AETR.bin",
                    "3ac65b877eb4aedf0d34a6434e7aabbbc7d7518329246aa8b528fcac67083348", 69148)
IMAGES["ti-c3x-load"] = IMAGES["ti-c3x"]
GATED.update({"c3x": C3X_SHA, "ti-c3x": C3X_SHA, "ti-c3x-load": C3X_SHA})
# Instrumentation overhead, validated on hardware: LOG_TIMING's service maximum is measured by TIMER2 in the
# uninstrumented image and in its TI build alike. Same procedure, same session => the difference of the per-window
# medians under bind load bounds the probe cost. Emulated estimate: 44-45 instructions = 0.6-1.25 us per call.
OVERHEAD_PAIRS = (("tfix1", "ti-tfix1"), ("usbctl1", "ti-usbctl2"))
# Measured on the preserved R2 bind-load capture (55 windows): per-window service max 169-234 us (median 222, IQR
# 212-225); two resamples of identical conditions differ in median by +-5 us (95 %), the capture's halves by 8 us.
# A +-5 us cross-run criterion is therefore at the noise floor and cannot resolve a ~1 us overhead. The primary
# criterion is PAIRED, per window, inside one TI capture: TIMER2 LOG_TIMING max (includes the probe calls) minus DWT
# wall max (excludes them) = probe cost on the same calls, no between-run noise (M11). The cross-image comparison stays
# as a gross-overhead guard with a bootstrap interval.
OVERHEAD_LIMIT_US = 15         # cross-image guard: 95 % CI of the median difference must stay below this
PAIRED_MEDIAN_US = (-1.0, 3.0) # TIMER2 truncation (< 1 us) and the probe calls (0.6-1.25 us estimated)
PAIRED_P90_US = 4.0


def pct(xs, f):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(f * (len(xs) - 1))))] if xs else None


def dist(xs):
    xs = [x for x in xs if x is not None]
    return {"n": len(xs), "min": pct(xs, 0), "p10": pct(xs, .1), "p50": pct(xs, .5), "p90": pct(xs, .9), "max": pct(xs, 1)} if xs else {"n": 0}
# R2 hardware baseline, recomputed with this tool's analyser from the preserved raw capture (not re-run):
# p51-v13/r2-research/evidence/R2-bind-load-rx00-20261220-231839/usb.raw (RX00, option 0, Bind, 60 s, aircraft not bound)
R2_BASELINE = {"capture": "R2-bind-load-rx00-20261220-231839", "a0_intervals": 2829, "a0_median_us": 15910,
               "a0_one_period_late": 152, "service_max_us": 234, "late_max_us": 42,
               "idle_service_max_us_range": [177, 233], "idle_late_max_us": 5}
# Timing (TIMING_BUDGET.md, IV-F005): loop() starts a service call only with > 1,500 us before the next RF callback, so
# per-call wall time < 1,500 us keeps the RF schedule; margin_lower_bound = 1,500 - service_max (guaranteed, not measured).
CRIT = {"guard_us": 1500, "margin_min_us": 500, "service_p99_us_limit": 500,
        "service_max_us_target": 500, "service_max_us_limit": 1000, "late_max_us_bind_limit": 65,
        "late_max_us_idle_limit": 10, "min_a0_intervals": 1500, "a0_median_tol_us": 3, "load_seconds": 60,
        "idle_seconds": 60, "status_period_s": 0.1, "clock_agree_us": 3, "veto_wait_s": 30, "reconnect_wait_s": 30}


# ---------------------------------------------------------------------------------------------- analysis
def analyse(p_lines, replies=()):
    """Timing and scheduler metrics from R2-family log records (P lines). Works for R2, TFIX1 and USBCTL1."""
    rec = [l.split(",") for l in p_lines]
    t = [f for f in rec if len(f) > 6 and f[3] == "LOG_TIMING"]
    c = [f for f in rec if len(f) > 6 and f[3] == "LOG_COUNTS"]
    kinds = {}
    for f in rec:
        if len(f) > 3:
            kinds[f[3]] = kinds.get(f[3], 0) + 1
    seqs = [int(f[1]) for f in rec if len(f) > 1 and f[1].isdigit()]
    w = H.wrap_events(p_lines)
    a0 = w["A0_SEND"]
    return {"records": len(rec), "kinds": kinds, "timing_reports": len(t),
            "service_max_us": max((int(f[4]) for f in t), default=None),
            "service_max_series": [int(f[4]) for f in t],
            "service_p99_us_max": max((int(f[5]) for f in t), default=None),
            "late_max_us": max((int(f[6]) for f in t), default=None),
            "log_dropped": sum(int(f[5]) for f in c if f[5].isdigit()),
            "log_partial": sum(int(f[6]) for f in c if f[6].isdigit()),
            "record_seq_gaps": sum(1 for a, b in zip(seqs, seqs[1:]) if b != a + 1 and b != a),
            "a0_intervals": a0.get("intervals", 0), "a0_median_us": a0.get("median_us"),
            "a0_one_period_late": a0.get("one_period_late", 0),
            "a0_done": kinds.get("A0_TX_DONE", 0), "a0_timeout": kinds.get("A0_TX_TIMEOUT", 0),
            "z_replies": len(replies)}


CYC_PER_US = 72.0
TI_KINDS = ("TI_SVC", "TI_MARGIN", "TI_ISR", "TI_CB", "TI_INFO")


def _s32(v):
    v = int(v) & 0xFFFFFFFF
    return v - (1 << 32) if v & 0x80000000 else v


def ti_analyse(p_lines):
    """Per-window timing from an instrumented image: each LOG_TIMING is followed (after LOG_COUNTS) by TI_SVC..TI_INFO
    for the same interval. Cycles are DWT counts at 72 MHz (13.9 ns); margins are TIMER2 ticks (0.5 us)."""
    rec = [l.split(",") for l in p_lines]
    windows, cur, last_tick = [], None, None
    for f in rec:
        if len(f) < 7: continue
        ev = f[3]
        if ev == "LOG_TIMING":
            tick = int(f[2])
            cur = {"log_service_max_us": int(f[4]), "log_p99_us": int(f[5]), "log_late_max_us": int(f[6]),
                   "span_us": (tick - last_tick) & 0xFFFFFFFF if last_tick is not None else None}
            last_tick = tick; windows.append(cur)
        elif ev in TI_KINDS and cur is not None:
            cur[ev] = f[4:8]
    full = [w for w in windows if all(k in w for k in TI_KINDS)]
    rows = []
    for w in full:
        s, m, i, c, info = (w[k] for k in TI_KINDS)
        span = w["span_us"]
        rows.append({
            "svc_wall_max_us": round(int(s[0]) / CYC_PER_US, 2), "svc_excl_max_us": round(int(s[1]) / CYC_PER_US, 2),
            "svc_calls": int(s[2]), "log_service_max_us": w["log_service_max_us"],
            "margin_min_us": None if _s32(m[0]) == 0x7FFFFFFF else _s32(m[0]) / 2, "margin_lt100": int(m[1]),
            "margin_neg": int(m[2]), "isr_us": round(int(i[0]) / CYC_PER_US, 1), "isr_max_us": round(int(i[1]) / CYC_PER_US, 2),
            "isr_n": int(i[2]), "isr_share": round(int(i[0]) / CYC_PER_US / span, 5) if span else None,
            "long_gaps": int(c[0]), "max_gap_ms": round(int(c[1]) / CYC_PER_US / 1000, 3),
            "first_long_gap_ms": round(int(c[2]) / CYC_PER_US / 1000, 3) if int(c[0]) else None,
            "first_long_gap_cnt_ccr1": c[3] or None, "probe_cyc": int(info[0]), "clock_hz": int(info[1]),
            "version": int(info[2])})
    margins = [r["margin_min_us"] for r in rows if r["margin_min_us"] is not None]
    paired = [round(r["log_service_max_us"] - r["svc_wall_max_us"], 2) for r in rows if r["svc_calls"]]
    agree = [abs(r["svc_wall_max_us"] - r["log_service_max_us"]) for r in rows if r["svc_calls"]]
    return {"windows": len(rows), "timing_reports": len(windows), "rows": rows,
            "svc_wall_max_us": max((r["svc_wall_max_us"] for r in rows), default=None),
            "svc_excl_max_us": max((r["svc_excl_max_us"] for r in rows), default=None),
            "margin_min_us": min(margins, default=None),
            "margin_lt100": sum(r["margin_lt100"] for r in rows), "margin_neg": sum(r["margin_neg"] for r in rows),
            "long_gaps": sum(r["long_gaps"] for r in rows),
            "isr_share_max": max((r["isr_share"] for r in rows if r["isr_share"] is not None), default=None),
            "isr_max_us": max((r["isr_max_us"] for r in rows), default=None),
            "dwt_vs_timer2_max_abs_us": round(max(agree), 2) if agree else None,
            "probe_cyc": max((r["probe_cyc"] for r in rows), default=None),
            "reporting_ok": bool(rows) and all(r["version"] == 1 and r["clock_hz"] == 72000000 for r in rows),
            "dist": {"svc_wall_max_us": dist([r["svc_wall_max_us"] for r in rows]),
                     "svc_excl_max_us": dist([r["svc_excl_max_us"] for r in rows]),
                     "margin_min_us": dist(margins), "isr_share": dist([r["isr_share"] for r in rows]),
                     "probe_paired_us": dist(paired)}}


def acceptance_gate(stage, review_path):
    """A gated stage runs only with a reviewer's verdict file that says ACCEPT for the exact image it rests on."""
    need = GATED.get(stage)
    if not need:
        return True, ""
    if not review_path or not Path(review_path).is_file():
        return False, f"{stage} needs --accepted-review <the separate reviewer's verdict file> (image {need[:8]}…)"
    text = Path(review_path).read_text(errors="ignore")
    if need not in text or "ACCEPT" not in text or "REJECT" in text:
        return False, f"{review_path} is not an ACCEPT verdict for image {need[:8]}…"
    return True, str(review_path)


def stage_c3x(link, op, st, reopen):
    """The USBCTL check set against c3x's identity, then the latch on hardware: a line left unread, the port closed
    and reopened at once (DTR falls and rises within milliseconds), no stale reply, and NEED_HELLO before HELLO."""
    link.expect_fw = link.legacy_fw = C3X_FW
    saved = L.ACCEPTED_FW; L.ACCEPTED_FW = C3X_FW
    try:
        final = stage_usbctl1(link, op, st) or link
    finally:
        L.ACCEPTED_FW = saved
    if any(c["verdict"] == "FAIL" for c in st.checks):
        return final
    final.transport.write((L.frame("71 HELLO") + "\r\n" + L.frame("77 STATUS") + "\r\n").encode())
    new = reopen(final)
    new.expect_fw = new.legacy_fw = C3X_FW
    r = new.send_raw(L.frame("5 SET preset RX01"), 5, timeout=1.0)
    st.check("R1", "new connection refuses state-changing commands before HELLO", r is not None and r.code == "NEED_HELLO",
             r and r.code, "NEED_HELLO")
    info = new.open()
    stale = [x.seq for x in new.replies if x.seq in (71, 77)]
    st.check("R2", "fast close/reopen: nothing from the old connection answers on the new one", not stale and new.stale_replies == 0,
             f"stale seqs {stale}, stale replies {new.stale_replies}, session {info['session']}", "none")
    return new


def stage_timing_load(link, op, st, expect_fw="p51r2c2"):
    """Control-command workload on USBCTL2-TI: HELLO, then STATUS every 100 ms for 60 s of bind load. No ARM, no SET,
    no APPLY: STATUS is read-only and is the most expensive reply. Criteria as M5-M8, on the loaded windows."""
    link.expect_fw = link.legacy_fw = expect_fw
    info = link.open()
    st.check("L1", f"module is the expected control build (fw {expect_fw})", info["fw"] == expect_fw, info["fw"], expect_fw)
    op.act("Press BIND on the radio now (aircraft stays OFF; the module sends A0 for up to a minute).")
    mark = len(link.p_lines); n0 = len(link.replies); end = link.transport.now() + CRIT["load_seconds"]; polls = 0
    while link.transport.now() < end:
        link.command("STATUS", timeout=0.3); polls += 1; link.pump(CRIT["status_period_s"])
    lines = window(link, mark)
    a = analyse(lines, link.replies[n0:]); ti = ti_analyse(lines)
    st.data.update(load=a, ti_load={k: v for k, v in ti.items() if k != "rows"}, ti_rows={"load": ti["rows"]}, status_polls=polls)
    answered = sum(1 for r in link.replies[n0:] if r.code.startswith("STATUS;"))
    st.check("L2", "STATUS load delivered and answered", answered >= 0.9 * polls and polls >= 300, f"{answered}/{polls}", ">= 90%, >= 300")
    st.check("L3", "bind load present", a["a0_intervals"] >= CRIT["min_a0_intervals"], a["a0_intervals"], f">= {CRIT['min_a0_intervals']}")
    st.check("L4", "two clocks agree under command load", (ti["dwt_vs_timer2_max_abs_us"] or 99) <= CRIT["clock_agree_us"],
             ti["dwt_vs_timer2_max_abs_us"], f"<= {CRIT['clock_agree_us']} µs")
    st.check("L5", "measured worst service call (command path) below the guard", (ti["svc_wall_max_us"] or 1e9) < CRIT["guard_us"],
             f"{ti['svc_wall_max_us']} µs wall, {ti['svc_excl_max_us']} µs exclusive", f"< {CRIT['guard_us']} (target <= {CRIT['service_max_us_target']})")
    st.check("L6", "measured margin under command load", ti["margin_min_us"] is not None and ti["margin_min_us"] >= CRIT["margin_min_us"]
             and ti["margin_neg"] == 0, f"min {ti['margin_min_us']} µs, <0 {ti['margin_neg']}", f">= {CRIT['margin_min_us']} µs")
    st.check("L7", "lost-compare detector agrees with the A0 method", ti["long_gaps"] >= a["a0_one_period_late"],
             f"{ti['long_gaps']} vs {a['a0_one_period_late']}", "detector >= A0 count")


def overhead_validation(out):
    """Cross-stage: per-window median of LOG_TIMING service max (TIMER2) under bind load, reference vs TI build."""
    def latest(stage):
        files = sorted((out / stage).glob("result_*.json")) if (out / stage).is_dir() else []
        return json.loads(files[-1].read_text()) if files else None
    rows = []
    for ref, ti in OVERHEAD_PAIRS:
        a, b = latest(ref), latest(ti)
        if not (a and b):
            rows.append({"pair": [ref, ti], "verdict": "NOT RUN"}); continue
        sa = sorted((a["data"].get("load") or {}).get("service_max_series") or [])
        sb = sorted((b["data"].get("load") or {}).get("service_max_series") or [])
        if not (sa and sb):
            rows.append({"pair": [ref, ti], "verdict": "NO DATA"}); continue
        import random, statistics
        ma, mb = statistics.median(sa), statistics.median(sb)
        rng = random.Random(51); boot = []
        for _ in range(4000):
            boot.append(statistics.median([rng.choice(sb) for _ in sb]) - statistics.median([rng.choice(sa) for _ in sa]))
        boot.sort(); lo, hi = boot[int(.025 * len(boot))], boot[int(.975 * len(boot)) - 1]
        rows.append({"pair": [ref, ti], "windows": [len(sa), len(sb)], "dist_ref_us": dist(sa), "dist_ti_us": dist(sb),
                     "delta_median_us": mb - ma, "ci95_us": [lo, hi], "guard_us": OVERHEAD_LIMIT_US,
                     "note": "between-run noise is about +-5 us (R2 capture); the probe cost itself is M11 (paired)",
                     "verdict": "PASS" if hi <= OVERHEAD_LIMIT_US and lo >= -OVERHEAD_LIMIT_US else "FAIL"})
    (out / "overhead_validation.json").write_text(json.dumps(rows, indent=1) + "\n")
    return rows


def window(link, since_p):
    return link.p_lines[since_p:]


# ---------------------------------------------------------------------------------------------- operator
class Operator:
    """A person at the bench. Every physical action is a prompt; nothing proceeds without Enter."""
    selftest = False

    def __init__(self, link_factory):
        self.make = link_factory

    def act(self, text):
        print(f"\n>>> {text}"); input("    Press Enter when done (Ctrl-C aborts; STOP is sent if armed). ")

    def yes(self, q):
        return input(f"    {q} Type YES to confirm: ").strip() == "YES"


class SimOperator(Operator):
    """Selftest: performs the physical actions on the protocol model instead of asking."""
    selftest = True

    def __init__(self, link_factory, transport):
        super().__init__(link_factory); self.t = transport

    def act(self, text):
        print(f"\n>>> [selftest] {text}")
        m = self.t.module
        if "end the bind" in text.lower(): self.t.binding_load = False
        elif "bind" in text.lower(): self.t.binding_load = True
        if "Option from 2 to 0" in text: m.option = 0
        if "Option back to 2" in text: m.option = 2
        if "Unplug" in text:
            m.host = False
            for _ in range(300): self.t.read()          # 3 s unplugged; the module runs on
            m.host = True

    def yes(self, q):
        print(f"    {q} YES (selftest)"); return True


class SelftestTransport(L.ModelTransport):
    """Model + LOG_TIMING each second + an A0 bind schedule while the simulated operator holds Bind.
    `wraps` inserts one-period-late A0 intervals at that rate (to test the analyser against R2-like data)."""

    def __init__(self, wraps=0.0, ti=False, **kw):
        super().__init__(**kw); self.binding_load = False; self.next_a0 = None; self.wraps = wraps; self.n = 0
        self.a0n = 0; self.ti = ti; self.ti_gaps = 0

    def _step(self):
        super()._step()
        if int(round(self.t * 100)) % 100 == 0:        # once per second, like R2's LOG_TIMING (illustrative values)
            svc = 230 if self.binding_load else 200
            self._plog("LOG_TIMING", svc, 400 if self.binding_load else 200, 40 if self.binding_load else 5)
            if self.ti:                                 # instrumented image: TI_ records for the same window (illustrative)
                us = int(self.t * 1e6)
                self._rec(us, "TI_SVC", svc * 72 + 50, svc * 72 - 400, 120)
                self._rec(us, "TI_MARGIN", 2 * (1500 - svc - 20), 0, 0)
                self._rec(us, "TI_ISR", 72 * 9000, 72 * 9, 3800)
                g, self.ti_gaps = self.ti_gaps, 0
                self._rec(us, "TI_CB", g, 72 * (15910 + (32768 if g else 0)), 72 * (15910 + 32768) if g else 0)
                self._rec(us, "TI_INFO", 1, 72000000, 1)
        if self.binding_load:
            us = int(self.t * 1e6)
            if self.next_a0 is None: self.next_a0 = us
            while us >= self.next_a0:                  # records carry their scheduled time, not the 10 ms tick
                self.a0n += 1; self._rec(self.next_a0, "A0_SEND", self.a0n)
                self._rec(self.next_a0 + 200, "A0_TX_DONE" if self.a0n % 2 else "A0_TX_TIMEOUT", self.a0n, 200)
                self.n += 1
                late = self.wraps and (self.n % max(1, int(1 / self.wraps)) == 0)
                if late: self.ti_gaps += 1
                self.next_a0 += 15910 + (32768 if late else 0)

    def _rec(self, us, ev, a, b=0, c=0):
        body = f"P,{self.pseq},{us},{ev},{a},{b},{c},"; self.pseq += 1
        self.pending += f"{body}*{L.xor(body.encode()):02X}\n".encode()


# ---------------------------------------------------------------------------------------------- stages
class Stage:
    def __init__(self, name, out):
        self.name, self.out = name, out; self.checks = []; self.data = {}

    def check(self, cid, title, ok, measured=None, criterion=None):
        verdict = "PASS" if ok is True else "FAIL" if ok is False else "INFO"
        self.checks.append({"id": cid, "check": title, "verdict": verdict, "measured": measured, "criterion": criterion})
        print(f"{verdict:4s} {cid} {title}" + (f"  [{measured}]" if measured is not None else ""))
        return ok

    def result(self):
        fails = [c for c in self.checks if c["verdict"] == "FAIL"]
        return {"stage": self.name, "verdict": "FAIL" if fails else "PASS", "checks": self.checks, "data": self.data}


def file_check(st, stage, image_path):
    name, sha, size = IMAGES[stage]
    if image_path is None:
        st.check("X0", f"image file to flash: {name}", None, "not given (--image); hash was checked by the launcher?",
                 f"SHA-256 {sha}")
        return True
    b = Path(image_path).read_bytes()
    h = hashlib.sha256(b).hexdigest()
    st.data["image"] = {"path": str(image_path), "sha256": h, "bytes": len(b)}
    return st.check("X0", f"image file is {name}", h == sha and len(b) == size, f"{h[:16]}… {len(b)} B",
                    f"{sha[:16]}… {size} B")


def stage_usbctl1(link, op, st):
    # U1 identity, read-only
    info = link.open(); stat = link.status()
    st.data["identity"] = info; st.data["initial_status"] = stat
    if not st.check("U1", "module answers as USBCTL2 protocol 1", info["fw"] == L.ACCEPTED_FW and
                    info["caps"]["raw"] == "CAPS;p=1;pr=0-9;lm=120;lk=2000", f"{info['fw']} {info['caps']['raw']}",
                    f"fw={L.ACCEPTED_FW}, CAPS;p=1;pr=0-9;lm=120;lk=2000 (p51r2c1 is refused as superseded)"):
        return
    if not st.check("U1b", "radio on RX 00, Option 2", stat.get("tx") == "RX00" and stat.get("opt") == 2,
                    f"tx={stat.get('tx')} opt={stat.get('opt')}", "tx=RX00 opt=2"):
        return
    # U2 idle cost: no commands at all
    op.act("Turn External RF ON at the radio (the module transmits on the bench; the aircraft stays OFF).")
    mark = len(link.p_lines); link.pump(CRIT["idle_seconds"])
    idle = analyse(window(link, mark)); st.data["idle"] = idle
    st.check("U2", f"idle service cost, {CRIT['idle_seconds']} s, no commands", idle["service_max_us"] is not None and
             idle["service_max_us"] <= CRIT["service_max_us_target"], idle["service_max_us"],
             f"<= {CRIT['service_max_us_target']} µs (R2 idle {R2_BASELINE['idle_service_max_us_range']})")
    st.check("U2b", "idle callback lateness", idle["late_max_us"] is not None and
             idle["late_max_us"] <= CRIT["late_max_us_idle_limit"], idle["late_max_us"],
             f"<= {CRIT['late_max_us_idle_limit']} µs (R2 {R2_BASELINE['idle_late_max_us']})")
    # U3 functional lifecycle (FIRST_HARDWARE_TEST §3): confirmations, apply, revert, watchdog, lease
    print("\nPhysical prerequisites (asked once for this stage; required before every ARM):")
    conf = {k: op.yes(q) for k, q in (("P", "Propellers removed?"), ("M", "Motors disconnected?"),
                                      ("R", "Aircraft restrained (or not powered)?"),
                                      ("F", "Transmitter failsafe checked?"))}
    if not st.check("U3a", "operator confirmations P M R F", all(conf.values())):
        return
    ft = _lifecycle(link, conf)
    st.data["lifecycle"] = ft
    # U3b IV-F001 on hardware: APPLY and STOP in ONE write; no restart, no IDENT 090013, epoch unchanged
    link.arm("f1", 30, conf); link.command("SET", "preset", "RX01"); v = link.command("VALIDATE")
    e0 = link.status()["epoch"]; mark = len(link.p_lines); s = link.next_seq(); link.next_seq()
    link.send_raw(L.frame(f"{s} APPLY {v.code.rsplit('_', 1)[1]}") + "\r\n" + L.frame(f"{s + 1} STOP"), s + 1)
    link.pump(1.0); st1 = link.status()
    idents = [l for l in link.p_lines[mark:] if l.split(",")[3] == "IDENT"]
    st.check("U3b", "APPLY+STOP in one write: no restart (IV-F001)", st1["epoch"] == e0 and not idents and
             st1["act"] == "RX00", f"epoch {e0}->{st1['epoch']}, IDENT records {len(idents)}, act={st1['act']}",
             "epoch unchanged, no IDENT, act=RX00")
    bad = [s for s in ft if s["pass"] is False]
    st.check("U3", "control lifecycle: apply RX01, revert, link watchdog, lease expiry", not bad,
             f"{len(ft) - len(bad)}/{len(ft)} steps" + (f"; failed: {[s['step'] for s in bad]}" if bad else ""),
             "every step passes")
    # U4 worst-case service cost under bind load, with STATUS (the most expensive reply) every 100 ms
    op.act("Press BIND on the radio now (aircraft stays OFF; the module sends A0 for up to a minute).")
    mark = len(link.p_lines); n0 = len(link.replies); end = link.transport.now() + CRIT["load_seconds"]; polls = 0
    while link.transport.now() < end:
        link.command("STATUS", timeout=0.3); polls += 1; link.pump(CRIT["status_period_s"])
    load = analyse(window(link, mark), link.replies[n0:]); load["status_polls"] = polls; st.data["load"] = load
    st.check("U4", "bind load present (A0 sends logged)", load["a0_intervals"] >= CRIT["min_a0_intervals"],
             load["a0_intervals"], f">= {CRIT['min_a0_intervals']} A0 intervals (R2 {R2_BASELINE['a0_intervals']})")
    smax = load["service_max_us"]; p99 = load["service_p99_us_max"]
    margin = CRIT["guard_us"] - smax if smax is not None else None
    load["callback_margin_lower_bound_us"] = margin
    st.check("U4b", "service execution time (wall, incl. interrupts) under bind load + STATUS every 100 ms",
             smax is not None and smax < CRIT["guard_us"], smax,
             f"< {CRIT['guard_us']} µs (the loop() guard: hard limit); offline range 130-600 µs; R2 under load "
             f"{R2_BASELINE['service_max_us']} µs")
    st.check("U4f", "callback margin after a service call (lower bound = 1,500 - service max)",
             margin is not None and margin >= CRIT["margin_min_us"], margin,
             f">= {CRIT['margin_min_us']} µs, i.e. service max <= {CRIT['guard_us'] - CRIT['margin_min_us']} µs "
             "(direct per-call margin needs the instrumented build, IV D-10)")
    st.check("U4g", "service p99 under load", p99 is not None and p99 <= CRIT["service_p99_us_limit"], p99,
             f"<= {CRIT['service_p99_us_limit']} µs (LOG_TIMING b, bucketed)")
    st.check("U4c", "bind-poll lateness under load", load["late_max_us"] is not None and
             load["late_max_us"] <= CRIT["late_max_us_bind_limit"], load["late_max_us"],
             f"<= {CRIT['late_max_us_bind_limit']} µs (R2 {R2_BASELINE['late_max_us']})")
    st.check("U4d", "STATUS replies under load all well-formed", link.bad_lines == 0 and
             load["z_replies"] >= int(polls * 0.95), f"{load['z_replies']}/{polls} replies, bad lines {link.bad_lines}",
             ">= 95 % answered, 0 bad lines")
    rate = load["a0_one_period_late"] / load["a0_intervals"] if load["a0_intervals"] else None
    st.check("U4e", "TIMER2 lost-compare rate (scheduler unchanged in USBCTL1: reported, compared with R2)", None,
             f"{load['a0_one_period_late']}/{load['a0_intervals']}",
             f"R2 {R2_BASELINE['a0_one_period_late']}/{R2_BASELINE['a0_intervals']}; >2x R2 rate would mean control "
             "service perturbs the scheduler")
    if rate is not None and rate > 2 * R2_BASELINE["a0_one_period_late"] / R2_BASELINE["a0_intervals"]:
        st.checks[-1]["verdict"] = "FAIL"
    op.act("If the radio is still binding, end the bind now (control cannot be armed while binding).")
    link.pump(1.0)
    # U5 the radio's veto: Option 2 -> 0 while armed with RX01 applied
    _armed_rx01(link, conf, "v1")
    n0 = len(link.revocations); mark = len(link.p_lines)
    op.act("Change Option from 2 to 0 on the radio (model page) now.")
    end = link.transport.now() + CRIT["veto_wait_s"]
    while link.transport.now() < end and not any(r.code == "REVOKED_OPTION" for r in link.revocations[n0:]):
        link.pump(0.2)
    stv = link.status()
    st.check("U5", "radio veto (Option 2 -> 0) revokes control and reverts", any(
        r.code == "REVOKED_OPTION" for r in link.revocations[n0:]) and stv["arm"] is False and stv["eff"] == "RX00",
        f"revocations={[r.code for r in link.revocations[n0:]]} eff={stv['eff']} arm={stv['arm']}",
        "REVOKED_OPTION, arm=0, eff=RX00")
    st.check("U5b", "revert identity 080014 in the log", H.wait_ident(link, H.IDENT[0], mark, s=3.0, keepalive=False))
    op.act("Set Option back to 2 on the radio.")
    link.pump(1.0)
    # U6 USB loss while armed
    _armed_rx01(link, conf, "u1")
    mark = len(link.p_lines)
    link.armed = link.uncertain = False                # deliberate: the host vanishes without STOP
    link.transport.close() if not op.selftest else None
    op.act("Unplug the module's USB cable, wait 5 seconds, plug it back in.")
    link2 = _reconnect(link, op)
    link2.pump(2.0)                                    # passive: queued records and the unsolicited revocation
    usb = [r.code for r in link2.revocations]
    stu = link2.status()
    st.check("U6", "USB loss while armed revokes control and reverts", "REVOKED_USB" in usb and stu["arm"] is False
             and stu["eff"] == "RX00", f"unsolicited={usb} eff={stu['eff']} arm={stu['arm']}",
             "REVOKED_USB after reconnect, arm=0, eff=RX00")
    st.data["after_usb"] = {"status": stu, "records_after_reconnect": analyse(link2.p_lines)["kinds"]}
    return link2


def _armed_rx01(link, conf, nonce):
    link.arm(nonce, 60, conf)
    rec = link.apply_preset(1)
    if not rec["effective_confirmed"]:
        raise L.ProtocolError(f"could not apply RX01 for the next check: {rec}")


def _lifecycle(link, conf):
    """FIRST_HARDWARE_TEST §3 steps after identity (already done in U1), using an existing confirmation set."""
    steps = []
    def step(name, ok, detail=""):
        steps.append({"step": name, "pass": bool(ok), "detail": detail}); print(("  pass " if ok else "  FAIL ") + name)
    step("SET refused before ARM", H._code(link.command("SET", "preset", "RX01")) == "NOT_ARMED"); link.uncertain = False
    step("ARM refused without confirmations", H._code(link.command("ARM", "t0", 30, "PM")) == "PREREQ_MISSING")
    link.uncertain = False
    s = link.next_seq(); step("reserved verb answered UNSUPPORTED", H._code(link.send_raw(L.frame(f"{s} BIND 1"), s)) == "UNSUPPORTED")
    s = link.next_seq(); step("bad checksum rejected with its seq", H._code(link.send_raw(f"{s} PING*00", s)) == "BAD_CHECKSUM")
    link.command("PING"); s = link.seq; step("reused seq rejected", H._code(link.send_raw(L.frame(f"{s} CAPS"), s)) == "SEQ_REUSED")
    z = link.arm("t1", 30, conf); step("ARM 30 s", z is not None and z.ok)
    mark = len(link.p_lines); rec = link.apply_preset(1)
    step("APPLY RX01 effective per STATUS", rec["effective_confirmed"], rec["apply"])
    step("RX01 identity 090013 in the log", H.wait_ident(link, H.IDENT[1], mark))
    mark = len(link.p_lines); step("STOP", H._code(link.stop()) == "STOPPED")
    step("revert identity 080014 in the log", H.wait_ident(link, H.IDENT[0], mark))
    link.arm("t2", 30, conf); mark = len(link.p_lines); link.apply_preset(1)
    step("second apply in the log", H.wait_ident(link, H.IDENT[1], mark))
    n0 = len(link.revocations); mark = len(link.p_lines); link.pump(3.0)
    step("link watchdog: REVOKED_LINK after 2 s silence", any(r.code == "REVOKED_LINK" for r in link.revocations[n0:]))
    step("watchdog revert 080014 in the log", H.wait_ident(link, H.IDENT[0], mark, keepalive=False))
    link.arm("t3", 5, conf); n0 = len(link.revocations); H.ping_for(link, 6.5)
    step("lease expiry: REVOKED_LEASE after 5 s", any(r.code == "REVOKED_LEASE" for r in link.revocations[n0:]))
    if link.armed or link.uncertain: link.stop()
    return steps


def _reconnect(old, op):
    if op.selftest:
        t = old.transport
    else:
        t = None; end = time.monotonic() + CRIT["reconnect_wait_s"]
        while t is None:
            try:
                t = L.SerialTransport(old.transport.s.port)
            except Exception:
                if time.monotonic() > end: raise
                time.sleep(0.5)
    return L.Link(t, raw_sink=old.raw_sink, journal=old.journal, journal_log_lines=True, timeout=old.timeout, legacy_fw=old.legacy_fw, arm_without_nonce=True)


def stage_tfix1(link, op, st):
    # Passive only: TFIX1 has no control code; nothing is ever written to the port.
    mark = len(link.p_lines)
    op.act("Turn External RF ON at the radio and press BIND (aircraft stays OFF). Same as the R2 capture.")
    link.pump(CRIT["load_seconds"])
    a = analyse(window(link, mark), link.replies); st.data["load"] = a
    st.check("T1", "nothing answers as a control module (this is not USBCTL1)", a["z_replies"] == 0, a["z_replies"], "0 Z lines")
    st.check("T2", "bind load present", a["a0_intervals"] >= CRIT["min_a0_intervals"], a["a0_intervals"],
             f">= {CRIT['min_a0_intervals']} (R2 {R2_BASELINE['a0_intervals']})")
    st.check("T3", "no TIMER2 lost compare (32,768 µs late A0 interval)", a["a0_intervals"] >= CRIT["min_a0_intervals"]
             and a["a0_one_period_late"] == 0, f"{a['a0_one_period_late']}/{a['a0_intervals']}",
             f"0 (R2 {R2_BASELINE['a0_one_period_late']}/{R2_BASELINE['a0_intervals']}; at R2's rate P(0) < 1e-40)")
    st.check("T4", "A0 schedule unchanged", a["a0_median_us"] is not None and
             abs(a["a0_median_us"] - R2_BASELINE["a0_median_us"]) <= CRIT["a0_median_tol_us"], a["a0_median_us"],
             f"{R2_BASELINE['a0_median_us']} ± {CRIT['a0_median_tol_us']} µs")
    st.check("T5", "service cost and lateness unchanged", a["service_max_us"] is not None and
             a["service_max_us"] <= CRIT["service_max_us_target"] and (a["late_max_us"] or 0) <= CRIT["late_max_us_bind_limit"],
             f"service {a['service_max_us']} µs, late {a['late_max_us']} µs",
             f"<= {CRIT['service_max_us_target']} / <= {CRIT['late_max_us_bind_limit']} (R2 {R2_BASELINE['service_max_us']} / {R2_BASELINE['late_max_us']})")
    st.check("T6", "A0 DONE/TIMEOUT alternation (separate mechanism; not expected to change)", None,
             f"done {a['a0_done']}, timeout {a['a0_timeout']}", "reported only")
    st.check("T7", "capture integrity", link.bad_lines == 0 and a["log_dropped"] == 0,
             f"bad {link.bad_lines}, dropped {a['log_dropped']}, seq gaps {a['record_seq_gaps']}", "0 bad, 0 dropped")


def stage_timing(kind):
    """Passive capture on an instrumented image (nothing is written to the port, also for USBCTL2-TI: control stays
    idle without a HELLO). 60 s idle, then 60 s bind load. Measurement only; the instrumented images are not
    candidates for anything. Criteria: takeover/timing/TIMING_INSTRUMENTATION.md."""
    expect_lost = kind in ("ti-r2", "ti-usbctl2", "ti-c3x")   # no TIMER2 fix in these images

    def run(link, op, st):
        mark = len(link.p_lines)
        op.act("Leave the transmitter on the P51 model (MULTI, SGF22, F35, RX 00, Option 2), External RF ON, press nothing "
               "(aircraft stays OFF). Wait one minute.")
        link.pump(CRIT["idle_seconds"])
        idle_lines = window(link, mark); mark2 = len(link.p_lines)
        op.act("Press BIND at the radio and keep it in bind for the next minute (aircraft stays OFF). Same as the R2 capture.")
        link.pump(CRIT["load_seconds"])
        load_lines = window(link, mark2)
        a = analyse(load_lines, link.replies)
        ti_idle, ti_load = ti_analyse(idle_lines), ti_analyse(load_lines)
        st.data.update(load=a, ti_idle={k: v for k, v in ti_idle.items() if k != "rows"},
                       ti_load={k: v for k, v in ti_load.items() if k != "rows"},
                       ti_rows={"idle": ti_idle["rows"], "load": ti_load["rows"]})
        both = [ti_idle, ti_load]
        st.check("M1", "instrumented image reporting (TI_ records, version 1, 72 MHz) in every window",
                 all(x["reporting_ok"] and x["windows"] >= x["timing_reports"] - 2 for x in both),
                 f"idle {ti_idle['windows']}/{ti_idle['timing_reports']}, load {ti_load['windows']}/{ti_load['timing_reports']}",
                 "all windows (first/last may be partial)")
        st.check("M2", "nothing answers as a control module", a["z_replies"] == 0, a["z_replies"], "0 Z lines")
        st.check("M3", "bind load present", a["a0_intervals"] >= CRIT["min_a0_intervals"], a["a0_intervals"],
                 f">= {CRIT['min_a0_intervals']}")
        st.check("M4", "probe overhead (CYCCNT read pair) small", (ti_load["probe_cyc"] or 99) <= 8,
                 ti_load["probe_cyc"], "<= 8 cycles")
        st.check("M5", "two clocks agree: DWT service max vs TIMER2 LOG_TIMING service max, every window",
                 ti_load["dwt_vs_timer2_max_abs_us"] is not None and ti_load["dwt_vs_timer2_max_abs_us"] <= CRIT["clock_agree_us"],
                 f"max |diff| {ti_load['dwt_vs_timer2_max_abs_us']} µs", f"<= {CRIT['clock_agree_us']} µs")
        wall = max((x["svc_wall_max_us"] or 0) for x in both)
        st.check("M6", "measured service wall time below the 1,500 µs guard", wall < CRIT["guard_us"],
                 f"{wall} µs (exclusive of USART2 ISR {max((x['svc_excl_max_us'] or 0) for x in both)} µs)",
                 f"< {CRIT['guard_us']} µs; target <= {CRIT['service_max_us_target']}")
        mmin = min((x["margin_min_us"] for x in both if x["margin_min_us"] is not None), default=None)
        st.check("M7", "measured callback margin at service exit", mmin is not None and mmin >= CRIT["margin_min_us"]
                 and sum(x["margin_neg"] for x in both) == 0,
                 f"min {mmin} µs, <100 µs {sum(x['margin_lt100'] for x in both)}, <0 {sum(x['margin_neg'] for x in both)}",
                 f">= {CRIT['margin_min_us']} µs, none negative (bound 1,500 - service max is no longer assumed)")
        gaps = ti_load["long_gaps"]
        if expect_lost:
            st.check("M8", "lost-compare detector agrees with the A0-interval method (no TIMER2 fix in this image)",
                     gaps >= a["a0_one_period_late"] and (a["a0_one_period_late"] == 0 or gaps > 0),
                     f"callback gaps >= 30 ms {gaps}; A0 one-period-late {a['a0_one_period_late']}/{a['a0_intervals']}",
                     f"gaps >= A0 count (R2 baseline {R2_BASELINE['a0_one_period_late']}/{R2_BASELINE['a0_intervals']})")
        else:
            st.check("M8", "no lost compare with TIMER2 fix (both detectors)", gaps == 0 and a["a0_one_period_late"] == 0,
                     f"callback gaps >= 30 ms {gaps}; A0 one-period-late {a['a0_one_period_late']}", "0 and 0")
        st.check("M9", "USART2 RX interrupt share and maximum (reported)", None,
                 f"share max {ti_load['isr_share_max']}, ISR max {ti_load['isr_max_us']} µs", "reported only")
        pr = (ti_idle["dist"]["probe_paired_us"], ti_load["dist"]["probe_paired_us"])
        allp = [d for d in pr if d.get("n")]
        st.check("M11", "probe overhead, paired per window (TIMER2 max - DWT max, same calls), idle and load",
                 bool(allp) and all(PAIRED_MEDIAN_US[0] <= d["p50"] <= PAIRED_MEDIAN_US[1] and d["p90"] <= PAIRED_P90_US for d in allp),
                 {"idle": pr[0], "load": pr[1]}, f"median in {PAIRED_MEDIAN_US} µs, p90 <= {PAIRED_P90_US} µs")
        st.check("M12", "distributions over all windows (reported)", None,
                 {"load": {k: ti_load["dist"][k] for k in ("svc_wall_max_us", "margin_min_us", "isr_share")}}, "reported only")
        st.check("M10", "capture integrity", link.bad_lines == 0 and a["log_dropped"] == 0,
                 f"bad {link.bad_lines}, dropped {a['log_dropped']}, seq gaps {a['record_seq_gaps']}", "0 bad, 0 dropped")
    return run


# ---------------------------------------------------------------------------------------------- package
def package(out):
    files = sorted(p for p in out.rglob("*") if p.is_file() and p.suffix != ".zip" and p.name != "SHA256SUMS.txt")
    sums = "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(out).as_posix()}\n" for p in files)
    (out / "SHA256SUMS.txt").write_text(sums, encoding="ascii")
    z = out / "P51-validation-evidence.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in files + [out / "SHA256SUMS.txt"]:
            zf.write(p, p.relative_to(out).as_posix())
    return z


def run_stage(stage, a, out):
    sdir = out / stage; sdir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    st = Stage(stage, sdir)
    if a.selftest:
        t = SelftestTransport(wraps=a.selftest_wraps, ti=stage in TI_STAGES or stage in GATED,
                              variant="c3x" if "c3x" in stage else "c2")
        op = SimOperator(None, t)
    else:
        t = L.SerialTransport(a.port); op = Operator(None)
    file_check(st, stage, a.image)
    raw = open(sdir / f"usb_{stamp}.raw", "wb"); log = open(sdir / f"events_{stamp}.log", "w", encoding="latin-1", newline="")
    link = L.Link(t, raw_sink=raw, journal=log, journal_log_lines=True, legacy_fw=L.ACCEPTED_FW, arm_without_nonce=True)
    final = link
    try:
        if stage == "usbctl1":
            final = stage_usbctl1(link, op, st) or link
        elif stage in TI_STAGES or stage == "ti-c3x":
            stage_timing(stage)(link, op, st)
        elif stage == "ti-usbctl2-load":
            stage_timing_load(link, op, st)
        elif stage == "ti-c3x-load":
            stage_timing_load(link, op, st, expect_fw=C3X_FW)
        elif stage == "c3x":
            def reopen(old):
                if a.selftest:
                    old.transport.reopen(); return L.Link(old.transport, raw_sink=old.raw_sink, journal=old.journal,
                                                          journal_log_lines=True, timeout=old.timeout, legacy_fw=old.legacy_fw, arm_without_nonce=True)
                port = old.transport.s.port; old.transport.close()
                return L.Link(L.SerialTransport(port), raw_sink=old.raw_sink, journal=old.journal, journal_log_lines=True,
                              timeout=old.timeout, legacy_fw=old.legacy_fw, arm_without_nonce=True)
            final = stage_c3x(link, op, st, reopen) or link
        else:
            stage_tfix1(link, op, st)
    except KeyboardInterrupt:
        st.check("ABORT", "operator abort", False)
    except Exception as e:
        st.check("ERROR", f"{type(e).__name__}: {e}", False)
    finally:
        for k in {id(link): link, id(final): final}.values():
            try:
                if k.armed or k.uncertain: k.stop()
            except Exception:
                pass
        if final is link or a.selftest:
            try: link.transport.close()
            except Exception: pass
        else:
            final.transport.close()
        raw.close(); log.close()
    res = st.result(); res.update(version=VERSION, started=stamp, provenance="SELFTEST (protocol model, not hardware)"
                                  if a.selftest else "HARDWARE", port=a.port, bad_lines=link.bad_lines,
                                  r2_baseline=R2_BASELINE, criteria=CRIT)
    (sdir / f"result_{stamp}.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(f"\nSTAGE {stage}: {res['verdict']}")
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True); g.add_argument("--port"); g.add_argument("--selftest", action="store_true")
    ap.add_argument("--stage", choices=["usbctl1", "tfix1", *TI_STAGES, *GATED, "all", "timing-all"], required=True)
    ap.add_argument("--accepted-review", help="gated stages: the separate reviewer's ACCEPT verdict file for USBCTL2")
    ap.add_argument("--image", help="the .bin file you flashed (its SHA-256 is recorded and checked)")
    ap.add_argument("--out", default="validation"); ap.add_argument("--selftest-wraps", type=float, default=0.0)
    a = ap.parse_args()
    if a.stage in ("all", "timing-all") and not a.selftest:
        ap.error(f"--stage {a.stage} is selftest only: each hardware stage needs its own flash")
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    stages = {"all": ["usbctl1", "tfix1"], "timing-all": list(TI_STAGES)}.get(a.stage, [a.stage])
    for s in stages:
        ok, why = acceptance_gate(s, a.accepted_review)
        if not ok:
            ap.error(why)
    results = [run_stage(s, a, out) for s in stages]
    ov = overhead_validation(out)
    for r in ov:
        print(f"overhead {r['pair'][1]} vs {r['pair'][0]}: {r['verdict']}" + (f" (median delta {r['delta_median_us']} us, 95% CI {r['ci95_us']})" if "ci95_us" in r else ""))
    z = package(out)
    print(f"\nEvidence package: {z}\nSHA-256 {hashlib.sha256(z.read_bytes()).hexdigest()}")
    sys.exit(0 if all(r["verdict"] == "PASS" for r in results) else 1)


if __name__ == "__main__":
    main()
