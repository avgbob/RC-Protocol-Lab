"""Runs one guided acquisition session of a collection: the passive engine on an instrument, every acquisition stored
as an immutable capture, operator prompts, pause / stop, recovery after a disconnect, deterministic resume.

Instruments (all receive-only):
  irx4     the IRX4 Plus with the receive-only firmware on a serial port (verified before the first acquisition)
  sim      the Python model of that firmware over a simulated transmitter (no hardware)
  replay   a recorded corpus of an earlier investigation (host/passive ReplayInstrument)
  stored   the session's own captures (offline re-analysis and the first part of a resumed session)

Resume: the engine is deterministic, so a session is continued by running it again from the start with its stored
captures answering the requests they answered before (and the stored operator answers); the first request that has
no stored capture goes to the instrument. Nothing is re-captured and nothing stored is changed."""
from __future__ import annotations

import json
import re
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
HOST = os.path.join(HERE, "..")
ROOT = os.path.join(HOST, "..")
sys.path[:0] = [HERE, os.path.join(HOST, "passive"), os.path.join(HOST, "irx4"), os.path.join(HOST, "blindrf"),
                os.path.join(ROOT, "sim"), HOST]
import derive as AN  # noqa: E402
import engine as E  # noqa: E402
import link as L  # noqa: E402

SIM_WORLDS = {
    "demo250k": "Simulated toy link: 250 kbit/s, six hop channels, throttle and steering, receiver beacon",
    "single125k": "Simulated single-channel link at 125 kbit/s",
    "gfsk250k": "Simulated 12-channel hopping link at 250 kbit/s (earlier test world)",
    "esb1m": "Simulated 1 Mbit/s link: outside the module's blind envelope (shows the limits)",
    "spread": "Simulated spread-spectrum style transmitter: energy and timing only",
    "dualsync_dev": "Simulated link whose bind frames and operational link use different sync words",
    "xn297_aircraft": "Simulated XN297 toy aircraft (4 sticks, switch, buttons, trims) for the contributor workflow",
}


def make_world(name):
    import demo_worlds as dw  # noqa: PLC0415
    import synthetic_tx as stx  # noqa: PLC0415
    return (dw.WORLDS.get(name) or stx.WORLDS[name])()


PROFILES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "profiles")


def load_profile(pid):
    """a built-in contributor profile by id (host/hdcoll/profiles/<id>.json)"""
    if not re.fullmatch(r"[a-z0-9_]+", pid or ""):
        raise ValueError("bad profile id")
    with open(os.path.join(PROFILES, pid + ".json"), encoding="utf-8") as f:
        return json.load(f)


def profile_controls(prof):
    return [(c["id"], c["kind"]) for c in prof["controls"]]


def lineage(session):
    """the chain of sessions a session's evidence comes from, root first: a follow-up session replays its parent, which
    may itself be a follow-up (chained follow-ups are allowed; DEF-04)"""
    chain, seen, cur = [], set(), session
    while cur is not None and cur.id not in seen:
        seen.add(cur.id)
        chain.append(cur)
        pid = (cur.meta().get("settings") or {}).get("followup_of")
        cur = cur.coll.session(pid) if pid else None
    return list(reversed(chain))


