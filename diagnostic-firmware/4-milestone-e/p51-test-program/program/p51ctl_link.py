"""P51 USB control, protocol 1: the one host-side protocol layer (TAKEOVER-D5).

The contract is hopdiag-usb-audit/CONTROL_PROTOCOL.md. When this module and the firmware disagree, the firmware is
authoritative. Every host component (GUI, CLI, experiment runner) talks to the module through `Link`; none parses
`Z,`/`P,` lines itself.

Layers:
  frame / checksum_ok / LineAssembler   bytes <-> lines; arbitrary chunk boundaries; overlong and corrupt lines counted
  parse_reply / parse_status / parse_caps  Z-line fields; never raise on malformed input (return None)
  Link                                   sequence numbers, reply matching, the CODEX_HANDOFF rules, raw preservation
  SerialTransport / ModelTransport       a real port (pyserial) or the protocol model (no hardware)

Rules enforced here (hopdiag-usb-audit/CODEX_HANDOFF.md):
  * open(): HELLO, CAPS, VERBS. ARM is refused locally when p != 1, or when a verb is absent from VERBS.
  * fw= must stay the same on every reply; a change raises FirmwareChanged.
  * Only PING/STATUS/CAPS/VERBS/CFG are retransmitted on a missing reply, with the same seq and text (the firmware
    replays its last reply). ARM, SET, VALIDATE, APPLY, DISARM, RENEW and HELLO are never retried: a missing reply
    is UNKNOWN and the caller must read STATUS.
  * Unsolicited Z,0,OK,REVOKED_<WHY> is recorded and drops the local armed state; STATUS is then authoritative.
  * close() sends STOP while armed (or after an UNKNOWN reply), whatever happened, and always frees the port. It returns
    `stop_confirmed`: True when the module answered STOPPED, False when it could not be told or did not answer, None
    when nothing had to be stopped.
  * Effective configuration is only ever taken from STATUS (eff/act), never inferred from a sent command.
  * Every byte read is appended to the raw sink before any parsing (a decoder failure cannot lose evidence).
"""
from __future__ import annotations

import errno
import os
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

PROTO = 1
ACCEPTED_FW = "p51r2c2"          # USBCTL2: IV-F001/F002/F003/F012 corrected
SUPERSEDED_FW = {"p51r2c1": "USBCTL1 510b8ec1 is SUPERSEDED FOR HARDWARE (IV-F001..F003, IV-F012); flash USBCTL2",
                 "p51r2e1": "the first Milestone E development image 8b97eecd is built on the rejected c4 r2 (RA-01, RA-02)"}
# Every control image this host knows, by its exact fw= identity (CF-20). The image hash cannot be read over USB, so the
# identity is all a module can say about itself; open() refuses any other one, whatever the caller expects. Being listed
# is not an acceptance: what may be flashed or used is decided elsewhere.
KNOWN_FW = {"p51r2c1": "USBCTL1", "p51r2c2": "USBCTL2", "p51r2c3x": "USBCTL2 + connection latch (experimental)",
            "p51r2c4": "USBCTL3 c4 r2 (rejected: RA-01, RA-02)", "p51r2c4r3": "USBCTL3 c4 r3",
            "p51r2e1": "Milestone E, first development image", "p51r2e2": "Milestone E rebuilt on c4 r3 (development)",
            "p51r2e3": "Milestone E on the accepted c4 r3, final build",
            "p51r2m1": "observe and control, nRF24L01 and A7105 families (development, never flashed)",
            "rclab-sim": "the application's own simulated module for all families, not a firmware",
            "p51r2m2": "observe and control, CC2500 and CYRF6936 families (development, never flashed)",
            "p51r2m3": "one image: observe, F-35, any protocol sent by the computer (development, never flashed)"}
# Images that cannot echo a HELLO nonce (CONTROL_PROTOCOL.md §3.2.4, c4 r3). With these a SESSION reply left by a dead
# connection cannot be told from this host's own (RA-01). open() accepts a plain SESSION only from the one image the
# caller names in Link(legacy_fw=...), compared as a whole string ("p51r2c4" is a prefix of "p51r2c4r3"), and only if
# it is listed here. The default, and expect_fw=None ("any image"), always require the echo.
NO_NONCE_FW = frozenset({"p51r2c1", "p51r2c2", "p51r2c3x", "p51r2c4"})
LINE_LIMIT = 512                  # module lines are short (< 160 B); longer means framing loss, counted as malformed
IDEMPOTENT = frozenset({"PING", "STATUS", "CAPS", "VERBS", "CFG", "RUN", "CH"})   # CFG: read-only, Milestone E only
CONFIRMATIONS = {"P": "propellers removed", "M": "motors disconnected", "R": "aircraft restrained or unpowered",
                 "F": "transmitter failsafe checked"}
