#!/usr/bin/env python3
"""Blind replay benchmark: could the automated planner have selected, on its own, the experiments that led the
manual investigation to the receiver's CH51 emission?

The engine replays the acceptance corpus without access to the manual findings. Reported:
  * the decision that sent it to the receiver-alone phase and its stated reason (evidence or standing question)
  * the channel search order and the acquisition at which CH51 was first captured
  * ablations of the search seed (evidence hint / link channels only / advertised channel table)
  * the manual path to the same result, from the recordings' own timestamps
  * what the replay CANNOT show: channels the operator never recorded are corpus gaps, so the replay can only
    confirm choices inside the recorded set (bias stated)"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import replay_run as RR  # noqa: E402

CTL = [("throttle", "oneway"), ("steering", "centred")]


def one(root, mode):
    r = RR.run(root, CTL, progress=None, q11_seed_mode=mode)
    F = {f["id"]: f for f in r["findings"]}
    q11 = [d for d in r["decisions"] if d["question"] == "Q11 emitters"]
    acq = [a for a in r["acquisitions"] if a["question"] == "Q11 emitters"]
    first51 = next((a for a in acq if a["request"].get("ch") == 51 and a["outcome"] == "completed" and a["lines"]), None)
    rec = F.get("receiver_emission", {})
    return {"seed_mode": mode, "decision": q11[0] if q11 else None,
            "search": [{"id": a["id"], "ch": a["request"]["ch"], "sync": a["request"]["sync"], "outcome": a["outcome"],
                        "lines": a["lines"]} for a in acq],
            "ch51_first_acquisition": first51["id"] if first51 else None,
            "ch51_channel_step": (rec.get("value") or {}).get("search_order") and
                                 [o["ch"] for o in rec["value"]["search_order"]].index(51) + 1
                                 if (rec.get("value") or {}).get("ch") == 51 else None,
            "acquisitions_before_ch51": int(first51["id"][1:]) - 1 if first51 else None,
            "instrument_s_before_ch51": round(sum(a["instrument_s"] for a in r["acquisitions"]
                                                  if first51 and a["id"] < first51["id"]), 1),
            "receiver_ch": (rec.get("value") or {}).get("ch"), "statement": rec.get("statement"),
            "windows": (F.get("receiver_windows") or {}).get("statement"),
            "copies": (F.get("offchannel_copies") or {}).get("statement"),
            "gaps_in_search": sum(1 for a in acq if a["outcome"] == "corpus_gap")}


def main(root, out):
    res = {"benchmark": "blind replay, CH51 receiver emission", "runs": [one(root, m) for m in
                                                                        ("evidence", "link_only", "table")]}
    res["manual_path"] = {
        "summary": "operator swept ch 48..53 (sync cfcfcfcf, 40-byte captures) with the receiver alone at "
                   "18:58:40-19:00:31Z after the fresh-bind and hop-channel analyses; ch 51 was the 4th channel "
                   "captured (3 h 25 min after the manual session started at 15:34:01Z). The receiver's frames were "
                   "already present, weak, in the 15:58Z start-up capture",
        "channel_step": 4, "elapsed_from_session_start_h": 3.41}
    res["limits"] = ["the replay answers only configurations the operator recorded: a planner choice outside "
                     "ch 48..53 in the receiver-alone phase would be a corpus gap, so the benchmark confirms choices "
                     "inside the recorded set and their order, not a search the operator never ran",
                     "the receiver-alone energy survey was never recorded (corpus gap): an energy-first search "
                     "cannot be evaluated here",
                     "the 32-bit sync was answered with its last 24 bits (the recordings used the one-bit-shifted "
                     "word); a live run would use the full word"]
    json.dump(res, open(out, "w"), indent=1, default=str)
    for r in res["runs"]:
        print("%-10s CH51 at channel step %s, acquisition %s (%s earlier acquisitions, %s s instrument time); search %s"
              % (r["seed_mode"], r["ch51_channel_step"], r["ch51_first_acquisition"], r["acquisitions_before_ch51"],
                 r["instrument_s_before_ch51"], [(s["ch"], s["outcome"][:4]) for s in r["search"]]))
        print("           reason: %s" % (r["decision"] or {}).get("reason"))
    print("manual: %s" % res["manual_path"]["summary"])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
