#!/usr/bin/env python3
"""USBCTL3 c4 r3 corrective regression tests for the independent acceptance findings RA-01 and RA-02
(independent-review-usbctl3/FINDINGS.md on review/usbctl3-c4r2-independent-acceptance @ dd4faa9).

Written BEFORE the correction: every RA case must FAIL on c4 r2 (1fa0363e) and pass on the corrected candidate.
Contract: hopdiag-usb-audit/CONTROL_PROTOCOL.md §3.2 (r3 amendments §3.2.2 item 2, §3.2.4, §3.2.5, §2 HELLO).

RA-01 cases run the image's own libmaple transmit path (usbdrv_emu.DriverBoard: usb_cdcacm_tx, vcomDataTxCb, usbReset
executed), never a model of it, and never clear the host's buffer before checking. Bus resets are injected at every
instruction position of the sending service call.
    python3 test_usbctl3_r3.py [--fw <elf>|--image c4|c4r3] [--cases RA01 RA02 ...] [--json out]"""
import argparse, json, lzma, os, sys, tempfile, traceback
from pathlib import Path
HERE = Path(__file__).resolve().parent
LAB = HERE.parents[1]
sys.path.insert(0, str(HERE))
from usbctl3_emu import Board, Radio, frame   # noqa: E402
from usbdrv_emu import DriverBoard, snapshot, restore   # noqa: E402

IMG = LAB / "hopdiag-usb-audit/fw/images"
IMAGES = {"c4": IMG / "ctl-on-c4/firmware.elf.xz", "c4r3": IMG / "ctl-on-c4r3/firmware.elf.xz"}
NM = os.environ.get("NM") or str(Path(os.environ.get("GCC_BIN", "/home/claude/tc/xpack-arm-none-eabi-gcc-8.3.1-1.4/bin")) / "arm-none-eabi-nm")
ELF = None
STALE_MAX = 64              # §3.2.5 r3: at most one IN packet formatted before a DTR boundary can reach the next host


class Fail(AssertionError):
    pass


def check(cond, msg, **kw):
    if not cond: raise Fail(msg + (" " + json.dumps(kw, default=str)[:900] if kw else ""))


def elf_of(name):
    out = Path(tempfile.gettempdir()) / f"usbctl3r3_{name}.elf"
    src = IMAGES[name]
    if not out.exists() or out.stat().st_mtime < src.stat().st_mtime: out.write_bytes(lzma.decompress(src.read_bytes()))
    return str(out)


def drv(rate=64):
    b = DriverBoard(ELF, NM, rate=rate); return Radio(b), b


def stub(rate=64):
    b = Board(ELF, NM, tx_model="cap", rate=rate); return Radio(b), b


def cs_ok(line):
    body, _, c = line.rpartition("*"); x = 0
    for ch in body.encode("latin-1"): x ^= ch
    return c == f"{x:02X}"


def host_rule(raw, hn):
    """The r3 host rule (§3.2.4): accept nothing before the SESSION reply that echoes this host's nonce; afterwards
    accept only well-formed, checksum-valid replies with that reply's s=. Returns (session, accepted lines, rejected)."""
    session = None; acc = []; rej = []
    for l in bytes(raw).split(b"\n"):
        l = l.decode("latin-1").strip("\r")
        if not l: continue
        ok = l.startswith("Z,") and cs_ok(l) and l.count(",") >= 4
        if ok and session is None:
            if Radio.code(l) == f"SESSION;hn={hn}": session = Radio.field(l, "s"); acc.append(l)
            else: rej.append(l)
        elif ok and Radio.field(l, "s") == session: acc.append(l)
        else: rej.append(l)
    return session, acc, rej


def in_flight(b):
    """Bytes formatted before now that the host can still read: libmaple's TX ring plus a VALID endpoint packet."""
    pend, _ = b.ring_state()
    ep = 0
    if b.stat_tx() == 3:
        bt = b._btable() + 8; ep = b._pma16(bt + 2) & 0x3FF
    return pend + ep


def new_host(r, b, hn="5eed01", seq=1, passes=6):
    """A new host opens (DTR rise already done), reads everything, sends HELLO with its nonce."""
    b.rate = 64
    r.send(f"{seq} HELLO {hn}", passes=passes)
    return host_rule(b.raw_all, hn)


