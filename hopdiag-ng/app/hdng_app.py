#!/usr/bin/env python3
"""HOPDIAG-NG Collections: local, offline, receive-only discovery application.

  py app\\hdng_app.py                    start and open the browser page (http://127.0.0.1:8765)
  py app\\hdng_app.py --root D:\\rc       keep collections somewhere else
  py app\\hdng_app.py --self-test        hardware-free check of the whole workflow, then exit

The server listens on 127.0.0.1 only, makes no outgoing connection, and has no upload, account or telemetry code.
It cannot transmit: the only instrument commands it can send are the receive commands in host/irx4/link.py."""
from __future__ import annotations

import argparse
import json
import time
import os
import re
import secrets
import sys
import threading
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path[:0] = [os.path.join(ROOT, "host", "hdcoll"), os.path.join(ROOT, "host", "irx4"), os.path.join(ROOT, "host", "imports"), os.path.join(ROOT, "host", "capture_ng")]
sys.path.append(os.path.join(ROOT, "host", "third_party", "mpmv2_cb6da60", "lib", "pyserial"))   # pyserial if none is installed
import derive as AN  # noqa: E402
import link as L  # noqa: E402
import runner as RN  # noqa: E402
import store as ST  # noqa: E402

VERSION = "0.5.3-candidate"
TOKEN = secrets.token_hex(16)
LOCK = threading.Lock()
APP = {"store": None, "runner": None, "corpora": {}, "unit_host": None}
CAPS = json.load(open(os.path.join(ROOT, "host", "irx4", "caps", "irx4-plus-hdng-rx.json"), encoding="utf-8"))
CHECKS = ["firmware", "no_model", "props"]


def default_root():
    docs = os.path.join(os.path.expanduser("~"), "Documents")
    return os.path.join(docs if os.path.isdir(docs) else os.path.expanduser("~"), "HOPDIAG-NG Collections")


def find_corpora():
    d = os.path.join(ROOT, "tests", "acceptance_corpus")
    out = {}
    if os.path.isdir(d):
        for n in sorted(os.listdir(d)):
            if os.path.isfile(os.path.join(d, n, "manifest.json")) and os.path.isfile(os.path.join(d, n, "states.json")):
                out[n] = os.path.join(d, n)
    return out


class ApiError(Exception):
    def __init__(self, msg, code=400):
        super().__init__(msg)
        self.code = code


def running():
    r = APP["runner"]
    return r if r is not None and r.is_alive() else None


def _not_the_workbench_port(port):
    """G-10 point 6: a port the Workbench holds is opened by nothing else in this app meanwhile."""
    import workbench_gui as WB  # noqa: PLC0415
    if port and port in WB.workbench_ports():
        raise ApiError("the Workbench has %s open: end its session there first" % port, 409)


def _app_ports_held():
    """For the Workbench: the ports the app's other workflows may hold. '*' when one is running and its port isn't known."""
    active = APP.get("guided")
    try:
        import p51_workflow as P51  # noqa: PLC0415
        p51 = (P51.ACTIVE and P51.ACTIVE["process"].poll() is None) or (P51.CONTROL_ACTIVE and P51.CONTROL_ACTIVE["process"].poll() is None)
    except Exception:  # noqa: BLE001
        p51 = False
    return {"*"} if (running() or (active and active.link) or p51) else set()


def session_view(s):
    m = s.meta()
    idx = s.index()
    out = {"meta": m, "captures": idx, "annotations": s.annotations(), "operator": s.operator_log(), "analyses": s.analyses(),
           "inventory": s.load("inventory.json"), "next": s.load("next.json"), "comparison": s.load("comparison.json"),
           "hypotheses": _slim(s.load("hypotheses.json")), "labels": s.load("label_comparison.json"),
           "report_html": bool(s.latest_analysis() and os.path.isfile(os.path.join(s.latest_analysis(), "report.html")))}
    res = s.load("result.json") or {}
    out["findings"] = [{"id": f["id"], "label": f["label"], "statement": f["statement"], "evidence": f.get("evidence"), "phase": f.get("phase")}
                       for f in res.get("findings", [])]
    out["decisions"] = res.get("decisions", [])
    out["session_info"] = res.get("session")
    surveys = []
    for e in idx:
        if e.get("kind") == "rssiscan" and e.get("n_lines"):
            rec, lines = s.capture(e["id"])
            pts = []
            for l in lines:
                p = l.split()
                if len(p) >= 5 and p[0] == "@rssi":
                    kv = dict(x.split("=", 1) for x in p[3:] if "=" in x)
                    try:
                        b = kv.get("busy", "0/1").split("/")
                        pts.append([int(p[1]), int(kv.get("max", -120)), round(1000 * int(b[0]) / max(1, int(b[1])))])
                    except ValueError:
                        pass
            surveys.append({"capture": e["id"], "phase": e.get("phase"), "threshold": rec["request"].get("min_dbm"),
                            "chip": rec.get("chip"), "points": pts})
    out["surveys"] = surveys
    return out


def _slim(h):
    """the hypothesis file for the page: leading and a few more candidates in full, the contradicted ones by name and reason"""
    if not h:
        return None
    return {"leading": h["leading"], "confidence_statement": h["confidence_statement"], "abstain": h["abstain"], "database": h["database"],
            "named": h.get("named", bool(h["leading"])), "abstain_reason": h.get("abstain_reason"), "naming_rule": h.get("naming_rule"),
            "unknown_alternative": h.get("unknown_alternative"),
            "observations": h["observations"], "consistent": h["consistent"][:8], "consistent_total": len(h["consistent"]),
            "contradicted": [{"protocol": c["protocol"], "contradictions": c["contradictions"][:2]} for c in h["contradicted"][:12]],
            "contradicted_total": len(h["contradicted"]), "next_experiment": h.get("next_experiment")}


