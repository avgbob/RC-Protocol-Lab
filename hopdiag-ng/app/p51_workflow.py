"""Read-only P51 R2 bridge. No serial port is opened by this module."""
from pathlib import Path
import hashlib
import json
import shutil
import sys

BASE = Path(__file__).resolve().parents[2] / "p51-v13"
sys.path.insert(0, str(BASE / "contributor-r2-run"))
import p51_decide  # noqa: E402
import r2_evidence  # noqa: E402

EVIDENCE = BASE / "r2-research" / "evidence"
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
    if not (path / "usb.raw").is_file():
        raise ValueError("not a P51 R2 session")
    report = analyse_dir(path)
    records, _, _ = r2_evidence.parse_raw((path / "usb.raw").read_bytes())
    return {"meta": session.meta(), "analysis": report,
            "events": records[:limit], "event_total": len(records),
            "raw_sha256": hashlib.sha256((path / "usb.raw").read_bytes()).hexdigest()}
