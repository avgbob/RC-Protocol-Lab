#!/usr/bin/env python3
"""G-10: the Workbench on the module's real port, offline (J-40). Only what is new on the real port is tested here;
the link, gate and continuity cases run again over the adapter in run_over_adapter.py.

No real port is opened: the backend's serial_factory leads to module_link.VirtualSerial, a stand-in for serial.Serial
over the emulated module, beneath the primary session's SerialTransport. Records are made here in temporary folders
and never committed.
    NM=arm-none-eabi-nm python3 test_real_port.py"""
import hashlib, json, os, subprocess, sys, tempfile, textwrap, threading, time, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "hopdiag-ng" / "host" / "irx4"))
from test_module_link_gate import ALL, Bench, H, W, cand   # noqa: E402
import module_link as ML                                    # noqa: E402

PORT = "/dev/ttyTEST7"


class Factory:
    """Counts what the backend asks pyserial to open; leads to the emulated module, or fails as told."""
    def __init__(self, busy=False, missing=False):
        self.opened, self.devices, self.busy, self.missing = [], [], busy, missing

    def __call__(self, name, *a, **k):
        self.opened.append((name, k))
        d = ML.VirtualSerial(W.EmulatedModule(W.load_image("e3")[0]), name, busy=self.busy, missing=self.missing)
        self.devices.append(d)
        return d


def hw_bench(aircraft="off", **kw):
    extra = dict(kw.pop("record_extra", None) or {})
    if aircraft is not None:
        extra["aircraft_state"] = aircraft
    b = Bench(test=False, record_extra=extra, **kw); f = Factory(); H._WB["impl"].serial_factory = f
    return b, f


def open_hw(b, port=PORT):
    return b.call("POST", "session/open", {"mode": "serial", "port": port})


class PortChoice(unittest.TestCase):
    def test_listing_opens_no_port_and_marks_do_not_open(self):
        import ports as PO
        fake = [{"port": "/dev/ttyACM0", "vid_pid": "1EAF:0004", "candidate": "irx4-or-multi-module", "what": "MULTI-Module", "caution": "firmware unknown"},
                {"port": "/dev/ttyACM1", "vid_pid": "1EAF:0003", "candidate": "module-bootloader", "what": "bootloader", "caution": "do not open: a flashing tool uses this"}]
        orig = PO.inventory; PO.inventory = lambda: [dict(x) for x in fake]
        try:
            b, f = hw_bench(); r = b.call("GET", "ports")
        finally:
            PO.inventory = orig
        self.assertEqual((r["ok"], r["opened"], f.opened), (True, 0, []))
        by = {p["port"]: p for p in r["ports"]}
        self.assertTrue(by["/dev/ttyACM0"]["choosable"]); self.assertFalse(by["/dev/ttyACM1"]["choosable"]); self.assertTrue(by["/dev/ttyACM1"]["do_not_open"])

    def test_nothing_connects_by_itself_and_a_port_must_be_named(self):
        b, f = hw_bench()
        r = b.call("POST", "session/open", {"mode": "serial", "port": "  "})
        self.assertEqual((r["ok"], r["error"]["code"]), (False, "PORT_NOT_FOUND")); self.assertEqual(f.opened, [])
        self.assertEqual(b.call("GET", "state")["connection"], "closed")

    def test_the_named_port_is_opened_exclusively(self):
        b, f = hw_bench(); r = open_hw(b)
        self.assertTrue(r["ok"], r.get("error")); self.assertEqual(f.opened[0][0], PORT); self.assertIs(f.opened[0][1].get("exclusive"), True)


class RefusedByDefault(unittest.TestCase):
    def test_no_record(self):
        b, f = hw_bench(); os.environ.pop("RC_LAB_AUTHORIZATION")
        r = open_hw(b); self.assertEqual((r["ok"], r["error"]["rule"]), (False, "no-record")); self.assertEqual(f.opened, [])

    def test_a_test_record_opens_the_virtual_port_only(self):
        b = Bench(test=True); f = Factory(); H._WB["impl"].serial_factory = f
        r = open_hw(b); self.assertEqual((r["ok"], r["error"]["rule"]), (False, "real-port")); self.assertEqual(f.opened, [])
        self.assertTrue(b.call("POST", "session/open", {"mode": "serial", "port": "virtual"})["ok"])

    def test_a_record_for_another_image(self):
        b, f = hw_bench(image="0" * 64); r = open_hw(b)
        self.assertEqual((r["ok"], r["error"]["rule"]), (False, "image")); self.assertEqual(f.opened, [])

    def test_the_page_can_show_which_record_is_loaded(self):
        b, f = hw_bench(); a = b.call("GET", "authorization")
        self.assertEqual((a["loaded"], a["test"], a["file"]), (True, False, "record.json")); self.assertIn("real port", a["opens"])


