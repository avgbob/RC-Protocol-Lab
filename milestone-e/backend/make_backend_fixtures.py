#!/usr/bin/env python3
"""Write milestone-e/fixtures/backend/*.json: responses of the emulated backend, recorded from one scripted session
(they are examples of real emulated behaviour, not hand-written; session ids, times and run ids vary by run).
    python3 make_backend_fixtures.py"""
import json, os, sys, tempfile, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
os.environ.setdefault("WORKBENCH_DIR", tempfile.mkdtemp(prefix="wb-fix-"))
sys.path.insert(0, str(HERE))
import workbench_http as H  # noqa: E402

OUT = HERE.parent / "fixtures" / "backend"
ALL = {"P": True, "M": True, "R": True, "F": True}


def call(m, p, b=None):
    return H.handle(m, "/api/workbench/" + p, b or {})


def save(name, obj):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.json").write_text(json.dumps(obj, indent=1, sort_keys=True) + "\n")


def main():
    save("capabilities_no_session", call("GET", "capabilities"))
    save("session_open_serial_refused", call("POST", "session/open", {"mode": "serial"}))
    save("session_open_e1", call("POST", "session/open", {"mode": "emulated"}))
    save("session_arm", call("POST", "session/arm", {"confirmations": ALL, "lease_s": 90}))
    c = call("POST", "candidates", {"candidate": {"format": "rc-lab-candidate/1", "label": "Arbitrary 0A0012, stock grid + listen",
                                                  "identity": {"id": "0A0012", "a0": "55"},
                                                  "overrides": {"crc": None, "row": None, "order": None, "hops": None},
                                                  "bind": {"a1_count": 28, "grid": True, "listen": True, "cold_a1": False, "reconnect": False}}})
    save("candidates_store", c)
    save("apply_effective_computer_bind", call("POST", "apply", {"candidate_id": c["candidate_id"], "bind_s": 3}))
    save("apply_refused_bind_active", call("POST", "apply", {"candidate_id": "ref-RX04"}))
    save("state_during_bind", call("GET", "state"))
    time.sleep(3.5)
    save("apply_effective_flight_start", call("POST", "apply", {"candidate_id": "ref-RX04"}))
    save("event_radio_bind", call("POST", "emulator/event", {"event": "radio_bind"}))
    call("POST", "session/open", {"mode": "emulated"}); call("POST", "session/arm", {"confirmations": ALL, "lease_s": 20})
    call("POST", "apply", {"candidate_id": "ref-RX04"})
    save("event_radio_tx_change", call("POST", "emulator/event", {"event": "radio_tx_change"}))
    call("POST", "session/arm", {"confirmations": ALL, "lease_s": 20})
    save("event_lease_expiry", call("POST", "emulator/event", {"event": "lease_expiry"}))
    call("POST", "session/arm", {"confirmations": ALL, "lease_s": 20}); call("POST", "apply", {"candidate_id": "ref-RX04"})
    save("stop", call("POST", "stop"))
    save("event_usb_loss", call("POST", "emulator/event", {"event": "usb_loss"}))
    save("session_open_c4_no_candidates", call("POST", "session/open", {"mode": "emulated", "image": "c4"}))
    print("wrote", sorted(p.name for p in OUT.glob("*.json")))


if __name__ == "__main__":
    main()