def api(method, path, q, body):
    st = APP["store"]
    p = [x for x in path.split("/") if x][1:]            # after /api
    if p and p[0] in ("workbench", "campaign", "stage") and not APP.get("contributor"):
        import workbench_gui as WB                        # Concept D Experiment Workbench (Milestone E interface; preset campaigns)
        if p[0] == "stage":                               # capability and stage results: host side, whichever backend answers /workbench
            return WB.stage_api(st.root, method, p[1:], body)
        if p[0] == "workbench":
            return WB.workbench_api(st.root, method, p[1:], body)
        if len(p) < 2:
            raise ApiError("collection required")
        return WB.campaign_api(st, method, p[1], p[2:], body)
    if p and p[0] == "control-simulator" and not APP.get("contributor"):
        import control_sim_job as CS
        if p == ["control-simulator", "start"] and method == "POST":
            if body.get("confirm") != "I authorize a simulated aircraft-off A0 experiment":
                raise ApiError("explicit simulation authorization required")
            baseline, capture = body.get("baseline_seconds"), body.get("capture_seconds")
            if type(baseline) is not int or type(capture) is not int or not (1 <= baseline <= 60 and 1 <= capture <= 60):
                raise ApiError("each simulated phase must be 1..60 seconds")
            conf = body.get("confirmations")
            if not isinstance(conf, dict) or not all(conf.get(k) is True for k in "PMRF"):
                raise ApiError("all four physical confirmations (P, M, R, F) are required before ARM")
            preset = body.get("preset", 1)
            if type(preset) is not int or not 0 <= preset <= 9:
                raise ApiError("preset must be 0..9")
            if APP.get("sim_job") and APP["sim_job"].is_alive():
                raise ApiError("another simulation is running", 409)
            coll = st.open(body.get("collection", ""))
            job = CS.SimJob(coll, baseline, capture, conf, preset)
            APP["sim_job"] = job
            job.start()
            return dict(job.view(), collection=coll.id, session=job.session.id)
        if p == ["control-simulator", "status"] and method == "GET":
            job = APP.get("sim_job")
            return job.view() if job else {"status": "idle", "provenance": "SIMULATED"}
        if p == ["control-simulator", "stop"] and method == "POST":
            job = APP.get("sim_job")
            if not job or not job.is_alive(): raise ApiError("no simulated experiment is running", 409)
            job.cancelled.set()
            return {"stopping": True, "provenance": "SIMULATED"}
        raise ApiError("unknown control simulator route", 404)
    if p and p[0] == "experiments" and not APP.get("contributor"):
        from experiment_plan import validate, next_run
        definition_path = os.path.join(ROOT, "..", "p51-v13", "contributor-r2-run", "p51_transition_capture.experiment.json")
        with open(definition_path, encoding="utf-8") as f:
            definition = validate(json.load(f), L.check_command)
        if len(p) == 3 and p[1] == definition["id"] and p[2] == "live" and method == "POST":
            from experiment_live import LiveExperiment
            import p51_workflow as P51
            port = str(body.get("port", ""))
            if not re.fullmatch(r"(?:COM\d{1,3}|/dev/[A-Za-z0-9._/-]+)", port):
                raise ApiError("select a named receive-only instrument port")
            secondary_port = str(body.get("secondary_port") or "") or None
            if secondary_port and (secondary_port == port or not re.fullmatch(r"(?:COM\d{1,3}|/dev/[A-Za-z0-9._/-]+)", secondary_port)):
                raise ApiError("second instrument needs a distinct named port")
            expected = "I approve receive-only capture on %s" % port
            if secondary_port:
                expected += " and %s" % secondary_port
            if body.get("confirm") != expected or not body.get("props_off"):
                raise ApiError("confirm every named port and propellers removed or motors disconnected")
            active = APP.get("guided")
            if (active and active.link) or running() or (P51.ACTIVE and P51.ACTIVE["process"].poll() is None) or (
                    P51.CONTROL_ACTIVE and P51.CONTROL_ACTIVE["process"].poll() is None):
                raise ApiError("another workflow owns a serial port", 409)
            _not_the_workbench_port(port); _not_the_workbench_port(secondary_port)
            coll = st.open(body.get("collection", ""))
            session = coll.new_session("guided-experiment", {"kind": "hdng-rx", "port": port},
                                       {"experiment": definition["id"], "port": port, "secondary_port": secondary_port, "props_off": True})
            ex = LiveExperiment(session, definition, port, secondary_port=secondary_port)
            APP["guided"] = ex
            try:
                return dict(ex.connect(), collection=coll.id, session=session.id)
            except Exception:
                APP["guided"] = None
                raise
        if len(p) == 5 and p[1] == definition["id"] and p[2] == "live":
            coll, session_id = st.open(p[3]), p[4]
            session = coll.session(session_id)
            if session.meta().get("settings", {}).get("experiment") != definition["id"]:
                raise ApiError("session is for another experiment")
            ex = APP.get("guided")
            if method == "GET":
                if ex and ex.session.dir == session.dir:
                    return ex.view()
                state_path = os.path.join(session.dir, "experiment_state.json")
                with open(state_path, encoding="utf-8") as f:
                    state = json.load(f)
                return dict(state, connected=False, recoverable=state.get("phase") != "stopped")
            if method == "POST":
                from experiment_live import LiveExperiment
                action = body.get("action")
                if action == "resume_connection" and not ex:
                    if running():
                        raise ApiError("another workflow owns the port", 409)
                    settings = session.meta()["settings"]
                    _not_the_workbench_port(settings.get("port")); _not_the_workbench_port(settings.get("secondary_port"))
                    ex = LiveExperiment(session, definition, settings["port"],
                                        secondary_port=settings.get("secondary_port"))
                    APP["guided"] = ex
                    return ex.connect()
                if not ex or ex.session.dir != session.dir:
                    raise ApiError("this experiment is not connected; resume its connection first", 409)
                if action == "choose": return ex.choose(body.get("step"), optional=body.get("optional") is True)
                if action == "record": return ex.record()
                if action == "now": return ex.now_prompt()
                if action == "finish": return ex.finish()
                if action == "pause": return ex.pause()
                if action == "stop":
                    result = ex.close()
                    APP["guided"] = None
                    return result
                raise ApiError("unknown experiment action")
        if p == ["experiments"] and method == "GET":
            return {"experiments": [{"id": definition["id"], "subject": definition["subject"],
                                      "status": definition["status"], "receive_only": True}]}
        if p == ["experiments", definition["id"]] and method == "GET":
            return definition
        if p == ["experiments", definition["id"], "next"] and method == "POST":
            step, runs = body.get("step"), body.get("runs", [])
            if step not in {x["id"] for x in definition["steps"]} or not isinstance(runs, list) or len(runs) > 100:
                raise ApiError("invalid experiment step or run history")
            return next_run(definition, step, runs)
        raise ApiError("unknown experiment route", 404)
    if p and p[0] == "p51" and not APP.get("contributor"):
        import p51_workflow as P51
        if p == ["p51", "catalog"] and method == "GET":
            return {"steps": P51.STEPS, "fixtures": P51.fixtures(), "mode": "offline-replay"}
        if len(p) == 3 and p[1] == "workflow" and method == "GET":
            return P51.workflow_state(st.open(p[2]))
        if len(p) == 3 and p[1] == "workflow" and method == "POST":
            return P51.workflow_action(st.open(p[2]), body.get("step"), body.get("action"), body.get("note", ""))
        if p == ["p51", "import"] and method == "POST":
            if running():
                raise ApiError("stop the current session before importing", 409)
            return P51.import_fixture(st.open(body.get("collection", "")), body.get("fixture", ""))
        if p == ["p51", "record"] and method == "POST":
            if running() or (APP.get("guided") and APP["guided"].link):
                raise ApiError("another capture is running", 409)
            return P51.start_recording(st.open(body.get("collection", "")), str(body.get("port", "")),
                                       body.get("rx"), body.get("seconds"), body.get("option"), body.get("confirm"))
        if p == ["p51", "record"] and method == "GET":
            return P51.status()
        if p == ["p51", "stop"] and method == "POST":
            return P51.stop_recording()
        if p == ["p51", "control"] and method == "POST":
            if running() or (APP.get("guided") and APP["guided"].link):
                raise ApiError("another capture is running", 409)
            return P51.start_control(st.open(body.get("collection", "")), str(body.get("port", "")),
                                     body.get("baseline_seconds"), body.get("capture_seconds"), body.get("confirm"))
        if p == ["p51", "control"] and method == "GET":
            return P51.control_status()
        if p == ["p51", "control-stop"] and method == "POST":
            return P51.stop_control()
        if len(p) == 4 and p[1] == "session" and method == "GET":
            try:
                after = int((q.get("after") or ["0"])[0]); limit = int((q.get("limit") or ["300"])[0])
            except ValueError:
                raise ApiError("invalid event page")
            event = (q.get("event") or [None])[0]
            if event and not re.fullmatch(r"[A-Z0-9_]{1,40}", event):
                raise ApiError("invalid event filter")
            return P51.view_session(st.open(p[2]).session(p[3]), limit=limit, after=after, event=event)
        raise ApiError("unknown P51 route", 404)
    if p[:1] == ["hopdiag-log"] and not APP.get("contributor"):
        import hopdiag_log_analyze as HA  # noqa: PLC0415
        if p == ["hopdiag-log", "compatibility"] and method == "GET":
            return HA.compatibility()
        if p == ["hopdiag-log", "analyze"] and method == "POST":
            import base64  # noqa: PLC0415
            encoded = body.get("content_b64")
            if not isinstance(encoded, str) or not encoded:
                raise ApiError("submit content_b64 of the original file bytes and a filename")
            try:
                content = base64.b64decode(encoded, validate=True)
            except Exception as exc:  # noqa: BLE001
                raise ApiError("content_b64 is not valid base64") from exc
            filename = str(body.get("filename") or "")
            if "/" in filename or "\\" in filename or not re.fullmatch(r"[^/\\:*?\"<>|]{1,180}", filename):
                raise ApiError("filename must be a single file name, not a path")
            preserve = os.path.join(st.root, "hopdiag-log-originals")
            try:
                result = HA.analyze_capture(content, body.get("confirm", ""), filename, preserve)
            except HA.AnalyzeError as exc:
                raise ApiError(str(exc), exc.status)
            result["_status"] = 200 if result["ok"] else 422
            return result
        raise ApiError("unknown hopdiag log route", 404)
    if APP.get("contributor"):
        # the contributor recorder: receive-only routes only (no TX service, no MPM-v2 bench, no imports)
        if p and p[0] == "contrib":
            return contrib_api(method, p[1:], body)
        if not (p in (["state"], ["terminal"], ["ports"]) or p == ["probe"] and method == "POST"):
            raise ApiError("not available in the contributor recorder", 403)
    if p == ["state"]:
        r = running()
        return {"version": VERSION, "receive_only": True, "hardware_validated": CAPS["hardware_validated"], "root": st.root,
                "running": r.state() if r else None, "last": APP["runner"].state() if APP["runner"] and not r else None,
                "sim_worlds": RN.SIM_WORLDS, "corpora": sorted(APP["corpora"]), "capabilities": CAPS, "checks": CHECKS,
                "instruments": instruments(),
                "allowlist": sorted(L.ALLOWED)}
    if p == ["terminal"] and method == "GET":
        # the live terminal: the current (or last) session's instrument transcript, read-only, from line `after`
        r = APP["runner"]
        if r is None:
            return {"lines": [], "next": 0, "session": None}
        try:
            after = max(0, int((q.get("after") or ["0"])[0]))
        except (TypeError, ValueError, AttributeError):
            after = 0
        path = r.session.transcript_path()
        lines = []
        if os.path.exists(path):
            with open(path, encoding="utf-8", errors="replace") as f:
                lines = f.read().splitlines()
        return {"session": r.session.id, "lines": lines[after:after + 400], "next": min(len(lines), after + 400), "total": len(lines)}
    if p == ["hwdiag"] and method == "POST":
        import hwdiag as HW  # noqa: PLC0415
        return HW.run(st.root)                                # opens nothing; saves the report in the Collections folder
    if p == ["identify"] and method == "POST":
        # firmware identification of ONE named port, only with the operator's explicit confirmation for that port
        import identify as ID  # noqa: PLC0415
        if running():
            raise ApiError("a session is running")
        port, step = str(body.get("port", "")), body.get("step")
        _not_the_workbench_port(port)
        if not re.fullmatch(r"[A-Za-z0-9/._-]+", port) or step not in ("listen", "probe"):
            raise ApiError("give a port and the step (listen or probe)")
        if body.get("confirm") != "I approve opening %s" % port:
            raise ApiError("not confirmed: type the confirmation exactly as shown")
        if step == "probe" and (APP.get("identified", {}).get(port, {}).get("state") != ID.UNIDENTIFIED or
                                not APP.get("identified", {}).get(port, {}).get("listened")):
            raise ApiError("probe only after listening on %s found nothing identifying" % port)
        lines, ident = ID.listen(port, float(body.get("seconds", 35))) if step == "listen" else ID.probe(port)
        ident.update(port=port, step=step, lines_seen=len(lines), listened=True)
        APP.setdefault("identified", {})[port] = ident
        d = os.path.join(st.root, "hardware-checks")
        os.makedirs(d, exist_ok=True)
        with _unique_create(os.path.join(d, "identify-%s-%s-%s.json" % (re.sub(r"\W", "_", port), step, time.strftime("%Y%m%d-%H%M%S")))) as f:
            json.dump({"format": "hdng-identify/1", "port": port, "step": step, "sent": [] if step == "listen" else ["info"],
                       "lines": lines[:200], "identification": ident}, f, indent=1)
        return ident
    if p == ["ports"]:
        import ports as PO  # noqa: PLC0415
        inv = PO.inventory()
        return {"ports": [dict(x, likely=x["candidate"] == "irx4-or-multi-module") for x in inv], "pyserial": _has_serial(),
                "opened": 0, "note": "listed from the operating system's device list; no port was opened"}
    if p == ["probe"] and method == "POST":
        if running() or (APP.get("guided") and APP["guided"].link):
            raise ApiError("a session is running: stop it before testing a port")
        port = str(body.get("port") or "")
        if not re.fullmatch(r"[A-Za-z0-9/._-]+", port):
            raise ApiError("choose the module's serial port")
        _not_the_workbench_port(port)
        if body.get("confirm") != "I approve opening %s" % port:   # opening a port is an approved step, as on the hardware page
            raise ApiError("not confirmed: type the confirmation exactly as shown")
        try:
            lk = L.Link(L.SerialTransport(port))
            try:
                ident = lk.verify()
            finally:
                lk.close()
            return {"ok": True, "identity": ident}
        except L.NotReceiveOnly as e:
            return {"ok": False, "reason": "not_receive_only", "message": str(e)}
        except L.NoResponse:
            return {"ok": False, "reason": "no_response", "message": "Nothing answered on this port. Is it the module, and is the receive-only firmware on it?"}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "reason": "error", "message": "%s: %s" % (type(e).__name__, e)}
    if p == ["import"] and method == "POST":
        path = os.path.expanduser(os.path.expandvars(str(body.get("path", "")).strip().strip('"')))
        if not os.path.isfile(path):
            raise ApiError("no such file: type the full path of a collection export zip on this computer")
        return st.import_zip(path).meta()
    if p == ["collections"]:
        if method == "POST":
            c = st.create(body.get("name", ""), body.get("description", ""), body.get("controls") or [])
            return c.meta()
        return {"collections": st.list()}
    if len(p) >= 2 and p[0] == "collections":
        c = st.open(p[1])
        if len(p) == 2:
            m = c.meta()
            m["sessions"] = [dict(s.meta(), captures=len(s.index()), analyses=len(s.analyses())) for s in c.sessions()]
            m["exports"] = sorted(os.listdir(os.path.join(c.dir, "exports")))
            m["path"] = c.dir
            return m
        if method == "POST" and p[2] == "rename":
            return c.rename(body.get("name", ""))
        if method == "POST" and p[2] == "setup":
            return c.describe(body.get("description"), body.get("controls"))
        if method == "POST" and p[2] == "transmitter":        # BR-1
            try:
                return c.set_transmitter(body)
            except ValueError as exc:
                raise ApiError(str(exc)) from exc
        if method == "POST" and p[2] == "archive":
            return c.archive(bool(body.get("archived", True)))
        if method == "POST" and p[2] == "verify":
            return c.verify()
        if method == "POST" and p[2] == "export":
            return {"file": os.path.basename(c.export()), "folder": os.path.join(c.dir, "exports")}
        if method == "POST" and p[2] == "import-dump":
            if running():
                raise ApiError("a session is running")
            import flow  # noqa: PLC0415
            path = os.path.expanduser(os.path.expandvars(str(body.get("path", "")).strip().strip('"')))
            if not os.path.isfile(path):
                raise ApiError("no such file: type the full path of a capture dump on this computer")
            if os.path.getsize(path) > 64 << 20:
                raise ApiError("file larger than 64 MB")
            import readiness as RD  # noqa: PLC0415
            ids = {x["id"] for x in RD.steps_spec()["steps"]}
            step = body.get("step") or None
            if step is not None and step not in ids:
                raise ApiError("unknown step")
            ctl = str(body.get("control") or "")[:40] or None
            if step == "control" and not ctl:
                raise ApiError("say which control moved in this file")
            s = flow.import_dump(c, path, user_labels=str(body.get("labels", ""))[:200], source_note=str(body.get("source", ""))[:300],
                                 step=step, control=ctl if step == "control" else None,
                                 provenance=body.get("provenance") if body.get("provenance") in ("RECORDED", "SIMULATED") else None)
            return {"collection": c.id, "session": s.id}
        if p[2] == "contribution" and method == "POST":
            import readiness as RD  # noqa: PLC0415
            return RD.contribution(c)
        if p[2] == "readiness" and method == "GET":
            import readiness as RD  # noqa: PLC0415
            return dict(RD.assess(c), spec=RD.steps_spec())
        if p[2] == "sessions" and len(p) == 3 and method == "POST":
            return start_session(c, body)
        if p[2] == "sessions" and len(p) >= 4:
            s = c.session(p[3])
            if len(p) == 4:
                return session_view(s)
            if p[4] == "captures" and len(p) == 6:
                rec, lines = s.capture(p[5])
                e = next(x for x in s.index() if x["id"] == p[5])
                return {"record": rec, "index": e, "lines": lines[:400], "total_lines": len(lines),
                        "class": AN.capture_class(rec, lines)}
            if p[4] == "compare":
                return s.compare(q["a"][0], q["b"][0])
            if method == "POST" and p[4] == "annotations":
                return s.annotate(body.get("text", ""), body.get("capture"), body.get("finding"))
            if method == "POST" and p[4] == "reanalyse":
                if running():
                    raise ApiError("a session is running")
                ctl = [tuple(x) for x in c.meta().get("controls") or []]
                r = RN.reanalyse(s, controls=ctl, seconds=float(s.meta().get("settings", {}).get("seconds", 4.0)))
                return {"status": r.status, "error": r.error}
            if method == "POST" and p[4] == "resume":
                return start_session(c, dict(s.meta().get("settings", {}), **body, resume=s.id))
            if len(p) >= 6 and p[4] == "tx":
                return tx_route(c, s, p[5], method, body)
            if method == "POST" and p[4] == "followup":
                import followup as FU  # noqa: PLC0415
                reqs = FU.read_requests(body.get("requests"))
                if not reqs:
                    raise ApiError("no acquisition requests found in that file (expected hdng-acquisition-request/3 objects)")
                if body.get("preview"):
                    res = s.load("result.json")
                    return FU.preview(res, reqs, s.meta()["mode"])
                pm = s.meta()
                base = {"mode": pm["mode"], **{k: v for k, v in (pm.get("instrument") or {}).items() if k in ("world", "corpus", "port")},
                        **pm.get("settings", {})}
                return start_session(c, dict(base, **{k: v for k, v in body.items() if k not in ("requests", "mode")},
                                             followup_of=s.id, followup_requests=reqs))
    if p and p[0] == "session" and method == "POST":
        r = running()
        if not r:
            raise ApiError("no session is running", 409)
        act = p[1] if len(p) > 1 else ""
        if act == "answer":
            r.answer(body.get("answer") if body.get("answer") in ("done", "skip", "retry") else "done")
        elif act == "pause":
            r.pause()
        elif act == "resume":
            r.unpause()
        elif act == "stop":
            r.stop()
        else:
            raise ApiError("unknown action", 404)
        return {"ok": True}
    raise ApiError("not found", 404)


