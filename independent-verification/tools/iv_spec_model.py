#!/usr/bin/env python3
"""Independent state-transition model of P51 USB control protocol 1, written from CONTROL_PROTOCOL.md and the
assignment's safety requirements, NOT from P51_usb_control.h or tools/p51ctl_model.py.

It predicts, per accepted line, (ok, code) and, per protocol restart, the preset that must run; and it records
whether the specification allows a restart at all. It deliberately encodes the specification's stated guarantees:
  G1  an APPLY whose restart has not yet happened is cancelled by revocation WITHOUT any restart (spec section 3)
  G2  control has an RF effect only for SGF22/F35 (assignment: no unsafe USB-triggered RF behaviour; spec scope)
  G3  a replayed reply is identical to the original (spec section 1)
Where the compiled firmware disagrees, either the firmware or the specification is wrong; tests/ decides which."""
from dataclasses import dataclass, field

LEASE_MAX, LINK_MS = 120, 2000
PRESET_BYTES = [(0x08, 0x14, 14, 0, 0, 0, 0), (0x09, 0x13, 14, 0, 0, 0, 0), (0x09, 0x13, 28, 0, 0, 0, 0), (0x09, 0x13, 28, 1, 0, 0, 0),
                (0x09, 0x13, 28, 1, 1, 0, 0), (0x41, 0x0F, 14, 0, 0, 0, 0), (0x41, 0x0F, 28, 1, 1, 0, 0), (0x09, 0x13, 0, 0, 0, 1, 0),
                (0x08, 0x14, 0, 0, 0, 1, 0), (0x08, 0x14, 14, 0, 0, 0, 1)]


def cfg(i):
    """Spec section 4, computed here from the formula, not from either implementation."""
    h = 2166136261
    for b in (1, i, *PRESET_BYTES[i]):
        h ^= b; h = (h * 16777619) % (1 << 32)
    return f"{h:08x}"


@dataclass
class Spec:
    option: int = 2; rx: int = 0; binding: bool = False; host: bool = True; sgf22_f35: bool = True
    armed: bool = False; lease_end: int = 0; last_valid: int = 0; nonce: str = ""; armed_rx: int = 0
    req: int = None; pend: int = None; applied: int = None; running: int = 0
    ctl_owed: bool = False                     # a restart the specification requires of the control code
    last: tuple = None                         # (seq, text) of the last executed line
    unsolicited: list = field(default_factory=list)

    # ---------------- revocation (spec section 5)
    def revoke(self, why, notify):
        had = self.armed or self.req is not None or self.pend is not None or self.applied is not None
        self.armed = False; self.req = self.pend = None; self.nonce = ""
        if self.applied is not None:
            self.applied = None
            self.ctl_owed = self.sgf22_f35 and self.running != self.rx       # G1: only to revert a running computer preset
        if had and notify: self.unsolicited.append("REVOKED_" + why)

    def periodic(self, now):
        if not self.host:
            if self.armed or self.applied is not None: self.revoke("USB", True)
        elif self.option != 2:
            if self.armed or self.applied is not None or self.req is not None: self.revoke("OPTION", True)
        elif not self.sgf22_f35:
            if self.armed or self.applied is not None or self.req is not None: self.revoke("SCOPE", True)
        elif self.armed and self.rx != self.armed_rx: self.revoke("TX", True)
        elif self.armed and now >= self.lease_end: self.revoke("LEASE", True)
        elif self.armed and now - self.last_valid > LINK_MS: self.revoke("LINK", True)

    # ---------------- one accepted, well-framed line (framing is tested elsewhere)
    def line(self, seq, text, now):
        if self.last and self.last[0] == seq and text.split()[0] not in ("STOP", "HELLO"):
            return ("REPLAY", None) if self.last[1] == text else (False, "SEQ_REUSED")
        self.last_valid = now
        r = self.verb(text.split(), now)
        self.last = None if text.split()[0] == "HELLO" else (seq, text)
        return r

    def verb(self, t, now):
        v, a = t[0], t[1:]
        if v in ("PING", "CAPS", "VERBS", "STATUS"): return (True, v)
        if v == "STOP": self.revoke("STOP", False); return (True, "STOPPED")
        if v == "HELLO": self.revoke("HELLO", False); return (True, "SESSION")
        if v in ("BIND", "LOG", "EXP", "PARAM"): return (False, "UNSUPPORTED")
        if self.option != 2: return (False, "OPTION_NOT_PERMIT")
        if not self.sgf22_f35: return (False, "NOT_P51")                 # G2 (proposed protocol addition, IV-F002)
        if v == "ARM":
            if len(a) != 3 or not 1 <= len(a[0]) <= 8 or not a[1].isdigit(): return (False, "SYNTAX")
            if not 1 <= int(a[1]) <= LEASE_MAX: return (False, "LEASE_RANGE")
            if not set("PMRF") <= set(a[2]): return (False, "PREREQ_MISSING")
            if self.armed: return (False, "ALREADY_ARMED")
            if self.binding: return (False, "BIND_ACTIVE")
            self.armed, self.nonce, self.lease_end, self.armed_rx = True, a[0], now + int(a[1]) * 1000, self.rx
            return (True, f"ARMED_{int(a[1])}")
        if v == "RENEW":
            if not self.armed or len(a) != 2 or a[0] != self.nonce or not a[1].isdigit() or not 1 <= int(a[1]) <= LEASE_MAX:
                return (False, "RENEW_REFUSED")
            self.lease_end = now + int(a[1]) * 1000; return (True, "RENEWED")
        if v == "DISARM": self.revoke("DISARM", False); return (True, "DISARMED")
        if not self.armed: return (False, "NOT_ARMED")
        if v == "SET":
            if len(a) != 2 or a[0] != "preset": return (False, "SYNTAX")
            s = a[1][2:] if a[1].startswith("RX") else a[1]
            if not s.isdigit() or int(s) > 9: return (False, "PRESET_RANGE")
            self.req, self.pend = int(s), None; return (True, f"REQUESTED_RX{int(s):02d}")
        if v == "VALIDATE":
            if self.req is None: return (False, "NOTHING_TO_VALIDATE")
            self.pend = self.req; return (True, f"PENDING_RX{self.pend:02d}_{cfg(self.pend)}")
        if v == "APPLY":
            if self.pend is None or len(a) != 1 or a[0] != cfg(self.pend): return (False, "APPLY_REFUSED")
            if self.binding: return (False, "BIND_ACTIVE")
            p = self.pend; self.req = self.pend = None; self.applied = p
            self.ctl_owed = self.sgf22_f35 and p != self.running       # G2
            return (True, f"APPLIED_RX{p:02d}")
        return (False, "UNKNOWN_VERB")

    # ---------------- protocol restart (whoever caused it)
    @property
    def restart_owed(self): return self.ctl_owed

    def radio_change(self, rx=None, sgf22=None):
        """The radio's own model change: restarts at once (Update_All); returns the preset that must run, or None."""
        if rx is not None: self.rx = rx
        if sgf22 is not None: self.sgf22_f35 = sgf22
        if not self.sgf22_f35:
            self.periodic_scope(); self.ctl_owed = False; return None
        return self.restart()

    def periodic_scope(self):
        if self.armed or self.applied is not None or self.req is not None: self.revoke("SCOPE", True)

    def restart(self):
        """Preset that must run after a restart: the computer's only while every gate still holds; else the radio's."""
        if self.applied is not None and (self.binding or self.rx != self.armed_rx or not self.armed):
            self.revoke("BIND" if self.binding else "TX", True)
        self.running = self.applied if self.applied is not None else self.rx
        self.ctl_owed = False
        return self.running
