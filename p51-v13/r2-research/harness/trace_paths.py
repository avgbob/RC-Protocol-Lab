"""Register-level SPI traces of the seven A0 paths, from the REAL firmware (R2 buildsrc) under H-R1a/H-R1b.
Times are host-model microseconds; CONFIG_before is the emulated CONFIG register before each transaction."""
import sys, json
sys.path.insert(0, '.')
from a0sim import Sim, Params, spi_log

def attempts(sim):
    ev = sim.events
    out, cur = [], None
    for i, (start, st, ret, end, outcome) in enumerate(ev):
        if st == 0:
            if cur: out.append(cur)
            cur = {"send_start": start, "callbacks": []}
        if cur is not None:
            cur["callbacks"].append({"start": round(start, 1), "state": st, "ret": ret, "outcome": outcome})
    if cur: out.append(cur)
    return out

def window(log, a, b):
    return [f"{x['t']:>9} CONFIG={x['config_before']:02X}  {x['text']}" for x in log if a <= x['t'] < b]

def classify(att):
    cbs = att["callbacks"]
    states = [c["state"] for c in cbs]
    lost = any(c["outcome"] == "LOST" for c in cbs)
    if 2 in states:
        return "DONE-200(wrap)" if lost else "DONE"
    return "TIMEOUT"

out = {}
for mode, name in ((1, "H-R1a"),):
    s = Sim(Params(startup_mode=mode, cost_poll=10.83, isr_byte_us=0.5, frame_jitter_us=20, isr_jitter_us=0.3,
                   race_before=0.5, seed=5)).run(4e6)
    log = spi_log(s)
    atts = attempts(s)
    picked = {}
    for i, a in enumerate(atts[1:-1], 1):
        k = classify(a); prev = classify(atts[i - 1])
        key = {"DONE": "successful A0 (after a timeout: radio powered)", "TIMEOUT": "A0 timeout (after a DONE: radio powered down)",
               "DONE-200(wrap)": "exceptional DONE-200 (lost compare)"}[k]
        if key not in picked:
            picked[key] = (i, a)
    picked["initial A0"] = (0, atts[0])
    res = {}
    for key, (i, a) in picked.items():
        end = atts[i + 1]["send_start"] + 1 if i + 1 < len(atts) else a["send_start"] + 50000
        res[key] = {"callbacks": a["callbacks"], "spi": window(log, int(a["send_start"]) - 1, int(end))[:60]}
    out[name] = res
    for key, v in res.items():
        print("====", key)
        for c in v["callbacks"]:
            print("   cb", c)
        print("\n".join("   " + x for x in v["spi"][:40]))
json.dump(out, open(sys.argv[1] if len(sys.argv) > 1 else "trace_paths.json", "w"), indent=1)
