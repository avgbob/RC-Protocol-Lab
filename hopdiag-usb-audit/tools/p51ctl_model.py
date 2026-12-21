#!/usr/bin/env python3
"""Executable reference model of the proposed P51 USB-control layer (INTEGRATION_DESIGN.md). Not firmware.

It fixes the semantics the firmware and the GUI must share: line framing, duplicate handling, authorisation lease,
the validate -> pending -> apply-at-epoch-boundary flow, revocation, and the reset state. tests/test_p51ctl_model.py
checks every Phase H requirement against it. Firmware built later must pass the same vectors (tests/vectors.json)."""
import hashlib, json

FW_ID = "r2-e41004b8"           # firmware identity reported in every ack (first 8 hex of the image SHA-256)
OPTION_PERMIT = 2               # EdgeTX SGF22 option value that permits computer control (0 log, 1 no log, unchanged)
LEASE_MAX_S = 120               # longest authorisation the firmware grants
LINK_TIMEOUT_MS = 2000          # no valid line for this long while armed -> revoke
PRESETS = range(0, 10)          # RX00..RX09, the R2 table; nothing else can be selected
# operator-confirmed physical prerequisites, one letter each in ARM: P propellers off, M motors disconnected,
# R aircraft restrained, F transmitter failsafe verified
PREREQ_ALL = ("P", "M", "R", "F")


def frame(body):
    x = 0
    for c in body.encode():
        x ^= c
    return f"{body}*{x:02X}"


