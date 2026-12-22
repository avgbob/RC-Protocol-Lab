#!/usr/bin/env python3
"""USBCTL3 c4 r3 corrective regression tests for the independent acceptance findings RA-01 and RA-02
(independent-review-usbctl3/FINDINGS.md on review/usbctl3-c4r2-independent-acceptance @ dd4faa9).

Written BEFORE the correction: every RA case must FAIL on c4 r2 (1fa0363e) and pass on the corrected candidate.
Contract: hopdiag-usb-audit/CONTROL_PROTOCOL.md §3.2 (r3 amendments §3.2.2 item 2, §3.2.4, §3.2.5, §2 HELLO).

RA-01 cases run the image's own libmaple transmit path (usbdrv_emu.DriverBoard: usb_cdcacm_tx, vcomDataTxCb, usbReset
executed), never a model of it, and never clear the host's buffer before checking. Bus resets are injected at every
instruction position of the sending service call.
    python3 test_usbctl3_r3.py [--fw <elf>] [--image c4|c4r3|e2|e3] [--cases RA01 RA02 ...] [--json out]"""
import argparse, json, lzma, os, sys, tempfile, traceback
from pathlib import Path
HERE = Path(__file__).resolve().parent
LAB = HERE.parents[1]
sys.path.insert(0, str(HERE))
from usbctl3_emu import Board, Radio, frame   # noqa: E402
from usbdrv_emu import DriverBoard, snapshot, restore   # noqa: E402

IMG = LAB / "hopdiag-usb-audit/fw/images"
IMAGES = {"c4": IMG / "ctl-on-c4/firmware.elf.xz", "c4r3": IMG / "ctl-on-c4r3/firmware.elf.xz",
          "e2": IMG / "development/e2/firmware.elf.xz",      # Milestone E on c4 r3: the same cases, unchanged
          "e3": IMG / "milestone-e-e3/firmware.elf.xz"}
NM = os.environ.get("NM") or str(Path(os.environ.get("GCC_BIN", "/home/claude/tc/xpack-arm-none-eabi-gcc-8.3.1-1.4/bin")) / "arm-none-eabi-nm")
ELF = None
FW = {"c4r3": "p51r2c4r3", "e2": "p51r2e2", "e3": "p51r2e3"}; FW_ID = "p51r2c4r3"      # identity the library must see from the image under test
FAST = True                 # no per-instruction hook once nothing is injected (usbdrv_emu.DriverBoard.fast)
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
# RA-01: replies of an earlier connection (independent review U-2)
#   Old commands carry seq >= 41000. Every byte the new host receives is logged and never cleared.
#   Pass: (1) bus reset: 0 old bytes; (2) DTR only: the bytes before the new connection's first LF are none or exactly
#   the packet loaded in the endpoint at the boundary, and the driver's ring is empty; (3) after that, no Z line with
#   seq >= 41000 and every P line complete; (4) the new host's HELLO with a nonce is echoed within HELLO_PASSES passes
#   and its replies arrive complete and in order; (5) 100 reopens with unread output: no stall, control revoked.
# ====================================================================================================================
OLD = 41000
HELLO_PASSES = 4
STATES = ("ping", "status", "three", "log", "mixed")
BOUNDARIES = ("dtr_fast", "dtr_absent", "reset")


def _old_session(rate=64):
    r, b = drv(rate); b.read_budget = None
    r.send(f"{OLD} HELLO 01dd0001", passes=4); r.send(f"{OLD + 1} ARM n1 60 PMRF", passes=4)
    return r, b


def _pend(r, b, state):
    """Produce the pending output of `state` (old session)."""
    q = {"ping": ["PING"], "status": ["STATUS"], "three": ["PING", "CAPS", "STATUS"], "log": [], "mixed": ["STATUS", "PING"]}[state]
    if state in ("log", "mixed"): r.radio("model", rx=0)                 # a radio restart: EPOCH/IDENT log records
    if q: b.host_write(b"".join(frame(f"{OLD + 10 + i} {v}").encode() + b"\r\n" for i, v in enumerate(q)))