# ---------------------------------------------------------------------------- offline TX service (Codex, hdng-tx-service/1)
# The collection UI only calls the service; it does not assess, review or simulate itself. Reports are kept beside the
# session (tx/), never inside its captures or analyses. The recording simulator is a locally built binary configured on
# the command line (--unit-host); a path is never taken from the browser.
def _tx():
    p = os.path.join(ROOT, "host", "tx")
    if p not in sys.path:
        sys.path.insert(0, p)
    import api as TXAPI  # noqa: PLC0415
    import bridge as TXB  # noqa: PLC0415
    import protocol_spec as TXS  # noqa: PLC0415
    return TXAPI, TXB, TXS


def _txdir(s):
    d = os.path.join(s.dir, "tx")
    os.makedirs(d, exist_ok=True)
    return d


def _unique_create(path):
    """open a new file for writing, never replacing one: name.json, name-2.json, name-3.json, ..."""
    base, ext = os.path.splitext(path)
    n = 1
    while True:
        try:
            return open(path, "x", encoding="utf-8")
        except FileExistsError:
            n += 1
            path = "%s-%d%s" % (base, n, ext)


def _txsave(s, name, obj):
    with _unique_create(os.path.join(_txdir(s), name)) as f:   # never overwritten: a new report gets a new name
        json.dump(obj, f, indent=1, default=str)
        return os.path.basename(f.name)