KEEPALIVE_S = 0.5                 # CODEX_HANDOFF: PING at least every 500 ms while armed (firmware watchdog 2 s)


class ProtocolError(Exception):
    """The module's behaviour is outside the protocol-1 contract."""


class FirmwareChanged(ProtocolError):
    """fw= changed between replies: a different image answered."""


class FirmwareSuperseded(ProtocolError):
    """The module runs a control image that must not be used (a known-defective version)."""


class UnknownFirmware(ProtocolError):
    """The module reports an identity that is not in KNOWN_FW: it is not one of this host's images."""


class Unsupported(ProtocolError):
    """The connected firmware does not advertise this verb or protocol version."""


class NotConfirmed(Exception):
    """Physical prerequisites were not all confirmed by the operator."""


# ---------------------------------------------------------------------------------------------- framing
def xor(data: bytes) -> int:
    x = 0
    for c in data:
        x ^= c
    return x


def frame(body: str) -> str:
    return f"{body}*{xor(body.encode('ascii')):02X}\r\n"


def checksum_ok(line: str) -> bool:
    body, sep, ck = line.rpartition("*")
    if not sep or len(ck) != 2:
        return False
    return ck == f"{xor(body.encode('latin-1')):02X}"


class LineAssembler:
    """Split a byte stream into lines whatever the chunking. `tail` is the unterminated remainder (partial line)."""

    def __init__(self):
        self.tail = b""
        self.overlong = 0

    def feed(self, chunk: bytes):
        self.tail += chunk
        out = []
        while True:
            i = self.tail.find(b"\n")
            if i < 0:
                break
            raw, self.tail = self.tail[:i], self.tail[i + 1:]
            line = raw.rstrip(b"\r").decode("latin-1")
            if line:
                out.append(line)
        if len(self.tail) > LINE_LIMIT:            # no newline for too long: discard but count, keep resyncing
            self.overlong += 1
            self.tail = b""
        return out


# ---------------------------------------------------------------------------------------------- parsing
@dataclass(frozen=True)
class Reply:
    seq: int
    ok: bool
    code: str
    fw: str
    exp: str
    cfg: str
    session: int
    epoch: int
    line: str

    @property
    def unsolicited(self):
        return self.seq == 0 and self.code.startswith("REVOKED_")

    @property
    def replay(self):
        """A retransmission answered from duplicate memory (';rep=1', c2). Its code is the ORIGINAL outcome; never
        update a displayed configuration from it (IV-F003 / D-6). Its state fields are current."""
        return ";rep=1" in self.code


def parse_reply(line: str):
    """A checksummed Z line -> Reply, or None if it is not a well-formed protocol-1 reply."""
    if not line.startswith("Z,") or not checksum_ok(line):
        return None
    f = line.rpartition("*")[0].split(",")
    if len(f) < 9 or f[2] not in ("OK", "ERR"):
        return None
    kv = dict(x.split("=", 1) for x in f[4:] if "=" in x)
    try:
        return Reply(int(f[1]), f[2] == "OK", f[3], kv["fw"], kv["exp"], kv["cfg"], int(kv["s"]), int(kv["e"]), line)
    except (KeyError, ValueError):
        return None


def _semi(code: str, head: str):
    parts = code.split(";")
    if parts[0] != head:
        return None
    return dict(p.split("=", 1) for p in parts[1:] if "=" in p)


def parse_status(code: str):
    """STATUS;tx=..;req=..;pend=..;act=..;eff=..;arm=0/1;lease=s;opt=n;rst=0/1 -> dict ('--' -> None)."""
    d = _semi(code, "STATUS")
    if d is None:
        return None
    out = {}
    for k, v in d.items():
        if v == "--":
            out[k] = None
        elif k in ("arm", "rst"):
            out[k] = v == "1"
        elif k in ("lease", "opt"):
            out[k] = int(v) if v.lstrip("-").isdigit() else v
        else:
            out[k] = v
    return out


def parse_caps(code: str):
    d = _semi(code, "CAPS")
    if d is None:
        return None
    caps = {"p": int(d.get("p", "0")), "lm": int(d.get("lm", "0")), "lk": int(d.get("lk", "0")),
            "cv": int(d.get("cv", "0")), "bw": int(d.get("bw", "0")), "raw": code}      # cv: runtime-candidate schema, 0 =
    # presets only; bw: longest computer-initiated bind in seconds, 0 = not stated by the module
    lo, _, hi = d.get("pr", "0-0").partition("-")
    caps["presets"] = list(range(int(lo), int(hi or lo) + 1))
    return caps


