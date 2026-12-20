#!/usr/bin/env python3
"""HOPDIAG-NG M1 stage 2: capture boundaries on the module clock (capture_ng/clock.py, segments.py, guided.py).

  1. clock: 32-bit counter unwrap (ordinary wrap, wrap during a long silence decided by the host clock); the
     lower-envelope map recovers offset and rate under transport jitter and a 10 s read stall; extrapolation widens the
     uncertainty and stops at its limit;
  2. simulated guided steps (virtual time, simmodule): with the old reading pattern (decode stall after Record) the old
     action window is contaminated by frames from before the prompt; the new segments are not, with either reading
     pattern, checked against the simulation's ground truth;
  3. instruction left on screen for 5 minutes, Record pressed late: pre-action is the 2 s before NOW, the action holds
     only post-prompt frames, coverage 1, no loss (counters bracketed and ring bound below 2048 bytes);
  4. counter wrap one second into the action and 80 ppm clock drift;
  5. real reader thread + GuidedStep on a virtual clock (speed 20, speed 5 on Windows): 6 minutes on screen, receiver configured once for two
     steps, no contamination, no loss;
  6. port lost during the action: the segment reports the disconnect, partial coverage and an open loss bracket;
  7. replay of the original P-51 sessions R1 and R2 (retrospective): every action segment free of pre-prompt frames;
     the old action captures measured for comparison.
No hardware, no RF."""
import json
import os
import statistics
import sys
import time

H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
ROOT = os.path.join(H, "..")
sys.path.insert(0, os.path.join(H, "capture_ng"))
sys.path.insert(0, os.path.join(H, "irx4"))
import clock as C  # noqa: E402
import guided as G  # noqa: E402
import reader as R  # noqa: E402
import segments as S  # noqa: E402
import simmodule as SM  # noqa: E402

fails = 0


def check(ok, msg):
    global fails
    print(("PASS " if ok else "FAIL ") + msg, flush=True)
    fails += not ok


W = 1 << 32
# 1. clock ------------------------------------------------------------------------------------------------------------
seq = [(W - 300, 0.0), (W - 100, 0.0002), (50, 0.0004), (400, 0.0007)]
u = C.unwrap(seq)
check(u == [W - 300, W - 100, W + 50, W + 400], "ordinary wrap unwrapped: %s" % [x - W for x in u])
gap_s = 2.4 * W / 1e6                                   # 2.4 wraps of silence
d1 = (W - 1000 + int(gap_s * 1e6)) % W
u = C.unwrap([(W - 1000, 10.0), (d1, 10.0 + gap_s)])
check(u[1] - u[0] == int(gap_s * 1e6), "wrap count during a %.0f min silence taken from the host clock" % (gap_s / 60))

import random  # noqa: E402
rnd = random.Random(5)
pts = []
true_off, ppm = 1000.0, 60.0
for i in range(60000):
    dev = i * 10000 + rnd.randrange(3000)            # 100 lines/s for 600 s
    ds = dev / 1e6
    delay = 0.0005 + rnd.expovariate(1000)
    if 200 <= ds < 210:
        delay += (210 - ds)                          # a 10 s stall: everything read at 210 s
    pts.append((dev, true_off + ds * (1 + ppm * 1e-6) + delay))
cm = C.ClockMap(pts)
errs = []
for h_dev in (5.0, 150.0, 205.0, 400.0, 599.0):
    h = true_off + h_dev * (1 + ppm * 1e-6)
    d, unc = cm.dev_of(h)
    errs.append(h_dev - d / 1e6)
check(all(0 <= e < 0.0015 for e in errs) and abs(cm.b * 1e6 - ppm) < 3,
      "envelope map through jitter and a 10 s stall: event placement early by %s ms (never late), rate %.1f ppm"
      % ([round(e * 1e3, 2) for e in errs], cm.b * 1e6))
check(all(e <= cm.dev_of(true_off)[1] for e in errs), "placement error within the stated uncertainty (%.1f ms)" % (cm.dev_of(true_off + 300)[1] * 1e3))
d, unc_far = cm.dev_of(true_off + 700)
check(d is not None and unc_far > 0.02, "100 s past the last anchor: uncertainty %.1f ms" % (unc_far * 1e3))
check(cm.dev_of(true_off + 1300) == (None, None), "700 s past the last anchor: the map refuses")


