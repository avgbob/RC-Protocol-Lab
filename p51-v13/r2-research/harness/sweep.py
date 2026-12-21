"""Feasibility sweep of the serial-ISR + compare-race mechanism (FITTING, not prediction).
Grid: no-ISR slack at the 200 us deadline (via cost_poll) x per-byte USART ISR cost.
Reports wrap rate, the fraction of wraps inside the serial-frame window, lag-1 ratio and wrap
probability after TIMEOUT vs after DONE-475.  Radio hypothesis H-R1a; 20 s per point."""
import sys, json, collections
sys.path.insert(0, '.')
from a0sim import Sim, Params
import r2_evidence as ev

def point(slack, isr, seed=5, secs=20e6, fj=0.0, ij=0.0):
    # chain without ISRs: e175 = 164 + 0.7 + 3x + 2*0.7 = 200 - slack  ->  x = (200 - slack - 166.1) / 3
    x = (200 - slack - 166.1) / 3
    s = Sim(Params(startup_mode=1, cost_poll=x, isr_byte_us=isr, seed=seed, frame_jitter_us=fj, isr_jitter_us=ij)).run(secs)
    d = s.capture_analysis()
    att = [a for a in d['_attempt_list'] if ev.label(a)]
    w = [ev.label(a) == 'DONE-200' for a in att]
    n, k = len(w), sum(w)
    lag = sum(w[i] and w[i + 1] for i in range(n - 1))
    exp = k * k / n if n else 0
    elapsed = collections.Counter(a['elapsed'] for a, ww in zip(att, w) if ww)
    def cond(prev):
        num = sum(1 for p, a in zip(att, att[1:]) if ev.label(p).startswith(prev) and ev.label(a) == 'DONE-200')
        den = sum(1 for p in att[:-1] if ev.label(p).startswith(prev))
        return round(num / den, 3) if den else None
    zeros = all(t in ('DONE-200->DONE-200', 'DONE-200->TIMEOUT-600', 'DONE-475->DONE-200', 'DONE-475->TIMEOUT-600',
                      'TIMEOUT-600->DONE-200', 'TIMEOUT-600->DONE-475') for t in d['transitions'])
    P = 6999.5
    inwin = [((a['send_tick'] - s.frame0) % P) for a, ww in zip(att, w) if ww]
    span = (round(min(inwin)), round(max(inwin))) if inwin else None
    return {"slack_us": slack, "isr_byte_us": isr, "frame_jitter_us": fj, "isr_jitter_us": ij, "wrap_phase_span_us": span, "cost_poll": round(x, 3), "attempts": n, "wraps": k,
            "wrap_rate": round(k / n, 4) if n else None, "lag1": lag, "lag1_indep": round(exp, 1),
            "wrap_after_timeout": cond('TIMEOUT'), "wrap_after_done475": cond('DONE-475'),
            "done200_elapsed": dict(elapsed), "excess": d['excess_by_cur'].get('DONE-200'),
            "only_observed_transitions": zeros}

if __name__ == '__main__':
    out = []
    for fj, ij in ((0.0, 0.0), (20.0, 0.3)):
        for slack in (0.5, 1.0, 1.5, 2.0, 3.0):
            for isr in (0.5, 1.0, 1.5, 2.0):
                r = point(slack, isr, fj=fj, ij=ij, secs=60e6); out.append(r); print(json.dumps(r), flush=True)
    json.dump(out, open(sys.argv[1] if len(sys.argv) > 1 else 'sweep.json', 'w'), indent=1)