def _boundary(r, b, kind):
    """Apply the boundary between service calls; returns the packet loaded in the endpoint just before it."""
    loaded = b.loaded_packet(); ring, _ = b.ring_state()
    if kind == "dtr_fast": b.line_state(False); b.line_state(True)
    elif kind == "dtr_absent": b.line_state(False); r.run(1); b.line_state(True)
    else: b.bus_reset(); r.run(1); b.enumerate(); b.line_state(True)
    return loaded, ring


def _new_host(r, b, hn):
    """The next host: logs every byte from now on (never cleared), HELLO with its nonce, then STATUS and PING."""
    b.read_budget = None; b.rate = 64; b.raw_all = bytearray(); orig = DriverBoard.in_transaction
    b.fast(FAST)
    def it():
        n0 = len(b.host_in); ok = orig(b); b.raw_all += b.host_in[n0:]; return ok
    b.in_transaction = it
    b.host_write(frame(f"1 HELLO {hn}").encode() + b"\r\n")
    echoed = None
    for k in range(1, HELLO_PASSES + 1):
        r.pass_()
        if f"SESSION;hn={hn}".encode() in bytes(b.raw_all): echoed = k; break
    b.host_write(frame("2 STATUS").encode() + b"\r\n" + frame("3 PING").encode() + b"\r\n"); r.run(6)
    return echoed


def _judge(raw, loaded, ring, kind, hn, echoed):
    """Conditions 1-4 on the bytes the new host received. Returns a list of violated conditions (empty = pass)."""
    bad = []
    if kind == "reset":
        if not raw.startswith(b"\n"): bad.append(("1", raw[:40]))
        pre = b""
    else:
        if ring: bad.append(("2-ring", ring))
        pre = loaded if raw.startswith(loaded) and raw[len(loaded):len(loaded) + 1] == b"\n" else None
        if pre is None: bad.append(("2", {"loaded": loaded, "head": raw[:len(loaded) + 8]}))
        pre = pre or b""
    after = raw[len(pre):]
    lines = [l.decode("latin-1").strip("\r") for l in after.split(b"\n")]
    for l in lines:
        if l.startswith("Z,") and l.count(",") >= 3:
            try:
                if Radio.seq(l) >= OLD: bad.append(("3", l[:60]))
            except ValueError: bad.append(("3-malformed", l[:60]))
        if l.startswith("P,") and not cs_ok(l): bad.append(("3-P", l[:60]))
    mine = [l for l in lines if l.startswith("Z,") and cs_ok(l) and Radio.field(l, "s") is not None]
    s, acc, rej = host_rule(after, hn)
    if echoed is None or s is None: bad.append(("4-echo", echoed))
    else:
        seqs = [Radio.seq(l) for l in acc]
        if seqs[:3] != [1, 2, 3]: bad.append(("4-order", seqs[:6]))
    return bad


def _combo(state, stop_after, kind, base=None):
    r, b = _old_session()
    _pend(r, b, state); b.read_budget = stop_after; r.run(6)
    loaded, ring = _boundary(r, b, kind)
    hn = f"{abs(hash((state, stop_after, kind))) & 0xFFFFFFFF:08x}"
    echoed = _new_host(r, b, hn)
    return _judge(bytes(b.raw_all), loaded, ring, kind, hn, echoed), loaded


def case_RA01a_states_and_boundaries():
    """Every pending-output state x host stops after 0/1/2 packets x DTR fast / DTR with absence / bus reset."""
    fails = []; n = 0; loaded_max = 0
    for state in STATES:
        for stop_after in (0, 1, 2):
            for kind in BOUNDARIES:
                bad, loaded = _combo(state, stop_after, kind); n += 1; loaded_max = max(loaded_max, len(loaded))
                if bad: fails.append({"state": state, "stop_after": stop_after, "boundary": kind, "violated": bad[:3]})
    check(not fails, f"{len(fails)} of {n} combinations violate U-2", first=fails[:4])
    return {"combinations": n, "largest_loaded_packet": loaded_max}