def parse_cfg(code: str):
    """CFG;src=..;ad=..;row=..;ord=..;hop=..;a1=..;fl=..;ov=..;bd=..;dg=.. -> dict: the effective configuration the module
    computed at its last F35 restart (milestone-e/RUNTIME_CONFIGURATION_CONTRACT.md §2). {"src": None} when it has none;
    None when the text is not a well-formed CFG reply. Values are what the module said, never what the host expects."""
    d = _semi(code, "CFG")
    if d is None or "src" not in d:
        return None
    if d["src"] == "--":
        return {"src": None}
    try:
        if (len(d["ad"]), len(d["hop"]), len(d["dg"])) != (10, 8, 8):
            return None
        int(d["ad"], 16); int(d["dg"], 16)
        return {"src": d["src"], "address": d["ad"], "row": int(d["row"]), "order": int(d["ord"]),
                "hops": [int(d["hop"][i:i + 2], 16) for i in range(0, 8, 2)], "a1_count": int(d["a1"]),
                "flags": int(d["fl"], 16), "overrides": int(d["ov"], 16), "bind_context": int(d["bd"]), "digest": d["dg"]}
    except (KeyError, ValueError):
        return None


def parse_verbs(code: str):
    if not code.startswith("VERBS;"):
        return None
    return frozenset(code[6:].split("."))


# ---------------------------------------------------------------------------------------------- link
@dataclass
class Event:
    t: float
    kind: str          # tx | z | p | other | bad | revoked | unknown | stop
    text: str


CONTROL_STATES = ("requested", "acknowledged", "confirmed", "refused", "unknown")


def control_state(rec):
    """BR-3: what is known about one APPLY request, never inferred beyond the evidence (CONTROL_STATES):
    requested    sent, no reply yet (a record still in flight)
    acknowledged APPLY answered OK, but no STATUS readback shows the preset in effect
    confirmed    STATUS readback: requested == active == effective, no restart pending
    refused      SET, VALIDATE or APPLY answered ERR: nothing was applied by this request
    unknown      a command went unanswered (its effect must be read with STATUS), or the readback contradicts it"""
    ok = rec.get("ok") or {}
    for k in ("set", "validate", "apply"):
        if ok.get(k) is False:
            return {"state": "refused", "basis": f"{k.upper()} answered {rec.get(k)}"}
    for k in ("set", "validate", "apply"):
        if k in rec.get("sent", ()) and k not in ok:
            st = rec.get("status")
            return {"state": "unknown", "basis": f"{k.upper()} unanswered; STATUS " +
                    ("unavailable" if not st else f"shows act={st.get('act')} eff={st.get('eff')}")}
    if ok.get("apply") is not True:
        return {"state": "requested", "basis": "no APPLY reply yet"}
    st = rec.get("status") or {}
    if rec.get("effective_confirmed"):
        return {"state": "confirmed", "basis": f"STATUS act={st.get('act')} eff={st.get('eff')} rst={st.get('rst')} "
                                               f"after {rec.get('status_polls')} poll(s)"}
    if st and not st.get("rst") and rec.get("requested") not in (st.get("act"), st.get("eff")):
        return {"state": "unknown", "basis": f"APPLY acknowledged, but STATUS shows act={st.get('act')} eff={st.get('eff')} "
                                             "with no restart pending (revoked or reverted?)"}
    return {"state": "acknowledged", "basis": "APPLY answered OK; STATUS has not shown the preset in effect"}


# Reply kinds of the session-opening verbs (CONTROL_PROTOCOL.md): a reply with the right seq but another kind is stale.
EXPECT = {"HELLO": lambda r: r.code == "SESSION", "CAPS": lambda r: r.code.startswith("CAPS;"),
          "VERBS": lambda r: r.code.startswith("VERBS;")}


