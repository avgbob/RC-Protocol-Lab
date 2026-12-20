"""IRX4 Plus 4-in-1 module as the capture instrument of the passive discovery engine (receive-only).

`Irx4Instrument.acquire(request)` has the interface of host/passive/instruments.py. It maps each engine request onto
what the module's radio chips can really do, and says so in the result:

  request                               chip      how
  energy survey / energy trace          CC2500    RSSI register (calibrated to about +-4 dB by the datasheet offset)
  raw capture <= 500 kbit/s
    16-bit sync, or 32-bit with two
    equal halves                        CC2500    the chip's own sync correlator (exact)
    24..40-bit sync                     CC2500    the chip correlates the LAST 16 bits (stated in the result)
    8-bit preamble sync (aa / 55)       CC2500    carrier-sense raw capture of the burst + host-side correlator
    32-bit sync, 62..64 bytes, or
    when the engine asks for the A7105  A7105     the sync as the chip's 32-bit ID code (exact), rate 500000/n
    aaaa / 5555 with alternative        CC2500    two captures, one after the other (one correlator)
  raw capture 1 or 2 Mbit/s
    24..40-bit sync                     nRF24L01  the sync is used as the receive address (no CRC, fixed length)
    8/16-bit preamble sync              --        REFUSED: the nRF24L01 has no short correlator. (An experimental
                                                  2-byte-address mode exists; off unless experimental=True.)

Outcomes (kept distinct, never merged into "nothing on air"):
  completed       the capture ran; `lines` may be empty (no sync / nothing above the threshold)
  refused         the module refused the setting (@err), or the request is outside the chip's limits
  no_response     the module stopped answering
  host_refused    the host allowlist rejected a line (a defect: reported, nothing was sent)
  device_error    anything else"""
from __future__ import annotations

import json
import os

import link as L

HERE = os.path.dirname(os.path.abspath(__file__))
CAPS = json.load(open(os.path.join(HERE, "caps", "irx4-plus-hdng-rx.json"), encoding="utf-8"))
PRESET = {250_000: "nrf250k", 1_000_000: "nrf1m", 2_000_000: "nrf2m"}
NRF_RATES = (250_000, 1_000_000, 2_000_000)
CC_MAX, NRF_MAX = 61, 32


def _bits(h):
    return [(int(h[i:i + 2], 16) >> (7 - j)) & 1 for i in range(0, len(h), 2) for j in range(8)]


def _hex(bits):
    return "".join("%02x" % int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits) - 7, 8))


def _find(hay, needle, limit):
    n = len(needle)
    for i in range(0, min(limit, len(hay) - n) + 1):
        if hay[i:i + n] == needle:
            return i
    return -1