# 2-4. simulated guided steps in virtual time -----------------------------------------------------------------------------
def sim_step(policy, wait_s, rate=200, action_s=6.0, dev0=2_360_000_000, drift_ppm=0.0, record_late_s=0.0):
    """instruction shown at t=1; Record pressed wait_s later, NOW 1.4 s after Record; old reading pattern: the host does
    not read while it decodes the pre-action lines (20.7 ms per line, at most 90 s of lines) just before Record"""
    T = 1.0 + wait_s + record_late_s + 400 + action_s + 5
    src = SM.raw_line_source(rate, dev0 + 20000, dev0 + int(T * 1e6 * 1.001), ch=36, seed=11, jitter_us=1500)
    mod = SM.SimModule(src, host_buf=4096, dev0_us=dev0, drift_ppm=drift_ppm)
    st = R.RawStore()
    core = R.ReaderCore(st)
    core.connected(0.0)
    mod.host_write("rxraw 32 36")
    rec_t = 1.0 + wait_s + record_late_s
    n_pre = int(min(wait_s + record_late_s, 90.0) * rate)
    stall = min(n_pre * 0.0207, rec_t - 1.0) if policy == "legacy" else 0.0
    now_t = rec_t + 1.4                                # as in the original sessions: NOW about 1.4 s after Record
    end_t = now_t + action_s + 0.5
    marks = [(1.0, "instruction_shown"), (rec_t, "record_pressed"), (now_t, "now_shown")]
    infos = [1.0 - 0.01, rec_t + 0.01, end_t]
    stalls = [(rec_t - stall, rec_t)] if stall else []   # the old engine decoded the pre-action lines before Record
    t = 0.0
    while t < end_t + 0.3:
        nt = t + 0.01
        for mt, ml in marks:
            if t <= mt < nt:
                mod.advance(mt)
                st.append("mark", mt, core.epoch, ml, label=ml)
        for it in infos:
            if t <= it < nt:
                st.append("sent", it, core.epoch, "info")
                mod.host_write("info")
        mod.advance(nt)
        if not any(a <= nt < b for a, b in stalls):
            core.feed(mod.host_read(), nt)
        t = nt
    # old action window: lines read from Record until Record + action_s (continue_previous)
    old = [r for r in st.records() if r["kind"] == "line" and r["lk"] == "raw" and rec_t <= r["host_t"] < rec_t + action_s]
    tl = S.Timeline(st)
    cap = tl.capture(now_t, action_s, pre_s=2.0, ch=36)
    true_now = mod.dev_us(now_t)
    return mod, tl, cap, old, true_now


def contamination(frames, true_now):
    return sum(1 for f in frames if f["dev_us"] < true_now)


for policy in ("legacy", "continuous"):
    mod, tl, cap, old, true_now = sim_step(policy, wait_s=20.0)
    old_dev = [int(r["text"].split()[1]) for r in old]
    old_bad = sum(1 for d in old_dev if d < true_now % W)
    a = cap["segments"]["action"]
    if policy == "legacy":
        check(old and old_bad / len(old) > 0.1,
              "old reading pattern: the old action window holds %d/%d frames from before the prompt (%.0f%%)"
              % (old_bad, len(old), 100.0 * old_bad / max(1, len(old))))
    check(cap["ok"] and contamination(a["frames"], true_now) == 0 and cap["pre_prompt_frames_in_action"] == 0,
          "%s reading: new action segment has 0 of %d frames from before the prompt (ground truth), prompt placed with "
          "%.1f ms uncertainty" % (policy, a["n"], cap["now_uncertainty_s"] * 1e3))
    lo = a["loss"]
    if policy == "continuous":
        check(lo["bracketed"] and lo.get("usbdrop") == 0 and a["ring_bound_bytes"] < 2048 and a["coverage"] == 1.0,
              "continuous: loss bracketed (usbdrop 0), ring bound %d B < 2048, coverage 1.0" % a["ring_bound_bytes"])
    else:
        p = cap["segments"]["pre_action"]
        check(lo.get("usbdrop", 0) > 0, "legacy: the loss counters show %d bytes dropped around the step" % lo.get("usbdrop", 0))

mod, tl, cap, old, true_now = sim_step("continuous", wait_s=300.0, record_late_s=40.0)
segs = cap["segments"]
a, p = segs["action"], segs["pre_action"]
check(cap["ok"] and contamination(a["frames"], true_now) == 0 and abs(a["n"] - 6 * 200) < 60 and abs(p["n"] - 2 * 200) < 30,
      "instruction on screen 5 min, Record 40 s later: pre-action %d frames (2 s), action %d frames (6 s), none before the prompt"
      % (p["n"], a["n"]))
