"""Experimental transmitter profiles (host side): profile JSON -> frames and a timed schedule, built only from the
generic encoding primitives. Nothing here talks to a radio; the output is a list of (time, channel, on-air bytes)
that a simulator, a Sonoff receive check or, once authorized, a transmitter backend can consume.

Timing is data: period, duplicate count and duplicate spacing are independent parameters; the schedule mode is
'fixed_channel' (one channel) or 'sequence' (an explicit, operator-supplied channel list). No adaptive timing and no
inferred hopping rule is applied. The throttle is forced to its rest value unless an INIT window is open (the same
bench interlock as the HOPDIAG engine)."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass

from . import primitives as P


def _int(x):
    return int(x, 0) if isinstance(x, str) else int(x)


@dataclass
class Profile:
    raw: dict

    @classmethod
    def load(cls, path):
        return cls(json.load(open(path, encoding="utf-8")))

    # -- framing
    def spec(self, inner=True) -> P.FramingSpec:
        f = self.raw["framing"]
        o, i = f["outer_crc"], f["inner_crc"]
        return P.FramingSpec(
            preamble=bytes.fromhex(self.raw["phy"]["preamble_hex"]), address=bytes.fromhex(self.raw["phy"]["address_hex"]),
            outer=P.CrcSpec(_int(o["poly"]), _int(o["init"]), o["reflected"]), outer_covers_address=o["covers_address"],
            inner=P.InnerCheck(P.CrcSpec(_int(i["poly"]), _int(i["init"]), i["reflected"]), i["cover_from"], i["cover_to"],
                               i["hi_pos"], i["lo_pos"]) if inner else None,
            conv_g0=_int(f["fec"]["conv_g0"]), conv_g1=_int(f["fec"]["conv_g1"]),
            pn9_bit_reversed=f["fec"]["pn9_bit_reversed"])

    def _ids(self, name):
        return bytes.fromhex(self.raw["identities"][name + "_hex"])

    def plaintext(self, kind, controls=None, init_window=False) -> bytes:
        n = self.raw["framing"]["plaintext_bytes"]
        out = bytearray(n)
        table = self.raw["advertised_channel_table"]["values"]
        ctl = self.raw["controls"]
        for fld in self.raw["frames"][kind]["fields"]:
            pos, what = fld[0], fld[1]
            if what == "const":
                out[pos] = fld[2] & 0xFF
            elif what == "id":
                out[pos] = self._ids(fld[2])[fld[3]]
            elif what == "table":
                out[pos] = table[fld[2]] & 0xFF
            elif what == "control":
                name = fld[2]
                c = ctl[name]
                rest = c.get("rest", c.get("centre", 0))
                v = (controls or {}).get(name, rest)
                v = max(c["min"], min(c["max"], int(v)))
                if c["kind"] == "oneway" and not init_window:
                    v = rest                     # bench interlock: throttle stays at rest outside an INIT window
                out[pos] = v & 0xFF
        return bytes(out)

    def frame(self, kind, controls=None, init_window=False) -> dict:
        enc = P.encode_frame(self.plaintext(kind, controls, init_window), self.spec(inner=True))
        enc["kind"] = kind
        return enc

    # -- schedule
    def schedule(self, phase, duration_us, frames_fn, t0_us=0):
        """phase: 'bind' or 'operational'. frames_fn(slot_index) -> frame dict. Returns [(t_us, channel, frame)].
        Each slot carries `duplicates` copies spaced `duplicate_spacing_us`; slots are `period_us` apart."""
        s = self.raw["schedule"][phase]
        per, dup, sp = float(s["period_us"]), int(s["duplicates"]), float(s["duplicate_spacing_us"])
        chans = s["channels"]
        mode = s.get("mode", "fixed_channel")
        if mode not in ("fixed_channel", "sequence"):
            raise ValueError("schedule mode must be fixed_channel or sequence (no inferred hopping)")
        out, k = [], 0
        while k * per < duration_us:
            ch = chans[0] if mode == "fixed_channel" else chans[k % len(chans)]
            fr = frames_fn(k)
            for d in range(dup):
                t = t0_us + k * per + d * sp
                if t - t0_us < duration_us:
                    out.append((t, ch, fr))
            k += 1
        return out

    def unresolved(self):
        return list(self.raw["evidence"]["unresolved"])


def default_profile_path():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "profiles", "experimental",
                        "two_motor_toy_aircraft.json")
