"""Continuous serial reader (HOPDIAG-NG M1 stage 1, fixes capture defect 1).

One thread owns the instrument's port from open to close. It reads whatever bytes arrive, cuts them into lines and
appends every line, with the host receive time, to an append-only RawStore. It never decodes, never analyses and has no
notion of instructions, prompts, buttons or screens: the user interface can be slow, paused or left on one instruction
for minutes and the port is still read. Capture boundaries are separate `mark` records that other code adds to the same
store (stage 2 turns them into device-time segments).

Commands go through the same reader (`request`): the line is checked against the receive-only allowlist of
irx4/link.py, written, and the reply is the first @ok/@err line the reader stores after it. Event lines (@raw, @rssi,
...) that arrive while a command waits are stored like any other line; nothing is parked or discarded.

Failure handling, all recorded as `link` records in the store so the evidence shows them:
  * a read error or end of file closes the transport, the bytes of an unfinished line are stored as a `partial` record
    (raw evidence, never parsed as a frame), and the reader reconnects with back-off through the transport factory;
    every connection has its own `epoch` number;
  * a line that arrives across several reads is assembled; a stray carriage return is removed; undecodable bytes are
    kept with replacement characters and flagged.

The deterministic core (`ReaderCore.feed`) takes the host time as an argument, so virtual-time simulations and replays
drive exactly the code the thread runs."""
from __future__ import annotations

import json
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.join(HERE, "..", "irx4") not in sys.path:
    sys.path.append(os.path.join(HERE, "..", "irx4"))
import link as L  # noqa: E402  (receive-only allowlist, exceptions)

STORE_FORMAT = "hdng-raw-store/1"


def line_kind(text):
    """what a device line is, without interpreting its content"""
    if text.startswith("@raw "):
        return "raw"
    if text.startswith("@ok"):
        return "reply_ok"
    if text.startswith("@err"):
        return "reply_err"
    if text.startswith("@"):
        return "event"
    if text.startswith("#"):
        return "banner"
    return "other"


class RawStore:
    """append-only record list shared by the reader (writer) and everything else (readers). Records are dicts:
       seq      position in the store (0, 1, 2, ...), never reused
       kind     line | partial | link | mark | sent
       host_t   host monotonic time (s) when the record was made (for a line: when its last byte was read)
       epoch    connection number (0 before the first connection)
       text     the line / the partial bytes (decoded, replacement characters if not ASCII) / the event text
    plus kind-specific fields (lk = line_kind for lines; label and data for marks; bad_bytes for undecodable input).
    An optional JSON-lines sink keeps a durable copy, one record per line, flushed per record."""

    def __init__(self, sink_path=None):
        self._recs = []
        self._cv = threading.Condition()
        self._sink = open(sink_path, "a", encoding="utf-8") if sink_path else None
        self._listeners = []
        if self._sink and self._sink.tell() == 0:
            self._sink.write(json.dumps({"format": STORE_FORMAT}) + "\n")

    def append(self, kind, host_t, epoch, text="", **kw):
        with self._cv:
            rec = {"seq": len(self._recs), "kind": kind, "host_t": host_t, "epoch": epoch, "text": text, **kw}
            if kind == "line":
                rec["lk"] = line_kind(text)
            self._recs.append(rec)
            if self._sink:
                self._sink.write(json.dumps(rec, sort_keys=True) + "\n")
                self._sink.flush()
            for fn in self._listeners:
                try:
                    fn(rec)
                except Exception:  # noqa: BLE001  (a failing transcript writer must not stop the reader)
                    pass
            self._cv.notify_all()
            return rec

    def add_listener(self, fn):
        """fn(record) is called for every new record, in store order, from the appending thread"""
        with self._cv:
            self._listeners.append(fn)

    def __len__(self):
        with self._cv:
            return len(self._recs)

    def since(self, seq):
        with self._cv:
            return list(self._recs[seq:])

    def records(self):
        with self._cv:
            return list(self._recs)

    def wait_new(self, seq, timeout):
        """block until a record with position >= seq exists (True) or the timeout passes (False)"""
        end = time.monotonic() + timeout
        with self._cv:
            while len(self._recs) <= seq:
                left = end - time.monotonic()
                if left <= 0:
                    return False
                self._cv.wait(left)
            return True

    def close(self):
        if self._sink:
            self._sink.close()
            self._sink = None

    @staticmethod
    def load(path):
        """a store written by the JSON-lines sink"""
        st = RawStore()
        with open(path, encoding="utf-8") as f:
            for ln in f:
                r = json.loads(ln)
                if "seq" in r:
                    st._recs.append(r)
        return st

    @staticmethod
    def from_transcript(path):
        """a stored session transcript (`<utc> <monotonic> <dir> <text>`, dir > sent, < received, M marker) as a raw
        store: received lines keep their recorded host time. This is how the original sessions are replayed through the
        new segmenter; their host times carry the old reader's stalls, which is exactly what the clock map must see
        through."""
        st = RawStore()
        with open(path, encoding="utf-8", errors="replace") as f:
            for ln in f:
                p = ln.rstrip("\n").split(" ", 3)
                if len(p) < 4:
                    continue
                try:
                    t = float(p[1])
                except ValueError:
                    continue
                d, text = p[2], p[3]
                if d == "<":
                    st.append("line", t, 1, text)
                elif d == ">":
                    st.append("sent", t, 1, text)
                elif d == "M":
                    st.append("mark", t, 1, text, label="transcript_marker")
        return st


