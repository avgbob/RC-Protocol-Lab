#!/usr/bin/env python3
"""Independent adversarial cases against the COMPILED c2 and c3x images (review of 2026-12-21).

    python3 adv_cases.py --c2 <c2.elf> --c3x <c3x.elf> [--json out.json]

Each case prints PASS/FAIL against the property it checks and records the observed values. A FAIL is a reproduced
behaviour of the compiled code under the stated model; whether it matters on hardware is argued in FINDINGS.md.
The idle pass is modelled as in loop(): Update_All() (which runs protocol_init and so consumes a pending
CHANGE_PROTOCOL_FLAG) followed by up to two p51_service() calls (Multiprotocol.ino, idle branch)."""
import argparse, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from adv_emu import AdvFw, frame, install_primask_tracker   # noqa: E402
sys.path.insert(0, "/home/claude/src/lab/independent-verification/tools")
from iv_spec_model import cfg                               # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("--c2", required=True); ap.add_argument("--c3x", required=True)
ap.add_argument("--json"); A = ap.parse_args()
RESULTS = []


def fw(img):
    f = install_primask_tracker(AdvFw(A.c2 if img == "c2" else A.c3x)); f.restarts = 0; return f


def idle_pass(f, services=2):
    if f.restart_pending(): f.protocol_init(); f.restarts += 1
    f.service(services)


def codes(f): return [r["code"] for r in f.replies()]


def setup_armed_pending(f, hellos=1, preset=4):
    seq = 0
    for _ in range(hellos):
        seq += 1; f.send(frame(f"{seq} HELLO")); idle_pass(f, 3)
    for b in ("ARM n 60 PMRF", f"SET preset RX{preset:02d}", "VALIDATE"):
        seq += 1; f.send(frame(f"{seq} {b}")); idle_pass(f, 3)
    f.replies(); return seq


def record(case, img, ok, prop, **obs):
    RESULTS.append(dict(case=case, image=img, result="PASS" if ok else "FAIL", property=prop, observed=obs))
    print(f"{'PASS' if ok else 'FAIL'}  {case:<34} {img:<4} {obs}")


# A1. APPLY and STOP sent in one write: is the APPLY cancelled before its restart runs?
def a1():
    for img, hellos in (("c2", 1), ("c2", 10), ("c3x", 1), ("c3x", 10)):
        f = fw(img); seq = setup_armed_pending(f, hellos)
        f.send(frame(f"{seq+1} APPLY {cfg(4)}") + frame(f"{seq+2} STOP"))
        lens = []
        for _ in range(4):
            idle_pass(f); lens.append(len(f.out))
        rs = f.replies()
        apply_len = next((len(r["raw"]) + 1 for r in rs if r["code"].startswith("APPLIED")), None)
        record("A1_apply_stop_same_write", f"{img}", f.restarts == 0,
               "STOP written together with APPLY cancels it with no restart (CONTROL_PROTOCOL.md s3)",
               session=hellos, applied_reply_bytes=apply_len, restarts=f.restarts, codes=[r["code"] for r in rs])


# A2. c3x: USB bus reset after a DTR rise, before the loop has discarded the stale bytes
def a2():
    f = fw("c3x"); setup_armed_pending(f)
    f.send(frame("90 STATUS") * 3)                      # 3 unread stale lines (old connection)
    stale = len(f.inbuf)
    f.line_state(False); f.line_state(True)              # host closes and reopens (both control transfers, no poll)
    cut, taken = f.r32("_ZL10p51ctl_cut"), f.r32("_ZL12p51ctl_taken")
    f.usb_reset()                                        # bus reset: ring emptied by libmaple, no hook
    for _ in range(3): idle_pass(f)
    f.replies()
    f.send(frame("1 HELLO") + frame("2 PING"))           # the new host's first input
    for _ in range(4): idle_pass(f)
    cs = codes(f)
    record("A2_bus_reset_after_latch", "c3x", "SESSION" in cs and "PONG" in "".join(cs),
           "the new host's first bytes after a bus reset are read, not discarded as stale",
           stale_bytes=stale, cut_minus_taken=(cut - taken) & 0xFFFFFFFF,
           stale_left_after=(f.r32("_ZL10p51ctl_cut") - f.r32("_ZL12p51ctl_taken")) & 0xFFFFFFFF, replies=cs)