class PortInPlainWords(unittest.TestCase):
    def test_busy_and_missing(self):
        for kw, code, words in (({"busy": True}, "PORT_BUSY", "another program"), ({"missing": True}, "PORT_NOT_FOUND", "no port")):
            b = Bench(test=False, record_extra={"aircraft_state": "off"}); H._WB["impl"].serial_factory = Factory(**kw)
            r = open_hw(b)
            self.assertEqual((r["ok"], r["error"]["code"]), (False, code)); self.assertIn(words, r["error"]["message"].lower()); self.assertIn(PORT, r["error"]["message"])
            self.assertEqual(b.call("GET", "state")["connection"], "closed")


class KeepAliveRealTime(unittest.TestCase):
    def test_control_ends_with_the_lease_with_no_browser(self):
        b, f = hw_bench(); open_hw(b); wb = H._WB["impl"]
        t = time.monotonic(); self.assertTrue(b.call("POST", "session/arm", {"confirmations": ALL, "lease_s": 3})["ok"])
        time.sleep(2.2)                                                      # past the 2 s link watchdog: the keep-alive held it
        self.assertEqual(wb.s["ownership"], "computer")
        while wb.s["ownership"] == "computer" and time.monotonic() - t < 8:  # no request: nobody asks
            time.sleep(0.05)
        self.assertEqual(wb.s["revoked"]["reason"], "REVOKED_LEASE"); self.assertLess(time.monotonic() - t, 5.0)
        tx = [json.loads(l)["text"] for l in Path(wb.s["m"].port.path).read_text().splitlines() if json.loads(l)["dir"] == "tx"]
        self.assertTrue(any(" PING*" in x for x in tx)); self.assertFalse(any("RENEW" in x for x in tx))

    def test_stop_goes_ahead_of_what_is_waiting(self):
        b, f = hw_bench(); open_hw(b); wb = H._WB["impl"]; done = []
        wb._stop_pending += 1
        th = threading.Thread(target=lambda: done.append(b.call("GET", "state"))); th.start(); time.sleep(0.3)
        self.assertEqual(done, [])                                           # waits while a STOP is waiting
        wb._stop_pending -= 1; th.join(5); self.assertTrue(done and done[0]["ok"])


class OneOwner(unittest.TestCase):
    def assertFree(self, dev):
        self.assertFalse(dev.is_open); self.assertNotIn(PORT, W.WORKBENCH_PORTS)

    def test_free_after_a_new_session_with_stop_first(self):
        b, f = hw_bench(); open_hw(b); b.call("POST", "session/arm", {"confirmations": ALL, "lease_s": 30})
        b.call("POST", "session/open", {"mode": "emulated"})
        self.assertFree(f.devices[0])
        st = b.call("GET", "state")
        self.assertIs(H._WB["impl"].last_close["stop_confirmed"], True)

    def test_free_after_a_loss_and_nothing_resumed(self):
        b, f = hw_bench(); cid = b.save("T1", cand("0C0010")); open_hw(b); b.call("POST", "session/arm", {"confirmations": ALL, "lease_s": 30})
        b.call("POST", "apply", {"candidate_id": cid}); dev = f.devices[0]; fail(dev, "read")   # the cable is pulled
        st = b.call("GET", "state")
        self.assertEqual((st["connection"], st["ownership"], st["effective"]), ("lost", "radio", None)); self.assertFree(dev)
        self.assertIs(st["last_close"]["stop_confirmed"], False); self.assertIn("watchdog", st["last_close"]["note"])
        n = len(f.opened); self.assertEqual(b.call("POST", "apply", {"candidate_id": cid})["error"]["code"], "CONNECTION_LOST")
        self.assertEqual(len(f.opened), n)                                   # no automatic reopening

    def test_free_after_a_refused_opening(self):
        b, f = hw_bench(fw="p51r2e2"); r = open_hw(b)
        self.assertEqual((r["ok"], r["error"]["rule"]), (False, "fw")); self.assertFree(f.devices[0])

    def test_free_when_the_program_ends_with_stop_first(self):
        b, f = hw_bench(); open_hw(b); b.call("POST", "session/arm", {"confirmations": ALL, "lease_s": 30})
        H._WB["impl"].shutdown(); self.assertFree(f.devices[0]); self.assertIs(H._WB["impl"].last_close["stop_confirmed"], True)

    def test_the_rest_of_the_app_leaves_the_port_alone(self):
        sys.path.insert(0, str(HERE.parents[1] / "hopdiag-ng" / "app"))
        import workbench_gui as WBG
        b, f = hw_bench(); open_hw(b)
        self.assertIn(PORT, WBG.workbench_ports())
        W.OTHER_PORT_HOLDERS.append(lambda: {"/dev/ttyOTHER"})
        try:
            r = b.call("POST", "session/open", {"mode": "serial", "port": "/dev/ttyOTHER"})
            self.assertEqual((r["ok"], r["error"]["code"]), (False, "PORT_BUSY"))
        finally:
            W.OTHER_PORT_HOLDERS.pop()