class Module:
    def __init__(self, edgetx_preset=0, option=0):
        self.edgetx_preset, self.option = edgetx_preset, option
        self.reset()

    # ---- power-on / reset: control disabled, nothing persisted
    def reset(self):
        self.armed = False; self.lease_end = 0; self.nonce = None; self.session = 0; self.epoch = 0
        self.computer = None; self.pending = None; self.active = self.edgetx_preset; self.last_rx = 0
        self.last = None; self.events = []; self.reinits = 0

    def cfg_hash(self, preset):
        return hashlib.sha256(f"{FW_ID}:{preset}".encode()).hexdigest()[:8]

    def effective(self):
        return self.pending if self.pending is not None else (self.computer if self.armed and self.computer is not None else self.edgetx_preset)

    def ack(self, seq, ok, code):
        return f"Z,{seq},{'OK' if ok else 'ERR'},{code},fw={FW_ID},exp=RX{self.active:02d},cfg={self.cfg_hash(self.active)},s={self.session},e={self.epoch}"

    def revoke(self, why):
        if self.armed or self.pending is not None or self.computer is not None:
            self.events.append(("REVOKE", why))
        self.armed = False; self.pending = None; self.computer = None; self.nonce = None
        if self.active != self.edgetx_preset:
            self.pending_boundary(self.edgetx_preset, "revert")

    def pending_boundary(self, preset, why):
        # the only way RF configuration changes: the existing protocol re-init (new epoch), never mid-experiment
        self.active = preset; self.epoch += 1; self.reinits += 1; self.events.append(("EPOCH", why, preset))

    # ---- periodic: called from loop() idle time
    def tick(self, now_ms):
        if self.option != OPTION_PERMIT:
            self.revoke("option")                     # transmitter-side veto, always wins
        elif self.armed and (now_ms >= self.lease_end or now_ms - self.last_rx > LINK_TIMEOUT_MS):
            self.revoke("lease" if now_ms >= self.lease_end else "link")

    # ---- one line from USB
    def line(self, raw, now_ms):
        if len(raw) > 63:
            return self.ack(0, False, "LINE_TOO_LONG")
        star = raw.rfind("*")
        body = raw[:star] if star >= 0 else raw
        tok = body.split(" ")
        seq = int(tok[0]) if tok and tok[0].isdigit() and 1 <= int(tok[0]) <= 65535 else 0
        if star < 0 or len(raw) - star != 3:
            return self.ack(seq, False, "NO_CHECKSUM")
        x = 0
        for c in body.encode():
            x ^= c
        if raw[star + 1:] != f"{x:02X}":
            return self.ack(seq, False, "BAD_CHECKSUM")
        if not seq or len(tok) < 2:
            return self.ack(0, False, "SYNTAX")
        digest = hashlib.sha256(body.encode()).hexdigest()
        if tok[1] in ("STOP", "HELLO"):                 # idempotent; never blocked by duplicate memory
            self.last_rx = now_ms; r = self.execute(seq, tok[1:], now_ms); self.last = (seq, digest, r); return r
        if self.last and self.last[0] == seq:
            return self.last[2] if self.last[1] == digest else self.ack(seq, False, "SEQ_REUSED")
        self.last_rx = now_ms
        r = self.execute(seq, tok[1:], now_ms)
        self.last = (seq, digest, r)
        return r

    def execute(self, seq, t, now):
        v = t[0]
        if v in ("PING", "CAPS", "STATUS"):
            return self.ack(seq, True, v)
        if v == "STOP":                                 # emergency stop: always accepted, never needs authorisation
            self.revoke("stop"); return self.ack(seq, True, "STOPPED")
        if v == "HELLO":                                # new host session; clears duplicate memory and any authorisation
            self.revoke("hello"); self.session += 1; return self.ack(seq, True, "SESSION")
        if self.option != OPTION_PERMIT:
            return self.ack(seq, False, "OPTION_NOT_PERMIT")
        if v == "ARM":                                  # ARM <nonce> <lease_s> <prereq letters, e.g. PMRF>
            if len(t) != 4 or not t[2].isdigit():
                return self.ack(seq, False, "SYNTAX")
            lease = int(t[2]); pre = set(t[3])
            if not 1 <= lease <= LEASE_MAX_S:
                return self.ack(seq, False, "LEASE_RANGE")
            if not set(PREREQ_ALL) <= pre:
                return self.ack(seq, False, "PREREQ_MISSING")
            if self.armed:
                return self.ack(seq, False, "ALREADY_ARMED")  # no silent extension: DISARM/STOP first, or RENEW
            self.armed = True; self.nonce = t[1]; self.lease_end = now + lease * 1000; self.events.append(("ARM", lease))
            return self.ack(seq, True, f"ARMED_{lease}")
        if v == "RENEW":                                # explicit, logged, needs the ARM nonce, never beyond LEASE_MAX_S from now
            if not self.armed or len(t) != 3 or t[1] != self.nonce or not t[2].isdigit() or not 1 <= int(t[2]) <= LEASE_MAX_S:
                return self.ack(seq, False, "RENEW_REFUSED")
            self.lease_end = now + int(t[2]) * 1000; self.events.append(("RENEW", int(t[2])))
            return self.ack(seq, True, "RENEWED")
        if not self.armed or now >= self.lease_end:
            return self.ack(seq, False, "NOT_ARMED")
        if v == "SET" and len(t) == 3 and t[1] == "preset":
            p = t[2][2:] if t[2].startswith("RX") else t[2]
            if not p.isdigit() or int(p) not in PRESETS:
                return self.ack(seq, False, "PRESET_RANGE")
            self.computer = int(p); return self.ack(seq, True, f"COMPUTER_RX{int(p):02d}")
        if v == "VALIDATE":
            if self.computer is None:
                return self.ack(seq, False, "NOTHING_TO_VALIDATE")
            self.pending = self.computer; return self.ack(seq, True, f"PENDING_RX{self.pending:02d}_{self.cfg_hash(self.pending)}")
        if v == "APPLY":                                # APPLY <cfg hash>: must match what was validated
            if self.pending is None or len(t) != 2 or t[1] != self.cfg_hash(self.pending):
                return self.ack(seq, False, "APPLY_REFUSED")
            p = self.pending; self.pending = None; self.pending_boundary(p, "apply")
            return self.ack(seq, True, f"ACTIVE_RX{p:02d}")
        if v == "DISARM":
            self.revoke("disarm"); return self.ack(seq, True, "DISARMED")
        return self.ack(seq, False, "UNKNOWN_VERB")


if __name__ == "__main__":
    m = Module(option=OPTION_PERMIT)
    for i, b in enumerate(["HELLO", "ARM n1 60 " + "".join(PREREQ_ALL), "SET preset RX04", "VALIDATE"], 1):
        print(m.line(frame(f"{i} {b}"), 100 * i))
    print(m.line(frame(f"5 APPLY {m.cfg_hash(4)}"), 500)); print(json.dumps(m.events))
