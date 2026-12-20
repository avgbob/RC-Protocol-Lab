#!/usr/bin/env python3
"""HOPDIAG-NG M1 stage 2, integration: Irx4Instrument and the engine on the continuous reader (capture_ng/readerlink.py,
engine_bridge.py), against the simulated module on a virtual clock. The firmware's serial protocol is unchanged: the
same commands, the same replies.

  1. the instrument identifies the receive-only firmware through ReaderLink and captures as before;
  2. A/B of the old failure: a pre-action recording left running, then the host busy for 8 s (the old engine decoded the
     pre-action lines there), then the action capture continuing it. Legacy Link: the module drops lines (usbdrop > 0).
     ReaderLink: nothing dropped, because the reader thread kept reading while the host was busy;
  3. the engine's action recut (Engine.ng_action) keeps only frames on the air after the prompt, whereas the capture
     flow's own lines still start with the backlog from before it;
  4. the legacy transcript is still written and replays through the segmenter.
No hardware, no RF."""
import os
import sys
import tempfile
import time

H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
for d in ("hdcoll", "passive", "irx4", "instruments", "imports", "hypotheses", "capture_ng"):
    sys.path.insert(0, os.path.join(H, d))
import engine as E  # noqa: E402
import engine_bridge as NB  # noqa: E402
import instrument as IN  # noqa: E402
import link as L  # noqa: E402
import reader as R  # noqa: E402
import readerlink as RL  # noqa: E402
import segments as S  # noqa: E402
import simmodule as SM  # noqa: E402

fails = 0
W = 1 << 32


def check(ok, msg):
    global fails
    print(("PASS " if ok else "FAIL ") + msg, flush=True)
    fails += not ok


SPEED = 10.0
RATE = 180


def vs(s):
    time.sleep(s / SPEED)


def new_module():
    src = SM.raw_line_source(RATE, 2_360_020_000, 2_360_000_000 + int(400e6), ch=36, seed=31, jitter_us=1500)
    mod = SM.SimModule(src, host_buf=4096, dev0_us=2_360_000_000)
    return mod, SM.SimTransport(mod, speed=SPEED)


class ChunkLines:
    """readline() over the simulated transport for the legacy Link (reads only when Link reads)"""

    def __init__(self, tr):
        self.tr, self.buf = tr, b""

    def readline(self, timeout):
        end = time.monotonic() + timeout
        while b"\n" not in self.buf:
            self.buf += self.tr.read_chunk(0.002)
            if time.monotonic() > end:
                return None
        l, self.buf = self.buf.split(b"\n", 1)
        return l.decode("ascii", "replace")

    def write(self, b):
        self.tr.write(b)

    def close(self):
        self.tr.close()


REQ_PRE = {"kind": "rxraw", "rate": 1_000_000, "ch": 36, "sync": "710f55", "alt": None, "len": 32, "seconds": 90,
           "min_dbm": -75, "keep_running": True, "segment": "pre-action"}
REQ_ACT = {"kind": "rxraw", "rate": 1_000_000, "ch": 36, "sync": "710f55", "alt": None, "len": 32, "seconds": 6,
           "min_dbm": -75, "continue_previous": True, "segment": "action"}


def scenario(inst, busy_s):
    """pre-action running while the instruction is read (3 s), operator answers, host busy busy_s, then the action
    capture continues the running one; NOW is shown 1 s after it starts"""
    import threading
    stop = threading.Event()
    inst.stop_when = stop.is_set
    box = {}
    th = threading.Thread(target=lambda: box.update(pre=inst.acquire(dict(REQ_PRE))))
    th.start()
    vs(3.0)
    stop.set()
    th.join()
    inst.stop_when = None
    vs(busy_s)                                   # the old engine decoded the pre-action recording here
    marks = {}
    th = threading.Thread(target=lambda: box.update(act=inst.acquire(dict(REQ_ACT, seconds=6 + NB.ARM_LEAD_S))))
    th.start()
    vs(1.0)
    marks["now"] = time.monotonic()
    th.join()
    return box["pre"], box["act"], marks


# 1 + 2: legacy Link -----------------------------------------------------------------------------------------------------
mod, tr = new_module()
legacy = L.Link(ChunkLines(tr))
inst = IN.Irx4Instrument(legacy)
check(inst.identity.get("hdng-rx") == "1", "legacy Link: receive-only firmware identified")
pre, act, _ = scenario(inst, busy_s=8.0)
check(act["integrity"].get("usbdrop_bytes", 0) > 0,
      "legacy Link, host busy 8 s between pre-action and action: the module dropped %s bytes of lines"
      % act["integrity"].get("usbdrop_bytes"))