@dataclass
class Link:
    transport: object
    raw_sink: object = None          # binary file: every byte read, before parsing
    journal: object = None           # text file: one line per event (tx, replies, revocations)
    expect_fw: str | None = ACCEPTED_FW   # refuse any other control image; None accepts any non-superseded one
    legacy_fw: str | None = None     # exact identity of an image that cannot echo the HELLO nonce (NO_NONCE_FW)
    arm_without_nonce: bool = False  # separately allow ARM in a session whose nonce was not verified
    timeout: float = 1.0             # default per-command reply timeout (s)
    settle_s: float = 1.5            # how long apply_preset polls STATUS for the restart to take effect
    journal_log_lines: bool = False  # also journal every P, line (the CLI's timestamped capture log)
    seq: int = 0
    fw: str | None = None
    caps: dict | None = None
    verbs: frozenset = frozenset()
    armed: bool = False
    uncertain: bool = False          # a state-changing command got no reply; STOP on close
    replies: list = field(default_factory=list)
    p_lines: list = field(default_factory=list)
    revocations: list = field(default_factory=list)
    bad_lines: int = 0
    other_lines: int = 0
    session: int | None = None       # s= of the SESSION reply that echoed this host's nonce (c4 r3); None before open()
    hello_nonce: str | None = None
    nonce_verified: bool = False     # the SESSION reply in force echoed this host's nonce
    unattributed: list = field(default_factory=list)   # Z lines not attributed to this connection (before the echo, other s=)
    _opening: bool = False
    stale_replies: int = 0           # same-seq replies of the wrong kind (stale input executed after a reconnect)
    last_tx: float = -1e9
    stop_confirmed: bool | None = None   # outcome of the STOP that close() sent; None: none was needed
    _closed: bool = False

    def __post_init__(self):
        self.asm = LineAssembler()

    # ---- low level
    def _log(self, kind, text):
        if self.journal:
            self.journal.write(f"{self.transport.now():.3f} {kind} {text}\n")

    def pump(self, seconds=0.0):
        """Read for at least one poll and up to `seconds`; classify every complete line."""
        end = self.transport.now() + seconds
        while True:
            chunk = self.transport.read()
            if chunk:
                if self.raw_sink:
                    self.raw_sink.write(chunk)
                for line in self.asm.feed(chunk):
                    self._classify(line)
            if self.transport.now() >= end:
                return
            self.transport.idle()

    def _classify(self, line):
        if line.startswith("Z,"):
            r = parse_reply(line)
            if r is None:
                self.bad_lines += 1; self._log("bad", line); return
            # c4 r3 (RA-01): while open() waits for the SESSION that echoes its nonce, only SESSION replies are kept
            # (for open() to judge); nothing else is attributed to this connection. Afterwards a line of any other
            # session is not attributed either: no reply, no revocation.
            # A session with a named legacy image is not filtered: it cannot be verified, its number could be a stale one,
            # and it is flagged nonce_verified=False instead.
            if self._opening and self.legacy_fw is None and self.session is None and not r.code.startswith("SESSION"):
                self.unattributed.append(r); self._log("unattributed", line); return
            if self.session is not None and r.session != self.session:
                self.unattributed.append(r); self.stale_replies += 1; self._log("stale", line); return
            if self.fw is not None and r.fw != self.fw:
                self._log("bad", f"FW_CHANGED {self.fw}->{r.fw}")
                raise FirmwareChanged(f"firmware identity changed from {self.fw} to {r.fw}")
            self.replies.append(r); self._log("z", line)
            if r.unsolicited:
                self.revocations.append(r); self.armed = False; self._log("revoked", r.code)
        elif line.startswith("P,"):
            if self._opening and self.legacy_fw is None and self.session is None:
                self._log("unattributed", line); return   # a log line before the echo may belong to a dead connection
            if checksum_ok(line):
                self.p_lines.append(line)
                if self.journal_log_lines:
                    self._log("p", line)
            else:
                self.bad_lines += 1; self._log("bad", line)
        else:
            self.other_lines += 1

    def _next_seq(self):
        self.seq = self.seq % 65535 + 1         # 1..65535 then wraps to 1
        return self.seq

    next_seq = _next_seq

    def send_raw(self, raw, want_seq, timeout=None):
        """DIAGNOSTIC ONLY: put an exact line on the wire (e.g. a bad checksum, a reused seq, a reserved verb) to test
        the FIRMWARE's own refusal, and return the reply carrying `want_seq`. No local gating, no retry. Never use it
        for a command meant to change state."""
        n0 = len(self.replies)
        self._send(raw if raw.endswith("\n") else raw + "\r\n")
        return self._await(want_seq, n0, self.timeout if timeout is None else timeout)

    def _send(self, raw):
        try:
            self.transport.write(raw.encode("ascii"))
        except OSError as e:
            self._log("tx_failed", f"{raw.strip()} ({e})")   # some or all of it may have reached the module
            raise
        self.last_tx = self.transport.now()
        self._log("tx", raw.strip())

    def _await(self, seq, n0, timeout, expect=None):
        """First reply after index n0 carrying `seq` (and, if given, satisfying `expect`). A same-seq reply that fails
        `expect` is a stale reply: after a reconnect the module may first execute lines an earlier host left in its USB
        buffer (takeover/verification/DTR_RECONNECT_GUARANTEES.md), and their replies precede ours."""
        end = self.transport.now() + timeout
        seen = set()
        while True:
            self.pump(0)
            for i, r in enumerate(self.replies[n0:], n0):
                if r.seq == seq:
                    if self.session is not None and r.session != self.session:   # another connection's session
                        if i not in seen:
                            seen.add(i); self.stale_replies += 1; self._log("stale", f"seq {seq} s={r.session}: {r.code}")
                        continue
                    if expect is None or expect(r):
                        return r
                    if i not in seen:
                        seen.add(i); self.stale_replies += 1; self._log("stale", f"seq {seq}: {r.code}")
            if self.transport.now() >= end:
                return None
            self.transport.idle()

    def command(self, verb, *args, timeout=None, retries=None, expect=None):
        """Send one command; return its Reply, or None (UNKNOWN). Refuses verbs the firmware does not advertise."""
        verb = verb.upper()
        timeout = self.timeout if timeout is None else timeout
        if self.verbs and verb not in self.verbs:
            raise Unsupported(f"{verb} is not advertised by {self.fw} (VERBS: {'.'.join(sorted(self.verbs))})")
        if verb == "ARM" and not self.nonce_verified and not self.arm_without_nonce:
            raise Unsupported("ARM refused: this session's nonce was not verified, so old replies cannot be told from "
                              "its own; Link(arm_without_nonce=True) allows it explicitly")
        if retries is None:
            retries = 2 if verb in IDEMPOTENT else 0
        if verb in IDEMPOTENT or verb == "STOP":
            pass
        elif verb not in ("HELLO",):
            retries = 0                          # never auto-retry a state-changing command
        body = " ".join((str(self._next_seq()), verb) + tuple(str(a) for a in args))
        raw = frame(body)
        if len(body) > 63:
            raise ValueError("command line exceeds 63 characters")
        n0 = len(self.replies)
        if verb == "HELLO":
            self.session = None                  # HELLO starts a new session; its own reply sets it again
            self.nonce_verified = False
        for attempt in range(retries + 1):
            try:
                self._send(raw)                  # identical seq+text: the firmware replays, does not re-execute
                r = self._await(self.seq, n0, timeout, expect or EXPECT.get(verb))
            except OSError as e:
                if verb not in IDEMPOTENT:
                    self.uncertain = True        # it may have reached the module: close() must try to STOP
                    self._log("unknown", f"{verb}: port failed; state must be read with STATUS")
                if verb == "STOP" and attempt < retries and getattr(e, "code", None) == "PORT_TIMEOUT":
                    continue                     # the port is still there: STOP is safe to repeat
                raise
            if r is not None:
                if verb == "HELLO":
                    self.fw = r.fw; self.nonce_verified = bool(args) and r.code == f"SESSION;hn={args[0]}"
                    self.session = r.session if self.nonce_verified else None
                return r
        if verb not in IDEMPOTENT:
            self.uncertain = True
            self._log("unknown", f"{verb}: no reply; state must be read with STATUS")
        return None

    # ---- protocol operations
    def open(self, hello_attempts=3):
        """Blank line, then HELLO (retried: HELLO is never blocked by duplicate memory and is safe to repeat), CAPS,
        VERBS. Required after every (re)connect before any other command (CONTROL_PROTOCOL.md §1). Never arms."""
        self.verbs = frozenset(); self.session = None; self.nonce_verified = False; self._opening = True
        try:
            return self._open(hello_attempts)
        finally:
            self._opening = False

    def _open(self, hello_attempts):
        self.transport.write(b"\r\n"); self._log("tx", "<blank line: resynchronise framing>")
        h = None
        import secrets
        for _ in range(hello_attempts):
            # c4 r3 (RA-01): a fresh nonce per attempt. Only the SESSION reply that echoes it is this host's own; a
            # SESSION formatted for a dead connection (at most one USB packet can survive a DTR boundary) is stale.
            # A plain SESSION is taken only from the exact old image the caller named (legacy_fw); never by default.
            hn = secrets.token_hex(4); self.hello_nonce = hn
            legacy = self.legacy_fw if self.legacy_fw in NO_NONCE_FW else None
            h = self.command("HELLO", hn, retries=0,
                             expect=lambda r, hn=hn, legacy=legacy: r.code == f"SESSION;hn={hn}" or (legacy is not None and r.code == "SESSION" and r.fw == legacy))
            if h is not None:
                break
        if h is None:
            for r in self.replies:               # refused either way; say so by name when it is a superseded image
                if r.code == "SESSION" and r.fw in SUPERSEDED_FW:
                    raise FirmwareSuperseded(f"{r.fw}: {SUPERSEDED_FW[r.fw]}")
            raise ProtocolError("no SESSION reply echoing this open()'s nonce: not a protocol-1 module, not connected, "
                                "or an image that cannot echo (name it exactly in legacy_fw)")
        if self.nonce_verified:                  # SESSION replies before ours were never this connection's
            k = self.replies.index(h); self.unattributed.extend(self.replies[:k]); del self.replies[:k]
        if h.fw in SUPERSEDED_FW:
            raise FirmwareSuperseded(f"{h.fw}: {SUPERSEDED_FW[h.fw]}")
        if h.fw not in KNOWN_FW:
            raise UnknownFirmware(f"module reports fw={h.fw}, which this host does not know (KNOWN_FW)")
        if self.expect_fw and h.fw != self.expect_fw:
            raise FirmwareChanged(f"expected firmware {self.expect_fw}, module reports {h.fw}")
        c = self.command("CAPS")
        v = self.command("VERBS")
        last = v or c or h
        self.caps = parse_caps(c.code) if c else None
        self.verbs = parse_verbs(v.code) if v else frozenset()
        if self.caps is None or not self.verbs:
            raise ProtocolError("CAPS or VERBS unanswered or malformed")
        self.armed = False; self.uncertain = False
        return {"fw": h.fw, "session": last.session, "epoch": last.epoch, "caps": self.caps, "verbs": sorted(self.verbs),
                "control_permitted": self.caps["p"] == PROTO, "nonce_verified": self.nonce_verified}

    def status(self):
        r = self.command("STATUS")
        if r is None:
            return None
        st = parse_status(r.code)
        if st is None:
            raise ProtocolError(f"malformed STATUS: {r.code}")
        st.update(fw=r.fw, cfg=r.cfg, exp=r.exp, session=r.session, epoch=r.epoch, nonce_verified=self.nonce_verified)
        self.armed = bool(st.get("arm"))
        return st

    def cfg(self):
        """The module's effective configuration (CFG), or None when unanswered. Raises Unsupported on an image without
        it. `epoch` is the restart it belongs to. Compare `digest` with one computed independently; never assume it."""
        if self.verbs and "CFG" not in self.verbs:
            raise Unsupported(f"CFG is not advertised by {self.fw}: it has no runtime candidates")
        r = self.command("CFG")
        if r is None:
            return None
        c = parse_cfg(r.code)
        if c is None:
            raise ProtocolError(f"malformed CFG: {r.code}")
        c.update(fw=r.fw, session=r.session, epoch=r.epoch, nonce_verified=self.nonce_verified)
        return c

    def arm(self, nonce, lease_s, confirmed):
        """confirmed: mapping letter->True for all four of P, M, R, F (the operator's physical confirmations)."""
        if not self.caps or self.caps["p"] != PROTO:
            raise Unsupported(f"control protocol {self.caps and self.caps['p']} is not {PROTO}; arming refused")
        missing = [k for k in CONFIRMATIONS if not confirmed.get(k)]
        if missing:
            raise NotConfirmed("unconfirmed: " + ", ".join(CONFIRMATIONS[k] for k in missing))
        if not 1 <= int(lease_s) <= self.caps["lm"]:
            raise ValueError(f"lease must be 1..{self.caps['lm']} s")
        r = self.command("ARM", nonce, int(lease_s), "PMRF")
        self.armed = bool(r and r.ok)
        if r is None:
            self.armed = self.uncertain = True     # assume armed until STATUS says otherwise
        return r

    def apply_preset(self, n):
        """SET, VALIDATE, APPLY with the module's hash, then STATUS. Returns a record; never infers success.
        rec["state"] (BR-3, control_state) says what is actually known: requested / acknowledged / confirmed /
        refused / unknown, with its basis."""
        rec = {"requested": f"RX{n:02d}", "set": None, "validate": None, "apply": None, "status": None,
               "effective_confirmed": False, "sent": [], "ok": {}}

        def done():
            rec["state"] = control_state(rec)
            return rec

        def step(name, *args):
            rec["sent"].append(name.lower())
            r = self.command(name, *args); rec[name.lower()] = r and r.code
            if r is not None:
                rec["ok"][name.lower()] = bool(r.ok)
            return r
        s = step("SET", "preset", f"RX{n:02d}")
        if not (s and s.ok):
            if s is None: rec["status"] = self.status()
            return done()
        v = step("VALIDATE")
        if v and v.ok and not v.code.startswith(f"PENDING_RX{n:02d}_"):
            rec["ok"]["validate"] = False                       # the module holds another pending preset
        if not (v and v.ok and rec["ok"]["validate"]):
            if v is None: rec["status"] = self.status()
            return done()
        a = step("APPLY", v.code.rsplit("_", 1)[1])
        if a is None or not a.ok:
            rec["status"] = self.status()            # APPLY outcome unknown or refused: report what the module says
            return done()
        # The restart runs on a later firmware pass: poll STATUS (bounded) until act and eff both show the preset.
        want = f"RX{n:02d}"; end = self.transport.now() + self.settle_s; polls = 0
        while True:
            st = self.status(); polls += 1
            rec["status"] = st
            if st and st.get("eff") == want and st.get("act") == want and not st.get("rst"):
                rec["effective_confirmed"] = True
                break
            if self.transport.now() >= end or not self.armed:
                break
            self.pump(0.05)
        rec["status_polls"] = polls
        return done()

    def keepalive(self):
        if self.armed and self.transport.now() - self.last_tx >= KEEPALIVE_S * 0.8:
            self.command("PING", timeout=0.4)

    def hold(self, seconds, cancel=lambda: False):
        """Stay connected for `seconds`, keeping the link watchdog fed while armed. Returns False if cancelled."""
        end = self.transport.now() + seconds
        while self.transport.now() < end:
            if cancel():
                return False
            self.keepalive()
            self.pump(0.05)
        return True

    # ---- the combined images (p51r2m1, p51r2m2): observe mode after every reset, control mode after approval
    def request_control(self):
        """Ask for control mode. Returns (token, None), or (None, code) when the module refuses (NO_RADIO, NOT_IN_IMAGE,
        OPTION_NOT_PERMIT, AUTOBIND, BIND_ACTIVE, ALREADY_CONTROL). Nothing is transmitted by asking."""
        r = self.command("MODE", "CONTROL")
        m = re.fullmatch(r"MODE_REQUESTED;t=([0-9a-f]{8});s=\d+", r.code) if r else None
        return (m[1], None) if m else (None, r.code if r else "NO_REPLY")

    def approve_control(self, token, confirmed):
        """The operator approved: the module starts the protocol selected on the radio and TRANSMITS. `confirmed` as in arm()."""
        missing = [k for k in CONFIRMATIONS if not confirmed.get(k)]
        if missing:
            raise NotConfirmed("unconfirmed: " + ", ".join(CONFIRMATIONS[k] for k in missing))
        return self.command("MODE", "CONTROL", token, "PMRF")

    def observe(self):
        """Back to observe mode: the transmitter is off when the reply arrives. True when the module confirmed it."""
        for _ in range(3):                       # always allowed and safe to repeat
            r = self.command("MODE", "OBSERVE")
            if r is not None and r.code == "MODE_OBSERVE":
                self.armed = self.uncertain = False
                return True
        return False

    def stop(self):
        r = self.command("STOP", retries=2)
        if r is not None and r.code == "STOPPED":
            self.armed = self.uncertain = False
        self._log("stop", r.code if r else "NO_REPLY")
        return r

    def close(self):
        """STOP while armed or uncertain, then free the port in every case. Returns stop_confirmed. A port that fails here
        does not raise: the port is freed and False says that the module may still be under computer control until its own
        watchdog (2 s without a valid line) or lease ends it. A second call does nothing."""
        if self._closed:
            return self.stop_confirmed
        self._closed = True
        try:
            if self.armed or self.uncertain:
                self.stop_confirmed = False
                r = self.stop()
                self.stop_confirmed = bool(r is not None and r.code == "STOPPED")
            self.pump(0.05)
        except OSError as e:
            self._log("close", f"port failed: {e}")
        finally:
            if self.stop_confirmed is False:
                self._log("close", "STOP_NOT_CONFIRMED")
            self.transport.close()
        return self.stop_confirmed