def _sweep(kind, at_boundary=False):
    """Interrupt sweep inside the service calls that hand old output to the driver (state `three`, host reading):
    every instruction from 60 before the first driver instruction to 60 after the last, every 10th elsewhere, up to the
    end of the call.
    The sweep checks its own aim: an interrupt asked for at instruction k is taken at k, or later only because k is
    masked or inside an IT block. Until 03c8150 the DTR fall and rise shared one counter, so position k was taken near
    k/2 and no DTR interrupt ever reached the driver; and up to 17 positions per call lay beyond its end."""
    rng = _driver_ranges()
    r, b = _old_session(); _pend(r, b, "three"); plan = []
    for c in range(14):
        hits = []; idx = {"n": 0}
        def tr(addr, hits=hits, idx=idx):
            idx["n"] += 1
            if any(lo <= addr < lo + n for lo, n in rng.values()): hits.append(idx["n"])
            return False
        b.deliver(); b.pending_irq.append((tr, lambda: None, "trace")); n = b.call("p51_service()"); b.pending_irq.clear(); r.collect()
        if hits:
            last = n if kind == "reset" else n - 1               # DTR needs one more instruction for the rise
            dense = set(range(max(1, min(hits) - 60), max(hits) + 61))
            plan.append((c, sorted(k for k in dense | set(range(1, n + 2, 10)) if k <= last), set(hits)))
        if len(plan) >= 3: break
    check(plan, "no service call handed output to the driver (set-up)")
    r, b = _old_session(); _pend(r, b, "three"); done = 0; fails = []; fired = 0; total = 0
    aim = {"in_driver_range": 0, "taken_on_a_driver_instruction": 0, "held_back_by_masking": 0}; missed = []
    for c, positions, driver in plan:
        while done < c: b.deliver(); b.call("p51_service()"); r.collect(); done += 1
        b.deliver(); snap = snapshot(r)
        for k in positions:
            restore(r, snap); total += 1
            got = {}
            def at(j, got=got, k=k):                             # each predicate has its own counter
                st = {"n": 0}
                def pr(addr):
                    st["n"] += 1
                    if st["n"] == k and "held" not in got: got["held"] = bool(b.primask); got["it"] = bool(getattr(b, "it_left", 0))
                    return st["n"] >= j
                return pr
            def taken(fn, got=got):
                def act():
                    got["at"] = b.count; return fn()              # instructions of this call executed when it is taken
                return act
            if kind == "reset":
                b.inject_reset_at_instr(k, f"reset@{c}.{k}")
                _, act, label = b.pending_irq.pop(); b.pending_irq.append((at(k), taken(act), label)); b.call("p51_service()")
                ok = len(b.fired) == 1; b.pending_irq.clear()
                loaded, ring = b"", 0
                r.run(1); b.enumerate(); b.line_state(True)
            else:
                b.pending_irq.append((at(k), taken(lambda: b._line_state_effect(False)), "fall"))
                seen = {}
                def rise(seen=seen):
                    seen["at"] = (b.loaded_packet(), b.ring_state()[0]); return b._line_state_effect(True)
                b.pending_irq.append((at(k + 1), rise, "rise"))
                b.call("p51_service()"); ok = len(b.fired) == 2; b.pending_irq.clear()
                loaded, ring = b.loaded_packet(), b.ring_state()[0]     # what the endpoint holds once the call ends
                if at_boundary and ok: loaded, ring = seen["at"]        # RA01g: what it held when the boundary happened
            fired += ok
            t = got.get("at", 0); aim["in_driver_range"] += k in driver; aim["taken_on_a_driver_instruction"] += t in driver
            aim["held_back_by_masking"] += bool(t > k and got.get("held"))
            if ok and not (t == k or (t > k and (got["held"] or t - k <= 4))): missed.append((c, k, t))
            hn = f"{(c << 20 | k) & 0xFFFFFFFF:08x}"
            echoed = _new_host(r, b, hn)
            bad = _judge(bytes(b.raw_all), loaded, ring, "reset" if kind == "reset" else "dtr", hn, echoed)
            if bad: fails.append({"call": c, "k": k, "violated": bad[:2]})
        restore(r, snap); b.call("p51_service()"); r.collect(); done += 1
    check(fired == total, "an injected interrupt did not fire", fired=fired, total=total)
    check(not missed, "an interrupt was not taken where the sweep asked for it", missed=len(missed), first=missed[:3])
    check(aim["in_driver_range"] and (aim["taken_on_a_driver_instruction"] or aim["held_back_by_masking"]),
          "the sweep never reached the driver hand-over", aim=aim)
    check(not fails, f"{len(fails)} of {total} interrupt positions violate U-2", aim=aim, first=fails[:3])
    return {"positions": total, "calls": [p[0] for p in plan], **aim}


