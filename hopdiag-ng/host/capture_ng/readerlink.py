"""irx4.link.Link's interface on top of the continuous reader (HOPDIAG-NG M1 stage 2).

Irx4Instrument, the engine and the runner keep calling cmd / events / drain / verify / marker / close exactly as before;
underneath, one reader thread owns the port and stores every line, so nothing the host does (decoding, waiting for the
operator, a slow page) can stop the port from being read. The module firmware and its serial protocol are unchanged.

Differences from Link, all on purpose:
  * events() hands out stored lines from a cursor; lines that arrived while a command waited for its reply are not
    parked in a separate list, they are simply the next stored lines (Link.pending stays empty);
  * drain() moves the cursor to the end of the store; nothing is deleted from the store, so the evidence stays;
  * the legacy transcript (`<utc> <monotonic> <dir> <text>`) is still written, from the store, in arrival order, so
    existing tools (reanalyse_xn297_session, corpus import) read new sessions unchanged; the store's own JSON-lines copy
    additionally keeps link events and partial lines.
`store` and `reader` are exposed so the engine can cut capture segments on the module clock (segments.py)."""
from __future__ import annotations

import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.join(HERE, "..", "irx4") not in sys.path:
    sys.path.append(os.path.join(HERE, "..", "irx4"))
import link as L  # noqa: E402

from reader import ContinuousReader, RawStore  # noqa: E402


class _TransportHandle:
    """what callers that reach into link.t (runner reopen, virtual-time checks) see: close() and nothing else"""

    def __init__(self, rl):
        self._rl = rl

    def close(self):
        self._rl.reader.stop(send_stop=False)


class ReaderLink:
    def __init__(self, open_transport, transcript=None, store=None, store_path=None, clock=time.monotonic, **reader_kw):
        self.tf = transcript
        self.store = store if store is not None else RawStore(store_path)
        self._written = 0
        self.store.add_listener(self._transcribe)
        self.reader = ContinuousReader(open_transport, self.store, clock=clock, **reader_kw)
        self.reader.start()
        if not self.reader.connected:
            self.reader.stop(send_stop=False)
            raise L.NoResponse("instrument not connected: %s" % (self.reader.failed or "no answer"))
        self.cursor = len(self.store)
        self.pending = []
        self.device_us = None
        self.identity = None
        self.sent = []
        self.t = _TransportHandle(self)

    # ------------------------------------------------------------------ transcript
    def _transcribe(self, rec):
        if not self.tf:
            return
        k = rec["kind"]
        d = {"line": "<", "sent": ">", "mark": "M", "partial": "<", "link": "M"}.get(k)
        if d is None:
            return
        text = rec["text"] if k in ("line", "sent", "mark") else ("[partial line] " + rec["text"] if k == "partial"
                                                                   else "[link] " + rec["text"])
        self.tf.write("%s %.6f %s %s\n" % (L._utc(), rec["host_t"], d, text))
        self.tf.flush()

    def marker(self, text):
        self.store.append("mark", self.reader.clock(), self.reader.epoch, text, label="marker")

    # ------------------------------------------------------------------ commands and events
    def cmd(self, line, timeout=3.0):
        r = self.reader.request(line, timeout=timeout)
        self.sent.append(line)
        return r

    def _next(self, timeout):
        """the next stored event line after the cursor (str), '' when none arrived within timeout"""
        while True:
            recs = self.store.since(self.cursor)
            for r in recs:
                self.cursor = r["seq"] + 1
                if r["kind"] == "line" and r["text"].startswith("@") and r["lk"] not in ("reply_ok", "reply_err"):
                    return r["text"]
                if r["kind"] == "link" and r.get("event") == "disconnected":
                    raise L.NoResponse("the instrument link was lost (%s)" % r["text"])
            if not self.store.wait_new(self.cursor, timeout):
                return ""
            timeout = 0.0

    def events(self, seconds, until_end=False, idle_timeout=5.0, stop_when=None):
        """same contract as Link.events on the module; durations on the reader's clock (the wall clock on hardware)"""
        clk = self.reader.clock
        wall_end = clk() + (2 * seconds + 5.0 if until_end else seconds)
        last = clk()
        while clk() < wall_end:
            if stop_when is not None and stop_when():
                return
            r = self._next(0.05)
            if not r:
                if until_end and clk() - last > idle_timeout:
                    raise L.NoResponse("no line for %.0f s before the end of the command" % idle_timeout)
                continue
            last = clk()
            yield r
            if r.startswith("@end"):
                return
        if until_end:
            raise L.NoResponse("the command did not end (@end) within %.0f s" % (2 * seconds + 5.0))

    def drain(self, seconds=0.05):
        time.sleep(seconds)
        self.cursor = len(self.store)
        self.pending = []

    def verify(self):
        return L.Link.verify(self)

    def close(self):
        self.reader.stop(send_stop=True)
        self.store.close()