def fail(dev, what):
    """Plant a port failure that leaves the serial object open, as a pulled cable does: reads, or writes, raise."""
    def boom(*a, **k):
        raise OSError(5, f"planted: {what} failed, the device went away")
    if what == "read":
        dev.__class__ = type("FailingRead", (type(dev),), {"in_waiting": property(lambda self: boom()), "read": boom})
    else:
        dev.write = boom
    n = {"close": 0}; orig = dev.close
    def close():
        n["close"] += 1; orig()
    dev.close = close
    return n


class PB01PortFreedAfterAFailure(unittest.TestCase):
    """PB-01 (usbctl3-reviewer 0026/0027): after a failed read or write the serial object itself is closed, once, and
    port_freed says what really happened."""
    def run_case(self, what):
        b, f = hw_bench(); cid = b.save("T1", cand("0C0010")); open_hw(b); b.call("POST", "session/arm", {"confirmations": ALL, "lease_s": 30})
        self.assertEqual(b.call("POST", "apply", {"candidate_id": cid})["final"], "effective")
        rid = b.call("POST", "experiment/start", {"candidate_id": cid, "authorization_text": b.call("GET", "capabilities")["authorization"]["run_sentence"]})["run_id"]
        dev = f.devices[0]; n = fail(dev, what)
        r = b.call("POST", "apply", {"candidate_id": cid}) if what == "write" else b.call("GET", "state")
        st = b.call("GET", "state")
        self.assertEqual((st["connection"], st["ownership"], st["effective"]), ("lost", "radio", None))
        self.assertFalse(dev.is_open); self.assertEqual(n["close"], 1)
        self.assertIs(st["last_close"]["port_freed"], True); self.assertNotIn(PORT, W.WORKBENCH_PORTS)
        self.assertIs(st["last_close"]["stop_confirmed"], False); self.assertIn("watchdog", st["last_close"]["note"])
        b.call("POST", "session/open", {"mode": "emulated"})                 # ending the session again closes nothing twice
        self.assertEqual(n["close"], 1)
        ev = b.call("GET", "evidence/" + rid)["run"]; self.assertFalse(ev["evidence_complete"])    # sealed, not resumed
        # whether a second program then gets the port is the reviewer's u10b_pty.py (pyserial on a pseudo-terminal)

    def test_failed_read_frees_the_port(self):
        self.run_case("read")

    def test_failed_write_frees_the_port(self):
        self.run_case("write")

    def test_a_close_that_fails_is_reported(self):
        b, f = hw_bench(); open_hw(b); dev = f.devices[0]; fail(dev, "read")
        def stuck():
            raise OSError(16, "planted: close failed")
        dev.close = stuck
        st = b.call("GET", "state")
        self.assertEqual(st["connection"], "lost"); self.assertIs(st["last_close"]["port_freed"], False)
        self.assertIn("could not be closed", st["last_close"]["note"]); self.assertIn(PORT, W.WORKBENCH_PORTS)
        W.WORKBENCH_PORTS.discard(PORT)


class Flaky(ML.VirtualSerial):
    """A stand-in port whose module may lose STOP on its way (drop_stop) or whose answers may be lost (mute)."""
    drop_stop = False; mute = False

    def write(self, data):
        if self.drop_stop and b" STOP" in bytes(data):
            return len(data)
        return super().write(data)

    def _run(self):
        super()._run()
        if self.mute:
            self.buf.clear()