def record(b):
    """Keep every byte the host has read from now on (Radio.collect consumes host_in)."""
    b.raw_all = bytearray(); orig = b.in_transaction
    def it():
        n0 = len(b.host_in); ok = orig(); b.raw_all += b.host_in[n0:]; return ok
    b.in_transaction = it


# ====================================================================================================================
# RA-01: replies of an earlier connection must not reach a later connection
# ====================================================================================================================
def case_RA01a_reopen_host_not_reading():
    """Host A: HELLO, STATUS, stops reading, closes. Host B opens: the old reply must not be accepted, and at most one
    packet (<= 64 bytes) of output formatted before the boundary may precede B's own output, which starts with LF."""
    r, b = drv(); r.send("1 HELLO"); r.send("2 ARM n1 60 PMRF")
    b.rate = 0; b.host_write(frame("3 STATUS").encode() + b"\r\n"); r.run(3)
    b.line_state(False); r.run(2)
    stale = in_flight(b)
    b.line_state(True); record(b)
    s, acc, rej = new_host(r, b)
    raw = bytes(b.raw_all)
    check(stale <= STALE_MAX, "more than one packet of the dead connection's output still in flight at the boundary", stale=stale)
    check(raw[stale:stale + 1] == b"\n", "the new connection's output does not start with LF right after the stale bytes", head=raw[:stale + 8])
    check(s is not None, "no SESSION reply echoing the host nonce", raw=raw[:300])
    check(all("arm=1" not in l and Radio.seq(l) != 3 for l in acc), "a reply of the dead connection was accepted", acc=acc)
    return {"stale_bytes": stale, "session": s, "rejected": len(rej)}


def case_RA01b_dead_host_after_hello():
    """Host A sends HELLO and CAPS and dies without reading (as in the reviewer's host-library case). Host B's nonce
    identifies its own SESSION: the accepted session is the one in force."""
    r, b = drv(); r.send("1 HELLO")
    b.rate = 0; b.host_write(frame("1 HELLO").encode() + b"\r\n" + frame("2 CAPS").encode() + b"\r\n"); r.run(4)
    b.line_state(False); r.run(2); stale = in_flight(b); b.line_state(True); record(b)
    s, acc, rej = new_host(r, b, hn="b0b0")
    st = [l for l in r.send("2 STATUS") if Radio.code(l).startswith("STATUS")]
    check(stale <= STALE_MAX, "stale output exceeds one packet", stale=stale)
    check(s is not None, "no SESSION reply echoing the nonce")
    check(st and Radio.field(st[-1], "s") == s, "the accepted session is not the session in force", s=s, status=st)
    return {"stale_bytes": stale, "session": s, "rejected": [l[:40] for l in rej]}


def _driver_ranges():
    import subprocess
    sizes = {}
    for l in subprocess.run([NM, "-S", "-C", ELF], capture_output=True, text=True, check=True).stdout.splitlines():
        f = l.split(None, 3)
        if len(f) == 4 and f[3] in ("usb_cdcacm_tx", "vcomDataTxCb"): sizes[f[3]] = (int(f[0], 16), int(f[1], 16))
    return sizes


def _verbs_setup():
    """HELLO, ARM, then VERBS written; returns (radio, board, index of the service call that hands VERBS' reply to
    the driver, counted from the first call after the write). The host reads between calls, as deliver() does."""
    r, b = drv(); r.send("1 HELLO"); r.send("2 ARM n1 60 PMRF"); r.run(2)
    b.host_write(frame("3 VERBS").encode() + b"\r\n")
    return r, b