class Irx4Instrument:
    live = True

    def __init__(self, link, inst_id="irx4-0", experimental=False):
        self.l = link
        self.id = inst_id
        self._phase = None
        self.experimental = experimental
        self.identity = link.verify()                    # raises unless it is the receive-only firmware
        self.chips = self.identity["chips"]
        self.caps = CAPS
        self.history = []                                # one record per acquisition (chip, path, limits)
        # continuous reception (host-only, firmware unchanged: rxraw runs until "stop"): an nRF24 capture asked with
        # keep_running is left running; the next capture with continue_previous and the SAME settings goes on reading
        # it without stop / retune (no gap). stop_when ends a wall-clock capture early (operator answered).
        self._open = None
        self.stop_when = None
        self._counts = self._counters(self.identity)    # cumulative firmware counters at the last check (SIM-02)

    @staticmethod
    def _counters(kv):
        out = {}
        for k in ("usbdrop", "ovf", "drop", "raw"):
            try:
                out[k] = int(kv.get(k))
            except (TypeError, ValueError):
                out[k] = None
        return out

    def _integrity(self):
        """firmware counters after an acquisition, compared with those before it (cumulative since power-up):
        usbdrop = bytes of output lines the module's USB ring dropped (lines that never reached this host),
        ovf = receive FIFO overflows, drop = frames discarded by the firmware's own checks (level / chip status).
        A non-zero usbdrop delta means lines of THIS acquisition are missing: its absences and gaps are not evidence."""
        try:
            kv = dict(x.split("=", 1) for x in self.l.cmd("info").split()[1:] if "=" in x)
        except Exception as e:  # noqa: BLE001
            return {"checked": False, "note": "counters not read: %s" % e}
        now = self._counters(kv)
        before, self._counts = self._counts, now
        d = {k: (now[k] - before[k]) if now[k] is not None and before.get(k) is not None else None for k in now}
        return {"checked": True, "usbdrop_bytes": d["usbdrop"], "fifo_overflows": d["ovf"],
                "firmware_discards": d["drop"], "lines_lost": bool(d["usbdrop"]),
                "guard": kv.get("guard")}

    @property
    def phase(self):
        return self._phase

    @property
    def virtual_time(self):
        """a simulated transport runs in its own (fast) time: an operator action 'during' a capture is applied as the
        capture starts, since wall-clock timing has no meaning there"""
        return hasattr(self.l.t, "phase")

    @phase.setter
    def phase(self, p):                 # simulated transports follow the operator's declared state at once
        self._phase = p
        if hasattr(self.l.t, "phase"):
            self.l.t.phase = p

    # ------------------------------------------------------------------ helpers
    def _phy(self, rate, chip):
        if rate in PRESET:
            return ["preset %s" % PRESET[rate]]
        return ["phy %d %d" % (rate, rate // 2)]

    def _run(self, setup, seconds=None, until_end=False, cont=False, keep=False):
        replies, lines = [], []
        if not cont:
            self.l.drain()
            for s in setup:
                replies.append([s, self.l.cmd(s)])
        for ev in self.l.events(seconds or 0, until_end=until_end, stop_when=None if until_end else self.stop_when):
            lines.append(ev)
            if ev.startswith("@end"):
                break
        if keep:
            return replies, lines
        try:
            replies.append(["stop", self.l.cmd("stop")])
        except L.Refused:
            pass
        # event lines that arrived between the end of the wait and the stop reply belong to this acquisition (on the
        # module they arrive after the wall-clock wait; cmd() parks them): keep them instead of discarding them
        if not lines or not lines[-1].startswith("@end"):
            lines += [p for p in self.l.pending if p.startswith("@")]
        self.l.pending = []
        return replies, lines

    def _end_open(self):
        self._open = None
        try:
            self.l.cmd("stop")
        except Exception:  # noqa: BLE001
            pass

    def _fail(self, req, outcome, note, setup=None, max_len=None):
        r = {"outcome": outcome, "lines": [], "note": note, "setup": setup or [], "served_by": [["irx4", self.id]]}
        if max_len:
            r["max_len"] = max_len
        return r

    def acquire(self, req):
        self.l.marker("operator: [%s] request %s" % (self.phase, json.dumps(req, sort_keys=True)))
        if not (req.get("kind") == "rxraw" and req.get("continue_previous")) and self._open:
            self._end_open()                             # any other request ends a running capture first
        try:
            res = getattr(self, "_" + req["kind"])(req)
        except L.Refused as e:
            res = self._fail(req, "refused", "module: %s" % e)
        except L.CommandRejected as e:
            res = self._fail(req, "host_refused", str(e))
        except L.NoResponse as e:
            res = self._fail(req, "no_response", str(e))
        except Exception as e:  # noqa: BLE001
            res = self._fail(req, "device_error", "%s: %s" % (type(e).__name__, e))
        finally:
            if not (self._open and req.get("keep_running")):
                self._open = None
                try:
                    self.l.cmd("stop")
                except Exception:  # noqa: BLE001
                    pass
        res.setdefault("served_by", [["irx4", self.id]])
        res["integrity"] = self._integrity()
        if res["integrity"].get("lines_lost"):
            res["note"] = "; ".join(x for x in (res.get("note"), "the module dropped %d bytes of output lines during this "
                                    "acquisition (USB): missing frames are not evidence of absence"
                                    % res["integrity"]["usbdrop_bytes"]) if x)
        if res["integrity"].get("guard") not in (None, "0"):
            raise L.NotReceiveOnly("the firmware's transmit guard tripped (guard=%s): stop and report this"
                                   % res["integrity"]["guard"])
        self.history.append({"request": req, "outcome": res["outcome"], "chip": res.get("chip"), "path": res.get("path"),
                             "note": res.get("note"), "lines": len(res["lines"]),
                             "integrity": res.get("integrity")})
        return res

    def _energy_chip(self):
        for c in ("cc2500", "cyrf6936", "a7105", "nrf24"):
            if self.chips.get(c):
                return c
        raise L.Refused("@err no radio chip answered")

    # ------------------------------------------------------------------ energy
    def _rssiscan(self, req):
        chip = self._energy_chip()
        top = {"cc2500": 85, "cyrf6936": 98, "a7105": 84, "nrf24": 125}[chip]
        last = min(req["last"], top)
        rate = min(req["rate"], 500_000) if chip == "cc2500" else req["rate"] if req["rate"] in NRF_RATES else 1_000_000
        setup = ["chip %s" % chip] + (["phy %d %d 812000" % (rate, rate // 2)] if chip == "cc2500" and req["rate"] > 500_000
                                      else self._phy(rate, chip)) + ["chplan 2400000000 1000000",
                 "rssiscan %d %d %d %d" % (req["first"], last, req["ms"], -req["min_dbm"])]
        replies, lines = self._run(setup, seconds=(last - req["first"] + 1) * req["ms"] / 1000.0, until_end=True)
        notes = []
        if last < req["last"]:
            notes.append("channels %d..%d are outside the %s tuning range and were not surveyed" % (last + 1, req["last"], chip))
        if chip != "cc2500":
            notes.append("levels from the %s are %s" % (chip, "above/below about -64 dBm only" if chip == "nrf24" else "uncalibrated"))
        return {"outcome": "completed", "lines": lines, "setup": setup, "replies": replies, "chip": chip, "path": "rssi",
                "note": "; ".join(notes) or None}

    def _rssitrace(self, req):
        chip = self._energy_chip()
        rate = min(req["rate"], 500_000) if chip == "cc2500" else req["rate"] if req["rate"] in NRF_RATES else 1_000_000
        setup = ["chip %s" % chip] + (["phy %d %d 812000" % (rate, rate // 2)] if chip == "cc2500" and req["rate"] > 500_000
                                      else self._phy(rate, chip)) + ["ch %d" % req["ch"],
                 "rssitrace %d %d %d" % (req["ms"], -req["min_dbm"], req.get("gap", 30))]
        replies, lines = self._run(setup, seconds=req["ms"] / 1000.0, until_end=True)
        # burst times are quantised by the sampling loop; the sample interval is not measured on hardware yet
        return {"outcome": "completed", "lines": lines, "setup": setup, "replies": replies, "chip": chip, "path": "rssi",
                "trace_ms": req["ms"], "note": None if chip == "cc2500" else "levels from the %s are not calibrated" % chip}

    # ------------------------------------------------------------------ raw capture
    def _rxraw(self, req):
        rate, n, sync, alt = req["rate"], req["len"], req["sync"].lower(), (req.get("alt") or "").lower() or None
        words = [sync] + ([alt] if alt else [])
        nb = 4 * len(sync)
        thr = -req["min_dbm"]
        secs = req.get("seconds", 4)
        a7 = rate and 500_000 % rate == 0 and nb == 32 and not alt and self.chips.get("a7105")
        if a7 and (req.get("chip") == "a7105" or CC_MAX < n <= 64):
            # exact 32-bit ID-code correlation, 64-byte buffer. No calibrated level (lvl= is the chip's raw number).
            st = ["chip a7105", "phy %d" % rate, "ch %d" % req["ch"], "sync %s" % sync, "rxraw %d %d" % (n, thr)]
            replies, lines = self._run(st, secs)
            return {"outcome": "completed", "lines": lines, "setup": st, "replies": replies, "chip": "a7105", "path": "id-code-sync",
                    "note": "A7105 with the FLYSKY modem settings; level not calibrated; not hardware-validated"}
        if req.get("chip") == "a7105":
            return self._fail(req, "refused", "instrument limit: the A7105 needs a 32-bit sync and a rate of 500000/n bit/s")
        if rate <= 500_000 and self.chips.get("cc2500"):
            base = ["chip cc2500"] + self._phy(rate, "cc2500") + ["ch %d" % req["ch"]]
            cap = CC_MAX if nb >= 16 else (8 * CC_MAX - nb - 16) // 8
            if n > cap:
                return self._fail(req, "refused", "instrument limit: the CC2500 holds %d bytes per capture; %d fit after this sync "
                                  "(requested %d)" % (CC_MAX, cap, n), max_len=cap)
            if nb >= 16:
                # the chip's correlator: exact for 16 bits and for 32 bits with equal halves, else the last 16 bits
                out, setup, replies, partial = [], [], [], False
                for w in words:
                    hw = w if (len(w) == 4 or (len(w) == 8 and w[:4] == w[4:])) else w[-4:]
                    partial |= hw != w
                    st = base + ["sync %s" % hw, "rxraw %d %d" % (n, thr)]
                    r, lines = self._run(st, secs / len(words))
                    setup += st
                    replies += r
                    out += lines
                note = []
                if partial:
                    note.append("the CC2500 correlates the last 16 bits of the %d-bit sync: captures that only share those 16 bits are possible" % nb)
                if len(words) > 1:
                    note.append("two sync words captured one after the other (%.1f s each): one correlator" % (secs / 2))
                return {"outcome": "completed", "lines": out, "setup": setup, "replies": replies, "chip": "cc2500",
                        "path": "chip-sync", "note": "; ".join(note) or None}
            # short (preamble) sync: carrier-sense capture of the burst, then the host correlates
            total = CC_MAX
            window = 8 * total - nb - 8 * n
            if window < 16:
                return self._fail(req, "refused", "instrument limit: %d bytes after an %d-bit sync do not fit a %d-byte CC2500 capture" % (n, nb, CC_MAX))
            st = base + ["sync none", "rxraw %d %d" % (total, thr)]
            replies, lines = self._run(st, secs)
            pats = [_bits(w) for w in words]
            out, miss = [], 0
            for l in lines:
                p = l.split()
                if len(p) < 4 or p[0] != "@raw":
                    continue
                bits = _bits(p[3])
                hits = [x for x in (_find(bits, pt, window) for pt in pats) if x >= 0]
                if not hits:
                    miss += 1
                    continue
                o = min(hits) + nb
                t = (int(p[1]) + int(o * 1e6 / rate)) & 0xFFFFFFFF
                out.append("@raw %d %s %s %s" % (t, p[2], _hex(bits[o:o + 8 * n]), " ".join(p[4:])))
            return {"outcome": "completed", "lines": out, "setup": st, "replies": replies, "chip": "cc2500",
                    "path": "carrier-sense+host-sync", "bursts": len(lines), "bursts_without_sync": miss,
                    "note": "carrier-sense capture (%d bursts, %d without the sync): bursts weaker than the chip's carrier-sense threshold are not captured" % (len(lines), miss)}
        if rate not in NRF_RATES or not self.chips.get("nrf24"):
            return self._fail(req, "refused", "instrument limit: no chip on this module receives %d bit/s" % rate)
        if n > NRF_MAX:
            return self._fail(req, "refused", "instrument limit: the nRF24L01 holds %d bytes per capture (requested %d)" % (NRF_MAX, n),
                              max_len=NRF_MAX)
        if nb < 24 and not self.experimental:
            return self._fail(req, "refused", "instrument limit: the nRF24L01 needs a sync of at least 24 bits; a %d-bit preamble "
                              "capture at %d bit/s is not possible on this module" % (nb, rate))
        base = ["chip nrf24"] + self._phy(rate, "nrf24") + ["ch %d" % req["ch"]]
        out, setup, replies = [], [], []
        cont_note = None
        for w in words:
            hw = {"aa": "00aa", "55": "0055"}.get(w, w[-10:])
            st = base + ["sync %s" % hw, "rxraw %d %d" % (n, thr)]
            single = len(words) == 1
            cont = single and req.get("continue_previous") and self._open == tuple(st)
            if single and req.get("continue_previous") and not cont:
                cont_note = "not continuous with the previous capture (settings differ or it had ended): a new capture started"
            if not cont and self._open:
                self._end_open()
            keep = single and bool(req.get("keep_running"))
            r, lines = self._run(st, secs / len(words), cont=cont, keep=keep)
            self._open = tuple(st) if keep else None
            setup += st if not cont else ["(continued: no stop, no retune)"]
            replies += r
            out += lines
        note = ["no level reading on the nRF24L01 (rpd=1: above about -64 dBm)"]
        if nb < 24:
            note.append("EXPERIMENTAL 2-byte address capture: yield unknown, not hardware-validated")
        if nb > 40:
            note.append("the last 40 bits of the sync are used as the address")
        if len(words) > 1:
            note.append("two sync words captured one after the other (%.1f s each)" % (secs / 2))
        if cont_note:
            note.append(cont_note)
        return {"outcome": "completed", "lines": out, "setup": setup, "replies": replies, "chip": "nrf24",
                "path": "address-sync", "note": "; ".join(note),
                "continuous": {"continued_previous": bool(req.get("continue_previous")) and not cont_note,
                               "left_running": bool(req.get("keep_running"))}}
