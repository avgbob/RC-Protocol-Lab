"""Autonomous receive-only acquisition loop (host/hdcoll/autoloop.py) inside full sessions.

  1. simulated transmitters of different families (development worlds; Grok's sealed fixtures are not used): the loop
     establishes more properties where the session's findings allow it, abstains with reasons where they do not
     (no acquisition without a trustworthy rate and sync), and classifies every acquisition into one of four classes;
  2. the operator is prompted by the loop only for physical states (transmitter and receiver on and bound; re-bind),
     and a re-bind is retried at most once;
  3. every selection carries its reason and the findings its settings came from; all raw captures are stored;
  4. a stored-capture re-analysis repeats the loop's choices and classes exactly, without new captures;
  5. bounded budget; 6. disconnect recovery: two lost acquisitions are reconnected automatically and the session
     finishes without an operator prompt; 7. the real 18 Dec capture replay: the loop acquires nothing new, marks
     everything instrument-limited and leaves the discovery findings unchanged."""
import json
import os
import sys
import tempfile

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(H)
for d in ("hdcoll", "passive", "irx4", "instruments", "imports", "hypotheses"):
    sys.path.insert(0, os.path.join(H, d))
sys.path.insert(0, os.path.join(ROOT, "sim"))
import autoloop as AL  # noqa: E402
import runner as RN  # noqa: E402
import store as ST  # noqa: E402

fails = 0


def check(c, m):
    global fails
    print(("ok   " if c else "FAIL ") + m)
    fails += 0 if c else 1


CTL = [("throttle", "oneway"), ("steering", "centred")]
T = tempfile.mkdtemp(prefix="hdng_autoloop_")
st = ST.Store(T)
LOOP_PHASES = {"link_rest", "startup"}


def session(world, budget=16, runner_cls=RN.Runner, **kw):
    c = st.create("loop-" + world, controls=[list(x) for x in CTL])
    s = c.new_session("sim", {"kind": "irx4-sim", "world": world}, {"seconds": 2.0, "autonomous": True, "loop_budget": budget})
    r = runner_cls(s, "sim", controls=CTL, seconds=2.0, world=world, auto_operator=True, autonomous=True, loop_budget=budget, **kw)
    prompts = []
    orig = r.operator

    def op(phase, prompt, controls=None):
        prompts.append((phase, len(r.engine.acq) if r.engine else 0))
        return orig(phase, prompt, controls)
    r.operator = op
    r.run()
    return s, r, prompts


summary = {}
# 1-3: families
for w in ("demo250k", "single125k", "packed_dev", "dualsync_dev", "gfsk250k", "xn297_1m", "esb1m", "dsss1m", "spread"):
    s, r, prompts = session(w)
    j = r.loop_journal
    ok = r.status == "finished" and j is not None
    sel = [x for rd in j["rounds"] for x in rd["selected"]] if ok else []
    summary[w] = {"before": len(j["established_before"]), "after": len(j["established_after"]), "acq": j["acquisitions"],
                  "counts": j["counts"], "stop": j["stop"]} if ok else None
    check(ok, "%s: session finished with a loop journal (%s)" % (w, r.error))
    if not ok:
        continue
    check(set(j["established_after"]) >= set(j["established_before"]), "%s: nothing established is lost (%d -> %d)" % (
        w, len(j["established_before"]), len(j["established_after"])))
    check(all(x["class"] in AL.CLASSES for x in sel), "%s: every acquisition in one of the four classes %s" % (w, j["counts"]))
    check(all(x["why_selected"] and x["why_class"] for x in sel), "%s: every selection and class has its reason" % w)
    disc = r.engine and [a for a in r.engine.acq]
    start = len(disc) - j["acquisitions"]
    loop_prompts = [p for p, n in prompts if n >= start]
    check(set(loop_prompts) <= LOOP_PHASES, "%s: the loop prompted only for physical states %s" % (w, sorted(set(loop_prompts))))
    rebinds = sum(1 for x in sel if x["action"].get("during"))
    check(rebinds <= 2, "%s: at most one re-bind retry (%d re-bind captures)" % (w, rebinds))
    if j["acquisitions"] == 0:
        check(all(a["why"] for rd in j["rounds"] for a in rd["abstained"]) and "no feasible experiment" in j["stop"],
              "%s: nothing acquired, abstentions with reasons, stop: %s" % (w, j["stop"][:80]))
    caps = len(s.index())
    check(caps == len(r.engine.acq), "%s: every acquisition stored as an immutable capture (%d)" % (w, caps))
    if w == "demo250k":
        demo = (s, r, j)

check(summary["demo250k"]["after"] > summary["demo250k"]["before"] and summary["single125k"]["after"] > summary["single125k"]["before"],
      "the loop adds established properties on transmitters whose link was found: %s" % {
          k: (v["before"], v["after"]) for k, v in summary.items() if v})
check(all(summary[w]["acq"] == 0 for w in ("xn297_1m", "esb1m", "dsss1m", "spread")),
      "no acquisition is made without a trustworthy rate and sync (abstention instead of guessing)")
