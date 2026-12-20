"""One guided step on top of the continuous reader (HOPDIAG-NG M1 stage 2).

The receiver is configured once and keeps running; showing an instruction, waiting for the operator, pressing Record
and showing NOW only add marks to the store. Nothing is started, stopped or decoded when the operator acts, so an
instruction left on screen for minutes changes nothing but the length of the stored stream.

    step = GuidedStep(reader, RxConfig(ch=36, length=32, sync="710f55"))
    step.ensure_receiving()            # chip/preset/ch/sync/rxraw, only when the running config differs
    step.instruction_shown("...")      # mark
    step.record_pressed()              # mark + info (opens the loss bracket)
    step.now_shown()                   # mark: the boundary, host time of the prompt
    cap = step.finish(action_s=6, pre_s=2)   # waits for the action interval on the module clock, info (closes the
                                             # bracket), returns the segments (segments.Timeline.capture)

Every command still goes through the receive-only allowlist of irx4/link.py."""
from __future__ import annotations

import time

from segments import Timeline  # noqa: E402


class RxConfig:
    def __init__(self, ch, length=32, sync=None, chip="nrf24", preset="nrf1m", min_dbm=-75):
        self.ch, self.length, self.sync, self.chip, self.preset, self.min_dbm = ch, length, sync, chip, preset, min_dbm

    def commands(self):
        c = ["chip %s" % self.chip, "preset %s" % self.preset, "ch %d" % self.ch]
        if self.sync:
            c.append("sync %s" % self.sync)
        c.append("rxraw %d %d" % (self.length, -self.min_dbm))
        return c

    def key(self):
        return (self.chip, self.preset, self.ch, self.sync, self.length, self.min_dbm)


class GuidedStep:
    def __init__(self, reader, cfg, sleep=time.sleep, timeline_kw=None):
        self.r = reader
        self.cfg = cfg
        self.sleep = sleep
        self.timeline_kw = timeline_kw or {}
        self.now_host = None
        self.record_host = None

    def ensure_receiving(self):
        running = getattr(self.r, "_hdng_rx_key", None)
        if running == (self.r.epoch, self.cfg.key()):
            return False
        if running is not None:
            self.r.request("stop")
        for c in self.cfg.commands():
            self.r.request(c)
        self.r._hdng_rx_key = (self.r.epoch, self.cfg.key())
        self.r.mark("receiver_configured", ch=self.cfg.ch, sync=self.cfg.sync, length=self.cfg.length)
        return True

    def instruction_shown(self, text, step=None):
        return self.r.mark("instruction_shown", text=text, step=step)

    def record_pressed(self, step=None):
        rec = self.r.mark("record_pressed", step=step)
        self.record_host = rec["host_t"]
        self.r.request("info")
        return rec

    def now_shown(self, step=None):
        rec = self.r.mark("now_shown", step=step)
        self.now_host = rec["host_t"]
        return rec

    def finish(self, action_s, pre_s=2.0, reaction_s=0.0, tail_s=0.0, margin_s=0.25, timeout_s=30.0):
        """wait until the module clock has passed the end of the action (plus tail) and the reader has read past it,
        close the loss bracket with info, and cut the segments"""
        assert self.now_host is not None, "now_shown() first"
        end_host = self.now_host + action_s + reaction_s + tail_s + margin_s
        deadline = self.r.clock() + timeout_s
        while self.r.clock() < end_host and self.r.clock() < deadline:
            self.sleep(min(0.05, max(0.0, end_host - self.r.clock())))
        try:
            self.r.request("info")
        except Exception as e:  # noqa: BLE001  (a lost link is recorded in the store and shows in the segment loss)
            self.r.mark("bracket_failed", error=str(e))
        tl = Timeline(self.r.store, **self.timeline_kw)
        cap = tl.capture(self.now_host, action_s, pre_s=pre_s, reaction_s=reaction_s, tail_s=tail_s, ch=self.cfg.ch)
        cap["record_host"] = self.record_host
        return cap
