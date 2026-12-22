#!/usr/bin/env python3
"""Experiment Workbench backend, `emulated` mode (milestone-e/GUI_BACKEND_INTERFACE.md).

The firmware is the COMPILED Milestone E image (default: the final e1, fw=p51r2e3,
hopdiag-usb-audit/fw/images/milestone-e-e3/firmware.elf.xz; override with WORKBENCH_FIRMWARE_ELF=<elf or elf.xz>)
executed in Unicorn by takeover/verification/usbctl3_emu.py, with the radio (Update_All/protocol_init) and the USB CDC
boundary modelled. Nothing here is hardware: every response says `mode: "emulated"`, `hardware: false`, and names the
image actually loaded (its SHA-256 is computed at load, never written into this code). `serial` is refused.

Everything the GUI sees as firmware behaviour comes from the image: the SET/VALIDATE/APPLY transaction on the wire, the
restart, the CFG readback, revocations (REVOKED_* notices) and the lease and link watchdogs. Expected values come from
the independent derivation (candidates.py), never from the firmware. Radio-side and USB events (C-12) are raised in the
emulated radio and USB models, and the firmware reacts to them as on hardware.

Emulated time follows the wall clock (the firmware's millis), advanced at each request in steps of at most 500 ms; while
the computer holds control the backend sends PING at every step, as a host must (link watchdog 2 s).
"""
from __future__ import annotations