def _driver_ranges():
    import subprocess
    sizes = {}
    for l in subprocess.run([NM, "-S", "-C", ELF], capture_output=True, text=True, check=True).stdout.splitlines():
        f = l.split(None, 3)
        if len(f) == 4 and f[3] in ("usb_cdcacm_tx", "vcomDataTxCb"): sizes[f[3]] = (int(f[0], 16), int(f[1], 16))
    return sizes


# Cases that stay runnable by name but are left out of a run without --cases, and are labelled in the output.
SUPERSEDED = {"RA01b_sweep_dtr": "SUPERSEDED by RA01g (independent review of c4 r3): judges at the end of the call instead of at the "
              "boundary, so it takes the new connection's own first packet for an old one. A FAIL here is this test's known fault, "
              "not a firmware fault."}


def case_RA01b_sweep_dtr():
    """SUPERSEDED by RA01g, see SUPERSEDED above. Kept as written."""
    return _sweep("dtr")


def case_RA01c_sweep_reset():
    return _sweep("reset")


def case_RA01d_reopen_100():
    """Condition 5: 100 reopens in a row, each with unread output: no stall, control revoked each time."""
    r, b = drv(); stalls = []; armed_after = []
    for i in range(100):
        hn = f"{0xA0000000 + i:08x}"
        echoed = _new_host(r, b, hn)
        out = [l for l in r.lines if Radio.code(l).startswith("STATUS")]
        if echoed is None: stalls.append(i)
        if out and Radio.field(out[-1], "s") and "arm=1" in Radio.code(out[-1]): armed_after.append(i)
        r.send(f"{OLD + 2 * i} ARM n1 60 PMRF", passes=3)
        b.read_budget = 0; b.host_write(b"".join(frame(f"{OLD + 2 * i + 1} STATUS").encode() + b"\r\n" for _ in range(1))); r.run(3)
        b.line_state(False); b.line_state(True)
    check(not stalls, "a new connection's HELLO went unanswered", reopens=stalls[:5])
    check(not armed_after, "control survived a reopen", reopens=armed_after[:5])
    return {"reopens": 100}


def case_RA01e_hello_nonce():
    """§2 r3: HELLO <hn> (1-8 characters 0-9 A-Z a-z) is answered SESSION;hn=<hn>; plain HELLO is unchanged; a malformed
    nonce is SYNTAX and HELLO is not executed."""
    r, b = stub(); out = {}
    for body in ("1 HELLO", "2 HELLO 1a2B", "3 HELLO 0", "4 HELLO 12345678", "5 HELLO 123456789", "6 HELLO xyz", "7 HELLO 12 34",
                 "8 HELLO n3wc0nn2", "9 HELLO ab;c", "10 HELLO a=b", "11 HELLO a-b"):
        c = [Radio.code(l) for l in r.send(body)]; out[body] = c[-1] if c else None
    exp = {"1 HELLO": "SESSION", "2 HELLO 1a2B": "SESSION;hn=1a2B", "3 HELLO 0": "SESSION;hn=0",
           "4 HELLO 12345678": "SESSION;hn=12345678", "5 HELLO 123456789": "SYNTAX", "6 HELLO xyz": "SESSION;hn=xyz",
           "7 HELLO 12 34": "SYNTAX", "8 HELLO n3wc0nn2": "SESSION;hn=n3wc0nn2", "9 HELLO ab;c": "SYNTAX", "10 HELLO a=b": "SYNTAX",
           "11 HELLO a-b": "SYNTAX"}
    check(out == exp, "HELLO nonce handling", got=out)
    return out


def case_RA01g_sweep_dtr_at_boundary():
    """RA01b's sweep with condition 2 taken literally: "exactly the packet loaded AT the boundary". RA01b samples when
    the interrupted call ends, so it mistakes the new connection's own first packet (LF, REVOKED_USB) for an old one, and
    would excuse an old packet handed over after the boundary. RA01b is kept as written."""
    return _sweep("dtr", at_boundary=True)


