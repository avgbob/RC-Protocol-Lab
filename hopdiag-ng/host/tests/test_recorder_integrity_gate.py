"""Focused regression: unresolved loss cannot become a Good contributor recording."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "hdcoll"))
import contrib  # noqa: E402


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
print("PASS: recorder integrity gate (7 cases)")