# ---------------------------------------------------------------------------------------------- transports
class PortError(OSError):
    """A serial port cannot be opened or has failed. `code` is one of PORT_CODES."""

    def __init__(self, code, text):
        super().__init__(f"{code}: {text}")
        self.code = code


PORT_CODES = {"PORT_BUSY": "another program has it, or this user may not open it",
              "PORT_NOT_FOUND": "no such port, or no name given",
              "PORT_LOST": "it went away, or a read or write failed",
              "PORT_TIMEOUT": "a write did not finish in time"}


def _serial_module():
    """pyserial, or the copy in third_party/ when it is not installed (as irx4/ports.py does)."""
    try:
        import serial
    except ImportError:
        sys.path.append(str(Path(__file__).resolve().parent / "third_party" / "mpmv2_cb6da60" / "lib" / "pyserial"))
        import serial
    return serial


def _open_code(e):
    """PortError code for a failed open. POSIX gives errno; on Windows pyserial gives only the repr of the Windows error,
    whose message is translated, so its exception name and number are used."""
    n = getattr(e, "errno", None)
    if n is None:
        m = re.search(r"(FileNotFoundError|PermissionError)\(", str(e))
        n = {"FileNotFoundError": errno.ENOENT, "PermissionError": errno.EACCES}.get(m.group(1)) if m else None
    if n in (errno.ENOENT, errno.ENXIO, errno.ENODEV):
        return "PORT_NOT_FOUND"
    if n in (errno.EBUSY, errno.EACCES, errno.EPERM, errno.EAGAIN):
        return "PORT_BUSY"
    return "PORT_LOST"