def case_RA01h_revoked_before_hello():
    """HELLO itself revokes, so STATUS after HELLO (RA01d) cannot show a missed boundary. 100 fast reopens with a
    computer preset RUNNING and unread output; STATUS, with a sequence number never used before, is sent BEFORE HELLO:
    arm=0 and eff back to RX00. Then HELLO with a new nonce is echoed in a new session."""
    import re
    r, b = drv(); q = OLD; bad = []; last = 0
    for i in range(100):
        r.send(f"{q} HELLO o{i:06d}", passes=4); r.send(f"{q + 1} ARM n1 60 PMRF", passes=4)
        r.send(f"{q + 2} SET preset RX04", passes=4); v = r.send(f"{q + 3} VALIDATE", passes=4)
        h = Radio.code(v[-1]).rsplit("_", 1)[1]; r.send(f"{q + 4} APPLY {h}", passes=5)
        st = [Radio.code(l) for l in r.send(f"{q + 5} STATUS", passes=4) if Radio.seq(l) == q + 5]
        check(st and "arm=1" in st[-1] and "eff=RX04" in st[-1], "set-up: no computer preset running", i=i, status=st)
        b.read_budget = 0; b.host_write(frame(f"{q + 6} STATUS").encode() + b"\r\n"); r.run(3)
        b.host_in.clear(); b.line_state(False); b.line_state(True); b.read_budget = None; n = len(r.lines)
        # LF first ends whatever text precedes it; r.lines only gets complete lines
        b.host_write(b"\r\n" + frame(f"{q + 7} STATUS").encode() + b"\r\n"); r.run(5)
        st = [Radio.code(l) for l in r.lines[n:] if l.startswith("Z,") and cs_ok(l) and Radio.seq(l) == q + 7]
        if not st or "arm=0" not in st[-1] or "eff=RX00" not in st[-1]: bad.append({"i": i, "status": st[-1:]})
        s = [l for l in r.send(f"{q + 8} HELLO n{i:06d}", passes=5) if Radio.seq(l) == q + 8 and cs_ok(l)]
        if not s or Radio.code(s[-1]) != f"SESSION;hn=n{i:06d}" or int(Radio.field(s[-1], "s")) <= last: bad.append({"i": i, "hello": s[-1:]})
        if s: last = int(Radio.field(s[-1], "s"))
        q += 10
    check(not bad, f"{len(bad)} violations in 100 reopens", first=bad[:3])
    return {"reopens": 100, "last_session": last}


def case_RA01i_host_legacy_conditions():
    """open() without an echo, four conditions: (1) the caller names the old image exactly, the default
    and "any image" fail; (2) whole-identity comparison, and an image that can echo and does not is always refused;
    (3) nonce_verified is in the result and in STATUS; (4) no ARM without a verified nonce unless asked separately."""
    import re
    L = _link_module(os.environ.get("P51CTL_LINK")); strip = lambda d: re.sub(rb";hn=[0-9A-Za-z]+", b"", d); fw3 = FW_ID
    def fake(name):                       # the same module, not echoing and reporting `name`, with valid checksums
        buf = bytearray()
        def ed(d):
            buf.extend(d); out = b""
            while b"\n" in buf:
                l, _, rest = bytes(buf).partition(b"\n"); buf[:] = rest
                if l.startswith(b"Z,") and b"*" in l:
                    t = strip(l.rpartition(b"*")[0]).replace(b"fw=" + fw3.encode(), b"fw=" + name.encode()); x = 0
                    for c in t: x ^= c
                    l = t + b"*%02X" % x
                out += l + b"\n"
            return out
        return ed
    def link(name, **kw):
        r, b = drv(); k = L.Link(EmuTransport(r, b, edit=fake(name) if name else None), **kw); k.timeout = 0.3; return k
    def opens(name, **kw):
        k = link(name, **kw)
        try: return k.open()
        except L.ProtocolError:             # refused although the module did answer: a silent module proves nothing
            return "refused" if any(x.code == "SESSION" for x in k.replies) else "no answer reached the library"
        except Exception as e: return type(e).__name__
    got = {"default_old": opens("p51r2c2"), "any_old": opens("p51r2c4", expect_fw=None),
           "prefix": opens(fw3, expect_fw=None, legacy_fw="p51r2c4"), "r3_no_echo_named": opens(fw3, expect_fw=None, legacy_fw=fw3),
           "other_old": opens("p51r2c3x", expect_fw=None, legacy_fw="p51r2c4")}
    check(all(v == "refused" for v in got.values()), "open() accepted a session without an echo", got=got)
    k = link("p51r2c4", expect_fw="p51r2c4", legacy_fw="p51r2c4"); o = k.open()
    check(o["nonce_verified"] is False and k.status()["nonce_verified"] is False, "unverified session not flagged", o=o)
    conf = {c: True for c in "PMRF"}
    try: k.arm("n1", 30, conf); check(False, "ARM allowed in an unverified session")
    except L.Unsupported: pass
    k = link("p51r2c4", expect_fw="p51r2c4", legacy_fw="p51r2c4", arm_without_nonce=True); k.open()
    check(k.arm("n1", 30, conf).ok, "ARM refused although allowed separately")
    k = link(None, expect_fw=fw3); o = k.open()
    check(o["nonce_verified"] is True and k.arm("n1", 30, conf).ok, "verified session cannot arm", o=o)
    return {"refused": sorted(got), "flag_and_arm": "ok"}