def _txload(s, prefix):
    d = os.path.join(s.dir, "tx")
    if not os.path.isdir(d):
        return None, None
    names = sorted((os.path.getmtime(os.path.join(d, n)), n) for n in os.listdir(d) if n.startswith(prefix))
    if not names:
        return None, None
    with open(os.path.join(d, names[-1][1]), encoding="utf-8") as f:      # DEF-24: closed
        return json.load(f), names[-1][1]


def tx_route(c, s, act, method, body):
    API, B, SPEC = _tx()
    analysis = os.path.basename(s.latest_analysis() or "")
    if act == "state":
        rep, name = _txload(s, "assessment-")
        rev, rname = _txload(s, "review-")
        return {"service": API.FORMAT, "profiles": list(SPEC.PROFILES), "template": B.TEMPLATE, "scope": B.SCOPE,
                "analysis": analysis, "assessment": rep, "assessment_file": name, "review": rev,
                "simulator_available": bool(APP.get("unit_host") and os.path.isfile(APP["unit_host"])),
                "hardware_tx_enabled": False}
    if method != "POST":
        raise ApiError("not found", 404)
    if not analysis:
        raise ApiError("the session has no frozen analysis")
    try:
        if act == "assess":
            prof = body.get("profile")
            if prof not in SPEC.PROFILES:
                raise ApiError("choose a profile")
            previous = None
            parent_id = (s.meta().get("settings") or {}).get("followup_of")
            if parent_id:
                prev, _ = _txload(c.session(parent_id), "assessment-")
                if prev and prev.get("selected_profile") == prof:
                    previous = prev
            rep = API.assess(s, analysis, prof, previous=previous)
            name = _txsave(s, "assessment-%s-%s-%s.json" % (analysis, prof, time.strftime("%Y%m%d%H%M%S")), rep)
            return {"assessment": rep, "file": name, "reassessed_from": parent_id if previous else None}
        if act == "prepare_review":
            return API.prepare_review(s, analysis)
        if act == "approve":
            pr = API.prepare_review(s, analysis)
            if body.get("expected_hash") != pr["handoff_sha256"]:
                raise ApiError("the handoff changed since it was shown; review it again")
            if not str(body.get("reviewer") or "").strip():
                raise ApiError("type the reviewer's name")
            rev = API.approve_review(s, analysis, pr["handoff"], pr["handoff_sha256"], body["reviewer"].strip(),
                                     body.get("profile"), body.get("scope"))
            name = _txsave(s, "review-%s-%s.json" % (analysis, time.strftime("%Y%m%d%H%M%S")),
                           {"review": rev, "handoff": pr["handoff"], "handoff_sha256": pr["handoff_sha256"]})
            return {"review": rev, "file": name}
        if act == "simulate":
            uh = APP.get("unit_host")
            if not uh or not os.path.isfile(uh):
                raise ApiError("the offline simulator is not available: build unit_host with tools/build_tx_offline.py and "
                               "start the application with --unit-host <path>")
            rv, _ = _txload(s, "review-")
            if not rv:
                raise ApiError("approve a review first")
            return API.simulate_reviewed(s, analysis, rv["handoff"], rv["review"], uh, int(body.get("slots", 8)))
    except B.Rejected as e:
        raise ApiError("rejected by the TX service: %s" % e)
    raise ApiError("unknown action", 404)