# A3. cable unplugged and replugged while the port was open: libmaple keeps line_dtr_rts, so DTR never "rises"
def a3():
    for img in ("c2", "c3x"):
        f = fw(img); seq = setup_armed_pending(f)
        gen0 = f.r32("_ZL10p51ctl_gen") if img == "c3x" else None
        f.connected = False                              # unplug: not configured, Serial false; DTR bit kept
        for _ in range(3): idle_pass(f)
        f.usb_reset(); f.connected = True                # replug + enumeration; no DTR change reaches the device
        f.line_state(True)                               # the new program opens the port: DTR=1 again (no edge)
        f.replies()
        f.send(frame("2 ARM n 60 PMRF"))                 # identical to the old host's seq 2 line, no HELLO first
        for _ in range(3): idle_pass(f)
        cs = codes(f)
        gen1 = f.r32("_ZL10p51ctl_gen") if img == "c3x" else None
        need_hello = img == "c3x" and any(c == "NEED_HELLO" for c in cs)
        record("A3_replug_no_dtr_edge", img, need_hello or (img == "c2" and not any(";rep=1" in c for c in cs)),
               "after a replug the new connection is recognised (c3x: NEED_HELLO) and gets no replay of the old "
               "connection's reply", gen_before=gen0, gen_after=gen1, replies=cs,
               armed_byte=f.ctl(0, 1)[0])


# A4. c3x: two reconnects between polls, stale partial line, then the new host
def a4():
    f = fw("c3x"); seq = setup_armed_pending(f)
    f.send(frame(f"{seq+1} APPLY {cfg(4)}") + f"{seq+2} STA")       # complete stale APPLY + partial line
    for d in (False, True, False, True): f.line_state(d)
    f.send("\r\n" + frame("1 HELLO") + frame("2 STATUS"))
    for _ in range(5): idle_pass(f)
    cs = codes(f)
    record("A4_double_reconnect_stale_apply", "c3x", f.restarts == 0 and cs[:1] == ["REVOKED_USB"] and "SESSION" in cs,
           "stale APPLY never executes; new host's HELLO works", restarts=f.restarts, replies=cs)


# A5. c3x: the 32-bit stream counters wrap
def a5():
    f = fw("c3x"); setup_armed_pending(f)
    base = 0xFFFFFFF0
    f.w32("_ZL12p51ctl_taken", base); f.w32("_ZL10p51ctl_cut", base)
    f.send(frame("50 STATUS") * 2)                     # 2 stale lines straddle the 2^32 wrap of taken
    f.line_state(False); f.line_state(True)
    f.send(frame("1 HELLO") + frame("2 PING"))
    for _ in range(5): idle_pass(f)
    cs = codes(f)
    record("A5_counter_wrap", "c3x", "SESSION" in cs and not any(c.startswith("STATUS") for c in cs),
           "stale bytes across the 2^32 wrap are discarded exactly; new host served",
           taken_after=hex(f.r32("_ZL12p51ctl_taken")), replies=cs)