def stop_bench():
    b, f = hw_bench(); dev = {}
    def fac(name, *a, **k):
        d = Flaky(W.EmulatedModule(W.load_image("e3")[0]), name); dev["d"] = d; return d
    H._WB["impl"].serial_factory = fac
    cid = b.save("T1", cand("0C0010")); open_hw(b); b.call("POST", "session/arm", {"confirmations": ALL, "lease_s": 60})
    assert b.call("POST", "apply", {"candidate_id": cid})["final"] == "effective"
    rid = b.call("POST", "experiment/start", {"candidate_id": cid, "authorization_text": b.call("GET", "capabilities")["authorization"]["run_sentence"]})["run_id"]
    return b, dev["d"], rid


def module_status(d):
    em = d.em; em.seq = 60000; em.seen = len(em.r.lines); line = em.cmd("STATUS")
    return dict(x.split("=", 1) for x in W._code(line).split(";") if "=" in x)


class StopConfirmation(unittest.TestCase):
    """0030 point 2: the radio is said to own the module only after the module confirmed STOP."""
    def test_confirmed_stop_works_as_before(self):
        b, d, rid = stop_bench()
        r = b.call("POST", "stop")
        self.assertEqual((r["ownership"], r["stop_confirmed"], r["firmware"]), ("radio", True, "STOPPED"))
        st = b.call("GET", "state")
        self.assertEqual((st["ownership"], st["revoked"]["reason"], st["stop_unconfirmed"]), ("radio", "STOPPED", None))
        self.assertEqual(st["effective"]["src"], "RX00")                       # the EdgeTX preset, read back
        ev = b.call("GET", "evidence/" + rid)["run"]; self.assertEqual(ev["stop_reason"], "STOP CONTROL")
        self.assertEqual(module_status(d)["arm"], "0")

    def test_unconfirmed_stop_is_said_and_nothing_keeps_the_module_armed(self):
        b, d, rid = stop_bench(); wb = H._WB["impl"]
        d.drop_stop = True                                                     # only STOP is lost on its way
        n = Path(wb.s["m"].port.path).read_text().count("\n")
        r = b.call("POST", "stop")
        self.assertEqual((r["ownership"], r["stop_confirmed"], r["effective"]), ("unconfirmed", False, None)); self.assertIn("not confirmed", r["note"])
        st = b.call("GET", "state")
        self.assertEqual(st["ownership"], "unconfirmed"); self.assertIsNone(st["effective"]); self.assertIn("press STOP CONTROL again", st["stop_unconfirmed"]["note"])
        self.assertEqual(st["transaction"]["revoked"]["reason"], "STOP_NOT_CONFIRMED")
        ev = b.call("GET", "evidence/" + rid)["run"]
        self.assertEqual(ev["stop_reason"], "STOP CONTROL: STOP not confirmed by the module"); self.assertFalse(ev["evidence_complete"])
        self.assertEqual(b.call("POST", "apply", {"candidate_id": "ref-RX01"})["error"]["code"], "NOT_ARMED")
        t = time.monotonic(); ended = None
        while time.monotonic() - t < 6:                                       # the page keeps polling; nothing keeps the watchdog alive
            st = b.call("GET", "state"); time.sleep(0.5)
            if st["ownership"] == "radio":
                ended = st; break
        tx = []
        for l in Path(wb.s["m"].port.path).read_text().splitlines()[n:]:     # what went out until the module ended control itself
            e = json.loads(l)
            if e["dir"] == "rx" and "REVOKED_" in e["text"]:
                break
            if e["dir"] == "tx":
                tx.append(e["text"])
        self.assertFalse(any(" PING*" in x or " STATUS*" in x or " RENEW*" in x for x in tx), tx)
        self.assertTrue(ended, "the module's own watchdog did not end control"); self.assertEqual(ended["revoked"]["reason"], "REVOKED_LINK")
        self.assertEqual(ended["stop_unconfirmed_ended"]["ended_by"], "REVOKED_LINK")      # both stay said: STOP unconfirmed, then ended
        d.drop_stop = False; self.assertEqual(module_status(d)["arm"], "0")

    def test_stop_control_can_be_pressed_again(self):
        b, d, rid = stop_bench()
        d.mute = True                                                          # STOP arrives, its answer doesn't
        self.assertEqual(b.call("POST", "stop")["ownership"], "unconfirmed")
        self.assertEqual(b.call("POST", "stop")["ownership"], "unconfirmed")   # again: still not confirmed, and said so
        d.mute = False
        r = b.call("POST", "stop"); self.assertEqual((r["ownership"], r["stop_confirmed"]), ("radio", True))
        self.assertIsNone(b.call("GET", "state")["stop_unconfirmed"])