class LineAssembler:
    """bytes -> complete lines; keeps the unfinished tail between reads"""

    def __init__(self, max_line=4096):
        self.buf = b""
        self.max_line = max_line
        self.overlong = 0

    def feed(self, b):
        self.buf += b
        out = []
        while True:
            i = self.buf.find(b"\n")
            if i < 0:
                break
            out.append(self.buf[:i])
            self.buf = self.buf[i + 1:]
        if len(self.buf) > self.max_line:            # no newline for far longer than any device line: keep it as evidence
            out.append(self.buf)
            self.buf = b""
            self.overlong += 1
        return out

    def take_partial(self):
        b, self.buf = self.buf, b""
        return b


def _text(b):
    t = b.decode("ascii", "replace").rstrip("\r")
    return t, t.count("\ufffd")


class ReaderCore:
    """the deterministic part of the reader: feed bytes with the host time at which they were read"""

    def __init__(self, store):
        self.store = store
        self.asm = LineAssembler()
        self.epoch = 0
        self.stats = {"bytes": 0, "lines": 0, "partials": 0, "connects": 0, "disconnects": 0, "reads": 0,
                      "max_read_gap_s": 0.0, "bad_byte_lines": 0}
        self._last_read = None

    def connected(self, host_t, note=""):
        self.epoch += 1
        self.stats["connects"] += 1
        self.asm = LineAssembler()
        return self.store.append("link", host_t, self.epoch, "connected" + (": " + note if note else ""), event="connected")

    def feed(self, b, host_t):
        if self._last_read is not None:
            self.stats["max_read_gap_s"] = max(self.stats["max_read_gap_s"], host_t - self._last_read)
        self._last_read = host_t
        self.stats["reads"] += 1
        if not b:
            return []
        self.stats["bytes"] += len(b)
        recs = []
        for raw in self.asm.feed(b):
            t, bad = _text(raw)
            if not t:
                continue
            kw = {"bad_bytes": bad} if bad else {}
            self.stats["bad_byte_lines"] += bool(bad)
            recs.append(self.store.append("line", host_t, self.epoch, t, **kw))
            self.stats["lines"] += 1
        return recs

    def stopped(self, host_t):
        """Preserve an unfinished byte tail on ordinary close, separately from loss."""
        part = self.asm.take_partial()
        if part:
            t, bad = _text(part)
            self.store.append("partial", host_t, self.epoch, t, nbytes=len(part), bad_bytes=bad)
            self.stats["partials"] += 1
        self.store.append("link", host_t, self.epoch, "reader stopped", event="stopped")

    def disconnected(self, host_t, reason):
        """the transport failed: keep the unfinished line as a partial record (never parsed), then the link event"""
        part = self.asm.take_partial()
        if part:
            t, bad = _text(part)
            self.store.append("partial", host_t, self.epoch, t, nbytes=len(part), bad_bytes=bad)
            self.stats["partials"] += 1
        self.stats["disconnects"] += 1
        self._last_read = None
        return self.store.append("link", host_t, self.epoch, "disconnected: %s" % reason, event="disconnected")