# A6. c3x: DTR edges delivered as interrupts at instruction sites inside a service call
#  (a) read loop: the old host closes (DTR fall) while its APPLY line is being read; it reopens later.
#  (b) stale discard: a new host closes again (fall) while the loop is discarding the previous connection's bytes,
#      then a third connection opens.
def a6():
    for skip in (0, 5, 15):
        f = fw("c3x"); seq = setup_armed_pending(f)
        f.send(frame(f"{seq+1} APPLY {cfg(4)}"))
        f.irq_line_state_at(0x080035AC, False, skip)
        idle_pass(f, 1); fired = f.irq_fired
        for _ in range(2): idle_pass(f)
        f.line_state(True); f.send(frame("1 HELLO"))
        for _ in range(4): idle_pass(f)
        cs = codes(f)
        record(f"A6a_irq_fall_in_read_loop_skip{skip}", "c3x", fired == 1 and f.restarts == 0 and "SESSION" in cs,
               "a close during the read of an APPLY line never lets that APPLY restart the radio",
               fired=fired, restarts=f.restarts, replies=cs)
    for skip in (0, 10, 40):
        f = fw("c3x"); setup_armed_pending(f)
        f.send(frame("70 STATUS") * 3)
        f.line_state(False); f.line_state(True)
        f.irq_line_state_at(0x0800351C, False, skip)
        idle_pass(f, 1); fired = f.irq_fired
        idle_pass(f); f.line_state(True); f.send(frame("1 HELLO") + frame("2 PING"))
        for _ in range(5): idle_pass(f)
        cs = codes(f)
        record(f"A6b_irq_fall_in_stale_discard_skip{skip}", "c3x",
               fired == 1 and not any(c.startswith("STATUS") for c in cs) and "SESSION" in cs and "PING" in cs,
               "no stale line executes and the third connection is served exactly", fired=fired, replies=cs,
               stale_left=(f.r32("_ZL10p51ctl_cut") - f.r32("_ZL12p51ctl_taken")) & 0xFFFFFFFF)


# A7. overflowing line, then a valid line; ring wrap of the libmaple ring is not modelled (see UNVERIFIED_ASSUMPTIONS)
def a7():
    for img in ("c2", "c3x"):
        f = fw(img); f.send(frame("1 HELLO")); idle_pass(f, 3); f.replies()
        f.send("2 " + "X" * 200 + "\r\n" + frame("3 PING"))
        for _ in range(6): idle_pass(f)
        cs = codes(f)
        record("A7_overlong_then_valid", img, cs == ["LINE_TOO_LONG", "PING"],
               "an overlong line is refused and the next valid line executes", replies=cs)


# A8. duplicate detection (F003): read-only re-executed; state-changing replayed with ;rep=1 and current fields
def a8():
    for img in ("c2", "c3x"):
        f = fw(img); seq = setup_armed_pending(f)
        f.send(frame(f"{seq+1} APPLY {cfg(4)}")); idle_pass(f, 3); f.replies()
        idle_pass(f, 3)                                    # Update_All runs the restart
        f.send(frame(f"{seq+1} APPLY {cfg(4)}")); idle_pass(f, 3)
        r1 = f.replies()
        f.send(frame(f"{seq+1} APPLY 00000000")); idle_pass(f, 3); r2 = f.replies()
        f.send(frame(f"{seq+2} STATUS")); idle_pass(f, 3); f.send(frame(f"{seq+2} STATUS")); idle_pass(f, 3); r3 = f.replies()
        ok = (r1 and r1[-1]["code"].endswith(";rep=1") and "exp=RX04" in r1[-1]["raw"] and r2[-1]["code"] == "SEQ_REUSED"
              and len(r3) == 2 and not r3[1]["code"].endswith(";rep=1") and f.restarts == 1)
        record("A8_duplicates", img, bool(ok), "replay marked and current; seq reuse refused; STATUS re-executed; 1 restart",
               replay=r1[-1]["raw"] if r1 else None, reuse=r2[-1]["code"] if r2 else None,
               status_codes=[r["code"][:20] for r in r3], restarts=f.restarts)


for c in (a1, a2, a3, a4, a5, a6, a7, a8): c()
if A.json: Path(A.json).write_text(json.dumps(RESULTS, indent=1))
print(f"{sum(r['result'] == 'PASS' for r in RESULTS)} PASS, {sum(r['result'] == 'FAIL' for r in RESULTS)} FAIL")
