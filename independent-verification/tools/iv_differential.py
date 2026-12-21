#!/usr/bin/env python3
"""Random adversarial differential: compiled USBCTL1 (iv_ctl_emu) against the independent specification model
(iv_spec_model). Every disagreement is classified and saved as a reproducible counterexample (the exact operation
list, replayable with --replay).

    python3 iv_differential.py --elf <USBCTL1 firmware.elf(.xz)> --streams 200 --seed 1 --out counterexamples.json"""
import argparse, json, random, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from iv_ctl_emu import Fw, frame        # noqa: E402
from iv_spec_model import Spec, cfg     # noqa: E402

VERBS = ["PING", "STATUS", "STOP", "HELLO", "DISARM", "VALIDATE", "BIND 1", "ARM n 60 PMRF", "ARM n 2 PMRF", "ARM n 60 PMR",
         "RENEW n 30", "RENEW x 30", "SET preset RX04", "SET preset RX01", "SET preset 0", "SET preset RX12", "APPLY good", "APPLY stale", "APPLY 00000000"]


def gen(rng):
    ops, seq, t = [], 0, 1000
    for _ in range(rng.randint(10, 60)):
        r = rng.random()
        if r < 0.12:                             # macro: reach the armed/pending states often
            for v in ("ARM n 60 PMRF", rng.choice(["SET preset RX04", "SET preset RX01", "SET preset RX00"]), "VALIDATE"):
                seq = seq % 65535 + 1; ops.append(["cmd", seq, v])
        elif r < 0.55:
            seq = seq % 65535 + 1 if rng.random() > 0.05 else max(seq, 1)
            ops.append(["cmd", seq, rng.choice(VERBS)])
        elif r < 0.62:
            seq = seq % 65535 + 1; s2 = seq % 65535 + 1
            ops.append(["burst", seq, rng.choice(["APPLY good", "SET preset RX01", "VALIDATE"]), s2, rng.choice(["STOP", "DISARM", "HELLO", "PING"])]); seq = s2
        elif r < 0.72: t += rng.choice([100, 900, 1900, 2100, 2500, 61000]); ops.append(["time", t])
        elif r < 0.76: ops.append(["option", rng.choice([0, 1, 2, 2])])
        elif r < 0.80: ops.append(["rx", rng.choice([0, 0, 1])])
        elif r < 0.83: ops.append(["bind", rng.random() < 0.4])
        elif r < 0.86: ops.append(["host", rng.random() < 0.7])
        elif r < 0.88: ops.append(["protocol", rng.choice([True, True, False])])
        else: ops.append(["loop"])           # main loop: Update_All runs protocol_init if the flag is set
    return ops


def resolve(text, spec, last_pend):
    if text == "APPLY good": return f"APPLY {cfg(spec.pend)}" if spec.pend is not None else "APPLY 00000000"
    if text == "APPLY stale": return f"APPLY {cfg(last_pend)}" if last_pend is not None else "APPLY 00000000"
    return text


def run(ops, elf):
    fw, sp = Fw(elf), Spec(); issues = []; last_pend = None; now = 1000
    def fw_lines(n):
        fw.service(n); return fw.replies()
    def check_restart(where):
        if fw.restart_pending() and not sp.restart_owed: issues.append({"kind": "restart_not_allowed_by_spec", "at": where})
        if sp.restart_owed and not fw.restart_pending(): issues.append({"kind": "restart_missing", "at": where})
    for k, op in enumerate(ops):
        kind = op[0]
        if kind in ("cmd", "burst"):
            if not sp.host: continue                         # nothing is read while no host is attached
            pairs = [(op[1], op[2])] + ([(op[3], op[4])] if kind == "burst" else [])
            texts = []
            for s, t in pairs:
                t = resolve(t, sp, last_pend)
                if sp.pend is not None: last_pend = sp.pend
                texts.append((s, t))
            fw.send("".join(frame(f"{s} {t}") for s, t in texts))
            got = fw_lines(2 if kind == "burst" else 1) + fw_lines(4)
            exp = []
            for s, t in texts:
                sp.periodic(now)
                exp.append(sp.line(s, t, now))
            mine = [g for g in got if not (g["seq"] == 0 and g["code"].startswith("REVOKED"))]
            for (s, t), e in zip(texts, exp):
                g = next((x for x in mine if x["seq"] == s), None)
                if g is not None: mine.remove(g)
                if g is None: issues.append({"kind": "no_reply", "at": k, "line": t}); continue
                if e[0] == "REPLAY": continue
                if (g["ok"], g["code"].split(";")[0]) != (e[0], e[1].split(";")[0]):
                    issues.append({"kind": "reply_differs", "at": k, "line": f"{s} {t}", "spec": e, "fw": [g["ok"], g["code"]]})
            check_restart(k)
        elif kind == "time": now = op[1]; fw.set_ms(now)
        elif kind == "option": fw.option(op[1]); sp.option = op[1]
        elif kind == "rx":
            if op[1] != sp.rx:
                p_fw = fw.radio_change(rx=op[1]); p_sp = sp.radio_change(rx=op[1])
                if p_fw != p_sp: issues.append({"kind": "preset_after_radio_change_differs", "at": k, "spec": p_sp, "fw": p_fw})
        elif kind == "bind": fw.bind(op[1]); sp.binding = op[1]
        elif kind == "host": fw.host = op[1]; sp.host = op[1]
        elif kind == "protocol":
            if op[1] != sp.sgf22_f35:
                p_fw = fw.radio_change(sgf22=op[1]); p_sp = sp.radio_change(sgf22=op[1])
                if p_fw != p_sp: issues.append({"kind": "preset_after_radio_change_differs", "at": k, "spec": p_sp, "fw": p_fw})
        elif kind == "loop":
            fw.service(1); sp.periodic(now); fw.replies()
            check_restart(k)
            if fw.restart_pending():
                if sp.sgf22_f35:
                    p_fw = fw.protocol_init(); p_sp = sp.restart()
                    if p_fw != p_sp: issues.append({"kind": "preset_after_restart_differs", "at": k, "spec": p_sp, "fw": p_fw})
                else:
                    issues.append({"kind": "usb_restart_of_non_sgf22_protocol", "at": k})
                    fw.w8("protocol_flags", fw.r8("protocol_flags") & ~2); sp.ctl_owed = False
    return issues


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--elf", required=True); ap.add_argument("--streams", type=int, default=100)
    ap.add_argument("--seed", type=int, default=1); ap.add_argument("--out", required=True); ap.add_argument("--replay")
    a = ap.parse_args()
    if a.replay:
        for c in json.loads(Path(a.replay).read_text()): print(c["kind"], run(c["ops"], a.elf)[:3])
        return
    rng = random.Random(a.seed); seen = {}; total = 0
    for i in range(a.streams):
        ops = gen(rng); iss = run(ops, a.elf); total += len(iss)
        for x in iss:
            key = x["kind"] + ("|" + x.get("line", "").split(" ", 1)[-1] if x["kind"] == "reply_differs" else "")
            if key not in seen or len(ops) < len(seen[key]["ops"]):
                seen[key] = {"kind": key, "first_issue": x, "ops": ops[:x["at"] + 1]}
    Path(a.out).write_text(json.dumps(list(seen.values()), indent=1) + "\n")
    print(f"{a.streams} streams, {total} disagreements, {len(seen)} kinds")
    for k, v in sorted(seen.items()): print(" ", k, v["first_issue"])


if __name__ == "__main__":
    main()