check(a["coverage"] == 1.0 and a["complete"] and a["loss"].get("usbdrop") == 0 and a["ring_bound_bytes"] < 2048,
      "... coverage 1.0, complete, usbdrop 0, ring bound %d B" % a["ring_bound_bytes"])
check(abs(a["rf_span_s"] - 6.0) < 0.05, "... action RF span %.2f s for a 6 s action" % a["rf_span_s"])

mod, tl, cap, old, true_now = sim_step("legacy", wait_s=300.0, record_late_s=40.0)
old_dev = [int(r["text"].split()[1]) for r in old]
check(cap["ok"] and contamination(cap["segments"]["action"]["frames"], true_now) == 0,
      "same step with the old reading pattern (%.0f s decode stall): new segments still clean; old window %d/%d pre-prompt"
      % (90 * 200 * 0.0207, sum(1 for d in old_dev if d < true_now % W), len(old)))

wait = 30.0
dev0 = W - int((1 + wait + 1.4 + 1.0) * 1e6)           # the counter wraps 1 s into the action
mod, tl, cap, old, true_now = sim_step("continuous", wait_s=wait, dev0=dev0, drift_ppm=80.0, rate=173)
a = cap["segments"]["action"]
wrapped = [f for f in a["frames"] if f["dev32"] < 10_000_000]
check(cap["ok"] and contamination(a["frames"], true_now) == 0 and wrapped and abs(a["rf_span_s"] - 6.0) < 0.05
      and abs(a["n"] - 6 * 173) < 60 and abs(cap["clock"]["rate_ppm"] + 80) < 10,
      "wrap 1 s into the action, 80 ppm drift: %d frames (%d after the wrap), span %.2f s, rate %.1f ppm, clean"
      % (a["n"], len(wrapped), a["rf_span_s"], cap["clock"]["rate_ppm"]))

# 5. real thread, virtual clock --------------------------------------------------------------------------------------------
SPEED = 5.0 if os.name == "nt" else 20.0  # Windows CI cannot drain a 150 fps stream reliably at 20x wall speed
src = SM.raw_line_source(150, 2_360_020_000, 2_360_000_000 + int(500e6), ch=36, seed=21)
mod = SM.SimModule(src, host_buf=4096, dev0_us=2_360_000_000)
tr = SM.SimTransport(mod, speed=SPEED)
st = R.RawStore()
rd = R.ContinuousReader(tr.factory, st, clock=tr.clock, chunk_timeout=0.01).start()


def vsleep(s):
    time.sleep(s / SPEED)


cfg = G.RxConfig(ch=36, length=32, sync="710f55")
step = G.GuidedStep(rd, cfg, sleep=vsleep)
first = step.ensure_receiving()
step.instruction_shown("Move the left stick ... (test)", step="t1")
vsleep(360.0)                                          # six minutes on screen
step.record_pressed(step="t1")
step.now_shown(step="t1")
cap = step.finish(action_s=6.0, pre_s=2.0)
true_now = mod.dev_us(step.now_host)
a = cap["segments"]["action"]
check(cap["ok"] and contamination(a["frames"], true_now) == 0 and abs(a["n"] - 900) < 60 and a["coverage"] == 1.0
      and a["loss"].get("usbdrop") == 0 and a["ring_bound_bytes"] < 2048,
      "real reader thread, 6 min on screen (virtual): action %d frames, none before the prompt, coverage 1, usbdrop 0, "
      "ring bound %d B" % (a["n"], a["ring_bound_bytes"]))
check(rd.core.stats["max_read_gap_s"] < 2.0, "reader's longest read gap %.3f s virtual = %.0f ms real (thread scheduling x%d)"
      % (rd.core.stats["max_read_gap_s"], rd.core.stats["max_read_gap_s"] / SPEED * 1e3, SPEED))
step2 = G.GuidedStep(rd, cfg, sleep=vsleep)
again = step2.ensure_receiving()
step2.instruction_shown("second step", step="t2")
vsleep(5.0)
step2.record_pressed(step="t2")
step2.now_shown(step="t2")
cap2 = step2.finish(action_s=6.0)
n_rxraw = sum(1 for r in st.records() if r["kind"] == "sent" and r["text"].startswith("rxraw"))
check(first and not again and n_rxraw == 1 and cap2["pre_prompt_frames_in_action"] == 0
      and contamination(cap2["segments"]["action"]["frames"], mod.dev_us(step2.now_host)) == 0,
      "receiver configured once for two steps (%d rxraw sent), second step clean" % n_rxraw)

