#!/usr/bin/env python3
"""HOPDIAG-NG M1 stage 1: the continuous serial reader (capture_ng/reader.py).

  1. line assembly: any split of the byte stream into reads gives the same lines; CR removed; undecodable bytes kept
     and flagged; an overlong run without newline kept as evidence;
  2. partial record: bytes of an unfinished line at a disconnect are stored as a `partial`, never as a line;
  3. module buffering (virtual time, simmodule): at a frame rate the old reading pattern could not keep up with, the
     old pattern (host stops reading while it decodes) loses whole lines in the module ring; the continuous reader
     loses none, whatever the host-side buffer size;
  4. instruction left on screen for 6 minutes (virtual time): the reader keeps every line, no module loss, read gaps
     stay at the poll interval;
  5. real thread, delayed user input: the user-interface thread sleeps; the reader thread keeps reading at full rate;
  6. commands during streaming: `info` gets its reply while @raw lines flow, no line is consumed by the command;
     a transmit-type command is refused before anything is written;
  7. disconnect and reconnect: the partial line is kept, the epoch changes, lines after the reconnect carry the new
     epoch, a command waiting for its reply is told the link was lost, a command while disconnected is refused;
  8. the durable JSON-lines copy of the store reloads identically.
No hardware, no RF: transports are in-memory doubles."""
import os
import random
import sys
import tempfile
import threading
import time

H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(H, "capture_ng"))
sys.path.insert(0, os.path.join(H, "irx4"))
import link as L  # noqa: E402
import reader as R  # noqa: E402
import simmodule as SM  # noqa: E402

fails = 0


def check(ok, msg):
    global fails
    print(("PASS " if ok else "FAIL ") + msg, flush=True)
    fails += not ok


# 1. line assembly ----------------------------------------------------------------------------------------------------
rnd = random.Random(7)
lines = ["@raw %d 21 %s rpd=1" % (1000 + i * 4000, "".join("%02x" % rnd.randrange(256) for _ in range(32)))
         for i in range(200)]
stream = "".join(l + ("\r\n" if i % 5 == 0 else "\n") for i, l in enumerate(lines)).encode()
ok_all = True
for trial in range(20):
    st = R.RawStore()
    core = R.ReaderCore(st)
    core.connected(0.0)
    i = 0
    while i < len(stream):
        n = rnd.choice([1, 2, 3, 7, 64, 500, 4096])
        core.feed(stream[i:i + n], i / 1e6)
        i += n
    got = [r["text"] for r in st.records() if r["kind"] == "line"]
    ok_all &= got == lines
check(ok_all, "20 random splits of 200 lines into reads (1..4096 bytes) give the same 200 lines, CR removed")
st = R.RawStore()
core = R.ReaderCore(st)
core.connected(0.0)
core.feed(b"@raw 5 21 ab\xff\xfecd rpd=1\n", 0.1)
r = st.records()[-1]
check(r["kind"] == "line" and r.get("bad_bytes") == 2 and "\ufffd" in r["text"], "undecodable bytes kept and flagged (%r)" % r["text"])
core.feed(b"x" * 5000, 0.2)
check(st.records()[-1]["text"] == "x" * 5000 and core.asm.overlong == 1, "5000 bytes without newline kept as one overlong record")

# 2. partial record -----------------------------------------------------------------------------------------------------
st = R.RawStore()
core = R.ReaderCore(st)
core.connected(0.0)
core.feed(b"@raw 100 21 aabbcc rpd=1\n@raw 200 21 dd", 0.1)
core.disconnected(0.2, "OSError: device reports readiness to read but returned no data")
kinds = [(r["kind"], r["text"]) for r in st.records()]
check(kinds[1] == ("line", "@raw 100 21 aabbcc rpd=1") and kinds[2] == ("partial", "@raw 200 21 dd")
      and kinds[3][0] == "link", "unfinished line at a disconnect stored as a partial record, then the link event: %s" % kinds[1:])
check(not any(r["kind"] == "line" and r["text"].startswith("@raw 200") for r in st.records()), "the partial is never stored as a line")