# ---------------------------------------------------------------------------- contributor recorder (--contributor)
# One built-in profile, one collection per recording set, one guided session driven by the discovery engine; the page
# only shows the engine's prompts, answers them and shows each capture's quality. Receive-only.
CONTRIB_PROFILE = "sayzon_aircraft"


def _profile():
    return RN.load_profile(CONTRIB_PROFILE)


def contrib_api(method, p, body):
    import contrib as CV  # noqa: PLC0415
    st = APP["store"]
    if p == ["profile"]:
        pr = _profile()
        return {"profile": pr, "version": VERSION, "simulator": bool(APP.get("contrib_sim"))}
    if p == ["start"] and method == "POST":
        sim = bool(body.get("simulate")) and bool(APP.get("contrib_sim"))
        if not body.get("props_off"):
            raise ApiError("confirm that the propellers are off (or the motors unplugged)")
        if not sim and not body.get("radio_rf_off"):
            raise ApiError("confirm that the radio's own transmitter is off (internal RF off) for the recording model")
        pr = _profile()
        aircraft = str(body.get("aircraft") or pr["aircraft_default"]).strip()[:80]
        c = st.create("Contribution %s %s" % (aircraft, time.strftime("%Y-%m-%d %H%M")),
                      "SAYZON contributor recorder, profile %s; transmitter: %s" % (CONTRIB_PROFILE, str(body.get("transmitter") or "")[:120]),
                      [list(x) for x in RN.profile_controls(pr)])
        req = {"mode": "sim" if sim else "irx4", "seconds": 2.0 if sim else 4.0, "profile": CONTRIB_PROFILE, "budget": 900}
        if sim:
            req["world"] = "xn297_aircraft"
            req["auto_operator"] = bool(body.get("auto_operator"))
        else:
            req["port"] = body.get("port")
            req["checks"] = {k: True for k in CHECKS}       # firmware: checked by the session itself (receive-only)
        out = start_session(c, req)
        APP["contrib_meta"] = {"aircraft": aircraft, "transmitter": str(body.get("transmitter") or "")[:200],
                               "notes": str(body.get("notes") or "")[:2000], "started": time.strftime("%Y-%m-%dT%H:%M:%S")}
        return out
    r = APP["runner"]
    if p == ["state"]:
        if r is None or not (r.session.meta().get("settings") or {}).get("profile"):
            return {"status": "idle"}
        return CV.view(r, r.profile)
    if p == ["answer"] and method == "POST":
        if not running():
            raise ApiError("no recording is running", 409)
        r.answer(body.get("answer") if body.get("answer") in ("done", "skip") else "done")
        return {"ok": True}
    if p == ["stop"] and method == "POST":
        if running():
            r.stop()
        return {"ok": True}
    if p == ["export"] and method == "POST":
        if r is None:
            raise ApiError("nothing recorded yet")
        if running():
            raise ApiError("the recording is still running: finish or stop it first", 409)
        s = r.session
        meta = dict(APP.get("contrib_meta") or {}, step_notes={str(k): str(v)[:1000] for k, v in (body.get("step_notes") or {}).items()},
                    profile=CONTRIB_PROFILE, app_version=VERSION, saved=time.strftime("%Y-%m-%dT%H:%M:%S"),
                    **{k: v for k, v in CV.view(r, r.profile).items() if k in ("complete", "incomplete_required")},
                    attempts=CV.view(r, r.profile)["steps"], session_status=r.status)
        with _unique_create(os.path.join(s.dir, "contributor.json")) as f:
            json.dump(meta, f, indent=1, default=str)
        raw_store = os.path.join(s.dir, "raw_store.jsonl")
        if os.path.isfile(raw_store):
            sys.path.insert(0, os.path.join(ROOT, "host", "capture_ng"))
            import transition as BT  # noqa: PLC0415
            findings = {f["id"]: f for f in (r.engine.findings if r.engine else [])}
            address = ((findings.get("bind_transition") or {}).get("value") or {}).get("link_address")
            family = ((findings.get("family_model") or {}).get("value") or {}).get("confirmed") or {}
            try:
                transition_report = BT.report_store(raw_store, address, family.get("channels"))
            except Exception as exc:  # preserve the raw evidence and make a failed analysis explicit
                transition_report = {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}
            with open(os.path.join(s.dir, "bind_transition.json"), "w", encoding="utf-8") as f:
                json.dump(transition_report, f, indent=1)
        z = s.coll.export()
        return {"_zip": z}
    raise ApiError("not found", 404)