def case_RA01j_nonce_contract_agreement():
    """One contract (§2: 1-8 characters 0-9 A-Z a-z, echoed unchanged) for firmware and host library, on both emulators
    (USB stub, and the compiled driver): every single character, every length, and what open() really sends."""
    import re, string
    L = _link_module(os.environ.get("P51CTL_LINK")); legal = string.digits + string.ascii_letters; bad = []; n = 0
    cases = [c for c in map(chr, range(0x21, 0x7F)) if c != "*"] + ["Z" * k for k in range(1, 12)] + [legal[i:i + 8] for i in range(0, len(legal), 8)]
    for make in (stub, drv):
        r, b = make(); q = 0
        for h in cases if make is stub else cases[::7] + cases[-19:]:
            q += 1; n += 1
            got = [Radio.code(l) for l in r.send(f"{q} HELLO {h}") if Radio.seq(l) == q]
            want = f"SESSION;hn={h}" if re.fullmatch(r"[0-9A-Za-z]{1,8}", h) else "SYNTAX"
            if got != [want]: bad.append((make.__name__, h, got[:2], want))
    sent = set()
    for _ in range(20):
        r, b = drv(); t = EmuTransport(r, b); w = t.write
        t.write = lambda d, w=w: (sent.update(re.findall(rb" HELLO (\S+)\*", bytes(d))), w(d))[1]
        k = L.Link(t, expect_fw=FW_ID); k.open()
        if k.hello_nonce.encode() not in sent or not re.fullmatch(r"[0-9A-Za-z]{1,8}", k.hello_nonce): bad.append(("host", k.hello_nonce))
    check(not bad and len(sent) == 20, "nonce contract disagreement", bad=bad[:5], distinct=len(sent))
    return {"firmware_cases": n, "host_opens": 20}


class EmuTransport:
    """p51ctl_link transport over the emulated module: each read() is one idle pass and returns every byte the host
    received since the previous read. Radio.collect() is switched off here: it takes complete lines out of host_in
    inside pass_(), so the library under test received no reply at all, on any image. `received` counts what it got."""
    def __init__(self, r, b, edit=None):
        self.r, self.b, self.edit = r, b, edit; b.read_budget = None; b.rate = 64
        r.collect = lambda: None; b.host_in.clear(); self.received = 0      # what the previous host had read is not ours
        b.fast(FAST)
    def now(self): return self.r.t / 1000
    def idle(self): pass
    def write(self, data): self.b.host_write(bytes(data))
    def read(self):
        self.r.pass_()
        out = bytes(self.b.host_in); self.b.host_in.clear(); self.received += len(out)
        return self.edit(out) if self.edit else out


def _link_module(path=None):
    import importlib.util
    path = path or str(LAB / "hopdiag-ng/host/p51ctl_link.py")
    spec = importlib.util.spec_from_file_location(f"p51ctl_link_{abs(hash(path))}", path); m = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = m; spec.loader.exec_module(m); return m


