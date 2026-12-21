"""Read-only P51 R2 bridge. No serial port is opened by this module."""
from pathlib import Path
import hashlib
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
ACTIVE_LOCK = threading.Lock()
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


def view_session(session, limit=300):
    path = Path(session.dir)
    if not (path / "usb.raw").is_file() and (path / "recording" / "usb.raw").is_file():
        path = path / "recording"
    if not (path / "usb.raw").is_file():
        raise ValueError("not a P51 R2 session")
    report = analyse_dir(path)
    records, _, _ = r2_evidence.parse_raw((path / "usb.raw").read_bytes())
    return {"meta": session.meta(), "analysis": report,
            "events": records[:limit], "event_total": len(records),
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
        if ACTIVE and ACTIVE["process"].poll() is None:
            raise ValueError("a P51 recording is already running")
        session = collection.new_session("p51-read-only", {"kind": "p51-r2", "port": port},
                                         {"rx": rx, "option": option, "seconds": seconds})
        output = (Path(session.dir) / "recorder.log").open("xb")
        args = [sys.executable, str(RECORDER), "--port", port, "--seconds", str(seconds),
                "--rx", str(rx), "--option", str(option), "--out", str(Path(session.dir) / "recording")]
        try:
            process = subprocess.Popen(args, stdout=output, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        except Exception:
            output.close()
            session.set_status("error", error="recorder could not start")
            raise
        output.close()
        session.set_status("running")
        ACTIVE = {"process": process, "collection": collection.id, "session": session.id,
                  "session_obj": session, "path": session.dir, "command": args, "finalized": False}
        return status()


def status():
    global ACTIVE
    if not ACTIVE:
        return {"running": False}
    job = ACTIVE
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
        if not job["finalized"]:
            job["session_obj"].set_status("finished" if code == 0 else "error",
                                          recorder_exit_code=code, integrity=meta.get("integrity", "unknown"))
            job["finalized"] = True
    return result


def stop_recording():
    if not ACTIVE or ACTIVE["process"].poll() is not None:
        raise ValueError("no active P51 recording")
    ACTIVE["process"].terminate()
    return {"stopping": True, "collection": ACTIVE["collection"], "session": ACTIVE["session"]}