def _has_serial():
    try:
        import serial  # noqa: F401, PLC0415
        return True
    except ImportError:
        return False


def instruments():
    """the selectable capture instruments and what each can do, shown before a session starts"""
    mc = json.load(open(os.path.join(ROOT, "host", "instruments", "caps", "mpmv2-bench-zbdongle-p.json"), encoding="utf-8"))
    d = os.environ.get("MPMV2_DIR") or os.path.join(ROOT, "host", "third_party", "mpmv2_cb6da60")
    return {"irx4": {"name": "IRX4 Plus", "role": "the product's instrument", "hardware_validated": CAPS.get("hardware_validated", False)},
            "mpmv2": {"name": "MPM-v2 bench", "role": "optional instrument", "device": mc["device"], "commit": mc["upstream"]["commit"],
                      "summary": "raw capture after a 1 to 4 byte sync (up to 1400 air bytes), XN297 receive at 1M and 250k, energy "
                                 "survey (rssiscan) and energy trace (rssitrace); one CC2652P radio, one channel at a time",
                      "not_available": "the IRX4's second-chip check (A7105), the CYRF6936 survey, and the IRX4 firmware's chip routing; "
                                       "its transmit functions are refused by the adapter",
                      "checkout": bool(d and os.path.isfile(os.path.join(d, "tools", "bench", "mpm_bench.py"))),
                      "hardware_validated_in_this_application": False},
            # operation-level capabilities from the single source (host/instruments/caps3.py), the same the planner uses
            "capabilities": {m: _caps3().descriptor(m) for m in ("irx4", "mpmv2", "sim")}}


def _caps3():
    p = os.path.join(ROOT, "host", "instruments")
    if p not in sys.path:
        sys.path.insert(0, p)
    import caps3  # noqa: PLC0415
    return caps3


