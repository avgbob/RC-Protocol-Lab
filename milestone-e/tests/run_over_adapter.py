#!/usr/bin/env python3
"""G-10: the existing link, gate and continuity cases, run once more over the real-port path (J-40).

The backend opens the "real" port through the primary session's SerialTransport, with a serial_factory that leads to
the virtual port: a stand-in for serial.Serial over the emulated module (module_link.VirtualSerial). No real port is
opened. The test files are not changed; this runner only changes what an operator would do differently on a real port:

  * the port is named (here /dev/ttyADAPTER0) instead of "virtual";
  * the record is not marked test (a test record opens the virtual port only), made in a temporary folder;
  * the run sentence is the one the backend asks for on a real port (G-10 point 3), as the page shows it;
  * the record states the aircraft state ("off"), which a real port requires.

test_run_continuity.py stays on the emulated mode (see below). Cases that need the emulator itself (its events, its clock, the module object behind the virtual port) or that check the
virtual port's own labels stay on the virtual port; they are listed with the reason, and they pass there unchanged.
    NM=arm-none-eabi-nm python3 run_over_adapter.py"""
import os, sys, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_module_link_gate as G   # noqa: E402
import module_link as ML            # noqa: E402

W, H = G.W, G.H
PORT = "/dev/ttyADAPTER0"
ELF = {}


def factory(name, *a, **k):
    if "e3" not in ELF:
        ELF["e3"] = W.load_image("e3")[0]
    return ML.VirtualSerial(W.EmulatedModule(ELF["e3"]), name)


_init = W.Workbench.__init__
def init(self, *a, **k):
    _init(self, *a, **k); self.serial_factory = factory
W.Workbench.__init__ = init

_bench = G.Bench.__init__
def bench(self, *a, test=True, **k):
    k["record_extra"] = dict(k.get("record_extra") or {}, aircraft_state="off")      # a real port needs the aircraft state
    _bench(self, *a, test=False, **k)
G.Bench.__init__ = bench

_handle = H.handle
def handle(method, path, body=None):
    body = dict(body or {})
    if path.endswith("/session/open") and body.get("mode") == "serial" and body.get("port", "virtual") == "virtual":
        body["port"] = PORT
    if path.endswith("/experiment/start") and str(body.get("authorization_text", "")).startswith("I authorize this aircraft-off run of"):
        caps = _handle("GET", "/api/workbench/capabilities", {})
        body["authorization_text"] = (caps.get("authorization") or {}).get("run_sentence") or body["authorization_text"]
    return _handle(method, path, body)
H.handle = handle

# the cases that stay on the virtual port, and why (they pass there unchanged, in their own suites)
VIRTUAL_ONLY = {
    "test_module_link_gate.Sent.test_named_configurations_are_sent": "checks the virtual port's labels (serial-virtual, hardware false)",
    "test_module_link_gate.RecordRefused.test_fw_expired_second_use_real_port": "is about a test record, which opens the virtual port only",
    "test_module_link_gate.ContinuityOnTheLink.test_usb_loss_ends_it": "uses the emulator's usb_loss event, refused on a real port; "
                                                                       "a failing real port is test_link_corrections LK04 below",
    "test_module_link_gate.ContinuityOnTheLink.test_radio_revocation_reaches_the_run_through_the_link": "uses the emulator's radio_tx_change event",
    "test_link_corrections.LK05_StopBeforeTheLinkCloses.test_new_session_over_an_armed_serial_session_stops_the_old_module":
        "asks the emulated module behind the virtual port itself (the real path has none in the backend)",
    "test_link_corrections.PlantedFaults.test_each_planted_fault_is_caught": "plants faults into cases listed here as virtual only",
    "test_module_link_gate.Sent.test_run_record_names_record_configuration_and_plan": "checks that the record is marked test, which it isn't here",
}
# test_run_continuity.py opens emulated sessions only (no record, no link) and drives the emulator's events and clock: it
# stays as it is. What it asks of a run over the link (sealed on a new session, on a failing port, never resumed) runs
# here in ContinuityOnTheLink and in LK04/LK06.

if __name__ == "__main__":
    names = sys.argv[1:] or ["test_module_link_gate", "test_link_corrections"]
    suite = unittest.TestSuite()
    skipped = []
    for n in names:
        for t in unittest.defaultTestLoader.loadTestsFromName(n):
            for c in (t if isinstance(t, unittest.TestSuite) else [t]):
                cases = c if isinstance(c, unittest.TestSuite) else [c]
                for case in cases:
                    if case.id() in VIRTUAL_ONLY:
                        skipped.append(case.id())
                    else:
                        suite.addTest(case)
    print(f"over the adapter ({PORT} -> SerialTransport -> VirtualSerial): {suite.countTestCases()} cases; on the virtual port only: {len(skipped)}")
    for s in skipped:
        print(f"  virtual only: {s}: {VIRTUAL_ONLY[s]}")
    r = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if r.wasSuccessful() else 1)