def followup_requests_of(session):
    """the requests a follow-up session was started with (saved at its start); for sessions made before that file
    existed, the requests are rebuilt from its plan (request id, kind, operator phase, observation; no settings, which is
    how the TX side states them)"""
    p = os.path.join(session.dir, "followup_requests.json")
    if os.path.isfile(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    p = os.path.join(session.dir, "followup_plan.json")
    if not os.path.isfile(p):
        return []
    with open(p, encoding="utf-8") as f:
        plan = json.load(f)
    out = []
    for group in ("actions", "refused", "abstained"):
        for a in plan.get(group, []):
            out.append({"request": {"format": "hdng-acquisition-request/3", "request_id": a["request_id"], "kind": a.get("kind"),
                                    "operator_phase": a.get("operator_phase"), "params": {}}, "resolves": a.get("resolves")})
    return out


class Stored:
    """stored captures as an instrument (read-only): one session's, or a whole lineage's in recorded order"""
    live = False

    def __init__(self, session):
        sessions = session if isinstance(session, list) else [session]
        self.s = sessions[-1]
        self.items = [x.capture(e["id"]) for x in sessions for e in x.index()]
        self.i = 0
        self.phase = None
        self.id = "stored"

    def next_matches(self, req):
        return self.i < len(self.items) and _same(self.items[self.i][0].get("request"), req)

    def take(self):
        rec, lines = self.items[self.i]
        self.i += 1
        res = {k: rec.get(k) for k in ("outcome", "note", "setup", "replies", "chip", "path", "served_by", "max_len", "trace_ms", "quality") if rec.get(k) is not None}
        res["lines"] = lines
        res["stored_capture"] = rec["id"]
        return res

    def acquire(self, req):
        if self.next_matches(req):
            return self.take()
        return {"outcome": "corpus_gap", "lines": [], "note": "not captured in this session", "setup": [], "served_by": [["stored", self.s.id]]}


def _canon(x):
    """numbers compared by value (2 and 2.0 are the same request setting)"""
    if isinstance(x, bool) or x is None or isinstance(x, str):
        return x                                    # a flag is not a number: True != 1 (agreed with the TX side, DEF-23)
    if isinstance(x, (int, float)):
        return float(x)                             # numbers by value: 2 == 2.0
    if isinstance(x, dict):
        return {k: _canon(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_canon(v) for v in x]
    return str(x)


def _same(a, b):
    return a is not None and json.dumps(_canon(a), sort_keys=True) == json.dumps(_canon(b), sort_keys=True)


class Recording:
    """instrument wrapper: stores each new acquisition, replays stored ones first, pause / stop / recover"""

    def __init__(self, runner, inner, stored=None):
        self.r, self.inner, self.stored = runner, inner, stored
        self.live = getattr(inner, "live", False) if inner is not None else False
        self.virtual_time = getattr(inner, "virtual_time", False) if inner is not None else False
        self.id = getattr(inner, "id", "stored")
        self._phase = None
        self.family_sync = getattr(inner, "family_sync", False)

    @property
    def phase(self):
        return self._phase

    @phase.setter
    def phase(self, p):
        self._phase = p
        for i in (self.inner, self.stored):
            if i is not None:
                i.phase = p

    def acquire(self, req):
        r = self.r
        r.gate()
        r.current = {"request": req, "since": time.time()}
        try:
            if self.stored is not None and self.stored.next_matches(req):
                res = self.stored.take()
                r.note("stored capture %s answers this request" % res["stored_capture"])
                return res
            if self.inner is None:
                return self.stored.acquire(req)
            if self.stored is not None and not r.went_live:
                r.went_live = True
                r.note("continuing on the instrument after %d stored captures" % self.stored.i)
            for _ in range(4):                 # bounded: a request that keeps failing is recorded as failed
                res = self.inner.acquire(req)
                if res.get("outcome") in ("no_response", "device_error") and r.recover(res):
                    continue
                break
            if res.get("outcome") == "completed":       # capture quality, computed once on the raw lines (kept with the capture)
                try:
                    import capture_check as CQ  # noqa: PLC0415
                    res["quality"] = CQ.acquisition(res.get("lines", []), req)
                except Exception as e:  # noqa: BLE001
                    res["quality"] = {"verdict": "not-applicable", "reasons": ["quality check failed: %s" % e]}
                integ = res.get("integrity") or {}
                if integ.get("lines_lost"):
                    # lines the module dropped on USB: the capture's content is real, its gaps and absences are not
                    q = res["quality"] = dict(res["quality"])
                    q["reasons"] = list(q.get("reasons", [])) + ["usb_lines_lost"]
                    q["lines_lost_bytes"] = integ.get("usbdrop_bytes")
                    if q.get("verdict") == "useful-candidate":
                        q["verdict"] = "degraded"
            rec = {k: res.get(k) for k in ("outcome", "note", "setup", "replies", "chip", "path", "served_by", "max_len",
                                           "trace_ms", "bursts", "bursts_without_sync", "quality", "integrity")}
            rec.update(request=req, phase=self._phase, instrument=self.id, instrument_kind=r.mode,
                       instrument_name=(r.identity or {}).get("instrument") if (r.identity or {}).get("simulated") else INSTRUMENT_NAMES.get(r.mode, r.mode),
                       provenance=(r.identity or {}).get("provenance") or {"sim": "SIMULATED", "irx4": "LIVE-UNVALIDATED", "mpmv2": "LIVE-UNVALIDATED",
                                                                          "replay": "RECORDED"}.get(r.mode, "UNKNOWN"))
            e = r.session.add_capture(rec, res.get("lines", []))
            r.captures += 1
            res["stored_capture"] = e["id"]
            return res
        finally:
            r.current = None


MPMV2_COMMIT = "cb6da60883eed6183e11b6d31d16efda0027a960"
INSTRUMENT_NAMES = {"irx4": "IRX4 Plus (hdng-rx receive-only firmware)", "sim": "simulator (hdrx-pysim model of the IRX4 firmware)",
                    "mpmv2": "MPM-v2 bench (Sonoff ZBDongle-P)", "replay": "recorded corpus", "import": "imported file",
                    "stored": "stored captures"}


def sim_identity(kv):
    """the instrument record of a simulated session: names the simulator and the firmware source it models, and states
    that no module firmware was involved (a simulated version is never presented as module firmware)"""
    settings = {k: v for k, v in kv.items() if k not in ("fw", "sim", "model", "models-fw", "device", "hdng-rx", "tx", "guard")}
    return {"instrument": "simulator", "provenance": "SIMULATED", "simulated": True,
            "simulator": "%s %s (Python model of the receive-only firmware; no module and no radio involved)" % (kv.get("sim"), kv.get("model")),
            "simulator_name": kv.get("sim"), "simulator_version": kv.get("model"),
            "models_firmware_source": kv.get("models-fw"), "module_firmware": None,
            "receive_only_reported": kv.get("tx") == "never", "settings_at_start": settings}


class Runner(threading.Thread):
    def __init__(self, session, mode, controls=None, seconds=4.0, budget=120, port=None, world=None, corpus=None,
                 auto_operator=False, resume=False, experimental=False, mpmv2_dir=None, parent=None, followup=None,
                 autonomous=None, loop_budget=None, auto_reconnects=2, reconnect_wait_s=1.0, profile=None):
        super().__init__(daemon=True)
        st = session.meta().get("settings") or {}
        # a contributor profile (host/hdcoll/profiles): control names, optional controls, final baseline; a re-analysis
        # uses the profile the session was recorded with
        self.profile = load_profile(st.get("profile")) if mode == "stored" and st.get("profile") else profile
        # the autonomous loop: switched on by the caller (the application does so for new sessions by default); a
        # re-analysis repeats it exactly when the session ran it (the decision is stored in the session's settings)
        if mode == "stored":
            self.autonomous = bool(st.get("autonomous"))
            self.loop_budget = st.get("loop_budget")
        else:
            self.autonomous = bool(autonomous) and mode in ("irx4", "sim", "mpmv2", "replay")
            self.loop_budget = loop_budget
        self.loop_journal, self.loop_last = None, None
        self.auto_reconnects, self.reconnect_wait_s, self.reconnects = auto_reconnects, reconnect_wait_s, []
        self.parent, self.followup_requests, self.followup_plan = parent, followup, None
        self.mpmv2_dir = mpmv2_dir
        self.session, self.mode, self.controls = session, mode, controls or []
        self.seconds, self.budget, self.port, self.world_name, self.corpus = seconds, budget, port, world, corpus
        self.auto, self.resume, self.experimental = auto_operator, resume, experimental
        self.status, self.error, self.prompt, self.current = "starting", None, None, None
        self.progress, self.captures, self.started, self.went_live = [], 0, time.time(), False
        self.engine, self.identity, self.files = None, None, []
        self._hold, self._halt, self._answer = threading.Event(), threading.Event(), None
        self._cv = threading.Condition()
        self.recovery = None
        # the sessions whose captures are replayed before anything new is acquired, root first
        if parent is not None:
            self.replay_chain = lineage(parent)
        elif mode == "stored":
            self.replay_chain = lineage(session)
        elif resume:
            self.replay_chain = [session]
        else:
            self.replay_chain = []
        # follow-ups inside that chain are executed again, in order, from their stored captures
        self.prior_followups = [x for x in self.replay_chain if (x.meta().get("settings") or {}).get("followup_of")]
        self._oplog = [o for x in self.replay_chain for o in x.operator_log()]
        self.link = None
        self._bench = None
        self._handles = []          # every file / port this runner opened, closed exactly once in run()'s finally
        self.released = []          # what was closed (diagnostics and tests): [(kind, ok, error)]

    # ------------------------------------------------------------------ control from the application
    def pause(self):
        self._hold.set()

    def unpause(self):
        self._hold.clear()
        with self._cv:
            self._cv.notify_all()

    def stop(self):
        self._halt.set()
        self.unpause()
        self.answer("skip")

    def answer(self, a):
        with self._cv:
            self._answer = a
            self._cv.notify_all()

    def gate(self):
        """called before every acquisition: honours pause and stop between acquisitions"""
        if self._hold.is_set() and not self._halt.is_set():
            self.status = "paused"
            with self._cv:
                while self._hold.is_set() and not self._halt.is_set():
                    self._cv.wait(0.2)
            self.status = "running"
        if self._halt.is_set():
            raise E.BudgetExhausted()

    def note(self, msg):
        self._progress({"t_s": round(time.time() - self.started, 1), "stage": "session", "msg": msg})

    def _progress(self, rec):
        self.progress.append(rec)
        self.progress = self.progress[-300:]
        try:
            self.session.log_progress(rec)
        except Exception:  # noqa: BLE001
            pass

    def _wait_answer(self):
        with self._cv:
            self._answer = None
            while self._answer is None and not self._halt.is_set():
                self._cv.wait(0.2)
            return self._answer or "skip"

    def operator(self, phase, prompt, controls=None):
        """the engine asks for a physical action"""
        hook = getattr(self, "_op_hook", None)
        stored = next((o for o in self._oplog if o["phase"] == phase and not o.get("_used")), None) if not self.went_live else None
        if stored:
            stored["_used"] = True
            if hook:
                hook(phase, prompt, controls)
            self.note("[stored answer] %s -> %s" % (prompt, stored["answer"]))
            return stored["answer"] != "skip"
        if self.mode == "stored":
            return True
        if hook:
            hook(phase, prompt, controls)
        if self.auto:
            ans = "done"
        else:
            self.status, self.prompt = "waiting_operator", {"phase": phase, "text": prompt, "since": time.time(), "controls": controls}
            ans = self._wait_answer()
            self.prompt, self.status = None, "running"
        self.session.log_operator(phase, prompt, ans, controls)
        if self.link:
            self.link.marker("operator: [%s] %s -> %s" % (phase, prompt, ans))
        self.note("%s -> %s" % (prompt, ans))
        return ans != "skip"

    def _reopen(self):
        """reopen the instrument after it stopped answering (the captures so far are stored and kept)"""
        if self.mode == "irx4":
            self._open_irx4(reopen=True)
            return
        if self.mode == "sim" and getattr(self, "_reopen_sim", None):
            self._reopen_sim()
            return
        raise RuntimeError("automatic reconnect is not available for the %s instrument" % self.mode)

    def recover(self, res):
        """the instrument stopped answering: keep everything; reconnect automatically a bounded number of times, then
        ask the operator (a cable or power check is a physical action), reopen the port on retry"""
        if self.mode not in ("irx4", "sim", "mpmv2"):
            return False
        for i in range(self.auto_reconnects):
            if self._halt.is_set():
                return False
            self.status = "reconnecting"
            self.note("instrument not answering (%s); automatic reconnect %d of %d" % (res.get("outcome"), i + 1, self.auto_reconnects))
            time.sleep(self.reconnect_wait_s)
            try:
                self._reopen()
                self.reconnects.append({"t_s": round(time.time() - self.started, 1), "attempt": i + 1, "ok": True})
                self.note("reconnected; continuing (captures so far kept)")
                self.status = "running"
                return True
            except Exception as e:  # noqa: BLE001
                self.reconnects.append({"t_s": round(time.time() - self.started, 1), "attempt": i + 1, "ok": False, "error": str(e)})
        self.status = "running"
        if self.mode != "irx4" or self.auto:
            return False
        self.status = "disconnected"
        self.recovery = {"note": res.get("note"), "since": time.time(),
                         "text": "The module stopped answering. Check the USB cable, then choose Retry. Nothing captured so far is lost."}
        ans = self._wait_answer()
        self.recovery = None
        if ans != "retry" or self._halt.is_set():
            self.status = "running"
            return False
        try:
            self._open_irx4(reopen=True)
            self.status = "running"
            return True
        except Exception as e:  # noqa: BLE001
            self.note("reconnect failed: %s" % e)
            return self.recover({"note": "reconnect failed: %s" % e})

    # ------------------------------------------------------------------ instruments
    def _own(self, kind, obj):
        self._handles.append((kind, obj))
        return obj

    def _release(self):
        """close every handle this runner opened: the instrument link (stop, then its transport), the MPM-v2 bench
        (its reader thread and serial port) and the transcript files. Runs on normal completion, on an exception, on a
        stop by the operator, and when opening failed half-way; a second call does nothing."""
        while self._handles:
            kind, obj = self._handles.pop()
            try:
                if kind == "file":
                    obj.close()
                elif kind == "link":
                    obj.close()
                elif kind == "bench":
                    obj.close()
                self.released.append((kind, True, None))
            except Exception as e:  # noqa: BLE001
                self.released.append((kind, False, "%s: %s" % (type(e).__name__, e)))

    def _open_irx4(self, reopen=False):
        import instrument as IN  # noqa: PLC0415
        if reopen and getattr(self.link, "reader", None) is not None:
            # ReaderLink already reconnects its transport into the same append-only store. Reuse it: opening another
            # ReaderLink on raw_store.jsonl would reset seq/epoch and leave two transcript listeners on one session.
            if not self.link.reader.connected:
                self.link.reader._up.wait(5.0)
            if not self.link.reader.connected:
                raise RuntimeError("the continuous reader has not reconnected yet")
            inst = IN.Irx4Instrument(self.link, experimental=self.experimental)
            if inst.identity.get("sim") or inst.identity.get("fw") in (None, "none"):
                raise RuntimeError("the reconnected device does not report a hardware receiver firmware version")
            self.identity = dict(inst.identity, instrument="IRX4 Plus", provenance="LIVE-UNVALIDATED",
                                 module_firmware=inst.identity.get("fw"), simulated=False)
            self._rec.inner = inst
            inst.phase = self._rec.phase
            return inst
        if reopen and self.link:
            try:
                self.link.t.close()
            except Exception:  # noqa: BLE001
                pass
        tf = self._own("file", open(self.session.transcript_path(), "a", encoding="utf-8", buffering=1))
        if os.environ.get("HDNG_LEGACY_LINK") == "1":
            self.link = L.Link(L.SerialTransport(self.port), tf)
        else:
            # one reader thread owns the port and stores every line (capture_ng); the instrument and the engine use the
            # same Link interface on top of it. The raw store is kept next to the transcript.
            sys.path.append(os.path.join(HOST, "capture_ng"))
            import readerlink as RL  # noqa: PLC0415
            port = self.port
            store = os.path.join(os.path.dirname(self.session.transcript_path()), "raw_store.jsonl")
            self.link = RL.ReaderLink(lambda: L.SerialTransport(port), tf, store_path=store)
        self._own("link", self.link)
        inst = IN.Irx4Instrument(self.link, experimental=self.experimental)      # raises unless receive-only firmware
        if inst.identity.get("sim") or inst.identity.get("fw") in (None, "none"):
            raise RuntimeError("the device on %s identifies as a simulator or reports no firmware version: a module session needs the module" % self.port)
        self.identity = dict(inst.identity, instrument="IRX4 Plus", provenance="LIVE-UNVALIDATED", module_firmware=inst.identity.get("fw"),
                             simulated=False)
        if reopen:
            self._rec.inner = inst
            inst.phase = self._rec.phase
        return inst

    def _open_mpmv2(self):
        """the optional MPM-v2 bench (Sonoff ZBDongle-P running mpm-v2, unmodified) through the existing adapter and the
        engine's existing LiveInstrument. Receive commands only (the adapter's guard refuses anything else). Never a
        fallback for the IRX4 and never replaced by another instrument if it fails."""
        for q in (os.path.join(HOST, "instruments"), os.path.join(HOST, "passive")):
            if q not in sys.path:
                sys.path.insert(0, q)
        import mpmv2_bench_adapter as AD  # noqa: PLC0415
        if self.mpmv2_dir:                     # an explicit checkout chosen by the user overrides the vendored copy
            if not os.path.isfile(os.path.join(self.mpmv2_dir, "tools", "bench", "mpm_bench.py")):
                raise RuntimeError("no mpm-v2 checkout at %s (tools/bench/mpm_bench.py missing)" % self.mpmv2_dir)
            os.environ["MPMV2_DIR"] = self.mpmv2_dir
        d = AD.mpmv2_dir()
        q = os.path.join(d, "lib", "pyserial")
        if q not in sys.path:
            sys.path.insert(0, q)
        import instruments as I  # noqa: PLC0415
        tf = self._own("file", open(self.session.transcript_path(), "a", encoding="utf-8", buffering=1))
        caps = os.path.join(HOST, "instruments", "caps", "mpmv2-bench-zbdongle-p.json")
        raw = self._own("bench", AD.open_bench(self.port, tf))   # owned before identify(): closed even if it raises
        b = AD.Mpmv2Bench(raw, "mpmv2", caps)
        self._bench = b
        info = b.identify()                    # raises unless an mpm-v2 bench with a sniffer version it accepts
        c = json.load(open(caps, encoding="utf-8"))
        emulated = info.get("simulated") == "1" or "emulator" in info
        self.identity = {"mpmv2_host_files": d, "instrument": "MPM-v2 bench" + (" EMULATOR" if emulated else ""), "device": c["device"] if not emulated else
                         "emulator %s (no bench, no radio)" % info.get("emulator"),
                         "provenance": "SIMULATED" if emulated else "LIVE-UNVALIDATED", "simulated": emulated,
                         "bench_reported": info, "bench_firmware_upstream": c["upstream"], "module_firmware": None,
                         "path": "optional instrument: not the IRX4 product path; the collection application's use of the bench is not "
                                 "validated on hardware"}
        return I.LiveInstrument(b)

    def _make(self):  # noqa: C901
        if self.mode == "irx4":
            return self._open_irx4()
        if self.mode == "sim":
            import instrument as IN  # noqa: PLC0415
            import pysim  # noqa: PLC0415
            tf = self._own("file", open(self.session.transcript_path(), "a", encoding="utf-8", buffering=1))
            self.link = self._own("link", L.Link(pysim.PySim(make_world(self.world_name)), tf))
            inst = IN.Irx4Instrument(self.link, inst_id="irx4-sim", experimental=self.experimental)
            self.identity = sim_identity(inst.identity)
            return inst
        if self.mode == "mpmv2":
            return self._open_mpmv2()
        if self.mode == "replay":
            import instruments as I  # noqa: PLC0415
            import replay_run as RR  # noqa: PLC0415
            inst = I.ReplayInstrument(self.corpus)
            rop = RR.ReplayOperator(self.corpus)
            rop.inst = inst
            self._op_hook = rop
            self.identity = {"replay": os.path.basename(os.path.abspath(self.corpus))}
            return inst
        return None

    def _chip_stages(self):
        """the IRX4 chip-routing stages (XN297 preamble capture, A7105 cross-check) only for IRX4 / simulated IRX4 sessions"""
        if self.mode == "stored":
            return self.session.meta().get("mode") in ("irx4", "sim")
        return True

    def run(self):
        s = self.session
        try:
            inner = self._make()
            stored = Stored(self.replay_chain) if self.replay_chain else None
            self._rec = Recording(self, inner, stored)
            if self.mode != "stored":
                s.set_status("running", instrument_identity=self.identity)
            self.status = "running"
            eng = E.Engine(self._rec, self.operator, controls=self.controls, progress=self._progress, seconds=self.seconds,
                           budget_acq=self.budget)
            self.engine = eng
            if self.profile:
                E.LABELS.update({c["id"]: c["label"] for c in self.profile["controls"]})
                eng.optional = {c["id"] for c in self.profile["controls"] if c.get("optional")}
                eng.k["xn297_sweep"] = True      # XN297Dump-AUTO style scan when the energy-ranked channels fail
                eng.skip_blind = True            # no general blind search in the contributor workflow
                if self.mode == "sim" or (self.mode == "stored" and s.meta().get("mode") == "sim"):
                    eng.step_seconds = {k: 2 for k in eng.step_seconds}   # simulation speed only (the module is modelled)
                    eng.k["sweep_passes"] = [(0.2, (1_000_000, 250_000, 2_000_000)), (0.4, (1_000_000, 250_000))]
            if self.mode in ("irx4", "sim", "stored") and self._chip_stages():
                import extra_stages as _XS  # noqa: PLC0415
                eng.early_family = _XS.xn297_first      # XN297 chip-family test right after the first energy survey
            res = eng.run()
            if self.mode in ("irx4", "sim", "stored") and not self._halt.is_set() and self._chip_stages():
                import extra_stages  # noqa: PLC0415
                extra_stages.run(eng)          # chip-family preamble capture, second-chip check: own findings
                res = eng.result()
            if self.autonomous and not self._halt.is_set():
                import autoloop as AL  # noqa: PLC0415
                loop_mode = s.meta().get("mode") if self.mode == "stored" else self.mode

                def _ln(m):
                    self.loop_last = m
                    self.note(m)
                self.status = "running (autonomous)"
                self.loop_journal = AL.run(eng, loop_mode, note=_ln, budget=self.loop_budget, session_id=s.id,
                                           halted=self._halt.is_set)
                self.status = "running"
                res = eng.result()
            if self.profile and not self._halt.is_set():
                import extra_stages as _XS2  # noqa: PLC0415
                try:
                    if not any(f["id"] == "fields" and f["label"] != "UNRESOLVED" for f in eng.findings):
                        _XS2.xn297_link_discovery(eng)   # bind attempts, then the bound link searched on every channel
                    if not any(f["id"] == "fields" and f["label"] != "UNRESOLVED" for f in eng.findings):
                        _XS2.evidence_only(eng)       # no link decoded: the steps are still recorded (and re-analysed)
                    _XS2.final_baseline(eng)
                except E.BudgetExhausted:
                    pass
                res = eng.result()
            import followup as FU  # noqa: PLC0415
            import store as ST  # noqa: PLC0415
            for prior in self.prior_followups:          # earlier follow-ups of the lineage, from their stored captures
                if self._halt.is_set():
                    break
                pmode = prior.meta().get("mode")
                pplan = FU.plan(followup_requests_of(prior), pmode, findings=eng.findings, k=eng.k)
                self.note("replaying follow-up %s: %d planned observation(s)" % (prior.id, len(pplan["actions"])))
                FU.execute(eng, pplan, session_id=prior.id)
                res = eng.result()
            if self.followup_requests is not None and not self._halt.is_set():
                ST._write_json(os.path.join(s.dir, "followup_requests.json"), self.followup_requests, exclusive=True)
                self.followup_plan = FU.plan(self.followup_requests, self.mode, findings=eng.findings, k=eng.k)
                ST._write_json(os.path.join(s.dir, "followup_plan.json"), self.followup_plan, exclusive=True)
                self.note("follow-up: %d request(s) planned, %d refused, %d abstained" % (
                    len(self.followup_plan["actions"]), len(self.followup_plan["refused"]), len(self.followup_plan["abstained"])))
                FU.execute(eng, self.followup_plan, session_id=s.id)
                res = eng.result()
            stopped = self._halt.is_set()
            # a re-analysis from stored captures keeps the session's own instrument mode and identity: the frozen result
            # describes the same captures, only analysed again (it is marked as such, never as another instrument)
            meta = s.meta()
            src_mode = meta.get("mode") if self.mode == "stored" else self.mode
            ident = self.identity if self.mode != "stored" else meta.get("instrument_identity")
            res["session"] = {"collection": s.coll.id, "session": s.id, "mode": src_mode,
                              "reanalysis_from_stored_captures": self.mode == "stored",
                              "lineage": [x.id for x in self.replay_chain if x.id != s.id] + [s.id],
                              "followup_of": self.parent.id if self.parent else (meta.get("settings") or {}).get("followup_of"),
                              "stopped_by_operator": stopped,
                              "instrument_identity": ident, "receive_only": True,
                              "hardware": src_mode in ("irx4", "mpmv2") and not (ident or {}).get("simulated"),
                              "simulated": src_mode == "sim" or bool((ident or {}).get("simulated")),
                              "instrument": INSTRUMENT_NAMES.get(src_mode, src_mode)}
            self.status = "analysing"
            n, d = AN.finish(s, res, note="stopped by the operator: partial result" if stopped else None)
            try:
                AN.compare(s)
                AN.hypothesise(s)
            except Exception as e:  # noqa: BLE001
                self.note("comparison step failed: %s" % e)
            self.files = sorted(os.listdir(d))
            if self.mode == "stored":
                s.set_status(s.meta().get("status"), analysis=n, reanalysed=True)
            else:
                s.set_status("stopped" if stopped else "finished", analysis=n, captures=len(s.index()))
            self.status = "stopped" if stopped else "finished"
        except L.NotReceiveOnly as e:
            self._fail("not the receive-only firmware", str(e))
        except Exception as e:  # noqa: BLE001
            import traceback  # noqa: PLC0415
            try:                                 # the full trace goes into the session's progress log for diagnosis
                self.note("internal error, trace: " + traceback.format_exc()[-2000:])
            except Exception:  # noqa: BLE001
                pass
            self._fail("error", "%s: %s" % (type(e).__name__, e))
        finally:
            self._release()

    def _fail(self, status, msg):
        self.error = msg
        self.status = "error"
        try:
            self.session.set_status("interrupted", error=msg, reason=status, captures=len(self.session.index()))
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------------ state for the application
    def state(self):
        eng = self.engine
        cur = self.current
        last = eng.decisions[-1] if eng and eng.decisions else None
        return {"status": self.status, "pause_requested": self._hold.is_set(), "error": self.error, "mode": self.mode, "collection": self.session.coll.id,
                "session": self.session.id, "elapsed_s": round(time.time() - self.started, 1), "captures": self.captures,
                "stored_replayed": self._rec.stored.i if getattr(self, "_rec", None) and self._rec.stored else 0,
                "prompt": self.prompt, "recovery": self.recovery, "identity": self.identity,
                "current": {"request": cur["request"], "running_s": round(time.time() - cur["since"], 1)} if cur else None,
                "phase": eng.phase if eng else None,
                "findings": [{"id": f["id"], "label": f["label"], "statement": f["statement"], "evidence": f.get("evidence")}
                             for f in (eng.findings if eng else [])],
                "decisions": (eng.decisions[-40:] if eng else []),
                "next": {"question": last["question"], "choice": last["choice"], "reason": last["reason"],
                         "info_bits": last.get("info_bits")} if last else None,
                "budget": {"used": len(eng.acq) if eng else 0, "max": self.budget},
                "autonomous": {"enabled": self.autonomous, "last": self.loop_last,
                               "journal": ({k: self.loop_journal[k] for k in ("stop", "counts", "established_before",
                                                                              "established_after", "acquisitions")}
                                           if self.loop_journal else None)},
                "reconnects": self.reconnects,
                "progress": self.progress[-80:], "files": self.files}


def reanalyse(session, controls=None, seconds=4.0):
    """regenerate the analysis of a session from its immutable captures only (no instrument)"""
    r = Runner(session, "stored", controls=controls or [], seconds=seconds, auto_operator=True)
    r.run()
    return r