class TrueLabels(unittest.TestCase):
    def test_hardware_mark_and_refused_emulator_events(self):
        b, f = hw_bench(); r = open_hw(b)
        self.assertEqual((r["mode"], r["hardware"]), ("serial", True))
        ins = b.call("GET", "capabilities")["instrument"]
        self.assertEqual((ins["port"], ins["transport"], ins["fw"]), (PORT, "usb-serial", "p51r2e3"))
        self.assertNotIn("never flashed, not reviewed", ins["classification"]); self.assertIn("Nothing here is validated on hardware", ins["classification"])
        for ev in ("radio_bind", "usb_loss", "radio_tx_change", "lease_expiry"):
            e = b.call("POST", "emulator/event", {"event": ev}); self.assertEqual((e["ok"], e["error"]["code"]), (False, "NOT_ON_HARDWARE"))

    def test_emulated_and_virtual_never_carry_the_mark(self):
        b = Bench(); r = b.call("POST", "session/open", {"mode": "emulated"})
        self.assertEqual((r["hardware"], b.call("GET", "state")["hardware"]), (False, False))
        self.assertNotIn("never flashed, not reviewed", r["capabilities"]["instrument"]["classification"])
        r = b.call("POST", "session/open", {"mode": "serial", "port": "virtual"}); self.assertEqual((r["mode"], r["hardware"]), ("serial-virtual", False))


class RunSentenceAndEvidence(unittest.TestCase):
    def test_sentence_names_image_configuration_bind_and_aircraft_off_and_evidence_bytes(self):
        b, f = hw_bench(); cid = b.save("T1", cand("0C0010")); open_hw(b); b.call("POST", "session/arm", {"confirmations": ALL, "lease_s": 60})
        self.assertEqual(b.call("POST", "apply", {"candidate_id": cid, "bind_s": 7})["final"], "effective")
        au = b.call("GET", "capabilities")["authorization"]; sent = au["run_sentence"]
        self.assertEqual((au["placeholder"], au["operational"]), (False, True))
        for part in ("aircraft-off", "T1", "22e04745d1647f73", "7 s computer bind"):
            self.assertIn(part, sent)
        r = b.call("POST", "experiment/start", {"candidate_id": cid, "authorization_text": W.PLACEHOLDER_SENTENCE.format(cid=cid)})
        self.assertEqual((r["ok"], r["error"]["code"]), (False, "AUTHORIZATION_REQUIRED"))
        rid = b.call("POST", "experiment/start", {"candidate_id": cid, "authorization_text": sent})["run_id"]
        b.call("POST", "experiment/stop", {"run_id": rid})
        runs = H._WB["impl"].root / "runs"
        rec_b = (runs / (rid + ".json")).read_bytes(); rec = json.loads(rec_b)
        self.assertEqual((rec["hardware"], rec["port"], rec["format"]), (True, PORT, "rc-lab-run/hardware"))
        self.assertEqual(rec["authorization_record"]["plan_sha256"], json.loads(b.rec.read_text())["plan"]["sha256"])
        self.assertTrue(rec["authorization_record"]["sha256"])
        # CF-44: bytes, not text: no CR anywhere, and every SHA-256 verifies outside the app
        side = (runs / (rid + ".sha256")).read_bytes()
        self.assertNotIn(b"\r", rec_b + side); self.assertEqual(side.split()[0].decode(), hashlib.sha256(rec_b).hexdigest())
        usb_b = (runs / rec["usb_capture"]["file"]).read_bytes()
        self.assertNotIn(b"\r\n", usb_b.replace(b"\\r\\n", b"")); self.assertEqual(hashlib.sha256(usb_b).hexdigest(), rec["usb_capture"]["sha256"])
        dirs = {json.loads(l)["dir"] for l in usb_b.decode().splitlines()}
        self.assertEqual(dirs, {"tx", "rx"})


