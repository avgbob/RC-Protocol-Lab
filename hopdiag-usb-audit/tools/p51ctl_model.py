#!/usr/bin/env python3
"""Pure-Python implementation of P51 USB-control protocol 1, for GUI adapters and simulators.

It is an independent second implementation of fw/control-src/Multiprotocol/P51_usb_control.h.
tests/test_model_vs_firmware.py drives both with the same random streams and requires identical output, byte for byte.
The specification is CONTROL_PROTOCOL.md. If this model and the firmware ever disagree, the firmware is
authoritative and this file is the bug."""

PROTO = 1
OPTION_PERMIT = 2
LEASE_MAX_S = 120
LINK_MS = 2000
NPRESET = 10
NOSEL = 0xFF
LINE_MAX = 63
READ_MAX = 64
FW_ID = "p51r2c2"          # c2: IV-F001/F002/F003/F012 corrected; c1 superseded
WHY = ["NONE", "STOP", "DISARM", "HELLO", "LEASE", "LINK", "OPTION", "USB", "TX", "BIND", "SCOPE"]
CODE_MAX = 47              # S.code / S.last_code hold 47 characters
READONLY = ("PING", "STATUS", "CAPS", "VERBS")
# R2 p51_configs: high, low, a1_count, listen, stock_grid, reconnect, cold_a1
PRESETS = [(0x08, 0x14, 14, 0, 0, 0, 0), (0x09, 0x13, 14, 0, 0, 0, 0), (0x09, 0x13, 28, 0, 0, 0, 0), (0x09, 0x13, 28, 1, 0, 0, 0),
           (0x09, 0x13, 28, 1, 1, 0, 0), (0x41, 0x0F, 14, 0, 0, 0, 0), (0x41, 0x0F, 28, 1, 1, 0, 0), (0x09, 0x13, 0, 0, 0, 1, 0),
           (0x08, 0x14, 0, 0, 0, 1, 0), (0x08, 0x14, 14, 0, 0, 0, 1)]


def fnv(data, h=2166136261):
    for b in data:
        h = ((h ^ b) * 16777619) & 0xFFFFFFFF
    return h


def cfg_hash(idx):
    """FNV-1a 32 over [PROTO, index, 7 preset bytes]; 0 for an index outside the table."""
    return fnv(bytes([PROTO, idx, *PRESETS[idx]])) if 0 <= idx < NPRESET else 0


def xor(s):
    x = 0
    for c in s.encode("latin-1"):
        x ^= c
    return x


def frame(body):
    return f"{body}*{xor(body):02X}"