# 3. module buffering in virtual time ----------------------------------------------------------------------------------
def run_sim(policy, host_buf, rate_hz=400, seconds=20.0, stalls=(), dev0=2_360_000_000):
    src = SM.raw_line_source(rate_hz, dev0 + 1000, dev0 + int(seconds * 1e6), seed=3)
    mod = SM.SimModule(src, host_buf=host_buf, dev0_us=dev0)
    st = R.RawStore()
    core = R.ReaderCore(st)
    core.connected(0.0)
    mod.host_write("rxraw 32 nrf24 1000000 21 aaaaaa")
    if policy == "continuous":
        SM.host_continuous(mod, core, seconds + 0.5)
    else:
        SM.host_with_stalls(mod, core, seconds + 0.5, stalls)
    raws = [r for r in st.records() if r["kind"] == "line" and r["lk"] == "raw"]
    sent = [e for e in mod.emitted if e[2]]
    return mod, core, raws, sent


# the old engine stopped reading while it decoded the pre-action recording (20.7 ms per stored line measured on the
# original sessions); a 400-line pre-action recording therefore meant ~8.3 s without a read
stall = [(5.0, 5.0 + 400 * 0.0207)]
for hb in (1024, 4096, 65536):
    mod, core, raws, sent = run_sim("legacy", hb, stalls=stall)
    lost_old = len(mod.emitted) - len(sent)
    check(mod.usbdrop > 0 and lost_old > 0,
          "host buffer %d B, old reading pattern with an 8.3 s decode stall: module ring loses %d lines (usbdrop %d B)"
          % (hb, lost_old, mod.usbdrop))
    mod, core, raws, sent = run_sim("continuous", hb)
    check(mod.usbdrop == 0 and len(raws) == len(mod.emitted) == len(sent) and core.stats["max_read_gap_s"] <= 0.0105,
          "host buffer %d B, continuous reader at 400 lines/s: %d of %d lines stored, usbdrop 0, longest read gap %.3f s"
          % (hb, len(raws), len(mod.emitted), core.stats["max_read_gap_s"]))

# 4. instruction left on screen for six minutes ------------------------------------------------------------------------
mod, core, raws, sent = run_sim("continuous", 4096, rate_hz=150, seconds=360.0, dev0=(1 << 32) - 180_000_000)
wrapped = sum(1 for a, b in zip(raws, raws[1:]) if int(b["text"].split()[1]) < int(a["text"].split()[1]))
check(mod.usbdrop == 0 and len(raws) == len(mod.emitted) and len(raws) > 50000,
      "6 minutes with the instruction on screen at 150 lines/s: %d lines stored, none lost" % len(raws))
check(wrapped == 1, "the 32-bit device counter wrapped once during those 6 minutes and the lines around it are kept")


# 5-7. real thread -----------------------------------------------------------------------------------------------------
class FakeModule:
    """bytes source for the real reader thread: emits @raw lines at a set rate, answers allowed commands, can fail"""

    def __init__(self, rate_hz=2000):
        self.rate = rate_hz
        self.t0 = time.monotonic()
        self.n = 0
        self.pending = b""
        self.written = []
        self.fail_after = None
        self.closed = False
        self.lock = threading.Lock()

    def read_chunk(self, timeout):
        if self.closed:
            raise OSError("closed")
        time.sleep(min(timeout, 0.002))
        with self.lock:
            due = int((time.monotonic() - self.t0) * self.rate)
            out = self.pending
            self.pending = b""
            while self.n < due:
                out += b"@raw %d 21 00112233445566778899aabbccddeeff rpd=1\n" % ((self.n * 500) % (1 << 32))
                self.n += 1
            if self.fail_after is not None and self.n >= self.fail_after:
                self.fail_after = None
                self.closed = True
                return out + b"@raw 9999 21 0011"   # cut mid-line
        return out

    def write(self, b):
        line = b.decode().strip()
        self.written.append(line)
        with self.lock:
            if line == "info":
                self.pending += b"@ok hdng-rx=1 fw=sim raw=%d usbdrop=0\n" % self.n
            else:
                self.pending += b"@ok " + line.encode() + b"\n"

    def close(self):
        self.closed = True


mods = []


def factory():
    m = FakeModule()
    mods.append(m)
    return m


