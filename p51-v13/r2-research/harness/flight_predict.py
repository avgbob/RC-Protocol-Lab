"""Radio-hypothesis predictions for FLIGHT packets (RX07 reconnect, no aircraft, no serial ISRs).
Reports per hypothesis: TX_DS delay after payload write, power-down length before the send, and
whether the first flight poll (520 us) would see TX_DS.  Discriminator for the SPI capture."""
import sys, json, collections
sys.path.insert(0, '.')
from a0sim import Sim, Params
out = {}
for name, mode in (("H-R0", 0), ("H-R1a", 1), ("H-R1b", 2)):
    for label, rx, bind in (("flight_rx07", 7, False), ("a0_rx00", 0, True)):
        s = Sim(Params(startup_mode=mode, rx=rx, bind=bind, serial=False, cost_poll=10.83, seed=2)).run(3e6)
        ev = [e for e in s.txev()[5:] if e["done"] > 0]
        lat = collections.Counter(int(round(e["done"] - e["write"], -1)) for e in ev)
        pd = collections.Counter(int(round(e["pd_len"], -2)) for e in ev)
        out[f"{name}/{label}"] = {"tx": len(ev), "txds_after_write_us": dict(sorted(lat.items())),
                                  "power_down_before_send_us": dict(sorted(pd.items()))}
        print(name, label, json.dumps(out[f"{name}/{label}"]))
json.dump(out, open(sys.argv[1] if len(sys.argv) > 1 else "flight_predict.json", "w"), indent=1)