class SerialTransport:
    """A serial port, as a plain adapter on pyserial (115200, DTR on) beneath `Link`. It knows nothing about what is connected:
    identity, nonces, STOP, leases and authorization belong to the layers above. It opens exactly the port it is given,
    exclusively (a second program that opens it this way gets PORT_BUSY), and opening sends nothing.

    Every failure is a PortError with a code from PORT_CODES. After PORT_LOST or close() the object is dead: it never
    reopens by itself, and a new connection needs a new object and a new Link session. After PORT_TIMEOUT it is still
    usable, but part of the line may have gone out. `serial_factory` replaces serial.Serial in tests; it is called as
    factory(name, 115200, timeout=..., write_timeout=..., exclusive=True)."""

    def __init__(self, name, timeout=0.02, write_timeout=1.0, serial_factory=None):
        name = name.strip() if isinstance(name, str) else name
        if not name or not isinstance(name, str):
            raise PortError("PORT_NOT_FOUND", "no port was named")
        self.name = name; self.s = None; self._dead = None; self._closed = False; self.t0 = time.monotonic()
        try:
            self.s = (serial_factory or _serial_module().Serial)(name, 115200, timeout=timeout, write_timeout=write_timeout, exclusive=True)
        except (OSError, ValueError) as e:       # serial.SerialException is an OSError
            code = _open_code(e)
            raise PortError(code, f"{name}: {PORT_CODES[code]} ({e})") from e
        try:
            self.s.dtr = True
        except Exception as e:
            if getattr(e, "errno", None) not in (errno.ENOTTY, errno.EINVAL):      # a pseudo-terminal has no DTR
                self.close()
                raise PortError("PORT_LOST", f"{name}: DTR could not be set ({e})") from e

    def _lost(self, what, e):
        self._dead = f"{self.name}: {what} ({e})"
        return PortError("PORT_LOST", self._dead)

    def _alive(self):
        if self._dead:
            raise PortError("PORT_LOST", self._dead)

    def write(self, data):
        self._alive()
        try:
            n = self.s.write(data)
        except Exception as e:
            if type(e).__name__ == "SerialTimeoutException":
                raise PortError("PORT_TIMEOUT", f"{self.name}: {PORT_CODES['PORT_TIMEOUT']}") from e
            raise self._lost("write failed", e) from e
        if n is not None and n < len(data):
            raise PortError("PORT_TIMEOUT", f"{self.name}: only {n} of {len(data)} bytes were written")

    def read(self):
        """What has arrived, waiting at most `timeout` for the first byte. Bytes received before a loss are returned; the
        next call reports the loss."""
        self._alive()
        got = b""
        try:
            n = self.s.in_waiting
            got = self.s.read(min(n, 4096) or 1)
            if got and not n:
                n = self.s.in_waiting
                if n:
                    got += self.s.read(min(n, 4095))
        except Exception as e:
            err = self._lost("read failed", e)
            if not got:
                raise err from e
        return got

    def now(self): return time.monotonic() - self.t0
    def idle(self): time.sleep(0.003)

    def close(self):
        self._dead = self._dead or f"{self.name}: closed"
        if self.s is not None and not self._closed:
            self._closed = True
            try:
                self.s.close()
            except Exception:                    # the port is gone: nothing is left to free
                pass