def case_RA01f_host_library():
    """Host part of U-2 with hopdiag-ng/host/p51ctl_link.py (or P51CTL_LINK=<file>): in every state and boundary the
    accepted session is the one in force and no old reply or REVOKED notice reaches the caller; an injected old
    SESSION (valid checksum, same seq, other nonce) is rejected; with no nonce echoed, open() fails."""
    L = _link_module(os.environ.get("P51CTL_LINK")); fails = []; n = 0
    fw = FW_ID
    for state in STATES:
        for kind in BOUNDARIES:
            r, b = _old_session(); _pend(r, b, state); b.read_budget = 1; r.run(6); _boundary(r, b, kind)
            k = L.Link(EmuTransport(r, b), expect_fw=fw); n += 1
            try:
                o = k.open(); st = k.status()
                old = [x for x in k.replies + k.revocations if x.seq >= OLD or x.session != o["session"]]
                if st is None or st.get("session") != o["session"] or old or st.get("arm"):
                    fails.append({"state": state, "boundary": kind, "session": o["session"], "status": st and st.get("session"),
                                  "old": [x.code for x in old][:3]})
            except Exception as e:
                fails.append({"state": state, "boundary": kind, "error": repr(e)[:120]})
    # an injected old SESSION, valid checksum, same seq as the new host's HELLO, another nonce, arriving first
    r, b = drv()
    t = EmuTransport(r, b); real = t.write; done = {"x": False}
    def write(data):
        if b"HELLO" in data and not done["x"]:
            done["x"] = True
            seq = int(bytes(data).split(b"HELLO")[0].split()[-1])
            body = f"Z,{seq},OK,SESSION;hn=0badc0de,fw={fw},exp=RX00,cfg=fb75353a,s=9,e=1"
            x = 0
            for c in body.encode(): x ^= c
            b.host_in += f"{body}*{x:02X}\n".encode()
        real(data)
    t.write = write
    k = L.Link(t, expect_fw=fw)
    try:
        o = k.open()
        if o["session"] == 9: fails.append({"injected_old_session": "accepted"})
    except Exception as e: fails.append({"injected_old_session": repr(e)[:120]})
    check(t.received > 0, "the transport delivered nothing to the library (harness)")
    # no nonce echoed: the transport strips ';hn=...' from SESSION replies
    import re
    r, b = drv(); k = L.Link(EmuTransport(r, b, edit=lambda d: re.sub(rb";hn=[0-9A-Fa-f]+", b"", d)), expect_fw=fw); k.timeout = 0.3
    try: k.open(); fails.append({"no_echo": "open() succeeded"})
    except Exception: pass
    check(not fails, f"host library: {len(fails)} failure(s)", first=fails[:4])
    return {"combinations": n}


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


def case_RA02e_continuous():
    """A new line before EVERY service call, the first one already in the ring when APPLY executes (so it is part of
    the snapshot). LF: that line is read in the next call, release, restart at pass 2. CRLF: its final LF is the
    snapshot's last byte and is read one poll later, restart at pass 3. Neither depends on the input after it."""
    got = {}
    for name, end in (("LF", b"\n"), ("CRLF", b"\r\n")):
        r, b = stub(); h = r.handshake(preset="RX04"); r0 = r.restarts
        b.host_write(frame(f"9 APPLY {h}").encode() + end); seq = [100]
        def between(i, b=b, end=end):
            seq[0] += 1; b.host_write(frame(f"{seq[0]} STATUS").encode() + end)
        first = None
        for p_ in range(1, 9):
            r.pass_(between=between)
            if r.restarts > r0 and first is None: first = p_
        got[name] = first
    check(got == {"LF": 2, "CRLF": 3}, "continuous input: restart pass", got=got)
    return got


def case_RA02f_partial_line_inside_snapshot():
    """A partial line that is part of the snapshot: release waits for that line's end (§3.2.2 item 2), then follows."""
    r, b = stub(); h = r.handshake(preset="RX04"); r0 = r.restarts
    b.host_write(frame(f"9 APPLY {h}").encode() + b"\r\n" + b"77 STA"); r.run(5)
    check(r.restarts == r0, "released before the snapshot's last line ended", restarts=r.restarts - r0)
    b.host_write(b"TUS*00\r\n"); r.run(1); a = r.restarts - r0; r.run(1)
    check(r.restarts - r0 == 1 and a <= 1, "no release after the snapshot's last line ended", after_1=a, after_2=r.restarts - r0)
    return {"restarts_after_line_end": r.restarts - r0}