class ContinuousReader:
    """the reader thread. open_transport() returns an object with read_chunk(timeout) -> bytes (b'' when nothing
    arrived; raises OSError or returns None when the port is gone), write(bytes) and close(). Transports that only offer
    readline(timeout) are wrapped by LineTransportAdapter."""

    def __init__(self, open_transport, store=None, clock=time.monotonic, reconnect=True,
                 backoff_s=(0.2, 0.5, 1.0, 2.0), max_connect_attempts=None, chunk_timeout=0.05):
        self.open_transport = open_transport
        self.store = store if store is not None else RawStore()
        self.clock = clock
        self.core = ReaderCore(self.store)
        self.reconnect = reconnect
        self.backoff_s = backoff_s
        self.max_connect_attempts = max_connect_attempts
        self.chunk_timeout = chunk_timeout
        self.t = None
        self._stop = threading.Event()
        self._up = threading.Event()
        self._wlock = threading.Lock()          # one writer at a time
        self._rlock = threading.Lock()          # one command waiting for its reply at a time
        self._th = None
        self.failed = None

    # ------------------------------------------------------------------ thread
    def start(self, wait_connected=5.0):
        self._th = threading.Thread(target=self._loop, name="hdng-reader", daemon=True)
        self._th.start()
        if wait_connected:
            self._up.wait(wait_connected)
        return self

    @property
    def connected(self):
        return self._up.is_set()

    @property
    def epoch(self):
        return self.core.epoch

    def _connect(self):
        attempts = 0
        while not self._stop.is_set():
            try:
                t = self.open_transport()
                if t is None:
                    raise OSError("no transport")
                self.t = t
                self.core.connected(self.clock())
                self._up.set()
                return True
            except Exception as e:  # noqa: BLE001
                attempts += 1
                self.store.append("link", self.clock(), self.core.epoch, "connect failed: %s" % e, event="connect_failed")
                if not self.reconnect or (self.max_connect_attempts and attempts >= self.max_connect_attempts):
                    self.failed = str(e)
                    return False
                self._stop.wait(self.backoff_s[min(attempts - 1, len(self.backoff_s) - 1)])
        return False

    def _loop(self):
        while not self._stop.is_set():
            if self.t is None and not self._connect():
                break
            try:
                b = self.t.read_chunk(self.chunk_timeout)
                if b is None:
                    raise EOFError("end of stream")
            except Exception as e:  # noqa: BLE001
                self._up.clear()
                self.core.disconnected(self.clock(), "%s: %s" % (type(e).__name__, e))
                try:
                    self.t.close()
                except Exception:  # noqa: BLE001
                    pass
                self.t = None
                if not self.reconnect:
                    break
                continue
            self.core.feed(b, self.clock())
        self._up.clear()

    def stop(self, send_stop=True):
        if send_stop and self.connected:
            try:
                self.request("stop", timeout=1.0)
            except Exception:  # noqa: BLE001
                pass
        self._stop.set()
        if self._th:
            self._th.join(timeout=5)
        self.core.stopped(self.clock())
        if self.t is not None:
            try:
                self.t.close()
            except Exception:  # noqa: BLE001
                pass
            self.t = None

    # ------------------------------------------------------------------ marks and commands
    def mark(self, label, **data):
        """a boundary or annotation from the host (operator answered, NOW shown, capture requested ...)"""
        return self.store.append("mark", self.clock(), self.core.epoch, label, label=label, data=data)

    def send(self, line):
        L.check_command(line)                 # receive-only allowlist; raises CommandRejected before anything is sent
        if not self.connected or self.t is None:
            raise L.NoResponse("instrument not connected")
        with self._wlock:
            rec = self.store.append("sent", self.clock(), self.core.epoch, line)
            self.t.write((line + "\n").encode("ascii"))
        return rec

    def request(self, line, timeout=3.0):
        """send one command and return its reply text (the first @ok/@err stored after the command was sent)"""
        with self._rlock:
            sent = self.send(line)
            seq, ep = sent["seq"] + 1, sent["epoch"]
            end = time.monotonic() + timeout
            while True:
                for r in self.store.since(seq):
                    seq = r["seq"] + 1
                    if r["kind"] == "link" and r.get("event") == "disconnected" and r["epoch"] == ep:
                        raise L.NoResponse("link lost while waiting for the reply to %r" % line)
                    if r["kind"] == "line" and r["epoch"] == ep and r["lk"] in ("reply_ok", "reply_err"):
                        if r["lk"] == "reply_err":
                            raise L.Refused(r["text"])
                        return r["text"]
                left = end - time.monotonic()
                if left <= 0:
                    raise L.NoResponse("no reply to %r" % line)
                self.store.wait_new(seq, min(left, 0.2))


class LineTransportAdapter:
    """wraps a transport that only has readline(timeout) (irx4.link.ProcTransport, test doubles) into read_chunk"""

    def __init__(self, t):
        self.t = t

    def read_chunk(self, timeout):
        l = self.t.readline(timeout)
        if l is None:
            return b""
        return (l.rstrip("\n") + "\n").encode("ascii", "replace")

    def write(self, b):
        self.t.write(b)

    def close(self):
        self.t.close()