st = R.RawStore()
rd = R.ContinuousReader(factory, st, backoff_s=(0.05,)).start()
check(rd.connected and rd.epoch == 1, "reader connected (epoch 1)")
t0 = time.monotonic()
time.sleep(3.0)                                   # the user-interface thread does nothing: instruction on screen
n_lines = sum(1 for r in st.records() if r["kind"] == "line")
check(n_lines >= 0.9 * 2000 * (time.monotonic() - t0) and rd.core.stats["max_read_gap_s"] < 0.25,
      "UI thread idle 3 s: reader stored %d lines at 2000 lines/s, longest read gap %.3f s"
      % (n_lines, rd.core.stats["max_read_gap_s"]))
before = len(st)
rep = rd.request("info")
check(rep.startswith("@ok hdng-rx=1"), "info answered while streaming: %r" % rep[:40])
time.sleep(0.2)
recs = st.since(before)
raw_after = [r for r in recs if r["kind"] == "line" and r["lk"] == "raw"]
seq_n = [int(r["text"].split()[1]) // 500 for r in st.records() if r["kind"] == "line" and r["lk"] == "raw"]
check(len(raw_after) > 100 and seq_n == list(range(seq_n[0], seq_n[0] + len(seq_n))),
      "no @raw line consumed by the command: %d consecutive lines, none missing" % len(seq_n))
w0 = len(mods[0].written)
try:
    rd.request("txraw 21 aabb")
    check(False, "transmit-type command refused")
except L.CommandRejected:
    check(len(mods[0].written) == w0 and not any(r["kind"] == "sent" and "txraw" in r["text"] for r in st.records()),
          "transmit-type command refused before anything was written or recorded as sent")

# disconnect mid-line, reconnect
mods[0].fail_after = mods[0].n + 50
deadline = time.monotonic() + 3
while rd.epoch < 2 and time.monotonic() < deadline:
    time.sleep(0.01)
recs = st.records()
parts = [r for r in recs if r["kind"] == "partial"]
links = [r.get("event") for r in recs if r["kind"] == "link"]
check(rd.epoch == 2 and parts and parts[0]["text"] == "@raw 9999 21 0011" and parts[0]["epoch"] == 1,
      "port lost mid-line: partial kept (%r), reconnected as epoch %d" % (parts[0]["text"] if parts else None, rd.epoch))
check(links[:3] == ["connected", "disconnected", "connected"], "link events recorded in order: %s" % links[:3])
time.sleep(0.3)
ep2 = [r for r in st.records() if r["kind"] == "line" and r["epoch"] == 2]
check(len(ep2) > 100 and all(r["seq"] > parts[0]["seq"] for r in ep2), "lines after the reconnect carry epoch 2 (%d)" % len(ep2))
check(rd.request("info").startswith("@ok"), "commands work after the reconnect")


# a command waiting for its reply when the port goes away
class Silent(FakeModule):
    def write(self, b):
        self.written.append(b.decode().strip())       # never answers


mods2 = []


def factory2():
    m = Silent(rate_hz=500)
    mods2.append(m)
    return m


st2 = R.RawStore()
rd2 = R.ContinuousReader(factory2, st2, reconnect=False).start()
th = threading.Timer(0.3, lambda: setattr(mods2[0], "closed", True))
th.start()
t1 = time.monotonic()
try:
    rd2.request("info", timeout=5.0)
    check(False, "waiting command told the link was lost")
except L.NoResponse as e:
    check(time.monotonic() - t1 < 2.0 and "lost" in str(e), "waiting command told the link was lost after %.2f s" % (time.monotonic() - t1))
time.sleep(0.1)
try:
    rd2.request("info", timeout=0.5)
    check(False, "command while disconnected refused")
except L.NoResponse:
    check(True, "command while disconnected refused (NoResponse), nothing written")
rd2.stop(send_stop=False)

# 8. durable copy ------------------------------------------------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    p = os.path.join(td, "raw.jsonl")
    st3 = R.RawStore(p)
    core = R.ReaderCore(st3)
    core.connected(1.0)
    core.feed(stream[:3000], 1.5)
    core.disconnected(2.0, "test")
    st3.close()
    re = R.RawStore.load(p)
    check(re.records() == st3.records() and len(re) > 10, "JSON-lines copy reloads identically (%d records)" % len(re))

rd.stop()
check(not rd.connected, "reader stopped")
print("RESULT", "FAIL %d" % fails if fails else "PASS")
sys.exit(1 if fails else 0)