class ModelTransport:
    """The protocol-1 model (hopdiag-usb-audit/tools/p51ctl_model.py) on simulated time; no hardware, no RF.

    The environment is reachable through `.module` (option, edgetx, binding, host) so tests can exercise the radio's
    veto, USB loss and binding. Protocol restarts emit EPOCH and IDENT records like R2's logger. `chunk` splits
    output into pieces of that many bytes to exercise reassembly."""

    def __init__(self, option=2, edgetx=0, chunk=None, tick_s=0.01, variant="c2"):
        here = Path(__file__).resolve().parent
        for tools in (here.parents[1] / "hopdiag-usb-audit" / "tools", here):   # repository, or a flat package
            if (tools / "p51ctl_model.py").is_file():
                if str(tools) not in sys.path:
                    sys.path.insert(0, str(tools))
                break
        import p51ctl_model as M
        self.M = M
        self.module = M.Module(variant)       # "c3x": the experimental USB connection latch
        self.module.option = option
        self.module.edgetx = edgetx
        self.module.init_preset(edgetx, False)
        self.t = 0.0; self.tick = tick_s; self.pending = b""; self.chunk = chunk; self.pseq = 1; self.closed = False

    def _plog(self, ev, a, b=0, c=0):
        body = f"P,{self.pseq},{int(self.t * 1e6)},{ev},{a},{b},{c},"
        self.pseq += 1
        self.pending += f"{body}*{xor(body.encode()):02X}\n".encode()

    def _step(self):
        """One loop() idle pass: TWO service calls, then Update_All's restart if the flag is set (IV-F009)."""
        m = self.module
        m.now = 1000 + int(self.t * 1000)
        out = m.service() + m.service()
        if m.flag:
            p = m.protocol_init()
            self._plog("EPOCH", m.epoch)
            self._plog("IDENT", self.M.PRESETS[p][0] << 16 | self.M.PRESETS[p][1])
        self.pending += out.encode("latin-1")

    def write(self, data): self.module.feed(data)

    def reopen(self):
        """Port closed and reopened at once: the host's unsent data is gone, DTR falls and rises between two
        service calls (what a fast close/open does); c3x latches the rise."""
        if hasattr(self.module, "dtr_rise"):
            self.module.dtr_rise()
        self.pending = b""

    def read(self):
        self.t += self.tick
        self._step()
        if self.chunk:
            b, self.pending = self.pending[:self.chunk], self.pending[self.chunk:]
        else:
            b, self.pending = self.pending, b""
        return b

    def now(self): return self.t
    def idle(self): pass
    def close(self): self.closed = True
