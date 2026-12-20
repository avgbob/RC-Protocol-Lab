"""Focused offline transition regression on both original P-51 exports."""
import json
import os
import sys
import tempfile
from collections import Counter

H = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(H, "capture_ng"))
import frames  # noqa: E402
import transition  # noqa: E402
from reader import RawStore  # noqa: E402

F = os.path.join(H, "..", "tests", "fixtures", "c1_hw_20261219")


def load(run, capture):
    p = os.path.join(F, run, "captures", capture)
    lines = open(p + ".lines", encoding="utf-8").read().splitlines()
    decoded = [frames.decode_line(line, "550800148f") for line in lines if line.startswith("@raw")]
    meta = json.load(open(p + ".json", encoding="utf-8"))
    integ = meta.get("integrity") or {}
    return decoded, {"usbdrop": integ.get("usbdrop_bytes"), "complete": False}


r2, loss = load("P51-R2-20261220-105630", "A048")
c = Counter(f["class"] for f in r2)
assert c["bind_a0"] == 917 and c["bind_a1"] == 9 and c["bind_ack_empty"] == 1
assert c["confirmation_51"] == 1
a = transition.analyse(r2, loss, [21, 52, 36, 68])
assert a["first_ack_delay_from_a0_us"] == 480, a
assert a["post_first_ack_a0_observed"] == 2, a
assert 15_800 <= a["a0_cadence_us"] <= 16_000, a
assert a["a1_count"] == {"lower_bound": 9, "exact": None}, a
assert a["confirmation_responses"][0]["candidate_unobserved_a1_slot"], a
assert a["confirmation_slots"]["observed_frames"] == 9
assert a["confirmation_slots"]["response_aligned_missing_slot_candidates"] == 1, a
partial = transition.analyse([f for f in r2 if f["class"] in ("bind_a0", "bind_ack_empty")],
                             {"complete": False, "usbdrop": 1170}, [21, 52, 36, 68])
assert partial["a1_count"] == {"lower_bound": 0, "exact": None} and partial["first_control"] is None, partial

r1, loss = load("P51-R1-20261220-100101", "A047")
b = transition.analyse(r1, loss, [21, 52, 36, 68])
assert b["a1_count"] == {"lower_bound": 2, "exact": None}, b
assert b["operational_replies_observed"] == 1, b
synthetic = [{"class": "control_candidate", "t_us": t, "ch": 21}
             for t in (0, 3980, 31840, 35820, 63680, 67660)]
timing = transition.analyse(synthetic, {"complete": True}, [21, 52, 36, 68])["operational_timing"]
assert timing["cycle_candidate_us"] == 31840 and timing["slot_candidate_us"] == 3980, timing
operation, _ = load("P51-R2-20261220-105630", "A079")
real_timing = transition.analyse(operation, {"complete": False}, [21, 52, 36, 68])["operational_timing"]
assert 31_700 <= real_timing["cycle_candidate_us"] <= 32_000, real_timing
assert 3_960 <= real_timing["slot_candidate_us"] <= 4_000, real_timing
comparison = transition.analyse(r2 + operation, {"complete": False}, [21, 52, 36, 68])["bind_vs_operational"]
assert abs(comparison["difference_us"]) < 100, comparison
with tempfile.TemporaryDirectory() as td:
    path = os.path.join(td, "raw_store.jsonl")
    store = RawStore(path)
    store.append("link", 0.0, 1, "connected", event="connected")
    store.append("line", r2[0]["t_us"] / 1e6 - 1, 1, "@ok info usbdrop=0 drop=0 ovf=0")
    for f in r2:
        store.append("line", f["t_us"] / 1e6 + 0.002, 1, f["raw"])
    store.append("line", r2[-1]["t_us"] / 1e6 + 1, 1, "@ok info usbdrop=1170 drop=0 ovf=0")
    store.close()
    exported = transition.report_store(path, "550800148f", [21, 52, 36, 68])
    assert exported["post_first_ack_a0_observed"] == 2 and exported["a1_count"]["exact"] is None, exported
    assert exported["integrity"]["usbdrop"] == 1170, exported
    store2 = RawStore(path + ".reconnect")
    store2.append("link", 0.0, 1, "connected", event="connected")
    for f in r2:
        store2.append("line", f["t_us"] / 1e6 + 0.002, 1, f["raw"])
    store2.append("link", r2[-1]["t_us"] / 1e6 + 2, 2, "connected", event="connected")
    store2.append("line", r2[-1]["t_us"] / 1e6 + 3, 2, r2[0]["raw"])
    store2.close()
    interrupted = transition.report_store(path + ".reconnect", "550800148f")
    assert interrupted["integrity"]["epoch_changed"] and interrupted["a1_observed"] == 9, interrupted
print("PASS: P-51 R1/R2 bind transitions, ACK, A0 persistence, A1 uncertainty and 51 slot")