class AircraftState(unittest.TestCase):
    """The aircraft state comes from the record (or its plan): the sentence, the step and the definition id follow it."""
    def run_with(self, state):
        b, f = hw_bench(aircraft=state); cid = b.save("T1", cand("0C0010")); r = open_hw(b)
        self.assertTrue(r["ok"], r.get("error")); b.call("POST", "session/arm", {"confirmations": ALL, "lease_s": 60})
        self.assertEqual(b.call("POST", "apply", {"candidate_id": cid})["final"], "effective")
        au = b.call("GET", "capabilities")["authorization"]
        self.assertTrue(au["run_sentence"].startswith(f"I authorize this aircraft-{state} run of configuration T1"), au["run_sentence"])
        self.assertEqual((au["aircraft_state"], au["definition_id"]), (state, f"aircraft-{state}-observation"))
        bad = au["run_sentence"].replace(f"aircraft-{state}", "aircraft-off" if state != "off" else "aircraft-on")
        self.assertEqual(b.call("POST", "experiment/start", {"candidate_id": cid, "authorization_text": bad})["error"]["code"], "AUTHORIZATION_REQUIRED")
        x = b.call("POST", "experiment/start", {"candidate_id": cid, "authorization_text": au["run_sentence"], "definition_id": "aircraft-off-observation"})
        self.assertTrue(x["ok"], x.get("error")); self.assertIn(f"Aircraft {state}", x["steps"][0]["text"])
        b.call("POST", "experiment/stop", {"run_id": x["run_id"]})
        rec = b.call("GET", "evidence/" + x["run_id"])["run"]
        self.assertEqual((rec["definition_id"], rec["aircraft_state"]), (f"aircraft-{state}-observation", state))

    def test_aircraft_off(self):
        self.run_with("off")

    def test_another_state(self):
        self.run_with("on-restrained")

    def test_without_a_state_a_real_port_is_refused(self):
        b, f = hw_bench(aircraft=None); r = open_hw(b)
        self.assertEqual((r["ok"], r["error"]["kind"], r["error"]["rule"]), (False, "record", "aircraft-state")); self.assertEqual(f.opened, [])
        self.assertTrue(b.call("POST", "session/open", {"mode": "serial", "port": "virtual"})["ok"])   # the virtual port needs none

    def test_from_the_plan_and_a_contradiction(self):
        import hashlib as _h
        b, f = hw_bench(aircraft=None); plan = json.loads((b.d / "plan.json").read_text()); plan["aircraft_state"] = "off"
        data = json.dumps(plan).encode(); (b.d / "plan.json").write_bytes(data)
        rec = json.loads(b.rec.read_text()); rec["plan"]["sha256"] = _h.sha256(data).hexdigest(); b.rec.write_text(json.dumps(rec))
        self.assertEqual(b.call("GET", "authorization")["loaded"], True)
        r = open_hw(b); self.assertTrue(r["ok"], r.get("error")); self.assertEqual(b.call("GET", "capabilities")["authorization"]["aircraft_state"], "off")
        rec["aircraft_state"] = "on-restrained"; rec["session"]["id"] = "other-session"; b.rec.write_text(json.dumps(rec))
        r = b.call("POST", "session/open", {"mode": "serial", "port": "/dev/ttyTEST8"})
        self.assertEqual((r["ok"], r["error"]["rule"]), (False, "aircraft-state"))


class StartWithoutEmulator(unittest.TestCase):
    def test_no_unicorn_and_no_nm(self):
        code = textwrap.dedent(f"""
            import sys, os, json, tempfile
            class Block:
                def find_spec(self, name, path=None, target=None):
                    if name.split(".")[0] in ("unicorn", "elftools"):
                        raise ImportError(f"No module named {{name!r}}", name=name)
            sys.meta_path.insert(0, Block())
            os.environ["NM"] = "/nonexistent/arm-none-eabi-nm"; os.environ["WORKBENCH_DIR"] = tempfile.mkdtemp(); os.environ.pop("RC_LAB_AUTHORIZATION", None)
            sys.path.insert(0, {str(HERE.parent / 'backend')!r})
            import workbench_http as H
            out = {{}}
            out["ports"] = H.handle("GET", "/api/workbench/ports").get("ok")
            r = H.handle("POST", "/api/workbench/session/open", {{"mode": "serial", "port": "/dev/ttyACM0"}}); out["real"] = r["error"]["rule"]
            r = H.handle("POST", "/api/workbench/session/open", {{"mode": "emulated"}}); out["emu"] = r["error"]
            out["loaded"] = "unicorn" in sys.modules
            print(json.dumps(out))
        """)
        p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
        out = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertTrue(out["ports"]); self.assertEqual(out["real"], "no-record"); self.assertFalse(out["loaded"])
        self.assertEqual(out["emu"]["code"], "EMULATOR_NOT_INSTALLED"); self.assertIn("requirements-emulator.txt", out["emu"]["message"]); self.assertNotIn("arm-none-eabi-nm", out["emu"]["message"])


if __name__ == "__main__":
    unittest.main()
