"""Read-only P51 R2 bridge. No serial port is opened by this module."""
from pathlib import Path
import hashlib
import os
import json
import shutil
import sys
import re
import subprocess
import threading
from datetime import datetime, timezone

BASE = Path(__file__).resolve().parents[2] / "p51-v13"
sys.path.insert(0, str(BASE / "contributor-r2-run"))
import p51_decide  # noqa: E402
import r2_evidence  # noqa: E402

EVIDENCE = BASE / "r2-research" / "evidence"
RECORDER = BASE / "consolidated-build-r2" / "bench_recorder.py"
ACTIVE = None
ACTIVE_LOCK = threading.RLock()
CONTROL_ACTIVE = None
CONTROL_IMAGE = BASE / "computer-control-bench" / "P51_COMPUTER_CONTROL_BENCH_UNVALIDATED_AETR.bin"
CONTROL_RUNNER = BASE / "computer_control_runner.py"
CONTROL_SHA256 = "769b51ad3050e33961a95fe9152ebd61fd82e4c7d939bc17922f4018f503a4db"
STEP_ACTIONS = {"start", "pause", "resume", "retry", "skip", "complete", "abort"}
STEPS = [
    {"id": "D1", "title": "RX08 stock reconnect", "rx": 8, "seconds": 60,
     "objective": "Check operational replies with the stock identity; this can be reconnection.",
     "instruction": "Aircraft motors disconnected. Select RX08, option 0 in EdgeTX. Start the read-only recorder before enabling External RF. Power the aircraft only when ready.",
     "question": "Are operational replies present without a bind attempt?"},
    {"id": "D2", "title": "RX01 novel identity on stock hop row", "rx": 1, "seconds": 90,
     "objective": "Separate acquisition and confirmation from operational acceptance.",
     "instruction": "Select RX01, option 0. Start recording, then perform the documented manual EdgeTX bind action. Keep motors disconnected.",
     "question": "Did fresh ACK, A1 and operational replies occur in one complete epoch?"},
    {"id": "D3", "title": "RX04 alternate confirmation handover", "rx": 4, "seconds": 90,
     "objective": "Compare confirmation handover while holding the novel identity and hop row.",
     "instruction": "Select RX04, option 0. Start recording before a manual bind action. Keep motors disconnected.",
     "question": "Does the alternate handover change operational replies?"},
    {"id": "D4", "title": "RX07/RX08 identity persistence", "rx": [7, 8], "seconds": 60,
     "objective": "Compare reconnect replies for novel and stock identities without initiating bind.",
     "instruction": "Record RX07 and RX08 in separate sessions. Do not initiate binding. Keep motors disconnected.",
     "question": "Which identity receives operational replies on reconnect?"},
    {"id": "A0", "title": "Aircraft-off A0 bind load", "rx": 0, "seconds": 60,
     "objective": "Measure A0 cadence and USB integrity without receiver participation.",
     "instruction": "Keep aircraft OFF. Select RX00, option 0. Record while manually enabling bind in EdgeTX.",
     "question": "Are A0 timeout alternation and timer anomalies visible?"},
]


def workflow_events(collection):
    path = Path(collection.dir) / "p51_workflow.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def workflow_state(collection):
    events = workflow_events(collection)
    state = {x["id"]: "not_started" for x in STEPS}
    for item in events:
        action = item["action"]
        state[item["step"]] = {"start": "in_progress", "pause": "paused", "resume": "in_progress",
                                "retry": "in_progress", "skip": "skipped", "complete": "completed",
                                "abort": "aborted"}[action]
    return {"steps": state, "events": events}