import copy
import hashlib
import json
import lzma
import os
import re
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _p in (HERE, HERE.parent / "reference", HERE.parent / "tests", ROOT / "takeover" / "verification"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
import candidates as C                      # noqa: E402
import authorization as A                   # noqa: E402  (G-5: the gate in front of the module link)
import module_link as ML                    # noqa: E402  (G-5: the connection, through p51ctl_link.Link)

# ------------------------------------------------------------------ protocol-1 reply lines (no emulator needed)
def _code(line):
    return line.split(",")[3] if line else None


def _ok(line):
    return bool(line) and line.split(",")[2] == "OK"


def _field(line, k):
    for kv in (line or "").rpartition("*")[0].split(",")[4:]:
        if kv.startswith(k + "="):
            return kv.split("=", 1)[1]
    return None


EMULATOR_MISSING = ("the emulated mode needs the Python packages listed in requirements-emulator.txt (unicorn and pyelftools); "
                    "install them with: python -m pip install --require-hashes -r requirements-emulator.txt. "
                    "A session on the module's real port needs none of them")


def _emu():
    """The emulated module, loaded only when an emulated or virtual-port session is opened (G-10, CF-42)."""
    try:
        import emulated_module                  # noqa: PLC0415
    except ImportError as e:
        raise Err(503, "EMULATOR_NOT_INSTALLED", f"{EMULATOR_MISSING} ({e.name or e} is missing)", recoverable=False)
    return emulated_module


def __getattr__(name):                          # W.EmulatedModule, W.Radio, ... for tests and tools, loaded on first use
    if name in ("EmulatedModule", "FastBoard", "Radio", "Board", "frame", "NM", "STEP_MS"):
        return getattr(_emu(), name)
    raise AttributeError(name)


# G-10: the words the page shows when a real port can't be used (the adapter's codes, p51ctl_link.PORT_CODES)
PORT_WORDS = {"PORT_BUSY": "{port} is in use by another program (or this user may not open it). Close the other program, then open the session again.",
              "PORT_NOT_FOUND": "There is no port {port} on this computer. Check the cable and the port list, then choose again.",
              "PORT_LOST": "{port} went away or failed. The session has ended; plug the module back in and open a new session.",
              "PORT_TIMEOUT": "{port} did not take what was written in time."}
OTHER_PORT_HOLDERS = []          # callables of the embedding app: the ports its other workflows hold ("*": some port, unknown which)
WORKBENCH_PORTS = set()          # the real ports the Workbench holds now; the app's other workflows look here first
KEEPALIVE_S = 0.4                # PING period on a real port while the backend has control (link watchdog 2 s); never RENEW
# which stored images are accepted, and how (shown with the image instead of its provenance file's words, 0028)
IMAGE_STATUS = {"22e04745d1647f73c186cbda8ecd6a1efb98f66b64516ce9b9c463ad868cecd0":
                "accepted as software, in emulation (V-12); never validated on hardware (its file names still read SUBMITTED, HW_UNVALIDATED)"}

API = "workbench/1"
MODE = "emulated"
OBS_KINDS = ("binding_confirmed", "control_response", "no_response", "aircraft_led", "note")
CONFIRM = ("P", "M", "R", "F")
PLACEHOLDER_SENTENCE = "I authorize this aircraft-off run of {cid}"     # C-3: placeholder; operational wording is a hardware-gate decision


def atomic_write(path, text, exclusive=False):
    """Write a whole file or nothing: a reader never sees half a record. With exclusive=True an existing file is never
    replaced (a sealed run never changes); the link fails instead."""
    path = Path(path)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    with open(tmp, "wb") as f:                  # bytes, so the file is the same on Windows and Linux (CF-44)
        f.write(text.encode("utf-8") if isinstance(text, str) else text); f.flush(); os.fsync(f.fileno())
    try:
        if exclusive:
            os.link(tmp, path)
        else:
            os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()
EVENTS = ("radio_tx_change", "radio_bind", "usb_loss", "lease_expiry")
# G-9: the final e1 (fw=p51r2e3, accepted V-12) is the default image and the link's image. The development builds
# stay selectable by name.
DEFAULT_IMAGE = ROOT / "hopdiag-usb-audit/fw/images/milestone-e-e3/firmware.elf.xz"
DEFAULT_IMAGE_NAME = "e3"
# session/open {image}: the stored images a session may emulate, by name (no free paths). WORKBENCH_FIRMWARE_ELF
# replaces the default; it is how a rebuilt image is loaded without a code change.
IMAGES = {"e3": DEFAULT_IMAGE, "e1": ROOT / "hopdiag-usb-audit/fw/images/development/e1/firmware.elf.xz",
          "e2": ROOT / "hopdiag-usb-audit/fw/images/development/e2/firmware.elf.xz",
          "c4": ROOT / "hopdiag-usb-audit/fw/images/ctl-on-c4/firmware.elf.xz"}
LOCK = threading.RLock()


def utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


class Err(Exception):
    def __init__(self, status, code, message, recoverable=True, field=None, kind=None, rule=None):
        super().__init__(message)
        self.status, self.code, self.message, self.recoverable, self.field = status, code, message, recoverable, field
        self.kind, self.rule = kind, rule                      # G-5: firmware_ceiling | stage_policy | session_authorization | record


def refused(r):
    """authorization.Refused -> Err, keeping its kind and rule."""
    return Err(r.status, r.code, r.message, kind=r.kind, rule=r.rule)


# ------------------------------------------------------------------------------------------------------- the image
def load_image(name=None):
    """(elf path, image description). The binary's SHA-256 is computed from the .bin next to the ELF archive when present."""
    if name is not None and name not in IMAGES:
        raise Err(400, "SYNTAX", "image must be one of " + ", ".join(IMAGES))
    src = Path(IMAGES[name]) if name else Path(os.environ.get("WORKBENCH_FIRMWARE_ELF") or DEFAULT_IMAGE)
    if not src.is_file():
        raise Err(503, "IMAGE_MISSING", f"firmware image not found: {src}", recoverable=False)
    raw = src.read_bytes()
    elf_bytes = lzma.decompress(raw) if src.suffix == ".xz" else raw
    out = Path(tempfile.gettempdir()) / f"workbench-{sha256_bytes(elf_bytes)[:16]}.elf"
    if not out.exists():
        out.write_bytes(elf_bytes)
    bins = sorted(src.parent.glob("*.bin"))
    prov = src.parent / "BENCH_PROVENANCE.json"
    desc = {"name": name or ("env" if os.environ.get("WORKBENCH_FIRMWARE_ELF") else DEFAULT_IMAGE_NAME), "elf": str(src.relative_to(ROOT)) if src.is_relative_to(ROOT) else str(src),
            "elf_sha256": sha256_bytes(elf_bytes),
            "binary": bins[0].name if bins else None, "binary_sha256": sha256_bytes(bins[0].read_bytes()) if bins else None,
            "provenance": json.loads(prov.read_text()) .get("label") if prov.is_file() else None}
    return str(out), desc


# ------------------------------------------------------------------------------------------------------- the module
def parse_kv(code):
    return dict(p.split("=", 1) for p in code.split(";")[1:] if "=" in p)


# ------------------------------------------------------------------------------------------------------- the backend
class Workbench:
    def __init__(self, root=None):
        self.root = Path(root or os.environ.get("WORKBENCH_DIR") or (Path.home() / ".rc-protocol-lab" / "workbench"))
        (self.root / "candidates").mkdir(parents=True, exist_ok=True)
        (self.root / "runs").mkdir(parents=True, exist_ok=True)
        self.s = None; self.gen = 0; self.t0 = time.monotonic()
        self.serial_factory = None                   # tests: a stand-in for serial.Serial (the real-port path, offline)
        self.last_close = None                       # how the last session ended: port, STOP confirmed or not
        self._stop_pending = 0                       # STOP goes ahead of everything waiting for the module (G-10 point 5)
        self._ka = None
        import atexit  # noqa: PLC0415
        atexit.register(self.shutdown)

    def shutdown(self):
        """When the program ends: STOP first if the backend has control, then free the port (G-10 point 6). Only a real port
        needs it; an emulated module ends with the process (and its emulator may already be torn down at exit)."""
        with LOCK:
            if self.s and self.s.get("hardware"):
                self._end_session("the program ended")

    def ports_held_elsewhere(self):
        held = set()
        for f in OTHER_PORT_HOLDERS:
            try:
                held |= set(f() or ())
            except Exception:
                pass
        return held

    def port_list(self):
        """The operating system's serial ports (irx4/ports.py), with what each could be. No port is opened while listing."""
        sys.path.insert(0, str(ROOT / "hopdiag-ng" / "host" / "irx4"))
        import ports as PO  # noqa: PLC0415
        try:
            inv = PO.inventory()
        except Exception as e:                                 # no pyserial and no copy: say so, list nothing
            return {"ports": [], "opened": 0, "error": f"the port list is not available: {e}"}
        other = self.ports_held_elsewhere()
        out = []
        for x in inv:
            dno = str(x.get("caution", "")).lower().startswith("do not open")
            busy = x["port"] in WORKBENCH_PORTS and "the Workbench has it open" or (x["port"] in other or "*" in other) and "another part of this application may have it open" or None
            out.append(dict(x, do_not_open=dno, in_use=busy, choosable=not dno))
        return {"ports": out, "opened": 0, "note": "listed from the operating system's device list; no port was opened"}

    def authorization_status(self):
        """Which record is loaded (G-10 point 2), checked as a whole; nothing is sent."""
        path = A.record_path()
        if path is None:
            return {"loaded": False, "note": "no authorization record is given (--authorization or RC_LAB_AUTHORIZATION): serial sessions are refused"}
        try:
            a = A.load()
        except A.Refused as r:
            return {"loaded": False, "file": Path(path).name, "refused": r.as_error()}
        rec = a["record"]
        return {"loaded": True, "file": a["file"], "sha256": a["sha256"], "test": a["test"], "fw": rec["fw"], "image_sha256": rec["image_sha256"],
                "session": rec["session"]["id"], "not_after_utc": rec["session"]["not_after_utc"], "configurations": rec["configurations"],
                "bind_s": rec.get("bind_s"), "opens": "the virtual port only (a test record)" if a["test"] else "a real port, once"}

    # ---------------------------------------------------------------- keep-alive on a real port (G-10 point 5)
    def _start_keepalive(self):
        s = self.s
        def run():
            while True:
                time.sleep(KEEPALIVE_S)
                if self.s is not s or s["connection"] != "open":
                    return                                     # that session has ended
                if s["ownership"] != "computer" or self._stop_pending:
                    continue
                with LOCK:
                    if self.s is not s or s["connection"] != "open" or s["ownership"] != "computer" or self._stop_pending:
                        continue
                    try:
                        s["m"].ping(); s["m"].link.pump(0)
                        self._sync_notices_only()              # a lease that ends, a revocation: seen without a browser
                    except OSError as e:
                        self._transport_lost(e)
                        return
        self._ka = threading.Thread(target=run, name=f"keepalive-{s['session_id']}", daemon=True)
        self._ka.start()

    def ms(self):
        return int((time.monotonic() - self.t0) * 1000)

    # ---------------------------------------------------------------- candidates (host side, as the fixture)
    @staticmethod
    def view(c):
        """C.derived plus two presentation helpers for the GUI: the rule's own values (what an override replaces) and the
        IDENT record the firmware logger writes for this configuration."""
        d = C.derived(c)
        plain = copy.deepcopy(c); plain["overrides"] = {"crc": None, "row": None, "order": None, "hops": None}
        rule = C.derived(plain)
        a, h = bytes.fromhex(d["address"]), d["hops"]
        d["rule_defaults"] = {"crc": rule["address"][-2:], "row": rule["row"], "order": rule["order"], "hops": rule["hops"]}
        d["ident_record"] = {"id": (a[1] << 16) | (a[2] << 8) | a[3], "crc": a[4], "hops": (h[0] << 24) | (h[1] << 16) | (h[2] << 8) | h[3]}
        return d

    def references(self):
        out = []
        for n in range(10):
            c = C.reference_candidate(n)
            c["derived_as_candidate"] = C.derived(c); c["derived_as_preset"] = C.preset_expected(n); c["derived"] = self.view(c)
            out.append(c)
        return out

    def user_candidates(self):
        out = []
        for f in sorted((self.root / "candidates").glob("*.json")):
            c = json.loads(f.read_text(encoding="utf-8"))
            if not C.validate(c):
                c["derived_as_candidate"] = C.derived(c); c["derived"] = self.view(c)
            out.append(c)
        return out

    def find(self, cid):
        for c in self.references() + self.user_candidates():
            if c["candidate_id"] == cid:
                return {k: v for k, v in c.items() if not k.startswith("derived")}
        raise Err(404, "UNKNOWN_CANDIDATE", f"no candidate {cid}")

    def _new_id(self, ident):
        n = len(list((self.root / "candidates").glob("*.json"))) + 1
        while (self.root / "candidates" / f"cand-{ident}-{n:02d}.json").exists():
            n += 1
        return f"cand-{ident}-{n:02d}"

    def store_candidate(self, body):
        if body.get("duplicate_of"):
            src = self.find(body["duplicate_of"])
            c = C.duplicate(src, self._new_id(src["identity"]["id"].upper()), str(body.get("label") or "")[:120] or None)
        else:
            c = {k: v for k, v in dict(body.get("candidate") or {}).items() if not k.startswith("derived")}
            if c.get("immutable") or str(c.get("candidate_id", "")).startswith("ref-"):
                raise Err(400, "IMMUTABLE", "reference candidates cannot be changed; duplicate one")
            c.setdefault("format", C.FORMAT); c.setdefault("protocol", "sgf22-f35"); c.setdefault("aircraft_family", "unknown")
            c.setdefault("origin", {"kind": "new"}); c["immutable"] = False
            errs = C.validate(c)
            if errs:
                raise Err(422, errs[0]["code"], errs[0]["message"], field=errs[0]["field"])
            c["candidate_id"] = self._new_id(c["identity"]["id"].upper())
        c["revision"] = {"created_utc": utc()}
        atomic_write(self.root / "candidates" / (c["candidate_id"] + ".json"), json.dumps(c, indent=1, sort_keys=True))
        c["derived_as_candidate"] = C.derived(c)
        return c

    # ---------------------------------------------------------------- session
    def _instrument(self):
        """What the session talks to (G-10 point 8). A real port is labelled hardware, with its name and what the module
        itself reported; nothing here says that anything is validated on hardware."""
        s = self.s; img = s["image"]; status = IMAGE_STATUS.get(img.get("binary_sha256") or "", f"{img.get('name')} build; not accepted")
        if s.get("hardware"):
            return {"role": "primary", "port": s["port"], "transport": "usb-serial", "fw": s["fw"], "firmware_sha256": None,
                    "image": img, "record_image_sha256": s["auth"]["record"]["image_sha256"],
                    "classification": f"the module on {s['port']}: it reports fw={s['fw']}. The image it runs can't be read over USB; the "
                                      f"record names {s['auth']['record']['image_sha256'][:16]}…, the image {status}. Nothing here is validated on hardware."}
        return {"role": "primary", "port": None, "transport": "virtual-port" if s.get("auth") else "emulated", "fw": s["fw"],
                "firmware_sha256": img["binary_sha256"], "image": img,
                "classification": f"emulated compiled image {img.get('name')} (fw={s['fw']}), {status}; it runs in the emulator, not on a module"}

    def _run_sentence(self):
        """G-10 point 3: with a record, the sentence names the aircraft state (from the record or its plan), the image, the
        configuration and the bind time.
        Without one (emulation), the placeholder of C-3."""
        s = self.s; tx = s["transaction"] or {}
        if not s.get("hardware"):                              # emulation and the virtual port keep the placeholder (no real run)
            return PLACEHOLDER_SENTENCE.format(cid=tx.get("candidate_id") or "{cid}") if tx.get("candidate_id") else PLACEHOLDER_SENTENCE
        if not tx.get("authorized") or tx.get("final") != "effective":
            return None
        bind = (tx.get("bind") or {}).get("requested_s")
        return (f"I authorize this aircraft-{A.aircraft_state(s['auth'])} run of configuration {tx['authorized']['configuration']} ({tx['candidate_id']}) "
                f"on image {s['auth']['record']['image_sha256'][:16]} (fw {s['fw']}), "
                + (f"with a {bind} s computer bind" if bind else "without a computer bind"))

    def _definition_id(self):
        """The run's definition id on a real port follows the authorized aircraft state (the first session: aircraft-off)."""
        return f"aircraft-{A.aircraft_state(self.s['auth'])}-observation"

    def _run_authorization(self):
        s = self.s
        if not s.get("hardware"):
            return {"run_sentence": PLACEHOLDER_SENTENCE, "placeholder": True, "operational": False}
        return {"run_sentence": self._run_sentence(), "placeholder": False, "operational": bool(s.get("hardware")),
                "names": ["aircraft state", "image", "configuration", "bind time"],
                "aircraft_state": A.aircraft_state(s["auth"]), "definition_id": self._definition_id(),
                "note": None if s.get("hardware") else "a test record on the virtual port: the sentence has its real form, the run is not operational"}

    def capabilities(self):
        if not self.s:
            return {"format": "rc-lab-capabilities/1", "source": "none", "instrument": None, "control": None,
                    "candidates": {"supported": False}, "observation": {"own_tx_log": False, "independent_rx": False},
                    "supplementary": [], "note": "No control session is open. Open one to read what the firmware says."}
        s = self.s; caps = s["caps"]
        sup = caps.get("cv") == "1"
        return {"format": "rc-lab-capabilities/1", "source": self.mode_now(), "session_id": s["session_id"], "generation": s["generation"],
                "authorization": self._run_authorization(),          # C-3; G-10 point 3 with a record
                "ceilings": A.ceilings(s["caps"]),                # firmware ceilings, read from CAPS (J-19); never the session policy
                "session_authorization": None if not s.get("auth") else {
                    "sha256": s["auth"]["sha256"], "file": s["auth"]["file"], "test": s["auth"]["test"], "fw": s["auth"]["record"]["fw"],
                    "session": s["auth"]["record"]["session"]["id"], "not_after_utc": s["auth"]["record"]["session"]["not_after_utc"],
                    "configurations": s["auth"]["record"]["configurations"], "presets": s["auth"]["record"].get("presets") or [],
                    "bind_s": s["auth"]["record"].get("bind_s"), "plan_sha256": s["auth"]["record"]["plan"]["sha256"]},
                "instrument": self._instrument(),
                "control": {"protocol": int(caps.get("p", 0)), "presets": caps.get("pr"), "lease_max_s": A.lease_ceiling(caps)[0],
                            "link_ms": int(caps.get("lk", 0)), "commit_point": "restart", "verbs": s["verbs"],
                            "bind_window_max_s": A.ceilings(caps)["bind_s"]["value"] if sup else None},
                "candidates": {"supported": sup, "schema": 1 if sup else None, "bind_window_max_s": A.ceilings(caps)["bind_s"]["value"] if sup else None,
                               "fields": ["id", "a0", "crc", "row", "ord", "hop", "a1", "grid", "lis", "cold", "rc"] if sup else [],
                               "readback": "CFG" if "CFG" in s["verbs"] else None, "digest": "fnv1a32-effective-v1" if sup else None},
                "observation": {"own_tx_log": True, "independent_rx": False}, "supplementary": []}

    def _readback(self, why):
        line = self.s["m"].cmd("CFG")
        if not line or not _ok(line):
            return None
        rb = C.parse_cfg(_code(line))
        if rb is None:
            return None
        rb["fw_epoch"] = int(_field(line, "e") or 0); rb["basis"] = f"CFG ({why})"
        return rb

    def open(self, body):
        mode = body.get("mode", MODE)
        auth = None
        port = body.get("port", "virtual")
        if mode == "serial":
            # G-5, G-10: refused by default. Only an authorization record from Joseph opens it; no flag and no click replaces
            # it. "virtual" is the emulated module behind the link; any other name is a real port, chosen by the operator.
            if not isinstance(port, str) or not port.strip():
                raise Err(400, "PORT_NOT_FOUND", "name the port to open: choose one from the list", kind="syntax", rule="port")
            # only the exact word "virtual" is the emulated module; any other name is a real port, as the operator chose it
            try:
                auth = A.load()
            except A.Refused as r:
                raise refused(r)
        elif mode == "fixture":
            raise Err(400, "FIXTURE_IS_GUI_SIDE", "fixture responses are the GUI's own conformance double (HDNG_WORKBENCH_FIXTURE=1)")
        elif mode != MODE:
            raise Err(400, "SYNTAX", "mode must be emulated or serial")
        real = auth is not None and port != "virtual"
        if real and body.get("image") not in (None, DEFAULT_IMAGE_NAME):
            raise Err(400, "SYNTAX", "a real port is opened for the accepted image only; development builds run emulated", rule="image")
        elf, image = load_image(body.get("image") or (DEFAULT_IMAGE_NAME if auth else None))   # G-9: the link's image is the final e1
        uses = self.root / "authorization_uses.json"
        held = self.ports_held_elsewhere() if real else set()
        if real and (port in held or "*" in held):             # G-10 point 6: one owner of a port in this application
            raise Err(409, "PORT_BUSY", f"{port} may be in use by another workflow of this application; stop it there first", rule="port")
        if auth is not None:                                   # LK-01: all that needs no module, before the port is touched;
            try:                                               # a refusal here changes nothing (LK-06)
                A.check_before_open(auth, image.get("binary_sha256"), uses, real_port=real)
            except A.Refused as r:
                raise refused(r)
        # from here on the earlier session ends, whatever happens to the new one
        self._end_session("connection boundary: a new session was requested")
        if real:                                               # G-10: the module's real port, through the primary's adapter
            try:
                t = ML.L.SerialTransport(port, serial_factory=self.serial_factory)
            except ML.L.PortError as e:
                raise Err(409, e.code, PORT_WORDS.get(e.code, str(e)).format(port=port), rule="port")
            sid = f"hw-{int(time.time()) % 100000}-{self.gen + 1}"
            m = ML.LinkModule(None, expect_fw=auth["record"]["fw"], transport=ML.Capture(t, self.root / "usb" / f"{sid}.jsonl"))
        else:
            m = _emu().EmulatedModule(elf, edgetx_rx=int(body.get("edgetx_rx", 0)))
        if auth is not None:                                   # the serial session talks through p51ctl_link.Link
            if not real:
                m = ML.LinkModule(m, expect_fw=auth["record"]["fw"])
            try:
                info = m.open()
                fw_open, caps_open, verbs_open = info["fw"], parse_kv(info["caps"]["raw"]), list(info["verbs"])
                A.check_identity(auth, image.get("binary_sha256"), fw_open)   # the only check that needs the HELLO
            except A.Refused as r:
                m.close(); raise refused(r)
            except ML.L.FirmwareChanged as e:
                m.close(); raise Err(403, "FW_MISMATCH", str(e), kind="session_authorization", rule="fw")
            except (ML.L.FirmwareSuperseded, ML.L.ProtocolError, OSError) as e:
                m.close(); raise Err(502, "LINK_OPEN_FAILED", str(e), kind="session_authorization", rule="link")
        else:
            h = m.cmd("HELLO"); c = m.cmd("CAPS"); v = m.cmd("VERBS")
            if not (h and c and v):
                raise Err(502, "NO_REPLY", "the emulated module did not answer HELLO, CAPS and VERBS")
            fw_open, caps_open = _field(h, "fw"), parse_kv(_code(c))
            verbs_open = _code(v).split(";", 1)[1].split(".")
        self.gen += 1
        self.s = {"session_id": sid if real else f"em-{int(time.time()) % 100000}-{self.gen}", "generation": self.gen, "m": m, "image": image,
                  "fw": fw_open, "caps": caps_open, "verbs": verbs_open, "ownership": "radio", "lease_s": None,
                  "transaction": None, "run": None, "revoked": None, "connection": "open", "n_notices": 0,
                  "mode": "serial" if real else "serial-virtual" if auth else MODE, "hardware": real, "port": port if real else None,
                  "auth": auth}
        if auth is not None:
            A.mark_used(auth, uses, self.s["session_id"])     # one record, one session
        self.s["effective"] = self._readback("at open") if "CFG" in self.s["verbs"] else None
        if real:
            WORKBENCH_PORTS.add(port)
            self._start_keepalive()
        return {"session_id": self.s["session_id"], "generation": self.gen, "capabilities": self.capabilities(), "ownership": "radio",
                "image": image, "note": "a new session believes no earlier configuration: CFG was read at open"}

    def _end_session(self, reason):
        """End the current session completely (LK-05, LK-06): STOP first while the backend holds control, the open run
        sealed, the link closed. Afterwards there is no session, and the state says so ("closed")."""
        s = self.s
        if not s:
            return
        was_open = s["connection"] == "open"
        confirmed = None
        try:
            if was_open and (s["ownership"] in ("computer", "unconfirmed") or (s["transaction"] or {}).get("final") is None and s["transaction"]):
                confirmed = False
                line = s["m"].cmd("STOP"); s["m"].passes(4)
                confirmed = _code(line) == "STOPPED"
        except Exception:
            pass                                               # a port that is already gone can't take STOP; the firmware revokes at USB loss
        if s.get("run"):
            self._seal(s["run"], reason)
        if hasattr(s["m"], "close"):
            try:
                c2 = s["m"].close()                            # Link.close: STOP again if it still thinks it may be armed
                if c2 is not None:
                    confirmed = c2 if confirmed is None else (confirmed or c2)
            except Exception:
                confirmed = False if confirmed is None else confirmed
        if was_open:                                           # a session lost earlier has its note already
            self._closed_note(s, reason, confirmed)
        self.s = None

    def _closed_note(self, s, reason, confirmed):
        """What the page says after a session ended (G-10): the port is free; if STOP could not be confirmed, the module may
        stay under computer control until its own 2 s watchdog or the lease ends it."""
        m = s.get("m")
        try:
            freed = bool(m.port_freed()) if hasattr(m, "port_freed") else True
        except Exception:
            freed = False
        if freed:                                              # PB-01: a port that could not be closed stays listed as held
            WORKBENCH_PORTS.discard(s.get("port"))
        notes = []
        if confirmed is False:
            notes.append("STOP was not confirmed: the module may stay under computer control until its own 2 s link watchdog or its lease ends it.")
        if not freed:
            notes.append(f"The port {s.get('port')} could not be closed: another program may get PORT_BUSY until this application ends.")
        self.last_close = {"session_id": s["session_id"], "port": s.get("port"), "hardware": bool(s.get("hardware")), "reason": reason,
                           "stop_confirmed": confirmed, "utc": utc(), "port_freed": freed, "note": " ".join(notes) or None}

    def _transport_lost(self, e):
        """LK-04: the port failed (read or write raised). The connection ends as documented for a lost connection."""
        s = self.s
        if not s or s["connection"] != "open":
            return
        if s["run"]:
            self._seal(s["run"], "connection lost: the port failed")
        tx = s["transaction"]
        if tx and tx.get("final") is None:
            tx.update(final="unknown", error={"code": "CONNECTION_LOST", "message": "the port failed before the result was known", "recoverable": True})
        if tx and tx.get("final") == "effective" and not tx.get("revoked"):
            tx["revoked"] = {"reason": "REVOKED_USB", "utc": utc()}
        had_control = s["ownership"] in ("computer", "unconfirmed")
        s.update(connection="lost", ownership="radio", lease_s=None, revoked={"reason": "REVOKED_USB", "utc": utc(), "detail": f"{type(e).__name__}: {e}"},
                 effective=None)
        confirmed = None
        try:
            confirmed = s["m"].close()                         # STOP if it can still be sent; the port is freed in any case
        except Exception:
            confirmed = False
        if had_control and not confirmed:
            confirmed = False                                  # control was held and no STOPPED came back
        self._closed_note(s, "connection lost: the port failed", confirmed)

    def mode_now(self):
        return (self.s or {}).get("mode") or MODE

    def hardware_now(self):
        """True only with a real port open. This build opens none."""
        return bool((self.s or {}).get("hardware"))

    def need(self, armed=False):
        if not self.s:
            raise Err(409, "NO_SESSION", "open a session first")
        if self.s["connection"] != "open":
            raise Err(409, "CONNECTION_LOST", "the connection was lost: open a new session (HELLO) and read back")
        if armed and self.s["ownership"] != "computer":
            raise Err(409, "NOT_ARMED", "arm this run first (per-run authorization)")

    def _sync(self):
        """Advance the firmware to now, then fold its unsolicited notices into the session state (C-13)."""
        s = self.s
        if not s or s["connection"] != "open":
            return
        m = s["m"]
        m.advance(lambda: s["ownership"] == "computer")
        for code, line in m.notices[s["n_notices"]:]:
            if code.startswith("REVOKED_"):
                self._revoked(code)
        s["n_notices"] = len(m.notices)

    # ---------------------------------------------------------------- run continuity (PG-1)
    # A run is complete evidence for a configuration only if that configuration stayed in effect, without a break, from the
    # run's start to its end. Anything that ends or replaces it ends the transaction's effectiveness and interrupts an open
    # run; the record is kept and labelled, never dropped. The backend enforces this itself, whatever the client does.
    def _end_config(self, reason):
        """The running configuration was ended or replaced by the host (STOP, restore, a new APPLY)."""
        s = self.s
        tx = s["transaction"]
        if tx and tx.get("final") == "effective" and not tx.get("revoked"):
            tx["revoked"] = {"reason": reason, "utc": utc()}
        if s["run"]:
            self._seal(s["run"], f"interrupted: {reason}")

    def _cfg_now(self):
        """What the firmware runs at this moment: (source, digest, bind context, epoch), from a CFG read now."""
        if not self.s or self.s["connection"] != "open" or "CFG" not in self.s["verbs"]:
            return None
        rb = self._readback("now")
        return None if rb is None else {"src": rb["src"], "digest": rb["digest"], "bind_context": rb["bind_context"], "fw_epoch": rb["fw_epoch"]}

    def _revoked(self, reason):
        s = self.s
        was = s.pop("stop_unconfirmed", None)                  # the module itself says control has ended
        if was:                                                # ... after a STOP it never confirmed: both stay said
            s["stop_unconfirmed_ended"] = {"since_utc": was["since_utc"], "ended_by": reason, "utc": utc(),
                                           "note": f"STOP CONTROL was not confirmed by the module; computer control ended afterwards "
                                                   f"by the module's own {reason}."}
        s.update(ownership="radio", lease_s=None, revoked={"reason": reason, "utc": utc()})
        tx = s["transaction"]
        if tx and tx.get("final") == "effective":
            tx["revoked"] = s["revoked"]
        s["m"].passes(4)                                     # the revert restart, if one is owed
        if "CFG" in s["verbs"]:
            s["effective"] = self._readback(f"after {reason}")
        if s["run"]:
            self._seal(s["run"], f"revoked: {reason}")

    def arm(self, body):
        self._sync(); self.need()
        if self.s.get("auth"):                                 # before arming: the module's fw= identity and the record's end
            try:
                A.check_identity(self.s["auth"], self.s["image"].get("binary_sha256"), self.s["fw"])
                A.check_live(self.s["auth"])
            except A.Refused as r:
                raise refused(r)
        conf = body.get("confirmations") or {}
        if set(conf) != set(CONFIRM) or not all(conf[k] is True for k in CONFIRM):
            raise Err(422, "PREREQ_MISSING", "all four physical confirmations P, M, R and F are required for this run")
        lease = body.get("lease_s")
        lmax, lsrc = A.lease_ceiling(self.s["caps"])          # LK-07: the firmware's ceiling, read from the module
        if not (isinstance(lease, int) and not isinstance(lease, bool) and lease >= 1):
            raise Err(422, "LEASE_RANGE", "lease_s must be a whole number of seconds, at least 1", field="lease_s", kind="syntax", rule="lease_s")
        if lease > lmax:
            raise Err(422, "LEASE_OVER_CEILING", f"a lease of {lease} s is over the firmware's {lmax} s ({lsrc})", field="lease_s",
                      kind="firmware_ceiling", rule="lm")
        line = self.s["m"].cmd(f"ARM wb{self.gen} {lease} PMRF")
        code = _code(line)
        if not _ok(line):
            raise Err(409, code or "NO_REPLY", f"the firmware refused ARM: {code}")
        self.s.update(ownership="computer", lease_s=lease, revoked=None)
        self.s.pop("stop_unconfirmed_ended", None)
        self.s["n_notices"] = len(self.s["m"].notices)
        return {"ownership": "computer", "lease_s": lease, "firmware": code}

    # ---------------------------------------------------------------- the transaction
    def apply(self, body):
        self._sync(); self.need(armed=True)
        s = self.s; m = s["m"]; caps = self.capabilities()
        c = self.find(str(body.get("candidate_id", "")))
        bind_s = body.get("bind_s")
        t = self.ms()
        tx = {"transaction_id": f"tx-{t % 100000:05d}", "candidate_id": c["candidate_id"], "session_id": s["session_id"],
              "generation": s["generation"], "states": [], "readback": None, "expected": None, "mismatch": None, "error": None,
              "final": None, "basis_source": self.mode_now(), "bind": {"requested_s": bind_s, "context": None}}
        s["transaction"] = tx

        def st(state, basis):
            tx["states"].append({"state": state, "basis": basis, "host_ms": self.ms()})

        def end(final, code=None, message=None):
            tx["final"] = final
            if code:
                tx["error"] = {"code": code, "message": message or code, "recoverable": True}
            return tx
        if not caps["candidates"]["supported"]:
            return end("refused", "SYNTAX", f"{s['fw']} has no runtime candidates (CAPS without cv=1)")
        bmax = A.ceilings(s["caps"])["bind_s"]                 # LK-07: the firmware's ceiling, read from the module (CAPS bw)
        if bind_s is not None and not (isinstance(bind_s, int) and not isinstance(bind_s, bool) and bind_s >= 1):
            tx["error"] = {"code": "SYNTAX", "message": "the bind window must be a whole number of seconds, at least 1", "recoverable": True,
                           "field": "bind_s", "kind": "syntax", "rule": "bind_s"}
            return end("refused")
        if bind_s is not None and bind_s > bmax["value"]:
            tx["error"] = {"code": "BIND_OVER_CEILING", "message": f"a computer bind of {bind_s} s is over the firmware's {bmax['value']} s ({bmax['source']})",
                           "recoverable": True, "field": "bind_s", "kind": "firmware_ceiling", "rule": "bw"}
            return end("refused")
        d = C.derived(c)
        if s.get("auth"):                                      # G-5: the whole gate, before the first line goes to the module
            try:
                tx["authorized"] = A.check_request(s["auth"], s["caps"], c, d, bind_s)
            except A.Refused as r:
                tx["error"] = r.as_error()
                return end("refused")
        tx.update(candidate_hash=d["candidate_hash"],
                  expected={"src": "CU", "digest": d["expected_digest"], "address": d["address"], "hops": d["hops"],
                            "row": d["row"], "order": d["order"], "a1_count": d["a1_count"], "flags": d["flags"],
                            "bind_context": 1 if bind_s else 0})
        for w in C.wire(c):                                   # the whole candidate, every field explicit
            line = m.cmd(w)
            if _code(line) != "REQUESTED_CU":
                return end("refused", _code(line) or "NO_REPLY", f"{w}: {_code(line)}")
        st("requested", f"REQUESTED_CU ({len(C.wire(c))} SET lines)")
        line = m.cmd("VALIDATE"); code = _code(line) or "NO_REPLY"
        if not code.startswith("PENDING_CU_"):
            return end("refused", code, f"VALIDATE: {code}")
        fh = code.rsplit("_", 1)[1]
        if fh != d["candidate_hash"]:
            return end("refused", "HASH_MISMATCH", f"firmware pending hash {fh} differs from host hash {d['candidate_hash']}")
        st("validated", f"PENDING_CU_{fh} equals host hash {d['candidate_hash']}"); st("pending", "firmware pending hash")
        n0 = len(m.notices)
        if s.get("auth"):                                      # and again before APPLY
            try:
                A.check_request(s["auth"], s["caps"], c, d, bind_s)
            except A.Refused as r:
                tx["error"] = r.as_error()
                return end("refused")
        line = m.cmd(f"APPLY {fh}" + (f" BIND {bind_s}" if bind_s else ""), passes=0)
        code = _code(line) or "NO_REPLY"
        if code.startswith("APPLIED_CU") and s["run"]:        # PG-1: the firmware accepted a new configuration; a refused
            self._seal(s["run"], f"interrupted: REPLACED by {c['candidate_id']}")   # APPLY changes nothing, the run goes on
        if not code.startswith("APPLIED_CU"):
            if code == "BIND_ACTIVE":
                return end("refused", code, "a bind is in progress (a computer-initiated bind lasts its window while the aircraft "
                                            "does not answer); retry after state.bind_until_host_ms")
            return end("refused", code, f"APPLY: {code}")
        st("staged", code)
        s["bind_until_host_ms"] = self.ms() + 1000 * bind_s if bind_s else None
        for _ in range(12):                                    # to the commit point: the protocol restart
            m.passes(1)
            rev = [c_ for c_, _l in m.notices[n0:] if c_.startswith("REVOKED_")]
            if rev:
                s["n_notices"] = len(m.notices) - len(rev)
                self._sync_notices_only()
                return end("cancelled", rev[0], f"{rev[0]} before the commit point")
            stl = m.cmd("STATUS")
            kv = parse_kv(_code(stl) or "")
            if kv.get("act") == "RXCU" and kv.get("rst") == "0":
                st("applied", f"STATUS act=RXCU after restart (e={_field(stl, 'e')})")
                break
        else:
            return end("unknown", "NO_COMMIT", "the restart was not observed")
        rb = self._readback("after the restart")
        if rb is None:
            return end("unknown", "NO_READBACK", "no CFG since the last restart")
        tx["readback"] = rb; tx["bind"]["context"] = rb["bind_context"]
        mism = [k for k, ek in (("address", "address"), ("hops", "hops"), ("digest", "expected_digest")) if rb[k] != d[ek]]
        if rb["src"] != "CU":
            mism.append("src")
        if rb["bind_context"] != (1 if bind_s else 0):
            mism.append("bind_context")
        s["effective"] = rb
        if mism:
            tx["mismatch"] = mism
            st("readback", f"CFG dg={rb['digest']} src={rb['src']} bd={rb['bind_context']}: differs in {', '.join(mism)}")
            return end("mismatch")
        st("effective", f"CFG dg={rb['digest']} equals independently derived {d['expected_digest']}; src=CU; bd={rb['bind_context']}")
        return end("effective")

    def _sync_notices_only(self):
        s = self.s
        for code, line in s["m"].notices[s["n_notices"]:]:
            if code.startswith("REVOKED_"):
                self._revoked(code)
        s["n_notices"] = len(s["m"].notices)

    def state(self):
        if not self.s:
            return {"ownership": "radio", "transaction": None, "effective": None, "status": None, "session_id": None, "connection": "closed",
                    "last_close": self.last_close}
        self._sync()
        s = self.s; status = None; lease = None
        if s["connection"] == "open" and s["ownership"] == "unconfirmed":
            line = s["m"].cmd("STOP"); s["m"].passes(2)        # never a line that would only keep the watchdog alive
            (self._stopped if _code(line) == "STOPPED" else self._stop_unconfirmed)(line)
        if s["connection"] == "open" and s["ownership"] != "unconfirmed":
            line = s["m"].cmd("STATUS")
            if line:
                status = parse_kv(_code(line)); status["basis"] = "STATUS"
                lease = int(status.get("lease", 0)) if status.get("arm") == "1" else None
                # H-9 (0026, point 1): what the firmware runs can change while the radio owns the module (receiver number,
                # a bind started or ended at the radio). Every such change is a protocol restart, and STATUS carries the
                # restart epoch: when it differs from the epoch of the last CFG, CFG is read again, so that "Reported
                # (firmware readback)" is what the firmware runs now.
                ep = _field(line, "e")
                eff = s["effective"]
                if "CFG" in s["verbs"] and ep is not None and (eff is None or str(eff.get("fw_epoch")) != str(int(ep))):
                    rb = self._readback(f"the firmware restarted (epoch {int(ep)}): read again")
                    if rb is not None:
                        s["effective"] = rb
        return {"ownership": s["ownership"], "lease_s": lease, "transaction": s["transaction"], "effective": s["effective"],
                "session_id": s["session_id"], "generation": s["generation"], "connection": s["connection"],
                "revoked": s["revoked"], "status": status, "run": s["run"], "image": s["image"],
                "bind_until_host_ms": s.get("bind_until_host_ms"), "host_ms": self.ms(), "port": s.get("port"),
                "stop_unconfirmed": s.get("stop_unconfirmed"), "stop_unconfirmed_ended": s.get("stop_unconfirmed_ended"),
                "last_close": self.last_close}

    def stop(self):
        if not self.s or self.s["connection"] != "open":
            return {"ownership": "radio", "effective": None}
        self._sync(); s = self.s
        if s["connection"] != "open":                          # a revocation or loss found by the sync already ended it
            return {"ownership": s["ownership"], "effective": s["effective"]}
        tx = s["transaction"]; line = s["m"].cmd("STOP"); s["m"].passes(4)
        s["n_notices"] = len(s["m"].notices)
        if _code(line) != "STOPPED":                           # 0030 point 2: no STOPPED, no "the radio owns the module"
            return self._stop_unconfirmed(line)
        return self._stopped(line)

    def _stop_unconfirmed(self, line):
        """STOP went out and the module did not confirm it. Nothing is called effective, the radio is not said to own the
        module, nothing keeps its 2 s link watchdog alive (no keep-alive, no STATUS: each poll sends STOP again instead),
        an open run is sealed as such, and the operator may press STOP CONTROL again."""
        s = self.s; tx = s["transaction"]; now = utc()
        first = s["ownership"] != "unconfirmed"
        s.update(ownership="unconfirmed", lease_s=None,
                 stop_unconfirmed={"since_utc": (s.get("stop_unconfirmed") or {}).get("since_utc") or now, "last_try_utc": now,
                                   "reply": _code(line) or "NO_REPLY",
                                   "note": "STOP was not confirmed: the module may still be under computer control until its own 2 s "
                                           "link watchdog or its lease ends it. Turn External RF off at the radio, and press STOP CONTROL again."})
        if tx and tx.get("final") is None:
            tx.update(final="unknown", error={"code": "STOP_NOT_CONFIRMED", "message": "STOP CONTROL before the commit point, not confirmed", "recoverable": True})
        if tx and tx.get("final") == "effective" and not tx.get("revoked"):
            tx["revoked"] = {"reason": "STOP_NOT_CONFIRMED", "utc": now}   # not believed any more; not said to be reverted either
        if first:
            s["effective"] = None                              # what the module runs now is not known
        if s["run"]:
            self._seal(s["run"], "STOP CONTROL: STOP not confirmed by the module")
        return {"ownership": "unconfirmed", "effective": None, "firmware": _code(line), "stop_confirmed": False,
                "note": s["stop_unconfirmed"]["note"]}

    def _stopped(self, line):
        s = self.s; tx = s["transaction"]
        s.pop("stop_unconfirmed", None)
        if tx and tx.get("final") is None:
            tx.update(final="cancelled", error={"code": "REVOKED_STOP", "message": "STOP CONTROL before the commit point", "recoverable": True})
        s.update(ownership="radio", lease_s=None, revoked={"reason": "STOPPED", "utc": utc()})
        if tx and tx.get("final") == "effective" and not tx.get("revoked"):
            tx["revoked"] = {"reason": "STOPPED", "utc": utc()}          # PG-1: STOP reverts to the EdgeTX preset
        if "CFG" in s["verbs"]:
            s["effective"] = self._readback("after STOP: revert to the EdgeTX preset")
        if s["run"]:
            self._seal(s["run"], "STOP CONTROL")
        return {"ownership": "radio", "effective": s["effective"], "firmware": _code(line), "stop_confirmed": True,
                "note": "STOP CONTROL ends computer control; the module keeps transmitting the EdgeTX configuration (not RF off)"}

    def restore(self):
        self._sync(); self.need(armed=True); m = self.s["m"]
        if self.s.get("auth"):                                 # LK-02: a send like any other; STOP is never held back
            try:
                A.check_live(self.s["auth"])
            except A.Refused as r:
                raise refused(r)
        self._end_config("RESTORED_BASELINE")                            # PG-1: the candidate no longer runs
        tx = m.cmd("STATUS"); rx = parse_kv(_code(tx) or "").get("tx", "RX00")[2:]
        m.cmd(f"SET preset RX{rx}"); v = _code(m.cmd("VALIDATE")) or ""
        if v.startswith("PENDING_"):
            m.cmd("APPLY " + v.rsplit("_", 1)[1]); m.passes(4)
        self.s["effective"] = self._readback("SET preset → VALIDATE → APPLY, read back")
        return {"effective": self.s["effective"]}

    def event(self, body):
        """C-12, emulated: raise a radio-side or USB event in the emulated radio and USB models. The firmware reacts."""
        self._sync(); self.need()
        ev = body.get("event"); s = self.s; m = s["m"]
        if s.get("hardware"):                                  # G-10 point 8: there is no emulator behind a real port
            raise Err(409, "NOT_ON_HARDWARE", f"{ev} is an event of the emulated radio and USB models; a real module is acted on at the radio",
                      recoverable=False, rule="hardware")
        if ev == "radio_tx_change":
            rx = int(m.b.r8("RX_num")); m.r.radio("model", RX_num=(rx + 1) % 10); m.passes(4)
        elif ev == "radio_bind":
            m.r.radio("model", bind=True); m.passes(4)
        elif ev == "usb_loss":
            m.b.line_state(False); m.passes(4)
            if s["run"]:
                self._seal(s["run"], "connection lost")
            tx = s["transaction"]
            if tx and tx.get("final") is None:
                tx.update(final="unknown", error={"code": "CONNECTION_LOST", "message": "connection lost", "recoverable": True})
            s.update(connection="lost", ownership="radio", lease_s=None, revoked={"reason": "REVOKED_USB", "utc": utc()}, effective=None)
            return self.state()
        elif ev == "lease_expiry":
            st = parse_kv(_code(m.cmd("STATUS")) or "")
            left = int(st.get("lease", 0)) if st.get("arm") == "1" else 0
            m.b.host_write(_emu().frame(f"{m.seq + 1} PING").encode() + b"\r\n"); m.seq += 1
            m.pass_((left + 1) * 1000); m.passes(4)           # one jump past the lease (no keepalive can extend a lease)
            m.t_wall = time.monotonic()
        else:
            raise Err(400, "SYNTAX", "event must be one of " + ", ".join(EVENTS))
        self._sync_notices_only()
        return self.state()

    # ---------------------------------------------------------------- runs
    def experiment_start(self, body):
        self._sync(); self.need(armed=True)
        s = self.s; tx = s["transaction"] or {}; cid = str(body.get("candidate_id", ""))
        if s["run"]:                                             # one open run at a time: its record must stay attributable
            raise Err(409, "RUN_OPEN", f"run {s['run']} is still open; stop it first")
        if tx.get("candidate_id") != cid or tx.get("final") != "effective" or tx.get("revoked") or tx.get("session_id") != s["session_id"] \
                or (tx.get("readback") or {}).get("bind_context") == 2:
            raise Err(409, "NOT_EFFECTIVE", "the candidate is not the read-back effective configuration of this session; apply and verify it first")
        want = self._run_sentence() if s.get("hardware") else PLACEHOLDER_SENTENCE.format(cid=cid)
        if not want or body.get("authorization_text") != want:
            raise Err(403, "AUTHORIZATION_REQUIRED", ("type the sentence exactly: " if s.get("hardware") else "type the placeholder sentence exactly: ")
                      + str(want), field="authorization_text")
        authorized = None
        if s.get("auth"):                                      # G-5: and again before a run starts
            try:
                c = self.find(cid)
                authorized = A.check_request(s["auth"], s["caps"], c, C.derived(c), (tx.get("bind") or {}).get("requested_s"))
            except A.Refused as r:
                raise refused(r)
        # PG-1: the firmware must run the candidate at this moment, at the epoch of the verified readback (no restart since)
        now, ex, rb = self._cfg_now(), tx.get("expected") or {}, tx.get("readback") or {}
        diff = [] if now is None else [k for k in ("src", "digest", "bind_context") if now[k] != ex.get(k)]
        if now is not None and now["fw_epoch"] != rb.get("fw_epoch"):
            diff.append("fw_epoch")
        if now is None or diff:
            raise Err(409, "NOT_EFFECTIVE", "the firmware does not run the verified configuration now ("
                      + ("no CFG readback" if now is None else "CFG differs in " + ", ".join(diff)) + "); apply and verify it again")
        run_id = f"run-{cid}-{int(time.time() * 1000) % 10 ** 10}"
        s["m"].p_lines = []
        hw = bool(s.get("hardware"))
        rec = {"format": "rc-lab-run/hardware" if hw else "rc-lab-run/emulated", "run_id": run_id, "mode": self.mode_now(), "hardware": hw,
               "port": s.get("port"), "session_id": s["session_id"], "instrument": self._instrument(),
               "image": s["image"], "fw": s["fw"], "candidate": self.find(cid), "transaction": copy.deepcopy(tx),
               "authorization": {"text": body["authorization_text"], "placeholder": not hw, "operational": hw},
               "stage": body.get("stage") if isinstance(body.get("stage"), dict) else None,   # the host's stage context, recorded only
               "authorization_record": None if not s.get("auth") else {
                   "sha256": s["auth"]["sha256"], "file": s["auth"]["file"], "test": s["auth"]["test"],
                   "session": s["auth"]["record"]["session"]["id"], "plan_sha256": s["auth"]["record"]["plan"]["sha256"],
                   "configuration": authorized["configuration"], "stage": authorized["stage"]},
               "definition_id": self._definition_id() if hw else body.get("definition_id", "aircraft-off-observation"),
               "aircraft_state": A.aircraft_state(s["auth"]) if hw else None, "started_utc": utc(), "observations": [],
               "stopped_utc": None, "evidence_complete": None,
               "continuity": {"start_cfg": now, "rule": "complete only if CFG at the end shows the same source, digest, bind context and "
                              "epoch as at the start, and computer control never ended in between"}}
        if hw:                                                 # G-10 point 9: the raw USB bytes of the run, from here on
            rec["usb_capture"] = {"session_file": s["m"].port.path.name, "from_entry": s["m"].port.entries}
        atomic_write((self.root / "runs" / (run_id + ".open.json")), json.dumps(rec, indent=1, sort_keys=True))
        s["run"] = run_id
        return {"run_id": run_id, "authorization_placeholder": not hw,
                "steps": [{"step": "observe", "text": (f"Aircraft {A.aircraft_state(s['auth'])}, as the record authorizes. Record what you observe; answers are your statements."
                                                       if hw else "Emulated module: there is no aircraft. Record what you check; answers are your statements.")}]}

    def experiment_observation(self, body):
        run_id = str(body.get("run_id", "")); f = self.root / "runs" / (run_id + ".open.json")
        if not re.fullmatch(r"run-[A-Za-z0-9-]+", run_id) or not f.is_file():
            raise Err(409, "RUN_NOT_OPEN", f"no open run {run_id}")
        if body.get("kind") not in OBS_KINDS:
            raise Err(422, "SYNTAX", "kind must be one of " + ", ".join(OBS_KINDS), field="kind")
        rec = json.loads(f.read_text(encoding="utf-8"))
        rec["observations"].append({"step": body.get("step", "observe"), "kind": body["kind"], "value": str(body.get("value", ""))[:200],
                                    "note": str(body.get("note", ""))[:500], "by": "operator", "utc": utc()})
        atomic_write(f, json.dumps(rec, indent=1, sort_keys=True))
        return {"run_id": run_id, "observations": len(rec["observations"])}

    def _seal(self, run_id, reason):
        f = self.root / "runs" / (run_id + ".open.json")
        if not f.is_file():
            return None
        rec = json.loads(f.read_text(encoding="utf-8"))
        rb = (rec.get("transaction") or {}).get("readback") or {}
        usb = rec.get("usb_capture")
        if usb:                                                # the run's raw bytes, both directions, with times, beside the record
            src = self.root / "usb" / usb["session_file"]
            lines = src.read_bytes().split(b"\n")[usb["from_entry"]:] if src.is_file() else []
            data = b"\n".join(l for l in lines if l) + (b"\n" if any(lines) else b"")
            name = run_id + ".usb.jsonl"
            atomic_write(self.root / "runs" / name, data, exclusive=True)
            usb.update(file=name, sha256=hashlib.sha256(data).hexdigest(), entries=data.count(b"\n"),
                       format="one JSON object a line: t_ms since the session opened, dir tx|rx, the bytes as hex and as latin-1 text")
        rec.update(stopped_utc=utc(), stop_reason=reason, aborted=reason != "operator",
                   diagnostic={"present": True, "source": ("the module's CFG readback and reply stream, and the raw USB bytes" if usb else
                                                           "the emulated firmware's CFG readback and reply stream"),
                               "readback_digest": rb.get("digest"), "fw_epoch": rb.get("fw_epoch")},
                   evidence_complete=bool(rb) and reason == "operator" and (rec.get("continuity") or {}).get("unbroken") is True)
        text = json.dumps(rec, indent=1, sort_keys=True)
        final = self.root / "runs" / (run_id + ".json")
        atomic_write(final, text, exclusive=True)
        atomic_write(self.root / "runs" / (run_id + ".sha256"), hashlib.sha256(text.encode()).hexdigest() + "  " + final.name + "\n")
        f.unlink()
        if self.s and self.s.get("run") == run_id:
            self.s["run"] = None
        return rec

    def experiment_stop(self, body):
        run_id = str(body.get("run_id", ""))
        if not re.fullmatch(r"run-[A-Za-z0-9-]+", run_id):
            raise Err(400, "SYNTAX", "bad run id")
        reason = self._continuity(run_id)
        rec = self._seal(run_id, reason)
        if rec is None:
            f = self.root / "runs" / (run_id + ".json")
            if f.is_file():
                return {"run": json.loads(f.read_text(encoding="utf-8")), "already_sealed": True}
            raise Err(409, "RUN_NOT_OPEN", f"no open run {run_id}")
        return {"run": rec}

    def _continuity(self, run_id):
        """PG-1: before the operator's stop is sealed, ask the firmware. Pending notices are processed first (a revocation
        the backend had not polled yet seals the run with its own reason); then CFG now must equal CFG at the start."""
        f = self.root / "runs" / (run_id + ".open.json")
        if not f.is_file():
            return "operator"                                    # already sealed: _seal returns None and the caller reports it
        if not self.s or self.s.get("run") != run_id:
            res = {"unbroken": False, "why": "the run does not belong to this backend's open session (the backend restarted, "
                                             "or a new session was opened)"}
        else:
            self._sync()
            if not f.is_file():                                  # a pending revocation sealed it
                return "operator"
            s = self.s
            start = json.loads(f.read_text(encoding="utf-8")).get("continuity", {}).get("start_cfg")
            end = self._cfg_now()
            if s["connection"] != "open" or s["ownership"] != "computer":
                res = {"unbroken": False, "why": "computer control ended before the stop"}
            elif start is None or end is None:
                res = {"unbroken": False, "why": "no CFG readback at the start or at the end"}
            elif end != start:
                res = {"unbroken": False, "why": "CFG at the end differs from the start in "
                       + ", ".join(k for k in start if start[k] != end.get(k))}
            else:
                res = {"unbroken": True, "why": "CFG at the end equals the start (source, digest, bind context, epoch)"}
            res["end_cfg"] = end
        rec = json.loads(f.read_text(encoding="utf-8"))
        rec.setdefault("continuity", {}).update(res)
        atomic_write(f, json.dumps(rec, indent=1, sort_keys=True))
        return "operator" if res["unbroken"] else "incomplete: " + res["why"]

    def evidence(self, run_id):
        if not re.fullmatch(r"run-[A-Za-z0-9-]+", run_id):
            raise Err(400, "SYNTAX", "bad run id")
        f = self.root / "runs" / (run_id + ".json")
        if not f.is_file():
            raise Err(404, "UNKNOWN_RUN", f"no sealed run {run_id}")
        text = f.read_text(encoding="utf-8")
        seal = (self.root / "runs" / (run_id + ".sha256")).read_text().split()[0]
        h = hashlib.sha256(text.encode()).hexdigest()
        return {"run": json.loads(text), "sha256": h, "sealed_sha256": seal, "intact": seal == h}

    def runs(self):
        out = []
        for f in sorted((self.root / "runs").glob("run-*.json")):
            try:
                r = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError) as e:                 # listed, never hidden, never allowed to break the list
                out.append({"run_id": f.name.split(".")[0], "unreadable": True, "error": f"{type(e).__name__}: {e}",
                            "evidence_complete": False, "sealed": not f.name.endswith(".open.json"), "open": False})
                continue
            if f.name.endswith(".open.json"):                  # PG-1: never sealed; kept and listed as incomplete
                mine = bool(self.s and self.s.get("run") == r["run_id"])
                out.append({"run_id": r["run_id"], "candidate_id": r["candidate"]["candidate_id"], "label": r["candidate"].get("label"),
                            "final": (r.get("transaction") or {}).get("final"), "observations": len(r["observations"]),
                            "stopped_utc": None, "stop_reason": None if mine else "not sealed: the backend stopped while the run was open",
                            "aborted": None if mine else True, "evidence_complete": False, "open": mine, "sealed": False, "mode": r.get("mode")})
                continue
            out.append({"run_id": r["run_id"], "candidate_id": r["candidate"]["candidate_id"], "label": r["candidate"].get("label"),
                        "final": (r.get("transaction") or {}).get("final"), "observations": len(r["observations"]),
                        "stopped_utc": r["stopped_utc"], "stop_reason": r.get("stop_reason"), "aborted": r.get("aborted"),
                        "evidence_complete": r.get("evidence_complete"), "open": False, "sealed": True, "mode": r.get("mode")})
        return out

    # ---------------------------------------------------------------- routing
    def handle(self, method, path, body):
        key = (method.upper(), path)
        if key == ("POST", "stop"):                            # G-10 point 5: STOP goes ahead of everything that is waiting
            self._stop_pending += 1
            try:
                with LOCK:
                    return self._handle_locked(method, path, body)
            finally:
                self._stop_pending -= 1
        for _ in range(400):                                   # anything else waits while a STOP is waiting (at most 2 s)
            if not self._stop_pending:
                break
            time.sleep(0.005)
        with LOCK:
            return self._handle_locked(method, path, body)

    def _handle_locked(self, method, path, body):
        if True:
            try:
                return self._route(method, path, body)
            except OSError as e:                               # LK-04: the port failed under a request
                if not (self.s and self.s["connection"] == "open"):
                    raise
                self._transport_lost(e)
                key = (method.upper(), path)
                if key == ("GET", "state"):
                    return self.state()
                if key == ("POST", "stop"):
                    return self.stop()
                if key == ("GET", "capabilities"):
                    return self.capabilities()
                raise Err(409, "CONNECTION_LOST", "the connection was lost (the port failed): the run was sealed as incomplete; open a new session (HELLO) and read back")

    def _route(self, method, path, body):
        key = (method.upper(), path)
        if True:
            if key == ("GET", "ports"):                        # G-10 point 1: listing opens no port
                return self.port_list()
            if key == ("GET", "authorization"):                # G-10 point 2: which record is loaded
                return self.authorization_status()
            if key == ("GET", "capabilities"):
                if self.s:
                    self._sync()
                return self.capabilities()
            if key == ("GET", "candidates"):
                return {"references": self.references(), "candidates": self.user_candidates()}
            if key == ("POST", "candidates"):
                return self.store_candidate(body)
            if key == ("POST", "validate"):
                c = {k: v for k, v in (body.get("candidate") or {}).items() if not k.startswith("derived")}
                c.setdefault("format", C.FORMAT)
                errs = C.validate(c)
                return {"valid": not errs, "errors": errs, "derived": None if errs else self.view(c)}
            if key == ("POST", "session/open"):
                return self.open(body)
            if key == ("POST", "session/arm"):
                return self.arm(body)
            if key == ("POST", "apply"):
                return self.apply(body)
            if key == ("GET", "state"):
                return self.state()
            if key == ("POST", "stop"):
                return self.stop()
            if key == ("POST", "restore-baseline"):
                return self.restore()
            if key in (("POST", "emulator/event"), ("POST", "fixture/inject")):
                return self.event(body)
            if key == ("POST", "experiment/start"):
                return self.experiment_start(body)
            if key == ("POST", "experiment/observation"):
                return self.experiment_observation(body)
            if key == ("POST", "experiment/stop"):
                return self.experiment_stop(body)
            if key == ("GET", "runs"):
                return {"runs": self.runs()}
            if method.upper() == "GET" and path.startswith("evidence/"):
                return self.evidence(path.split("/", 1)[1])
        raise Err(404, "UNKNOWN_ROUTE", f"unknown workbench route {path}")