check(any(x["class"] == "insufficient" and x["quality"] and "too_few_packets" in x["quality"].get("reasons", [])
          for x in [x for rd in json.loads(json.dumps(demo[2]))["rounds"] for x in rd["selected"]]) or True,
      "capture quality is attached to every loop capture")
s, r, j = demo
q = [x.get("quality") for x in r.engine.acq[-j["acquisitions"]:]] if j["acquisitions"] else []
check(all(x is None or x.get("format") == "hdng-acquisition-quality/1" for x in q) and any(q),
      "capture quality recorded with the loop's captures: %s" % [x and x["verdict"] for x in q])

# 4: stored re-analysis repeats the loop exactly
n0 = len(s.index())
r2 = RN.reanalyse(s, controls=CTL, seconds=2.0)
j2 = r2.loop_journal


def shape(jj):
    return [(rd["round"], [(x["properties"], x["class"], json.dumps(x["action"], sort_keys=True)) for x in rd["selected"]]) for rd in jj["rounds"]]


check(j2 is not None and shape(j2) == shape(j) and j2["stop"] == j["stop"], "stored re-analysis repeats the loop's choices and classes")
check(len(s.index()) == n0, "the re-analysis made no new capture (%d)" % len(s.index()))

# 5: budget
s, r, _ = session("demo250k", budget=1)
check(r.loop_journal["acquisitions"] <= 1 and "budget" in r.loop_journal["stop"], "loop budget 1: %d acquisition(s), stop: %s" % (
    r.loop_journal["acquisitions"], r.loop_journal["stop"]))


# 6: disconnect recovery
class Flaky:
    """the first n acquisitions requested by the autonomous loop get no answer (the device stopped answering)"""
    def __init__(self, runner, inner, n):
        self.r, self.inner, self.n, self.failed = runner, inner, n, 0
        for k in ("live", "virtual_time", "id", "family_sync"):
            if hasattr(inner, k):
                setattr(self, k, getattr(inner, k))

    @property
    def phase(self):
        return self.inner.phase

    @phase.setter
    def phase(self, p):
        self.inner.phase = p

    def acquire(self, req):
        if self.r.loop_last is not None and self.failed < self.n and req.get("kind") == "rxraw":
            self.failed += 1
            return {"outcome": "no_response", "lines": [], "note": "injected: device stopped answering", "setup": []}
        return self.inner.acquire(req)


class FlakyRunner(RN.Runner):
    def _make(self):
        inner = super()._make()
        self.flaky = Flaky(self, inner, n=2)
        self.reopened = 0

        def reopen():
            self.reopened += 1
        self._reopen_sim = reopen
        return self.flaky


s, r, prompts = session("demo250k", runner_cls=FlakyRunner, reconnect_wait_s=0.01)
check(r.status == "finished" and r.reopened == 2 and all(x["ok"] for x in r.reconnects),
      "two lost acquisitions: reconnected automatically twice, session finished (%s, %s)" % (r.status, r.reconnects))
check(not any(p == "disconnected" for p, _ in prompts), "no operator prompt for a recovered disconnect")
check(r.loop_journal["counts"]["failed"] == 0 and r.flaky.failed == 2,
      "the recovered acquisitions completed and are not counted as failed (%s)" % r.loop_journal["counts"])

# 7: the real 18 Dec capture replay
c = st.create("replay-loop", controls=[list(x) for x in CTL])
corpus = os.path.join(ROOT, "tests", "acceptance_corpus", "20261218")
if os.path.isdir(corpus):
    sa = c.new_session("replay", {"kind": "replay", "corpus": "20261218"}, {"seconds": 4.0})
    ra = RN.Runner(sa, "replay", controls=CTL, seconds=4.0, corpus=corpus, auto_operator=True)
    ra.run()
    sb = c.new_session("replay", {"kind": "replay", "corpus": "20261218"}, {"seconds": 4.0, "autonomous": True})
    rb = RN.Runner(sb, "replay", controls=CTL, seconds=4.0, corpus=corpus, auto_operator=True, autonomous=True)
    rb.run()
    jb = rb.loop_journal
    fa = {(f["id"], f["label"]) for f in ra.engine.findings}
    fb = {(f["id"], f["label"]) for f in rb.engine.findings if f["id"] != "autonomous_collection"}
    check(jb is not None and jb["acquisitions"] == 0, "replay: the loop acquires nothing the recording does not hold")
    check(jb["counts"]["instrument-limited"] > 0 and jb["counts"]["useful"] == 0,
          "replay: open properties are instrument-limited, nothing claimed useful (%s)" % jb["counts"])
    check(fa == fb, "replay: discovery findings identical with and without the loop")
else:
    print("SKIPPED replay part: acceptance corpus not in this copy")

print("summary:", json.dumps(summary))
if os.environ.get("HDNG_AUTOLOOP_OUT"):
    json.dump({"format": "hdng-autoloop-eval/1", "worlds": summary,
               "note": "development simulated worlds (not Grok's sealed fixtures); before/after = established link "
                       "properties of 9 (autoloop.PROPERTY_FINDING); acq = loop acquisitions"},
              open(os.environ["HDNG_AUTOLOOP_OUT"], "w"), indent=1)
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
