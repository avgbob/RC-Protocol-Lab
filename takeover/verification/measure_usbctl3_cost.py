#!/usr/bin/env python3
"""USBCTL3 cost with the USB transmit driver EXECUTED (RA-04): maximum instructions per p51_service() call, and the
longest run of instructions with PRIMASK set inside a call (c4 r3 masks interrupts across the hand-over to libmaple).

Workload: a seeded random mix over many idle passes - every verb, the full ARM/SET/VALIDATE/APPLY transaction,
malformed and overlong lines, CRLF/LF, host read rates 0/1/8/64 bytes, DTR toggles and bus resets - on
usbdrv_emu.DriverBoard (usb_cdcacm_tx, vcomDataTxCb, usbReset executed). Counts are instructions; any time derived
from them is an estimate (72 MHz, CPI 1-2), never a measurement.
    python3 measure_usbctl3_cost.py --fw <elf> [--seeds 4] [--passes 600] [--json out]"""
import argparse, json, os, random, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from unicorn import UC_HOOK_CODE              # noqa: E402
from usbctl3_emu import Radio, frame          # noqa: E402
from usbdrv_emu import DriverBoard            # noqa: E402

NM = os.environ.get("NM") or str(Path(os.environ.get("GCC_BIN", "/home/claude/tc/xpack-arm-none-eabi-gcc-8.3.1-1.4/bin")) / "arm-none-eabi-nm")


def run(elf, seed, passes):
    rnd = random.Random(seed)
    b = DriverBoard(elf, NM); r = Radio(b)
    st = {"masked": 0, "max_masked": 0, "in_call": False}
    def hk(uc, addr, size, ud):
        if not st["in_call"]: return
        if b.primask:
            st["masked"] += 1
            if st["masked"] > st["max_masked"]: st["max_masked"] = st["masked"]
        else:
            st["masked"] = 0
    b.u.hook_add(UC_HOOK_CODE, hk)
    orig = b.call; worst = {"n": 0, "what": ""}
    def call(name, *a):
        st["in_call"] = name == "p51_service()"; st["masked"] = 0
        n = orig(name, *a); st["in_call"] = False
        if name == "p51_service()" and n > worst["n"]: worst.update(n=n, what=f"pass {r.passes}")
        return n
    b.call = call
    seq = [1]; h = [None]
    def nxt():
        seq[0] = seq[0] % 60000 + 1; return seq[0]
    def line(body):
        return frame(f"{nxt()} {body}").encode() + rnd.choice((b"\r\n", b"\n", b"\r"))
    for _ in range(passes):
        x = rnd.random()
        if x < 0.30: b.host_write(line(rnd.choice(("STATUS", "PING", "CAPS", "VERBS", "STOP", "HELLO", f"HELLO {rnd.randrange(1 << 32):08x}"))))
        elif x < 0.45:
            b.host_write(line("HELLO") + line("ARM n1 60 PMRF") + line(f"SET preset RX{rnd.randrange(10):02d}"))
        elif x < 0.55:
            out = r.send(f"{nxt()} VALIDATE")
            c = [Radio.code(l) for l in out if Radio.code(l).startswith("PENDING_")]
            if c: b.host_write(line(f"APPLY {c[-1].rsplit('_', 1)[1]}") + (line("STOP") if rnd.random() < 0.3 else b""))
        elif x < 0.62: b.host_write(bytes(rnd.randrange(32, 127) for _ in range(rnd.randrange(1, 140))) + b"\r\n")
        elif x < 0.66: b.host_write(b"".join(line("STATUS") for _ in range(6)))
        elif x < 0.69: b.line_state(False); r.run(1); b.line_state(True)
        elif x < 0.71: b.bus_reset(); r.run(1); b.enumerate(); b.line_state(True)
        if rnd.random() < 0.1: b.rate = rnd.choice((0, 1, 8, 64))
        r.run(1)
    b.rate = 64; r.run(20)
    return {"seed": seed, "max_instr_per_service_call": worst["n"], "at": worst["what"],
            "max_masked_run_instr": st["max_masked"], "in_packets": b.in_packets, "lines": len(r.lines)}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--fw", required=True); ap.add_argument("--seeds", type=int, default=4)
    ap.add_argument("--passes", type=int, default=600); ap.add_argument("--json"); a = ap.parse_args()
    res = [run(a.fw, s, a.passes) for s in range(1, a.seeds + 1)]
    for x in res: print(json.dumps(x), flush=True)
    m = max(x["max_instr_per_service_call"] for x in res); mm = max(x["max_masked_run_instr"] for x in res)
    out = {"fw": a.fw, "runs": res, "max_instr_per_service_call": m, "max_masked_run_instr": mm,
           "estimate_us_at_72MHz_cpi1_2": [round(m / 72, 1), round(2 * m / 72, 1)],
           "masked_estimate_us": [round(mm / 72, 1), round(2 * mm / 72, 1)]}
    print("MAX", json.dumps({k: v for k, v in out.items() if k != "runs"}))
    if a.json: Path(a.json).write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