def case_RA01c_reset_inside_send():
    """A bus reset taken at every instruction position inside the driver's copy (usb_cdcacm_tx, vcomDataTxCb) of each
    service call that hands VERBS' reply to libmaple, and at a stride of 8 elsewhere in those calls. Afterwards no
    byte formatted before the reset may reach the next host (usbReset empties the driver; the image must not refill
    it), and the next host's own output starts with LF."""
    rng = _driver_ranges()
    # probe: which calls reach the driver's copy, and where inside them
    r, b = _verbs_setup(); plan = []
    for c in range(12):
        hits = []; idx = {"n": 0}
        def tr(addr, hits=hits, idx=idx):
            idx["n"] += 1
            if any(lo <= addr < lo + n for lo, n in rng.values()): hits.append(idx["n"])
            return False
        b.deliver(); b.pending_irq.append((tr, lambda: None, "trace")); n = b.call("p51_service()"); b.pending_irq.clear(); r.collect()
        if hits: plan.append((c, sorted(set(hits) | set(range(1, n + 2, 8)))))
        if any("VERBS;" in l for l in r.lines): break
    check(plan, "no service call handed the reply to the driver (test set-up)")
    leaks = []; nonce = []; fired = 0; total = 0
    r, b = _verbs_setup(); done = 0
    for c, positions in plan:
        while done < c: b.deliver(); b.call("p51_service()"); r.collect(); done += 1
        b.deliver(); snap = snapshot(r)                       # the state right before call c
        for k in positions:
            total += 1
            restore(r, snap)
            b.inject_reset_at_instr(k, f"reset@{c}.{k}"); b.call("p51_service()")
            fired += bool(b.fired); b.pending_irq.clear(); b.host_in.clear()     # what the OLD host held is not the new host's
            b.enumerate(); b.line_state(True); record(b)
            s, acc, rej = new_host(r, b, hn="c0de")
            raw = bytes(b.raw_all)
            old = [l for l in raw.split(b"\n") if b"VERBS;" in l or b"ARMED" in l or b",s=1," in l]
            if old or not raw.startswith(b"\n"): leaks.append({"call": c, "k": k, "old": [o[:60] for o in old], "head": raw[:20]})
            if s is None: nonce.append(k)
        restore(r, snap); b.call("p51_service()"); r.collect(); done += 1    # continue the unperturbed run
    check(fired == total, "an injected reset did not fire", fired=fired, total=total)
    check(not leaks, f"output formatted before a bus reset reached the next host at {len(leaks)} of {total} positions", example=leaks[:2])
    check(not nonce, f"no SESSION reply echoing the nonce at {len(nonce)} positions")
    return {"positions": total, "calls_reaching_driver": [c for c, _ in plan], "inside_copy": sum(len(p) for _, p in plan)}