def workflow_action(collection, step, action, note=""):
    if step not in {x["id"] for x in STEPS} or action not in STEP_ACTIONS:
        raise ValueError("unknown step or action")
    old = workflow_state(collection)["steps"][step]
    allowed = {"not_started": {"start", "skip"}, "in_progress": {"pause", "retry", "complete", "abort"},
               "paused": {"resume", "retry", "skip", "abort"}, "skipped": {"retry"},
               "completed": {"retry"}, "aborted": {"retry"}}
    if action not in allowed[old]:
        raise ValueError(f"cannot {action} {step} while {old}")
    event = {"utc": datetime.now(timezone.utc).isoformat(), "step": step, "action": action,
             "previous": old, "note": str(note)[:500]}
    with (Path(collection.dir) / "p51_workflow.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(event, sort_keys=True) + "\n")
    return workflow_state(collection)


def fixtures():
    return [{"id": d.name, "bytes": (d / "usb.raw").stat().st_size}
            for d in sorted(EVIDENCE.iterdir()) if (d / "usb.raw").is_file()]


def analyse_dir(path):
    result = p51_decide.analyse(path)
    return result


def import_fixture(collection, fixture):
    names = {x["id"] for x in fixtures()}
    if fixture not in names:
        raise ValueError("unknown preserved fixture")
    src = EVIDENCE / fixture / "usb.raw"
    session = collection.new_session("replay", {"kind": "p51-r2", "source": fixture}, {"workflow": "p51-r2"})
    dst = Path(session.dir) / "usb.raw"
    with src.open("rb") as inp, dst.open("xb") as out:
        shutil.copyfileobj(inp, out)
    digest = hashlib.sha256(dst.read_bytes()).hexdigest()
    report = analyse_dir(session.dir)
    public = {k: v for k, v in report.items() if k != "_records"}
    (Path(session.dir) / "p51_analysis.json").write_text(json.dumps(public, indent=2), encoding="utf-8")
    session.set_status("finished", raw_sha256=digest, source_fixture=fixture)
    return {"collection": collection.id, "session": session.id, "sha256": digest, "analysis": public}


def view_session(session, limit=300, after=0, event=None):
    path = Path(session.dir)
    if not (path / "usb.raw").is_file() and (path / "recording" / "usb.raw").is_file():
        path = path / "recording"
    if not (path / "usb.raw").is_file():
        raise ValueError("not a P51 R2 session")
    report = analyse_dir(path)
    records, _, _ = r2_evidence.parse_raw((path / "usb.raw").read_bytes())
    filtered = [r for r in records if event is None or r.get("event") == event]
    after = max(0, min(after, len(filtered)))
    limit = max(1, min(limit, 1000))
    return {"meta": session.meta(), "analysis": report,
            "events": filtered[after:after + limit], "event_total": len(filtered), "unfiltered_total": len(records),
            "after": after, "next": min(len(filtered), after + limit), "filter": event,
            "raw_sha256": hashlib.sha256((path / "usb.raw").read_bytes()).hexdigest()}


def start_recording(collection, port, rx, seconds, option, confirmation):
    """Explicit operator action. The established recorder opens serial read-only; it sends no commands."""
    global ACTIVE
    if (not re.fullmatch(r"(?:COM\d{1,3}|/dev/[A-Za-z0-9._/-]+)", str(port)) or
            confirmation != f"I approve read-only recording on {port}"):
        raise ValueError("confirm the named COM port for read-only recording")
    if not isinstance(rx, int) or rx not in range(10) or option not in (0, 1) or not 5 <= seconds <= 1800:
        raise ValueError("invalid preset, option or duration")
    with ACTIVE_LOCK:
        if (ACTIVE and ACTIVE["process"].poll() is None) or (CONTROL_ACTIVE and CONTROL_ACTIVE["process"].poll() is None):
            raise ValueError("a P51 recording is already running")
        session = collection.new_session("p51-read-only", {"kind": "p51-r2", "port": port},
                                         {"rx": rx, "option": option, "seconds": seconds})
        output = (Path(session.dir) / "recorder.log").open("xb")
        args = [sys.executable, str(RECORDER), "--port", port, "--seconds", str(seconds),
                "--rx", str(rx), "--option", str(option), "--out", str(Path(session.dir) / "recording"),
                "--stop-file", str(Path(session.dir) / "STOP_REQUESTED")]
        try:
            process = subprocess.Popen(args, stdout=output, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        except Exception:
            output.close()
            session.set_status("error", error="recorder could not start")
            raise
        output.close()
        session.set_status("running")
        ACTIVE = {"process": process, "collection": collection.id, "session": session.id,
                  "session_obj": session, "path": session.dir, "command": args, "finalized": False, "lock": threading.Lock()}
        threading.Thread(target=_finalize_when_done, args=(ACTIVE, status), daemon=True).start()
        return status()


def _finalize_when_done(job, status_fn):
    job["process"].wait()
    status_fn(job)


def status(job=None):
    global ACTIVE
    if job is None:
        job = ACTIVE
    if not job:
        return {"running": False}
    code = job["process"].poll()
    result = {"running": code is None, "collection": job["collection"], "session": job["session"],
              "exit_code": code}
    if code is not None:
        path = Path(job["path"])
        meta = json.loads((path / "recording" / "summary.json").read_text(encoding="utf-8")) if (
            path / "recording" / "summary.json").exists() else {}
        result["recorder_summary"] = meta
        result["log_tail"] = (path / "recorder.log").read_text(encoding="utf-8", errors="replace")[-1500:]
        result["has_raw"] = (path / "recording" / "usb.raw").is_file()
        with job["lock"]:
            if not job["finalized"]:
                job["session_obj"].set_status("finished" if code == 0 else "error",
                                              recorder_exit_code=code, integrity=meta.get("integrity", "unknown"))
                job["finalized"] = True
    return result


def stop_recording():
    if not ACTIVE or ACTIVE["process"].poll() is not None:
        raise ValueError("no active P51 recording")
    (Path(ACTIVE["path"]) / "STOP_REQUESTED").touch(exist_ok=True)
    return {"stopping": True, "collection": ACTIVE["collection"], "session": ACTIVE["session"],
            "method": "graceful_stop_file"}


SUPERSEDED_ENV = "HDNG_ENABLE_SUPERSEDED_P51_CTRL1"
SUPERSEDED_REASON = ("The P51_CTRL_1 live control path (image 769b51ad) is superseded and unavailable: while it holds "
                     "control the radio's receiver-number change is ignored and there is no lease or option-2 veto "
                     "(takeover/TAKEOVER_AUDIT.md, TAKEOVER-D2). Use protocol 1 (USBCTL1) after its hardware "
                     "validation: hopdiag-usb-audit/FIRST_HARDWARE_TEST.md.")


def control_available():
    return os.environ.get(SUPERSEDED_ENV) == "1"


def start_control(collection, port, baseline_s, capture_s, confirmation):
    """Operator-authorized aircraft-off A0 sequence. Never starts from page load or a replay action.

    SUPERSEDED (TAKEOVER-D2): refused unless HDNG_ENABLE_SUPERSEDED_P51_CTRL1=1, which exists only so the preserved
    implementation stays testable. The GUI does not offer it."""
    global CONTROL_ACTIVE
    if not control_available():
        raise ValueError(SUPERSEDED_REASON)
    if not re.fullmatch(r"COM\d{1,3}|/dev/[A-Za-z0-9._/-]+", str(port)):
        raise ValueError("select a named diagnostic COM port")
    required = f"I confirm aircraft OFF, motors disconnected, throttle low, and authorize A0 RF on {port}"
    if confirmation != required:
        raise ValueError("aircraft-off A0 authorization did not match")
    if not all(isinstance(x, int) and 1 <= x <= 60 for x in (baseline_s, capture_s)):
        raise ValueError("each bounded phase must be 1..60 seconds")
    if not CONTROL_IMAGE.is_file() or hashlib.sha256(CONTROL_IMAGE.read_bytes()).hexdigest() != CONTROL_SHA256:
        raise ValueError("computer-control firmware image missing or hash mismatch")
    with ACTIVE_LOCK:
        if (ACTIVE and ACTIVE["process"].poll() is None) or (CONTROL_ACTIVE and CONTROL_ACTIVE["process"].poll() is None):
            raise ValueError("a diagnostic recording already owns the port")
        session = collection.new_session("p51-computer-control", {"kind": "p51-r2-control", "port": port},
                                         {"workflow": "aircraft-off-A0", "baseline_seconds": baseline_s,
                                          "capture_seconds": capture_s, "expected_firmware_sha256": CONTROL_SHA256})
        path = Path(session.dir)
        args = [sys.executable, str(CONTROL_RUNNER), "--port", port, "--out", str(path / "recording"),
                "--baseline-seconds", str(baseline_s), "--capture-seconds", str(capture_s),
                "--firmware", str(CONTROL_IMAGE), "--stop-file", str(path / "STOP_REQUESTED")]
        try:
            with (path / "control_runner.log").open("xb") as log:
                process = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
        except Exception:
            session.set_status("error", error="control runner could not start")
            raise
        session.set_status("running")
        CONTROL_ACTIVE = {"process": process, "session_obj": session, "path": path,
                          "collection": collection.id, "session": session.id, "finalized": False, "lock": threading.Lock()}
        threading.Thread(target=_finalize_when_done, args=(CONTROL_ACTIVE, control_status), daemon=True).start()
        return control_status()


def control_status(job=None):
    if job is None:
        job = CONTROL_ACTIVE
    if not job:
        return {"running": False}
    code = job["process"].poll()
    result = {"running": code is None, "collection": job["collection"], "session": job["session"],
              "exit_code": code}
    if code is not None:
        p = job["path"]
        summary = p / "recording" / "control_summary.json"
        result["summary"] = json.loads(summary.read_text(encoding="utf-8")) if summary.exists() else {}
        result["has_raw"] = (p / "recording" / "usb.raw").is_file()
        result["log_tail"] = (p / "control_runner.log").read_text(encoding="utf-8", errors="replace")[-1500:]
        with job["lock"]:
            if not job["finalized"]:
                job["session_obj"].set_status("finished" if code == 0 else "error", runner_exit_code=code)
                job["finalized"] = True
    return result


def stop_control():
    if not CONTROL_ACTIVE or CONTROL_ACTIVE["process"].poll() is not None:
        raise ValueError("no active controlled experiment")
    (CONTROL_ACTIVE["path"] / "STOP_REQUESTED").touch(exist_ok=True)
    return {"stopping": True, "watchdog_seconds": 2}