def start_session(c, body):
    with LOCK:
        if running() or (APP.get("guided") and APP["guided"].link):
            raise ApiError("another session is running: one instrument, one session at a time", 409)
        import p51_workflow as P51
        if (P51.ACTIVE and P51.ACTIVE["process"].poll() is None) or (P51.CONTROL_ACTIVE and P51.CONTROL_ACTIVE["process"].poll() is None):
            raise ApiError("P51 recorder already owns an instrument", 409)
        mode = body.get("mode")
        if mode not in ("sim", "irx4", "replay", "mpmv2"):
            raise ApiError("mode must be sim, irx4, mpmv2 or replay")
        ctl = [tuple(x) for x in (c.meta().get("controls") or [])]
        seconds = min(20.0, max(1.0, float(body.get("seconds", 4.0))))
        kw = {"controls": ctl, "seconds": seconds, "budget": int(body.get("budget", 120)), "auto_operator": bool(body.get("auto_operator"))}
        if body.get("profile"):
            kw["profile"] = RN.load_profile(body["profile"])
        # autonomous follow-up loop: on unless switched off (advanced), never in an explicit follow-up session
        autonomous = mode in ("sim", "irx4", "mpmv2") and body.get("autonomous", True) is not False and not body.get("followup_of")
        loop_budget = max(0, min(64, int(body.get("loop_budget", 16))))
        kw["autonomous"], kw["loop_budget"] = autonomous, loop_budget
        inst = {"kind": mode}
        if mode == "sim":
            if body.get("world") not in RN.SIM_WORLDS:
                raise ApiError("choose a simulated transmitter")
            kw["world"] = inst["world"] = body["world"]
        elif mode == "replay":
            if body.get("corpus") not in APP["corpora"]:
                raise ApiError("choose a recorded corpus")
            kw["corpus"] = APP["corpora"][body["corpus"]]
            inst["corpus"] = body["corpus"]
        elif mode == "mpmv2":
            if not (body.get("checks") or {}).get("bench_rx"):
                raise ApiError("confirm the bench checklist item first")
            if not body.get("port") or not re.fullmatch(r"[A-Za-z0-9/._-]+", body["port"]):
                raise ApiError("type the bench's serial port (for example COM5)")
            _not_the_workbench_port(body["port"])
            kw["port"] = inst["port"] = body["port"]
            d = str(body.get("mpmv2_dir") or "").strip().strip('"')
            if d and not os.path.isfile(os.path.join(d, "tools", "bench", "mpm_bench.py")):
                raise ApiError("no mpm-v2 checkout in that folder (tools\\bench\\mpm_bench.py missing); leave the field empty to use the copy included")
            kw["mpmv2_dir"] = d or None
            inst["mpmv2_commit"] = RN.MPMV2_COMMIT
        else:
            missing = [k for k in CHECKS if not (body.get("checks") or {}).get(k)]
            if missing:
                raise ApiError("confirm every item of the receive-only checklist first (%s)" % ", ".join(missing))
            if not body.get("port") or not re.fullmatch(r"[A-Za-z0-9/._-]+", body["port"]):
                raise ApiError("choose the module's serial port")
            _not_the_workbench_port(body["port"])
            kw["port"] = inst["port"] = body["port"]
            kw["experimental"] = bool(body.get("experimental"))
            inst["checks_confirmed"] = CHECKS
        if body.get("followup_of"):
            parent = c.session(body["followup_of"])
            if parent.meta()["mode"] != mode:
                raise ApiError("a follow-up runs on the kind of instrument the session used (%s)" % parent.meta()["mode"])
            if not parent.latest_analysis():
                raise ApiError("the session has no finished analysis to continue from")
            kw["parent"], kw["followup"] = parent, body["followup_requests"]
        if body.get("resume"):
            s = c.session(body["resume"])
            if s.meta()["mode"] != mode:
                raise ApiError("a session is resumed on the kind of instrument it was started with (%s)" % s.meta()["mode"])
            kw["resume"] = True
        else:
            s = c.new_session(mode, inst, {"seconds": seconds, "mode": mode, **{k: inst[k] for k in ("world", "corpus", "port") if k in inst},
                                           **({"profile": body["profile"]} if body.get("profile") else {}),
                                           "autonomous": autonomous, "loop_budget": loop_budget,
                                           **({"followup_of": body["followup_of"]} if body.get("followup_of") else {})})
        r = RN.Runner(s, mode, **kw)
        APP["runner"] = r
        r.start()
        return {"collection": c.id, "session": s.id}


class Handler(BaseHTTPRequestHandler):
    server_version = "HOPDIAG-NG"

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:")
        self.end_headers()
        self.wfile.write(b)

    def _local(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def _handle(self, method):
        if not self._local():
            return self._send(403, "local use only", "text/plain")
        u = urlparse(self.path)
        try:
            if u.path == "/" and method == "GET":
                page = open(os.path.join(HERE, "recorder.html" if APP.get("contributor") else "ui.html"),
                            encoding="utf-8").read().replace("__TOKEN__", TOKEN).replace("__VERSION__", VERSION).replace("__HOSTED__", "0").replace("__AUTH__", "token")
                return self._send(200, page, "text/html; charset=utf-8")
            if u.path == "/p51" and method == "GET" and not APP.get("contributor"):
                page = open(os.path.join(HERE, "p51.html"), encoding="utf-8").read().replace("__TOKEN__", TOKEN)
                return self._send(200, page, "text/html; charset=utf-8")
            if u.path.startswith("/ux/") and method == "GET":
                # shared UI assets (design tokens, transmitter guidance); static files from app/ux only
                name = u.path[4:]
                kinds = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}
                f = os.path.join(HERE, "ux", name)
                if not re.fullmatch(r"[a-z0-9_-]+\.(js|css)", name) or not os.path.isfile(f):
                    return self._send(404, "not found", "text/plain")
                return self._send(200, open(f, "rb").read(), kinds[os.path.splitext(name)[1]])
            if u.path == "/guide" and method == "GET" and not APP.get("contributor"):
                # practice mode and component preview: no token, no API calls, no hardware
                return self._send(200, open(os.path.join(HERE, "ux", "guide.html"), "rb").read(), "text/html; charset=utf-8")
            if u.path == "/favicon.ico":
                return self._send(204, b"", "image/x-icon")
            if u.path == "/report" and method == "GET":
                q = parse_qs(u.query)
                s = APP["store"].open(q["c"][0]).session(q["s"][0])
                f = os.path.join(s.latest_analysis() or "", "report.html")
                if not os.path.isfile(f):
                    return self._send(404, "no report", "text/plain")
                return self._send(200, open(f, "rb").read(), "text/html; charset=utf-8")
            if not u.path.startswith("/api/"):
                return self._send(404, "not found", "text/plain")
            if self.headers.get("X-HDNG-Token") != TOKEN:
                return self._send(403, json.dumps({"error": "open the application page again (token)"}))
            body = {}
            if method == "POST":
                n = int(self.headers.get("Content-Length") or 0)
                limit = (20 << 20) if u.path == "/api/hopdiag-log/analyze" else (1 << 20)
                if n > limit:
                    raise ApiError("request too large", 413)
                raw = self.rfile.read(n)
                body = json.loads(raw.decode("utf-8")) if raw else {}
                if not isinstance(body, dict):
                    raise ApiError("bad request")
            out = api(method, u.path, parse_qs(u.query), body)
            if isinstance(out, dict) and "_zip" in out:          # the contribution file, as a download
                data = open(out["_zip"], "rb").read()
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Content-Disposition", 'attachment; filename="%s"' % os.path.basename(out["_zip"]))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                return self.wfile.write(data)
            status = 200
            if isinstance(out, dict) and "_status" in out:
                status = int(out.pop("_status"))
            return self._send(status, json.dumps(out, default=str))
        except ApiError as e:
            return self._send(e.code, json.dumps({"error": str(e)}))
        except zipfile.BadZipFile:
            return self._send(400, json.dumps({"error": "that file is not a zip archive"}))
        except (KeyError, StopIteration) as e:
            return self._send(404, json.dumps({"error": "not found: %s" % e}))
        except (ValueError, FileExistsError) as e:
            return self._send(400, json.dumps({"error": str(e)}))
        except Exception as e:  # noqa: BLE001
            return self._send(500, json.dumps({"error": "%s: %s" % (type(e).__name__, e)}))

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")