def case_RA01d_boundary_between_format_and_send():
    """DTR fall and rise as interrupts at every position of the call that hands the reply over: a reply formatted for
    the earlier generation is never handed over afterwards beyond the one-packet bound, and is never accepted."""
    probe_r, probe_b = drv(); probe_r.send("1 HELLO")
    probe_b.host_write(frame("2 STATUS").encode() + b"\r\n"); probe_b.deliver(); probe_b.call("p51_service()")
    n = probe_b.call("p51_service()")
    bad = []
    for k in range(1, n + 2, max(1, n // 60)):
        r, b = drv(); r.send("1 HELLO")
        b.host_write(frame("2 STATUS").encode() + b"\r\n"); b.deliver(); b.call("p51_service()")
        st = {"n": 0}
        def at(j):
            def p(addr):
                st["n"] += 1; return st["n"] >= j
            return p
        b.rate = 0
        b.pending_irq.append((at(k), lambda: b._line_state_effect(False), "fall"))
        b.pending_irq.append((at(k + 1), lambda: b._line_state_effect(True), "rise"))
        b.call("p51_service()"); b.pending_irq.clear()
        stale = in_flight(b)
        r.run(2); stale = max(stale, in_flight(b) if b.stat_tx() == 3 and stale else stale)
        record(b); s, acc, rej = new_host(r, b, hn="d00d")
        if stale > STALE_MAX or s is None or any(Radio.seq(l) == 2 for l in acc):
            bad.append({"k": k, "stale": stale, "session": s})
    check(not bad, "a reply formatted before the boundary crossed it beyond the bound or was accepted", bad=bad[:3])
    return {"positions": len(range(1, n + 2, max(1, n // 60)))}


def case_RA01e_hello_nonce():
    """§2 r3: HELLO <hn> (1-8 hex digits) is answered SESSION;hn=<hn>; plain HELLO is unchanged; a malformed nonce is
    SYNTAX and HELLO is not executed."""
    r, b = stub(); out = {}
    for body in ("1 HELLO", "2 HELLO 1a2B", "3 HELLO 0", "4 HELLO 12345678", "5 HELLO 123456789", "6 HELLO xyz", "7 HELLO 12 34"):
        c = [Radio.code(l) for l in r.send(body)]; out[body] = c[-1] if c else None
    exp = {"1 HELLO": "SESSION", "2 HELLO 1a2B": "SESSION;hn=1a2B", "3 HELLO 0": "SESSION;hn=0",
           "4 HELLO 12345678": "SESSION;hn=12345678", "5 HELLO 123456789": "SYNTAX", "6 HELLO xyz": "SYNTAX", "7 HELLO 12 34": "SYNTAX"}
    check(out == exp, "HELLO nonce handling", got=out)
    return out


def case_RA01f_reading_host_toggles():
    """A host that reads normally while STATUS traffic runs closes and reopens five times: every connection accepts
    only its own replies and the stale bound holds at each boundary."""
    r, b = drv(); worst = 0
    for i in range(5):
        hn = f"a{i}"; record(b)
        r.send(f"{10 * i + 1} HELLO {hn}", passes=6)
        b.host_write(b"".join(frame(f"{10 * i + j} STATUS").encode() + b"\r\n" for j in range(2, 6))); r.run(1)
        s, acc, rej = host_rule(b.raw_all, hn)
        check(s is not None and all(Radio.field(l, "s") == s for l in acc), "a connection accepted another session's reply", i=i)
        b.line_state(False); r.run(1); worst = max(worst, in_flight(b)); b.line_state(True)
    check(worst <= STALE_MAX, "stale bound exceeded", worst=worst)
    return {"worst_stale": worst}


# ====================================================================================================================
# RA-02: input that arrives after APPLY executed never postpones release (§3.2.2 items 2, 6; checklist B5)
# ====================================================================================================================
def apply_then(end, later, split=None, stub_rate=64, passes=8):
    """Handshake (CRLF), APPLY with line end `end`; `later` (bytes) arrives after the service call that executed
    APPLY. Returns the pass index (1-based, counted from APPLY) of the first control restart, or None."""
    r, b = stub(stub_rate); h = r.handshake(preset="RX04"); r0 = r.restarts
    body = frame(f"9 APPLY {h}").encode() + end
    if split: b.host_write(body[:split]); later = body[split:] + later
    else: b.host_write(body)
    first = []
    def between(i):
        if i == 1 and later is not None: b.host_write(later)
    for p in range(1, passes + 1):
        r.pass_(between=between if p == 1 else None)
        if r.restarts > r0 and not first: first.append(p)
    return (first[0] if first else None), r


def case_RA02a_line_ends_partial_after():
    res = {}
    for name, end in (("LF", b"\n"), ("CRLF", b"\r\n"), ("CR", b"\r")):
        p, r = apply_then(end, b"77 STA"); res[name] = p
    check(res == {"LF": 2, "CRLF": 2, "CR": 2}, "restart pass after APPLY differs by line end (partial line after APPLY)", got=res)
    return res


def case_RA02b_fragmented_crlf():
    """APPLY ...\\r in one packet; \\n then a partial line in a later packet."""
    p, r = apply_then(b"\r", b"\n77 STA"); check(p == 2, "fragmented CRLF", restart_pass=p)
    return {"restart_pass": p}


def case_RA02c_trailing_delimiters():
    p, r = apply_then(b"\r\n\r\n\n", b"77 STA"); check(p == 2, "trailing delimiters in the snapshot", restart_pass=p)
    return {"restart_pass": p}


def case_RA02d_reviewer_repro():
    """The reviewer's form: APPLY executed, then the partial line, idle passes until the restart (<= 3)."""
    out = {}
    for name, end in (("LF", b"\n"), ("CRLF", b"\r\n")):
        r, b = stub(); h = r.handshake(preset="RX04"); r0 = r.restarts
        b.host_write(frame(f"9 APPLY {h}").encode() + end); b.deliver(); b.call("p51_service()")
        b.host_write(b"77 STA"); n = 0
        while r.restarts == r0 and n < 400: r.pass_(); n += 1
        out[name] = n if r.restarts > r0 else None
    check(all(v is not None and v <= 3 for v in out.values()), "release postponed by a later partial line", got=out)
    return out


def case_RA02e_continuous_crlf():
    """A new CRLF line before every service call after APPLY (B5_continuous with CRLF)."""
    r, b = stub(); h = r.handshake(preset="RX04"); r0 = r.restarts
    b.host_write(frame(f"9 APPLY {h}").encode() + b"\r\n"); seq = [100]
    def between(i):
        seq[0] += 1; b.host_write(frame(f"{seq[0]} STATUS").encode() + b"\r\n")
    first = None
    for p in range(1, 9):
        r.pass_(between=between)
        if r.restarts > r0 and first is None: first = p
    check(first == 2, "continuous CRLF input postponed release", restart_pass=first)
    return {"restart_pass": first}


def case_RA02f_partial_line_inside_snapshot():
    """A partial line that is part of the snapshot: release waits for that line's end (§3.2.2 item 2), then follows."""
    r, b = stub(); h = r.handshake(preset="RX04"); r0 = r.restarts
    b.host_write(frame(f"9 APPLY {h}").encode() + b"\r\n" + b"77 STA"); r.run(5)
    check(r.restarts == r0, "released before the snapshot's last line ended", restarts=r.restarts - r0)
    b.host_write(b"TUS*00\r\n"); r.run(1); a = r.restarts - r0; r.run(1)
    check(r.restarts - r0 == 1 and a <= 1, "no release after the snapshot's last line ended", after_1=a, after_2=r.restarts - r0)
    return {"restarts_after_line_end": r.restarts - r0}


def case_RA02g_stop_outcomes_preserved():
    """STOP outcomes must not weaken: STOP in the snapshot (whole or split) cancels with 0 restarts, with every line
    end; a STOP already present after the snapshot when its last byte is read is still processed first (CRLF: 0);
    a STOP that arrives after release gives apply + revert (2)."""
    out = {}
    for name, end in (("LF", b"\n"), ("CRLF", b"\r\n")):
        r, b = stub(); h = r.handshake(preset="RX04"); r0 = r.restarts
        b.host_write(frame(f"9 APPLY {h}").encode() + end + frame("10 STOP").encode() + end); r.run(6)
        out[f"in_snapshot_{name}"] = r.restarts - r0
        r, b = stub(); h = r.handshake(preset="RX04"); r0 = r.restarts
        s = frame("10 STOP").encode() + end
        b.host_write(frame(f"9 APPLY {h}").encode() + end + s[:4]); r.run(2); b.host_write(s[4:]); r.run(6)
        out[f"split_in_snapshot_{name}"] = r.restarts - r0
    r, b = stub(); h = r.handshake(preset="RX04"); r0 = r.restarts
    b.host_write(frame(f"9 APPLY {h}").encode() + b"\r\n")
    r.pass_(between=lambda i: b.host_write(frame("10 STOP").encode() + b"\r\n") if i == 1 else None); r.run(6)
    out["later_packet_CRLF"] = r.restarts - r0
    r, b = stub(); h = r.handshake(preset="RX04"); r0 = r.restarts
    b.host_write(frame(f"9 APPLY {h}").encode() + b"\n")
    r.pass_(between=lambda i: b.host_write(frame("10 STOP").encode() + b"\n") if i == 1 else None); r.run(6)
    out["later_packet_LF"] = r.restarts - r0
    r, b = stub(); h = r.handshake(preset="RX04"); r0 = r.restarts
    b.host_write(frame(f"9 APPLY {h}").encode() + b"\r\n"); r.run(3); b.host_write(frame("10 STOP").encode() + b"\r\n"); r.run(4)
    out["after_commit"] = r.restarts - r0
    exp = {"in_snapshot_LF": 0, "split_in_snapshot_LF": 0, "in_snapshot_CRLF": 0, "split_in_snapshot_CRLF": 0,
           "later_packet_CRLF": 0, "later_packet_LF": 2, "after_commit": 2}
    check(out == exp, "STOP outcome changed", got=out)
    return out


CASES = {k: v for k, v in globals().items() if k.startswith("case_")}


def main():
    global ELF
    ap = argparse.ArgumentParser(); ap.add_argument("--fw"); ap.add_argument("--image", default="c4r3")
    ap.add_argument("--cases", nargs="*"); ap.add_argument("--json")
    a = ap.parse_args()
    ELF = a.fw or elf_of(a.image)
    res = {}; bad = 0
    for name, fn in CASES.items():
        cid = name[5:]
        if a.cases and not any(cid.startswith(c) for c in a.cases): continue
        try: d = fn(); v = "PASS"
        except Fail as e: d = str(e); v = "FAIL"
        except Exception: d = traceback.format_exc()[-1200:]; v = "ERROR"
        res[cid] = {"verdict": v, "detail": d}; print(f"{v:5} {cid}  {str(d)[:300]}", flush=True)
        bad += v != "PASS"
    print(f"== {ELF}: {len(res) - bad}/{len(res)} PASS")
    if a.json: Path(a.json).write_text(json.dumps({"elf": ELF, "results": res}, indent=1, default=str) + "\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
