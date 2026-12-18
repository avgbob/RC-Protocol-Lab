"""Instrument calibration model: what the receiving instrument can and cannot observe, built from MEASUREMENTS taken
during the run (and from the recorded corpus in replay), each item labelled:

  MEASURED   taken from this instrument's own output in this run
  BOUND      an inequality the measurements imply (e.g. re-arm time <= x)
  ASSUMED    not measurable with the data at hand; stated, with the decisions it affects

The engine asks the model before choosing an acquisition (capture length, whether a duplicate can be seen at all) and
the report lists every limitation that shaped a conclusion. Nothing here is specific to a transmitter."""
from __future__ import annotations

import math
import statistics
from collections import defaultdict

REARM_ASSUMED_US = 200          # mpm-v2 raw capture re-arm after a capture: not measured on this device


class InstrumentModel:
    def __init__(self, inst_id, caps=None):
        self.id = inst_id
        self.caps = caps or {}
        self.accepted = {}                 # setting -> accepted / refused (device replies)
        self.max_raw_bytes = None          # largest rxraw length the device accepted in this run
        self.min_gap_us = {}               # (rate, len) -> smallest interval between two captures (bounds re-arm)
        self.noise = []                    # energy-survey maxima with nothing declared on (dBm)
        self.levels = []                   # captured frame RSSI (dBm)
        self.offchannel = []               # (delta_ch, delta_db, evidence) same content seen on two channels
        self.sync_equivalence = []         # (sync_a, sync_b, shift_bits, evidence)
        self.window_limits = []            # captures that ended before a frame did
        self.clock = []                    # (period_us measured, source)
        self.gaps = []                     # corpus gaps / refusals that blocked a question

    # ------------------------------------------------------------------ observations
    def setting(self, kind, value, ok, evidence):
        self.accepted[(kind, str(value))] = {"ok": ok, "evidence": evidence}
        if kind == "rxraw_len" and ok:
            self.max_raw_bytes = max(self.max_raw_bytes or 0, int(value))

    def captures(self, times_us, nbytes, rate, evidence):
        t = sorted(times_us)
        if len(t) > 1:
            g = min(b - a for a, b in zip(t, t[1:]) if b > a) if any(b > a for a, b in zip(t, t[1:])) else None
            if g is not None:
                k = (rate, nbytes)
                if k not in self.min_gap_us or g < self.min_gap_us[k][0]:
                    self.min_gap_us[k] = (g, evidence)

    def survey_noise(self, levels_dbm):
        self.noise += list(levels_dbm)

    def frame_levels(self, rssi):
        self.levels += [r for r in rssi if r is not None]

    def offchannel_copy(self, d_ch, d_db, evidence):
        self.offchannel.append((d_ch, round(d_db, 1), evidence))

    def sync_equiv(self, a, b, shift, evidence):
        self.sync_equivalence.append((a, b, shift, evidence))

    def window(self, needed_bytes, had_bytes, evidence):
        self.window_limits.append((needed_bytes, had_bytes, evidence))

    def period(self, us, evidence):
        self.clock.append((us, evidence))

    def gap(self, what, why, evidence):
        self.gaps.append({"what": what, "why": why, "evidence": evidence})

    # ------------------------------------------------------------------ predictions used by the planner
    @staticmethod
    def busy_us(nbytes, rate):
        return 8.0 * nbytes * 1e6 / rate

    def rearm(self, rate=None, nbytes=None):
        """(value, label): the smallest observed capture-to-capture interval minus the busy time is an UPPER bound"""
        b = None
        for (r, n), (g, ev) in self.min_gap_us.items():
            ub = g - self.busy_us(n, r)
            if b is None or ub < b[0]:
                b = (ub, ev)
        return {"assumed_us": REARM_ASSUMED_US, "label": "ASSUMED",
                "upper_bound_us": round(b[0]) if b else None, "upper_bound_label": "BOUND" if b else None,
                "bound_evidence": b[1] if b else None}

    def observable_spacing(self, spacing_us, nbytes, rate):
        """can a second frame `spacing_us` after a captured one be captured with `nbytes` captures?"""
        busy = self.busy_us(nbytes, rate)
        if busy >= spacing_us:
            return {"observable": False, "why": "capture busy %.0f us >= spacing %.0f us" % (busy, spacing_us)}
        if busy + REARM_ASSUMED_US >= spacing_us:
            return {"observable": "unknown", "why": "busy %.0f us + re-arm (ASSUMED %d us) >= spacing" % (busy, REARM_ASSUMED_US)}
        return {"observable": True, "why": "busy %.0f us + re-arm (ASSUMED %d us) < spacing %.0f us"
                                           % (busy, REARM_ASSUMED_US, spacing_us)}

    def min_capture_bytes(self, block_end_bit_after_sync):
        """smallest whole-byte capture holding everything up to bit `block_end_bit_after_sync` (counted from the end
        of the configured sync), one byte margin for a one-bit alignment shift"""
        return int(math.ceil(block_end_bit_after_sync / 8.0)) + 1

    def floor_dbm(self):
        if not self.noise:
            return None
        return statistics.median(self.noise)

    # ------------------------------------------------------------------ report
    def to_dict(self):
        oc = defaultdict(list)
        for d, db, ev in self.offchannel:
            oc[d].append(db)
        return {
            "instrument": self.id,
            "max_raw_bytes_accepted": {"value": self.max_raw_bytes, "label": "MEASURED" if self.max_raw_bytes else None},
            "settings": [{"setting": k[0], "value": k[1], **v} for k, v in sorted(self.accepted.items())],
            "rearm": self.rearm(),
            "capture_intervals": [{"rate": r, "bytes": n, "min_interval_us": g, "busy_us": round(self.busy_us(n, r)),
                                   "evidence": ev, "label": "MEASURED"} for (r, n), (g, ev) in sorted(self.min_gap_us.items())],
            "noise_floor_dbm": {"median_max": self.floor_dbm(), "label": "MEASURED" if self.noise else None,
                                "samples": len(self.noise)},
            "frame_level_dbm": {"min": min(self.levels), "max": max(self.levels), "label": "MEASURED"} if self.levels else None,
            "offchannel_response": [{"delta_channels": d, "delta_db_median": statistics.median(v), "n": len(v),
                                     "label": "MEASURED", "mechanism": "UNRESOLVED (instrument selectivity or emitter "
                                     "spectrum; needs a second instrument or a known signal generator)"}
                                    for d, v in sorted(oc.items())],
            "sync_equivalence": [{"sync_a": a, "sync_b": b, "shift_bits": s, "evidence": ev, "label": "MEASURED"}
                                 for a, b, s, ev in self.sync_equivalence],
            "capture_window_limits": [{"needed_bytes": n, "captured_bytes": h, "evidence": ev}
                                      for n, h, ev in self.window_limits],
            "clock": {"periods_us": [{"us": round(u, 2), "evidence": ev} for u, ev in self.clock],
                      "absolute_accuracy": "UNRESOLVED: one instrument, no time reference; a period measured here and "
                                           "on another instrument differ by the two clocks' ppm offsets",
                      "label": "MEASURED" if self.clock else None},
            "blocked": self.gaps,
        }