class Module:
    """Environment inputs are attributes (option, edgetx, binding, host, in_scope, epoch, now); feed() queues USB bytes;
    service() is one glue service call and returns the reply text taken by the host; protocol_init() is the
    firmware's protocol restart."""

    def __init__(self, variant="c2"):
        self.variant = variant           # "c3x": the experimental USB connection latch (fw/control3x-src)
        self.option, self.edgetx, self.binding, self.host, self.epoch, self.now = 2, 0, False, True, 1, 1000
        self.in_scope = True       # the radio selected SGF22/F35 (c2)
        self.withdrawn = 0
        self.inbuf = b""; self.flag = False
        self.reset()
        self.init_preset(self.edgetx, False)

    def reset(self):
        self.armed = False; self.lease_end = self.last_rx = 0; self.nonce = ""; self.armed_tx = 0
        self.requested = self.pending = self.override = self.active = NOSEL; self.pending_hash = 0; self.restart_req = False
        self.session = 0; self.have_last = False; self.last_seq = 0; self.last_hash = 0; self.last_ok = False; self.last_code = ""
        self.code = ""; self.code_ok = False; self.flushed = 0
        self.taken = self.cut = self.gen = self.usb_gen = 0; self.need_hello = False; self.reconnects = 0
        self.inl = bytearray(); self.in_over = False; self.out = ""; self.note = 0

    # ---- firmware entry points
    def effective(self):
        return self.override if self.override != NOSEL else self.edgetx

    def init_preset(self, edgetx, binding):
        p = edgetx
        if self.override != NOSEL:
            if binding or edgetx != self.armed_tx or not self.armed:
                self.note = 9 if binding else 8 if edgetx != self.armed_tx else 2
                self.override = NOSEL; self.armed = False; self.requested = self.pending = NOSEL
            else:
                p = self.override
        self.active = p; self.restart_req = False
        return p

    def protocol_init(self):
        self.flag = False; self.epoch += 1
        if not self.in_scope:
            return None                # another protocol: its init never consults the presets
        return self.init_preset(self.edgetx, self.binding)

    def feed(self, data):
        self.inbuf += data.encode("latin-1") if isinstance(data, str) else data

    def service(self, drain=True):
        self.poll()
        # glue (c2): this model's flag is only ever raised here (radio requests are raised and consumed inside one
        # Update_All, outside any service call), so a pending flag no longer needed is withdrawn (IV-F001); it is
        # never raised out of scope (IV-F002)
        if self.flag and not self.restart_req:
            self.flag = False; self.withdrawn += 1
        if self.restart_req and not self.flag and self.in_scope:
            self.flag = True
        if not self.host:
            self.out = ""; return ""
        if not drain:
            return ""
        r, self.out = self.out, ""
        return r

    # ---- internals (mirror P51_usb_control.h)
    def ack(self, seq, ok, code):
        self.code = code[:CODE_MAX]; self.code_ok = ok
        a = self.active if self.active != NOSEL else self.edgetx
        fw = "p51r2c3x" if self.variant == "c3x" else FW_ID   # outside the f-string: Python < 3.12 cannot nest quotes
        body = (f"Z,{seq},{'OK' if ok else 'ERR'},{code},fw={fw},exp=RX{a:02d},cfg={cfg_hash(a):08x},"
                f"s={self.session & 0xFFFF},e={self.epoch & 0xFFFF}")
        self.out = f"{body}*{xor(body):02X}\n"

    def revoke(self, why):
        had = self.armed or self.requested != NOSEL or self.pending != NOSEL or self.override != NOSEL
        self.armed = False; self.requested = self.pending = NOSEL; self.nonce = ""
        if self.override != NOSEL:
            self.override = NOSEL; self.restart_req = self.active != NOSEL and self.active != self.edgetx
        if had and why not in (1, 2, 3):
            self.note = why

    @staticmethod
    def num(t, lo, hi):
        if not t or not t.isascii() or not t.isdigit():
            return None
        v = 0
        for ch in t:
            if v > 100000:
                return None
            v = v * 10 + ord(ch) - 48
        return v if lo <= v <= hi else None

    def status(self, seq):
        def px(p):
            return "--" if p == NOSEL else f"{p:02d}"
        left = (self.lease_end - self.now + 999) // 1000 if self.armed and self.lease_end > self.now else 0
        self.ack(seq, True, f"STATUS;tx=RX{px(self.edgetx)};req=RX{px(self.requested)};pend=RX{px(self.pending)};"
                            f"act=RX{px(self.active)};eff=RX{px(self.effective())};arm={int(self.armed)};lease={left};"
                            f"opt={self.option};rst={int(self.restart_req)}")

    def execute(self, seq, t, now):
        v = t[0]; nt = len(t)
        if v == "PING": return self.ack(seq, True, "PING")
        if v == "CAPS": return self.ack(seq, True, f"CAPS;p={PROTO};pr=0-{NPRESET - 1};lm={LEASE_MAX_S};lk={LINK_MS}")
        if v == "VERBS": return self.ack(seq, True, "VERBS;HELLO.PING.CAPS.VERBS.STATUS.STOP.ARM.RENEW.DISARM.SET.VALIDATE.APPLY")
        if v == "STATUS": return self.status(seq)
        if v == "STOP": self.revoke(1); return self.ack(seq, True, "STOPPED")
        if v == "HELLO":
            self.revoke(3); self.session = (self.session + 1) & 0xFFFF; self.need_hello = False
            return self.ack(seq, True, "SESSION")
        if self.variant == "c3x" and self.need_hello: return self.ack(seq, False, "NEED_HELLO")
        if v in ("BIND", "LOG", "EXP", "PARAM"): return self.ack(seq, False, "UNSUPPORTED")
        if self.option != OPTION_PERMIT: return self.ack(seq, False, "OPTION_NOT_PERMIT")
        if not self.in_scope: return self.ack(seq, False, "NOT_P51")
        if v == "ARM":
            lease = self.num(t[2], 0, 100000) if nt == 4 else None
            if nt != 4 or not 1 <= len(t[1]) <= 8 or lease is None: return self.ack(seq, False, "SYNTAX")
            if not 1 <= lease <= LEASE_MAX_S: return self.ack(seq, False, "LEASE_RANGE")
            if not all(c in t[3] for c in "PMRF"): return self.ack(seq, False, "PREREQ_MISSING")
            if self.armed: return self.ack(seq, False, "ALREADY_ARMED")
            if self.binding: return self.ack(seq, False, "BIND_ACTIVE")
            self.armed = True; self.nonce = t[1]; self.lease_end = (now + lease * 1000) & 0xFFFFFFFF; self.armed_tx = self.edgetx
            return self.ack(seq, True, f"ARMED_{lease}")
        if v == "RENEW":
            lease = self.num(t[2], 1, LEASE_MAX_S) if nt == 3 else None
            if not self.armed or nt != 3 or t[1] != self.nonce or lease is None: return self.ack(seq, False, "RENEW_REFUSED")
            self.lease_end = (now + lease * 1000) & 0xFFFFFFFF; return self.ack(seq, True, "RENEWED")
        if v == "DISARM": self.revoke(2); return self.ack(seq, True, "DISARMED")
        if not self.armed: return self.ack(seq, False, "NOT_ARMED")
        if v == "SET":
            if nt != 3 or t[1] != "preset": return self.ack(seq, False, "SYNTAX")
            s = t[2][2:] if t[2].startswith("RX") else t[2]
            p = self.num(s, 0, NPRESET - 1)
            if p is None: return self.ack(seq, False, "PRESET_RANGE")
            self.requested = p; self.pending = NOSEL; return self.ack(seq, True, f"REQUESTED_RX{p:02d}")
        if v == "VALIDATE":
            if self.requested == NOSEL: return self.ack(seq, False, "NOTHING_TO_VALIDATE")
            self.pending = self.requested; self.pending_hash = cfg_hash(self.pending)
            return self.ack(seq, True, f"PENDING_RX{self.pending:02d}_{self.pending_hash:08x}")
        if v == "APPLY":
            if self.pending == NOSEL or nt != 2 or len(t[1]) != 8 or t[1] != f"{self.pending_hash:08x}":
                return self.ack(seq, False, "APPLY_REFUSED")
            if self.binding: return self.ack(seq, False, "BIND_ACTIVE")
            p = self.pending; self.pending = self.requested = NOSEL; self.override = p; self.restart_req = self.active != p
            return self.ack(seq, True, f"APPLIED_RX{p:02d}")
        return self.ack(seq, False, "UNKNOWN_VERB")

    def line(self, raw, now):
        i = 0; sq = 0
        while i < len(raw) and i < 6 and 48 <= raw[i] <= 57:
            sq = sq * 10 + raw[i] - 48; i += 1
        seq = sq if i and i < len(raw) and raw[i] == 32 and 1 <= sq <= 65535 else 0
        star = raw.rfind(b"*")
        if star < 0 or len(raw) - star != 3: return self.ack(seq, False, "NO_CHECKSUM")
        body = raw[:star]
        x = 0
        for b in body: x ^= b
        if raw[star + 1:] != f"{x:02X}".encode(): return self.ack(seq, False, "BAD_CHECKSUM")
        h = fnv(body)
        t = [p for p in body.decode("latin-1").split(" ") if p][:6]
        if not seq or len(t) < 2 or len(t) > 5: return self.ack(seq, False, "SYNTAX")
        idem = t[1] in ("STOP", "HELLO")
        if not idem and self.have_last and seq == self.last_seq:
            if h != self.last_hash: return self.ack(seq, False, "SEQ_REUSED")
            if t[1] not in READONLY:
                self.ack(seq, self.last_ok, (self.last_code + ";rep=1")[:55]); self.last_rx = now; return
        self.last_rx = now
        self.execute(seq, t[1:], now)
        self.have_last = True; self.last_seq = seq; self.last_hash = h; self.last_ok = self.code_ok; self.last_code = self.code
        if t[1] == "HELLO": self.have_last = False

    def dtr_rise(self):
        """c3x: SET_CONTROL_LINE_STATE with DTR rising (USB interrupt): latch the stream position and a generation."""
        self.cut = (self.taken + len(self.inbuf)) & 0xFFFFFFFF; self.gen = (self.gen + 1) & 0xFFFFFFFF

    def _take(self, k):
        self.inbuf = self.inbuf[k:]; self.taken = (self.taken + k) & 0xFFFFFFFF

    def stale_left(self):
        d = (self.cut - self.taken) & 0xFFFFFFFF
        return 0 if d & 0x80000000 else d

    def tick(self, now):
        if self.variant == "c3x" and self.gen != self.usb_gen:
            self.usb_gen = self.gen; self.reconnects += 1
            if self.armed or self.override != NOSEL: self.revoke(7)
            self.inl = bytearray(); self.in_over = False; self.have_last = False; self.need_hello = True
            self.out = ""
        if not self.host:
            if self.armed or self.override != NOSEL: self.revoke(7)
            if self.variant == "c3x":
                self.cut = self.taken; self.need_hello = True; self.have_last = False   # r3
            self.inl = bytearray(); self.in_over = False
            k = min(READ_MAX, len(self.inbuf)); self._take(k); self.flushed += k   # c2: stale input
            return
        if self.option != OPTION_PERMIT:
            if self.armed or self.override != NOSEL or self.requested != NOSEL: self.revoke(6)
            return
        if not self.in_scope:
            if self.armed or self.override != NOSEL or self.requested != NOSEL or self.pending != NOSEL: self.revoke(10)
            self.restart_req = False; return
        if self.armed and self.edgetx != self.armed_tx: return self.revoke(8)
        if self.armed and ((now - self.lease_end) & 0xFFFFFFFF) < 0x80000000: return self.revoke(4)
        if self.armed and ((now - self.last_rx) & 0xFFFFFFFF) > LINK_MS: return self.revoke(5)

    def poll(self):
        now = self.now
        self.tick(now)
        if not self.host: return False
        if self.variant == "c3x":
            k = min(READ_MAX, self.stale_left(), len(self.inbuf))
            if k: self._take(k); self.flushed += k
            if self.stale_left(): return k > 0
        if self.out: return False
        if self.note:
            n, self.note = self.note, 0
            self.ack(0, True, f"REVOKED_{WHY[n] if n < len(WHY) else 'NONE'}"); return True
        n = 0; worked = False
        while n < READ_MAX and self.inbuf:
            if self.variant == "c3x" and self.gen != self.usb_gen: break   # r4 (no effect without concurrency)
            c = self.inbuf[0]; self._take(1); n += 1; worked = True
            if c in (13, 10):
                if not self.inl: continue
                if self.in_over: self.ack(0, False, "LINE_TOO_LONG")
                else: self.line(bytes(self.inl), now)
                self.inl = bytearray(); self.in_over = False
                break
            if len(self.inl) < LINE_MAX: self.inl.append(c)
            else: self.in_over = True
        return worked
