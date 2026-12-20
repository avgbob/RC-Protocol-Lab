"""Focused regression: unresolved loss cannot become a Good contributor recording."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "hdcoll"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "capture_ng"))
import contrib  # noqa: E402
from reader import RawStore  # noqa: E402
from segments import Timeline  # noqa: E402
from guided import RxConfig  # noqa: E402


def check(rec, expected):
    got = contrib.integrity_problems(rec)
    assert bool(got) == expected, (rec, got)


check({}, False)
check({"integrity": {"checked": True, "usbdrop_bytes": 12, "lines_lost": True}}, True)
check({"integrity": {"checked": False}}, True)
check({"capture_ng": {"ok": False, "why": "no clock"}}, True)
check({"capture_ng": {"ok": True, "segments": {"action": {"complete": True, "coverage": 1.0,
                                                      "loss": {"bracketed": True, "usbdrop": 0,
                                                               "drop": 0, "ovf": 0}}}}}, False)
check({"capture_ng": {"ok": True, "segments": {"action": {"complete": False, "coverage": 1.0,
                                                      "loss": {"bracketed": True}}}}}, True)
check({"capture_ng": {"ok": True, "segments": {"action": {"complete": True, "coverage": 1.0,
                                                      "loss": {"bracketed": True, "ovf": 1}}}}}, True)
store = RawStore()
store.append("link", 0.0, 1, "connected", event="connected")
store.append("line", 0.1, 1, "@ok info usbdrop=0 drop=0 ovf=0")
store.append("line", 0.2, 1, "@raw 100 21 aa")
store.append("line", 0.3, 1, "@raw broken")
store.append("line", 0.4, 1, "@raw 90 21 bb", bad_bytes=1)
store.append("partial", 0.5, 1, "@raw 95", nbytes=7)
store.append("line", 0.9, 1, "@ok info usbdrop=10 drop=2 ovf=1")
loss = Timeline(store).loss(1, 0.1, 0.9)
assert (loss["usbdrop"], loss["drop"], loss["ovf"]) == (10, 2, 1), loss
assert (loss["malformed_records"], loss["bad_byte_records"], loss["timestamp_discontinuities"],
        loss["partials"]) == (1, 1, 1, 1), loss
assert loss["host_drops"] is None, loss  # the serial protocol cannot independently count host driver overrun
assert RxConfig(ch=36, min_dbm=-75).commands()[-1] == "rxraw 32 75"
assert RxConfig(ch=36, min_dbm=-75).key() != RxConfig(ch=36, min_dbm=-60).key()
print("PASS: recorder integrity gate (7 cases) and independent integrity counters")