# 6. port lost during the action ------------------------------------------------------------------------------------------
step3 = G.GuidedStep(rd, cfg, sleep=vsleep)
step3.ensure_receiving()
step3.record_pressed(step="t3")
step3.now_shown(step="t3")
vsleep(2.0)
tr.cut()
cap3 = step3.finish(action_s=6.0)
a = cap3["segments"]["action"]
lo = a["loss"]
check(rd.epoch == 2 and lo["disconnects"] >= 1 and a["coverage"] < 0.6 and not lo["bracketed"],
      "port lost 2 s into the action: disconnect recorded, coverage %.2f, loss bracket open (unknown, not zero)" % a["coverage"])
rd.stop()

# 7. replay of the original P-51 sessions (retrospective) ------------------------------------------------------------------
FX = os.path.join(ROOT, "tests", "fixtures", "c1_hw_20261219")
summary = {}
for sess in ("P51-R1-20261220-100101", "P51-R2-20261220-105630"):
    d = os.path.join(FX, sess)
    st = R.RawStore.from_transcript(os.path.join(d, "transcript.log"))
    tl = S.Timeline(st)
    steps = S.transcript_steps(tl)
    idx = [json.loads(l) for l in open(os.path.join(d, "captures", "index.jsonl"))]
    by_phase = {}
    for r in idx:
        if r["kind"] == "rxraw":
            by_phase.setdefault(r["phase"], []).append(r["id"])
    text2dev = {f["text"]: f["dev_us"] for f in tl.frames[1]}
    seen = {}
    rows = []
    for s in steps:
        cap = tl.capture(s["now_host"], s["action_s"], pre_s=2.0, ch=s["ch"])
        k = seen.get(s["step"], 0)
        seen[s["step"]] = k + 1
        ids = by_phase.get(s["step"], [])
        old_frac = old_span = None
        if k < len(ids):
            lines = [l.strip() for l in open(os.path.join(d, "captures", ids[k] + ".lines")) if l.startswith("@raw")]
            devs = [text2dev[l] for l in lines if l in text2dev]
            if devs:
                early = sum(1 for x in devs if x < cap["now_dev"] - int(cap["now_uncertainty_s"] * 1e6))
                old_frac = early / len(devs)
                old_span = (max(devs) - min(devs)) / 1e6
        a = cap["segments"]["action"]
        rows.append({"step": s["step"], "ok": cap["ok"], "early_new": cap["pre_prompt_frames_in_action"], "n": a["n"],
                     "span": a["rf_span_s"], "action_s": s["action_s"], "coverage": a["coverage"],
                     "ring": a["ring_bound_bytes"], "u_ms": cap["now_uncertainty_s"] * 1e3,
                     "old_frac": old_frac, "old_span": old_span})
    ok_new = all(r["ok"] and r["early_new"] == 0 and r["span"] <= r["action_s"] + 0.01 for r in rows)
    old_fr = [r["old_frac"] for r in rows if r["old_frac"] is not None]
    old_sp = [r["old_span"] for r in rows if r["old_span"] is not None]
    ring_ok = sum(1 for r in rows if r["ring"] < 2048)
    summary[sess] = {"steps": len(rows), "old_matched": len(old_fr), "old_pre_prompt_median": statistics.median(old_fr),
                     "old_span_median_s": statistics.median(old_sp), "new_span_max_s": max(r["span"] for r in rows),
                     "coverage_median": statistics.median(r["coverage"] for r in rows),
                     "ring_bound_below_2048": ring_ok, "u_ms_max": max(r["u_ms"] for r in rows), "clock": tl.clocks[1].summary()}
    check(ok_new and len(rows) >= 10, "%s: %d action segments rebuilt, none holds a frame from before its prompt, RF span <= "
          "requested" % (sess, len(rows)))
    check(len(old_fr) == len(rows) and statistics.median(old_fr) > 0.2,
          "%s: the original action captures held a median %.0f%% pre-prompt frames (RF span median %.1f s) - the defect"
          % (sess, 100 * statistics.median(old_fr), statistics.median(old_sp)))
    print("INFO", sess, json.dumps(summary[sess], sort_keys=True))
print("RESULT", "FAIL %d" % fails if fails else "PASS")
sys.exit(1 if fails else 0)