def _outcome(verb, where, end):
    """Control restarts caused by APPLY (preset RX04 over EdgeTX RX00) followed by `verb`:
    in_snapshot: same write as APPLY; split: same write, the verb's line completed in a later write;
    next_call: arrives after the service call that executed APPLY, before the next one of the same idle pass, i.e.
               before the commit point (with CRLF it is read in the same poll as the snapshot's final LF);
    later_poll: arrives after the restart was committed."""
    r, b = stub(); h = r.handshake(preset="RX04"); r0 = r.restarts
    ap = frame(f"9 APPLY {h}").encode() + end; vl = frame(f"10 {verb}").encode() + end
    if where == "in_snapshot": b.host_write(ap + vl); r.run(6)
    elif where == "split": b.host_write(ap + vl[:4]); r.run(2); b.host_write(vl[4:]); r.run(6)
    elif where == "next_call": b.host_write(ap); r.pass_(between=lambda i: b.host_write(vl) if i == 1 else None); r.run(6)
    else: b.host_write(ap); r.run(3); b.host_write(vl); r.run(4)
    return r.restarts - r0


def case_RA02g_line_after_snapshot_outcomes():
    """RA-02: exact restarts for STOP, DISARM, HELLO and an ordinary line (STATUS) in each position, LF and CRLF.
    A revocation read before the commit point cancels with 0 restarts, whatever the line end: in the snapshot, split
    across writes, or in the next service call. With CRLF that call reads it in the same poll as the snapshot's final
    LF, before release (as c4 r2 did); with LF release already happened in APPLY's own call, and the glue withdraws the
    flag it raised (§3.2.2 table). After the commit point: apply + revert, 2. An ordinary line never changes the
    outcome: 1."""
    exp = {}
    for v in ("STOP", "DISARM", "HELLO"):
        for e in ("LF", "CRLF"):
            exp[(v, "in_snapshot", e)] = 0; exp[(v, "split", e)] = 0; exp[(v, "next_call", e)] = 0; exp[(v, "later_poll", e)] = 2
    for w in ("in_snapshot", "split", "next_call", "later_poll"):
        for e in ("LF", "CRLF"): exp[("STATUS", w, e)] = 1
    got = {k: _outcome(k[0], k[1], b"\n" if k[2] == "LF" else b"\r\n") for k in exp}
    diff = {"/".join(k): (got[k], exp[k]) for k in exp if got[k] != exp[k]}
    check(not diff, "restart count differs (got, expected)", diff=diff)
    return {"cases": len(exp)}


CASES = {k: v for k, v in globals().items() if k.startswith("case_")}


def main():
    global ELF, FW_ID
    ap = argparse.ArgumentParser(); ap.add_argument("--fw"); ap.add_argument("--image", default="c4r3")
    ap.add_argument("--cases", nargs="*"); ap.add_argument("--json")
    a = ap.parse_args()
    ELF = a.fw or elf_of(a.image); FW_ID = FW.get(a.image, FW_ID)
    res = {}; bad = 0
    for name, fn in CASES.items():
        cid = name[5:]
        if a.cases and not any(cid.startswith(c) for c in a.cases): continue
        if cid in SUPERSEDED:
            print(f"NOTE  {cid}  {SUPERSEDED[cid]}", flush=True)
            if not a.cases or not any(c.startswith("RA01b") for c in a.cases): continue
        try: d = fn(); v = "PASS"
        except Fail as e: d = str(e); v = "FAIL"
        except Exception: d = traceback.format_exc()[-1200:]; v = "ERROR"
        res[cid] = {"verdict": v, "detail": d, **({"superseded": SUPERSEDED[cid]} if cid in SUPERSEDED else {})}; print(f"{v:5} {cid}  {str(d)[:300]}", flush=True)
        bad += v != "PASS"
    print(f"== {ELF}: {len(res) - bad}/{len(res)} PASS")
    if a.json: Path(a.json).write_text(json.dumps({"elf": ELF, "results": res}, indent=1, default=str) + "\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