tr.close()

# ReaderLink -------------------------------------------------------------------------------------------------------------
mod, tr = new_module()
with tempfile.TemporaryDirectory() as td:
    tpath = os.path.join(td, "transcript.log")
    tf = open(tpath, "a", encoding="utf-8", buffering=1)
    rl = RL.ReaderLink(tr.factory, tf, store_path=os.path.join(td, "raw_store.jsonl"), clock=tr.clock, chunk_timeout=0.01)
    inst = IN.Irx4Instrument(rl)
    check(inst.identity.get("hdng-rx") == "1" and inst.identity.get("tx") == "never",
          "ReaderLink: receive-only firmware identified through the same commands")
    res = inst.acquire({"kind": "rxraw", "rate": 1_000_000, "ch": 36, "sync": "710f55", "alt": None, "len": 32, "seconds": 2,
                        "min_dbm": -75})
    n_raw = sum(1 for l in res["lines"] if l.startswith("@raw"))
    check(res["outcome"] == "completed" and abs(n_raw - 2 * RATE * SPEED / SPEED) < 0.5 * 2 * RATE,
          "ReaderLink capture of 2 s: %d @raw lines, outcome %s" % (n_raw, res["outcome"]))
    pre, act, marks = scenario(inst, busy_s=8.0)
    check(act["integrity"].get("usbdrop_bytes") == 0 and pre["integrity"].get("usbdrop_bytes") == 0,
          "ReaderLink, host busy 8 s: usbdrop 0 in both captures (the reader kept reading)")

    # 3: engine recut --------------------------------------------------------------------------------------------------
    now_host = rl.reader.clock() - (time.monotonic() - marks["now"]) * SPEED     # the virtual host time of NOW
    rl.store.append("mark", now_host, rl.reader.epoch, "operator: [link_test] shown NOW: test", label="now_shown")
    eng = E.Engine.__new__(E.Engine)
    eng.inst, eng.acq, eng.k, eng._now_host = inst, [{"id": "A099", "lines": len(act["lines"])}], {"sync": "710f55"}, now_host
    caps = eng.ng_action("A099", 36, 6.0)
    true_now = mod.dev_us(now_host) % W
    flow_devs = [int(l.split()[1]) for l in act["lines"] if l.startswith("@raw")]
    flow_early = sum(1 for d in flow_devs if d < true_now)
    devs = [int(c["raw"].split()[1]) if "raw" in c else None for c in caps]
    line_devs = [int(t.split()[1]) for t in NB.action_segment(inst, now_host, 6.0, 36)[0]]
    ev = eng.acq[0].get("capture_ng", {})
    a = ev.get("segments", {}).get("action", {})
    check(caps and len(caps) == len(line_devs) and all(d >= true_now for d in line_devs),
          "engine recut: %d action frames, none on the air before NOW (ground truth)" % len(caps))
    check(flow_early > 0, "the capture flow's own action lines still start with %d frames from before NOW (backlog)" % flow_early)
    check(a.get("coverage", 0) > 0.95 and a.get("loss", {}).get("usbdrop") == 0 and ev.get("pre_prompt_frames_in_action") == 0,
          "evidence on the acquisition record: coverage %.2f, usbdrop %s, pre-prompt 0" % (a.get("coverage", 0), a.get("loss", {}).get("usbdrop")))
    rl.close()
    tf.close()

    # 4: legacy transcript ----------------------------------------------------------------------------------------------
    st2 = R.RawStore.from_transcript(tpath)
    st1 = R.RawStore.load(os.path.join(td, "raw_store.jsonl"))
    n1 = sum(1 for r in st1.records() if r["kind"] == "line")
    n2 = sum(1 for r in st2.records() if r["kind"] == "line")
    tl = S.Timeline(st2)
    cap = tl.capture(now_host, 6.0, ch=36)
    check(n1 == n2 and n1 > 1000, "legacy transcript written from the store: %d lines in both" % n1)
    check(cap["ok"] and cap["pre_prompt_frames_in_action"] == 0 and abs(cap["segments"]["action"]["n"] - len(caps)) <= 2,
          "the transcript replays through the segmenter to the same action segment (%d frames)" % cap["segments"]["action"]["n"])

print("RESULT", "FAIL %d" % fails if fails else "PASS")
sys.exit(1 if fails else 0)