def recover_interrupted_sessions(store):
    """On application restart, preserve evidence and mark orphaned session metadata.

    No RF or serial command is sent. A guided run can be reconnected through its
    recorded session; an old subprocess must be checked by the operator first.
    """
    count = 0
    for collection in store.list():
        coll = store.open(collection["id"])
        for session in coll.sessions():
            meta = session.meta()
            if meta.get("status") == "running":
                session.set_status("interrupted", recovery="application restarted; raw evidence retained")
                count += 1
    return count


def self_test(root):
    """the complete workflow without hardware: collection, simulated session, analysis, verify, export"""
    APP["store"] = ST.Store(root)
    c = APP["store"].create("Self-test (simulated transmitter)", "created by --self-test", [["throttle", "oneway"], ["steering", "centred"]])
    out = start_session(c, {"mode": "sim", "world": "demo250k", "seconds": 2, "auto_operator": True})
    APP["runner"].join(900)
    s = c.session(out["session"])
    v = session_view(s)
    ver = c.verify()
    z = c.export()
    ok = APP["runner"].status == "finished" and ver["ok"] and any(f["id"] == "rate" for f in v["findings"])
    print("self-test: session %s, %d captures, %d findings, hashes %s, export %s" % (
        APP["runner"].status, len(v["captures"]), len(v["findings"]), "ok" if ver["ok"] else "BAD", os.path.basename(z)))
    print("SELF-TEST " + ("PASSED" if ok else "FAILED: %s" % APP["runner"].error))
    return 0 if ok else 1


def main():
    if os.environ.get("PYTHONHASHSEED") != "0":
        # the engine breaks ties between equally strong channels in set order; a fixed hash seed makes two runs on the
        # same captures choose the same channel
        import signal  # noqa: PLC0415
        import subprocess  # noqa: PLC0415
        child = subprocess.Popen([sys.executable] + sys.argv, env=dict(os.environ, PYTHONHASHSEED="0"))

        def _end(*_):                      # never leave the real application running behind a stopped launcher
            child.terminate()
        for sig in (signal.SIGTERM, getattr(signal, "SIGBREAK", signal.SIGTERM)):
            signal.signal(sig, _end)
        try:
            sys.exit(child.wait())
        except KeyboardInterrupt:
            try:
                child.wait(15)
            except subprocess.TimeoutExpired:
                child.terminate()
            sys.exit(0)
        finally:
            if child.poll() is None:
                child.terminate()
    ap = argparse.ArgumentParser(description="HOPDIAG-NG Collections (local, offline, receive-only)")
    ap.add_argument("--root", default=os.environ.get("HDNG_COLLECTIONS") or default_root())
    ap.add_argument("--http-port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--stage-policy", default=os.environ.get("HDNG_STAGE_POLICY"),
                    help="stage policy file (rc-lab-stage-policy/1), or 'example'; none: stage results are not checked")
    ap.add_argument("--authorization", default=os.environ.get("RC_LAB_AUTHORIZATION"),
                    help="Joseph's authorization record (rc-lab-authorization/1) for serial sessions; none: serial sessions are refused")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--unit-host", default=None, help="locally built offline TX recording simulator (unit_host); optional")
    ap.add_argument("--contributor", action="store_true", help="the guided contributor recorder (built-in profile, receive-only)")
    ap.add_argument("--contributor-simulator", action="store_true", help="contributor recorder: offer the simulated aircraft (tests)")
    a = ap.parse_args()
    # the contributor package has no full application page: it always runs the recorder
    APP["contributor"] = a.contributor or a.contributor_simulator or not os.path.isfile(os.path.join(HERE, "ui.html"))
    APP["contrib_sim"] = a.contributor_simulator
    APP["corpora"] = find_corpora()
    if a.self_test:
        import tempfile  # noqa: PLC0415
        sys.exit(self_test(tempfile.mkdtemp(prefix="hdng_selftest_")))
    APP["store"] = ST.Store(a.root)
    recover_interrupted_sessions(APP["store"])
    APP["unit_host"] = os.path.abspath(a.unit_host) if a.unit_host else None
    import stage_policy                                   # the stage policy is data, given here; none means "not checked"
    stage_policy.configure(a.stage_policy)
    if a.authorization:                                   # G-10 point 2: the record is given at start; the page shows which one
        os.environ["RC_LAB_AUTHORIZATION"] = os.path.abspath(a.authorization)
    import workbench_gui as _WBG  # noqa: PLC0415
    _WBG.PORT_HOLDERS.append(_app_ports_held)
    srv = ThreadingHTTPServer(("127.0.0.1", a.http_port), Handler)
    url = "http://127.0.0.1:%d/" % a.http_port
    print("HOPDIAG-NG Collections %s  (receive-only, offline)\n  page:        %s\n  collections: %s\n  Ctrl+C stops the application." % (
        VERSION, url, APP["store"].root), flush=True)
    if not a.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        r = running()
        if r:
            r.stop()
            r.join(20)
        if APP.get("guided") and APP["guided"].link:
            APP["guided"].close()
        import p51_workflow as P51
        if P51.ACTIVE and P51.ACTIVE["process"].poll() is None:
            P51.stop_recording()
        if P51.CONTROL_ACTIVE and P51.CONTROL_ACTIVE["process"].poll() is None:
            P51.stop_control()
        if APP.get("sim_job") and APP["sim_job"].is_alive():
            APP["sim_job"].cancelled.set()
        wbh = sys.modules.get("workbench_http")            # G-10: STOP first if the Workbench has control, then free its port,
        if wbh and wbh._WB.get("impl"):                     # here and not only at exit (an emulated stand-in may be gone by then)
            wbh._WB["impl"].shutdown()
        print("stopped")


if __name__ == "__main__":
    main()
