#!/usr/bin/env python3
"""USBCTL3 regression matrix (tests first; operator 14:03, b943927 step 2; reviewer checklist B, C, D, F, G).

Runs every case on every control image, on the COMPILED code (usbctl3_emu.py), and asserts EXACT values written
against the USBCTL3 rule in hopdiag-usb-audit/CONTROL_PROTOCOL.md §3.2 (c4). No tolerance of the "0 or 2" kind.

Rule under test (summary; the contract is authoritative):
  R1 APPLY stages. The stage is released to the radio (restart flag raised) only when every byte that was in the USB
     receive ring when APPLY executed has been consumed and the line containing the last of them has ended.
  R2 The commit point is the Update_All() that consumes the raised restart. Any revocation processed before it costs
     0 restarts; after it, exactly 2 (apply, revert). A radio-originated restart is the radio's and is never withdrawn.
  R3 Input is read and executed while earlier replies are still being sent (multi-reply output queue). A line is read
     only when the queue has room for its reply; a host that stops reading therefore stops further input, which keeps
     the stage unreleased until the link watchdog revokes it.
  R4 Every connection boundary (DTR rise, bus reset, observed absence) revokes, drops queued replies, clears duplicate
     memory and requires HELLO. R5 Autobind models: ARM refused (AUTOBIND); nothing control does stops RF or binds.

    python3 test_usbctl3_matrix.py [--images NAME ...] [--cases PREFIX ...] [--jobs 2] [--json out.json]
Exit status: 0 when every failure is listed in usbctl3_expected_failures.json for that image (historical) and every
case passes on the candidates; 1 otherwise (a new regression or an unexpected change)."""
import argparse, json, lzma, multiprocessing, os, sys, tempfile, traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[1]
sys.path.insert(0, str(HERE))
from usbctl3_emu import Board, Radio, frame, PROTO_BAYANG, F_CHANGE  # noqa: E402

IMG = LAB / "hopdiag-usb-audit/fw/images"
IMAGES = {   # name: (ELF archive, image SHA-256 prefix, role)
    "c1": (IMG / "ctl-on/firmware.elf.xz", "510b8ec1", "historical"),
    "c2": (IMG / "ctl-on-c2/firmware.elf.xz", "5a45c491", "historical"),
    "c3x-r1": (IMG / "experimental/ctl3x/firmware.elf.xz", "27309597", "historical"),
    "c3x-r4": (IMG / "experimental/ctl3x-r4/firmware.elf.xz", "8ee0df35", "historical"),
    "c3x-r5": (IMG / "experimental/ctl3x-r5/firmware.elf.xz", "84c3d567", "historical"),
    "c4-r1": (IMG / "experimental/ctl4-r1/firmware.elf.xz", "23c1b078", "historical"),   # superseded by r2 (bind)
    "c4": (IMG / "ctl-on-c4/firmware.elf.xz", None, "candidate"),
    # Milestone E images (never flashed): every c4 obligation must still hold, so failures count like a candidate's
    "e1": (IMG / "development/e1/firmware.elf.xz", "8b97eecd", "historical"),   # on the rejected c4 r2
    "e2": (IMG / "development/e2/firmware.elf.xz", "206e1528", "development"),
    "e3": (IMG / "milestone-e-e3/firmware.elf.xz", "22e04745", "candidate"),   # Milestone E final build, submitted for review
    "c4r3": (IMG / "ctl-on-c4r3/firmware.elf.xz", "90b2833a", "candidate"),   # corrective revision for RA-01, RA-02
}
NM = os.environ.get("NM") or str(Path(os.environ.get("GCC_BIN", "/home/claude/tc/xpack-arm-none-eabi-gcc-8.3.1-1.4/bin")) / "arm-none-eabi-nm")
FW = {"c4": "p51r2c4", "c4r3": "p51r2c4r3", "e1": "p51r2e1", "e2": "p51r2e2", "e3": "p51r2e3"}   # exact identity; older images: prefix only
RATES = (0, 1, 8, 16, 32, 48, 64)
REVS = {"STOP": "STOPPED", "DISARM": "DISARMED", "HELLO": "SESSION"}


def elf_path(name):
    src = IMAGES[name][0]
    out = Path(tempfile.gettempdir()) / f"usbctl3_{name}.elf"
    if not out.exists() or out.stat().st_mtime < src.stat().st_mtime:
        out.write_bytes(lzma.decompress(src.read_bytes()))
    return str(out)


BOARDS = []   # every Board created by the current case: R-05 cost is the max over all of their service calls


def mk(name, tx_model="cap", rate=64, autobind=False, **kw):
    b = Board(elf_path(name), NM, tx_model=tx_model, rate=64); BOARDS.append(b)
    return Radio(b, autobind=autobind, **kw), rate


class Fail(AssertionError):
    pass


def check(cond, msg, **detail):
    if not cond:
        raise Fail(msg + " " + json.dumps(detail, default=str))


def ctl_restarts(r, r0, q0=0):
    return (r.restarts - r0) - (r.radio_restarts - q0)


def drain(r, passes=40):
    r.b.rate = 64; r.run(passes)


def replies_after(r, n0):
    return [(Radio.seq(l), Radio.code(l)) for l in r.lines[n0:]]


def hello_to(r, s):
    """Advance the session counter to s with HELLOs (s=1 after the first)."""
    cur = 0
    for l in r.lines:
        if Radio.code(l) == "SESSION": cur = int(Radio.field(l, "s"))
    while cur < s:
        k = min(s - cur, 20)
        r.send(*[f"{9000 + i} HELLO" for i in range(k)], passes=k)
        r.run(2)
        cur = int(Radio.field([l for l in r.lines if Radio.code(l) == "SESSION"][-1], "s"))
    check(cur == s, "session not reached", cur=cur, want=s)


# ======================================================================================================================
# B1/B2/B7 (R-01): APPLY + revocation in ONE host write, every host read rate, both TX models, reply lengths around 64
# ======================================================================================================================
def case_r01(name, tx_model, rate, rev, s=1, e=None, autobind=False):
    r, _ = mk(name, tx_model=tx_model)
    if s > 1: hello_to(r, s - 1)
    h = r.handshake(seq0=1)                       # its HELLO makes the session s
    if e is not None: r.b.w16("p51_epoch", e)
    r0, n0 = r.restarts, len(r.lines)
    r.b.rate = rate
    r.b.host_write(frame(f"5 APPLY {h}").encode() + b"\r\n" + frame(f"6 {rev}").encode() + b"\r\n")
    r.run(6)
    in_flight = len(r.b.host_in) + sum(len(l) for l in r.lines[n0:])
    restarts_window = r.restarts - r0
    flag_after = r.change_pending()
    drain(r)
    got = replies_after(r, n0)
    app = [l for l in r.lines[n0:] if Radio.seq(l) == 5]
    check(restarts_window == 0 and r.restarts - r0 == 0, "restarts", window=restarts_window, total=r.restarts - r0)
    check(not flag_after, "restart flag still pending after the window")
    check(got[:2] == [(5, "APPLIED_RX04"), (6, REVS[rev])], "replies/order", got=got[:4])
    # no reply is shortened: the APPLY reply carries the full identity, the session and the epoch it was formatted with
    f = {k: Radio.field(app[0], k) for k in ("fw", "s", "e")}
    check(f["s"] == str(s) and (e is None or f["e"] == str(e)) and f["fw"] and (f["fw"] == FW[name] if name in FW else f["fw"].startswith("p51r2c")),
          "reply fields", fields=f, reply_len=len(app[0]) + 1)
    return {"apply_reply_bytes": len(app[0]) + 1, "fw": f["fw"]}


def case_r01_inflight(name):
    """B7: STOP is processed while the APPLY reply is still being sent (host reads 1 B per call)."""
    r, _ = mk(name); h = r.handshake(); r0, n0 = r.restarts, len(r.lines)
    r.b.rate = 1
    r.b.host_write(frame(f"5 APPLY {h}").encode() + b"\r\n" + frame("6 STOP").encode() + b"\r\n")
    r.run(2)
    sent = len(r.b.host_in)
    check(sent < 60, "APPLY reply already fully sent: not a backpressure test", sent=sent)
    check(r.restarts == r0 and not r.change_pending(), "STOP not processed while the reply was in flight",
          restarts=r.restarts - r0, flag=r.change_pending())
    drain(r, 120)
    check(replies_after(r, n0)[:2] == [(5, "APPLIED_RX04"), (6, "STOPPED")], "order", got=replies_after(r, n0))
    return {"host_bytes_when_checked": sent}


# ======================================================================================================================
# B3/B4: every mechanism before (stage held by an unterminated line in the snapshot) and after the commit point
# ======================================================================================================================
MECH = ("STOP", "DISARM", "HELLO", "option", "lease", "link", "scope", "bind", "usb_loss", "reconnect", "bus_reset",
        "tx_change")
# expected (control restarts, radio restarts) after the mechanism, before / after the commit point
EXPECT_AFTER = {m: (2, 0) for m in MECH}
EXPECT_AFTER.update({"scope": (1, 1), "bind": (1, 1), "tx_change": (1, 1)})
EXPECT_BEFORE = {m: (0, 0) for m in MECH}
EXPECT_BEFORE.update({"scope": (0, 1), "bind": (0, 1), "tx_change": (0, 1)})
NOTE = {"option": "REVOKED_OPTION", "lease": "REVOKED_LEASE", "link": "REVOKED_LINK", "scope": "REVOKED_SCOPE",
        "bind": "REVOKED_BIND", "tx_change": "REVOKED_TX"}


def apply_mech(r, m, seq=30):
    if m in ("STOP", "DISARM", "HELLO"):
        r.b.host_write(frame(f"{seq} {m}").encode() + b"\r\n"); r.run(3)
    elif m == "option":
        r.radio("option", v=0); r.run(3)
    elif m == "lease":
        r.run(1, ms=1200); r.run(2)
    elif m == "link":
        r.run(1, ms=2100); r.run(2)
    elif m == "scope":
        r.radio("model", protocol=PROTO_BAYANG, sub_protocol=0); r.run(3)
    elif m == "bind":
        r.radio("model", bind=True); r.run(2); r.radio("binding", on=False); r.run(2)
    elif m == "tx_change":
        r.radio("model", RX_num=1); r.run(3)
    elif m == "usb_loss":
        r.b.line_state(False); r.run(3); r.b.line_state(True); r.run(2)
    elif m == "reconnect":
        r.b.line_state(False); r.b.line_state(True); r.run(3)
    elif m == "bus_reset":
        r.b.bus_reset(); r.b.enumerate(); r.run(3)


def case_mech(name, m, when, autobind=False):
    r, _ = mk(name)
    h = r.handshake(lease=1 if m == "lease" else 60)
    r0, q0, n0 = r.restarts, r.radio_restarts, len(r.lines)
    if when == "before" and m in REVS:
        # the verb is the last line of the APPLY's input snapshot: processed before the release, so 0 restarts
        r.b.host_write(b"".join(frame(x).encode() + b"\r\n" for x in [f"5 APPLY {h}", "6 PING", f"30 {m}"]))
        r.run(6)
        got = (ctl_restarts(r, r0, q0), r.radio_restarts - q0)
        check(got == EXPECT_BEFORE[m], "restarts (control, radio)", got=got, want=EXPECT_BEFORE[m])
        return {"restarts": got}
    if when == "before":
        # stage held: the snapshot ends inside an unterminated line, so the stage cannot be released (R1)
        r.b.host_write(frame(f"5 APPLY {h}").encode() + b"\r\n" + b"7 PI")
        r.run(3)
        check(ctl_restarts(r, r0, q0) == 0 and not r.change_pending(), "stage released before the snapshot ended",
              restarts=r.restarts - r0)
    else:
        r.send(f"5 APPLY {h}", passes=4)
        check(ctl_restarts(r, r0, q0) == 1, "APPLY did not restart", restarts=r.restarts - r0)
    apply_mech(r, m)
    if when == "before" and m not in ("usb_loss", "reconnect", "bus_reset", "HELLO"):
        r.b.host_write(b"NG*" + b"%02X" % 0 + b"\r\n")      # end the held line (rejected: bad checksum, harmless)
    r.run(4)
    got = (ctl_restarts(r, r0, q0), r.radio_restarts - q0)
    want = (EXPECT_BEFORE if when == "before" else EXPECT_AFTER)[m]
    check(got == want, "restarts (control, radio)", got=got, want=want)
    if m in NOTE and m not in ("tx_change",):
        codes = [Radio.code(l) for l in r.lines[n0:]]
        check(NOTE[m] in codes, "revocation notice", codes=codes)
    return {"restarts": got}


def case_between_calls(name, rev):
    """R2 boundary: released in service call 1; the revocation arrives before call 2 of the SAME pass (before Update_All):
    withdrawn, 0 restarts. Arriving after the Update_All that consumed it: exactly 2."""
    out = {}
    for when, want in (("same_pass", 0), ("next_pass", 2)):
        r, _ = mk(name); h = r.handshake(); r0 = r.restarts
        r.b.host_write(frame(f"5 APPLY {h}").encode() + b"\r\n")
        injected = {"done": False}
        def between(i, when=when):
            if when == "same_pass" and i == 1 and not injected["done"]:
                r.b.ring += frame(f"6 {rev}").encode() + b"\r\n"; injected["done"] = True
        r.pass_(between=between)
        if when == "next_pass":
            r.pass_()
            check(r.restarts - r0 == 1, "not restarted after the commit point", restarts=r.restarts - r0)
            r.b.host_write(frame(f"6 {rev}").encode() + b"\r\n")
        r.run(5)
        out[when] = r.restarts - r0
        check(out[when] == want, f"{when}", got=out[when], want=want)
    return out


# ======================================================================================================================
# B5: fragmented, coalesced, continuous input
# ======================================================================================================================
def case_fragmented_stop(name):
    r, _ = mk(name); h = r.handshake(); r0, n0 = r.restarts, len(r.lines)
    stop = frame("6 STOP").encode() + b"\r\n"
    r.b.host_write(frame(f"5 APPLY {h}").encode() + b"\r\n" + stop[:4]); r.run(2)
    r.b.host_write(stop[4:]); r.run(4)
    check(r.restarts - r0 == 0, "fragmented STOP did not cancel the staged APPLY", restarts=r.restarts - r0)
    check(replies_after(r, n0)[:2] == [(5, "APPLIED_RX04"), (6, "STOPPED")], "order", got=replies_after(r, n0))
    return {}


def case_fragmented_apply(name):
    r, _ = mk(name); h = r.handshake(); r0 = r.restarts
    a = frame(f"5 APPLY {h}").encode() + b"\r\n"
    r.b.host_write(a[:7]); r.run(2)
    check(r.restarts == r0, "a partial APPLY line acted")
    r.b.host_write(a[7:]); r.run(4)
    check(r.restarts - r0 == 1, "complete APPLY not applied exactly once", restarts=r.restarts - r0)
    return {}


def case_coalesced(name):
    r, _ = mk(name); r0, n0 = r.restarts, len(r.lines)
    bodies = ["1 HELLO", "2 ARM n1 60 PMRF", "3 SET preset RX04", "4 VALIDATE"]
    r.send(*bodies, passes=6)
    h = Radio.code(r.lines[-1]).rsplit("_", 1)[1]
    r.b.host_write(b"".join(frame(x).encode() + b"\r\n" for x in [f"5 APPLY {h}", "6 PING", "7 STATUS", "8 STOP"]))
    r.run(10)
    got = replies_after(r, n0)
    check([s for s, _ in got] == [1, 2, 3, 4, 5, 6, 7, 8], "seq order", got=got)
    check(r.restarts - r0 == 0, "coalesced APPLY..STOP restarted", restarts=r.restarts - r0)
    return {}


def case_continuous(name):
    """One write: APPLY + 3 PINGs; a new PING is written before every service call (continuous traffic). The PING written
    before the APPLY's own call is delivered with it, so the snapshot is: the APPLY line's trailing LF, PINGs 6, 7, 8
    and 100. One line per call: pass 0 call 2 = 6; pass 1 = 7, 8; pass 2 call 1 = 100; pass 2 call 2 reads 100's LF
    (snapshot end) and then executes 101, and the stage is released at the end of that call. The restart is in the
    Update_All of pass 3. Later PINGs never postpone it."""
    r, _ = mk(name); h = r.handshake(); r0 = r.restarts; k = [100]
    r.b.host_write(b"".join(frame(x).encode() + b"\r\n" for x in [f"5 APPLY {h}", "6 PING", "7 PING", "8 PING"]))
    def feed(i):
        r.b.host_write(frame(f"{k[0]} PING").encode() + b"\r\n"); k[0] += 1
    restart_pass = None
    for p in range(12):
        r.pass_(between=feed)
        if restart_pass is None and r.restarts > r0: restart_pass = p
    check(restart_pass == 3, "release not at the snapshot bound", restart_pass=restart_pass)
    check(r.restarts - r0 == 1, "restarts", restarts=r.restarts - r0)
    worst = max(r.b.svc_counts)
    return {"restart_pass": restart_pass, "max_instr_per_call": worst}


# ======================================================================================================================
# B6: host stops reading; output queue full
# ======================================================================================================================
def case_host_stops(name, resume):
    r, _ = mk(name); h = r.handshake(); r0, n0 = r.restarts, len(r.lines)
    r.b.rate = 0
    bodies = [f"5 APPLY {h}"] + [f"{i} PING" for i in range(6, 12)] + ["12 STOP"]
    r.b.host_write(b"".join(frame(x).encode() + b"\r\n" for x in bodies))
    r.run(50)
    check(r.restarts - r0 == 0, "restart while the host was not reading", restarts=r.restarts - r0)
    if resume:
        drain(r, 80)
        got = replies_after(r, n0)
        check([s for s, _ in got] == list(range(5, 13)), "every reply exactly once, in order", got=got)
        check(got[-1] == (12, "STOPPED"), "STOP last", got=got)
    else:
        r.run(220)                                         # > LINK_MS without a line read
        drain(r, 120)
        codes = [c for _, c in replies_after(r, n0)]
        check("REVOKED_LINK" in codes, "link watchdog did not revoke", codes=codes)
    check(r.restarts - r0 == 0, "restarts", restarts=r.restarts - r0)
    return {}


# ======================================================================================================================
# B8/D: radio ownership, autobind (R-04)
# ======================================================================================================================
def case_radio_change_staged(name):
    """B8: radio selects another receiver number while a USB APPLY is staged: the radio's restart runs (never withdrawn),
    the USB stage is cancelled (REVOKED_TX), no control restart."""
    r, _ = mk(name); h = r.handshake(); r0, q0, n0 = r.restarts, r.radio_restarts, len(r.lines)
    r.b.host_write(frame(f"5 APPLY {h}").encode() + b"\r\n" + b"7 PI"); r.run(2)
    r.radio("model", RX_num=1); r.run(4)
    got = (ctl_restarts(r, r0, q0), r.radio_restarts - q0)
    check(got == (0, 1), "restarts (control, radio)", got=got)
    check(r.b.r8("RX_num") == 1, "radio configuration lost")
    return {}


def autobind_running(name):
    """An autobind model as Multiprotocol.ino runs it (WAIT_FOR_BIND + ENABLE_BIND_CH compiled in): at selection
    protocol_init() waits (RF stopped, flag set); the pilot raises the bind channel: bind restart, RF on; the channel
    goes down: End_Bind. RF is now running with autobind set and the bind channel low."""
    r, _ = mk(name, autobind=True)
    check(r.wait_bind() and r.change_pending() and not r.rf, "autobind selection did not wait for the bind channel")
    r.radio("bind_ch_up"); r.run(2); r.radio("bind_end"); r.run(2)
    check(r.rf and not r.wait_bind() and not r.change_pending(), "autobind model not running after its bind", rf=r.rf)
    return r


def case_bind_without_restart(name):
    """c4 r2 (found by the IV differential at 7cb16db): with a computer preset running, the radio is binding but its
    restart has not run in this model (the IV harness toggles the bind flag alone). Control is revoked (BIND) and must
    raise NO restart while the bind lasts; the revert to EdgeTX follows when the bind ends: exactly 1 apply + 0 + 1."""
    r, _ = mk(name); h = r.handshake(); r0, q0 = r.restarts, r.radio_restarts
    r.send(f"5 APPLY {h}", passes=4)
    check(ctl_restarts(r, r0, q0) == 1, "APPLY did not restart", restarts=r.restarts - r0)
    r.set_flags(off=0x80)                                     # BIND_IN_PROGRESS, no radio restart
    flags_seen = []
    for _ in range(6):
        r.pass_(); flags_seen.append(r.change_pending())
    check(ctl_restarts(r, r0, q0) == 1 and not any(flags_seen), "control restart raised during a radio bind",
          restarts=r.restarts - r0, flags=flags_seen)
    r.set_flags(on=0x80); r.run(4)                            # bind over
    check(ctl_restarts(r, r0, q0) == 2, "revert after the bind", restarts=r.restarts - r0)
    return {}


def case_autobind_arm(name):
    """D1/D2: autobind model running after its bind, bind channel low: ARM refused (AUTOBIND); SET/VALIDATE/APPLY then
    refused (NOT_ARMED); nothing control does stops RF or starts a bind."""
    r = autobind_running(name); r0, n0 = r.restarts, len(r.lines)
    r.send("1 HELLO"); a = r.send("2 ARM n1 60 PMRF")
    check(a and Radio.code(a[-1]) == "AUTOBIND", "ARM not refused", got=[Radio.code(x) for x in a])
    r.send("3 SET preset RX04"); r.send("4 VALIDATE")
    r.send("5 APPLY 8ac7be0a", passes=6)
    codes = [Radio.code(l) for l in r.lines[n0:]]
    check(codes == ["SESSION", "AUTOBIND", "NOT_ARMED", "NOT_ARMED", "NOT_ARMED"], "replies", codes=codes)
    check(r.rf and not r.wait_bind() and r.restarts == r0, "RF stopped or restarted", rf=r.rf, wait=r.wait_bind(),
          restarts=r.restarts - r0)
    return {}


def case_autobind_turns_on(name):
    """D5: while control is armed with a stage held, the radio selects an autobind model. The radio's restart waits for
    the bind channel (RF stopped, flag set: the radio's own behaviour). Control is revoked and never touches that flag;
    no control restart. When the pilot raises the bind channel the radio's bind restart runs."""
    r, _ = mk(name); h = r.handshake(); r0, q0 = r.restarts, r.radio_restarts
    r.b.host_write(frame(f"5 APPLY {h}").encode() + b"\r\n" + b"7 PI"); r.run(2)
    r.radio("model", autobind=True); r.run(4)
    check(ctl_restarts(r, r0, q0) == 0 and r.wait_bind() and r.change_pending(), "the radio's waiting restart was disturbed",
          restarts=r.restarts - r0, wait=r.wait_bind(), flag=r.change_pending())
    r.b.host_write(b"NG*00\r\n"); r.run(2)                     # end the held line
    st = r.send("8 STATUS")
    check(bool(st) and "arm=0" in Radio.code(st[-1]) and "stg=RX--" in Radio.code(st[-1]), "still armed or staged", st=st)
    r.radio("bind_ch_up"); r.run(3)
    got = (ctl_restarts(r, r0, q0), r.radio_restarts - q0)
    check(got == (0, 1) and r.rf, "restarts (control, radio)", got=got, rf=r.rf)
    return {}


def case_wait_bind_flag_owned(name):
    """D3: the radio is in protocol_init's WAIT_BIND path (flag still set, RF stopped: an autobind model just selected).
    Nothing the control does may clear that flag; the radio's bind then proceeds."""
    r, _ = mk(name, autobind=True)
    check(r.wait_bind() and r.change_pending(), "model setup")
    r.send("1 HELLO"); r.send("2 ARM n1 60 PMRF"); r.send("3 STOP"); r.send("4 DISARM"); r.run(5)
    check(r.change_pending() and r.wait_bind(), "the radio's pending restart was withdrawn")
    r0 = r.restarts
    r.radio("bind_ch_up"); r.run(2)
    check(r.rf and r.restarts - r0 == 1, "radio bind did not proceed", rf=r.rf, restarts=r.restarts - r0)
    return {}


# ======================================================================================================================
# C: reconnect, reset, lifecycle (R-02, R-03)
# ======================================================================================================================
def stale_then(r, k=3):
    for i in range(k): r.b.ring += (frame(f"{40 + i} STATUS") + "\r\n").encode()


def case_c1_reset_after_latch(name):
    """Review A2: stale bytes latched at a DTR rise, then a bus reset before the loop discarded them; the next host's
    HELLO and PING must be served, nothing stale owed."""
    r, _ = mk(name); r.handshake(); n0 = len(r.lines)
    stale_then(r); r.b.line_state(False); r.b.line_state(True)
    r.b.bus_reset(); r.b.enumerate()
    got = r.send("1 HELLO", "2 PING", passes=4)
    check([Radio.code(l) for l in got if Radio.seq(l) in (1, 2)] == ["SESSION", "PING"], "new host not served",
          got=[Radio.code(l) for l in got])
    check(not any(Radio.code(l).startswith("STATUS") for l in r.lines[n0:]), "a stale line executed")
    return {}


def case_c2_reset_variants(name):
    out = {}
    # (a) reset with no prior latch, (b) reset during the stale discard (interrupt at the 2nd byte read), (c) reset with a
    # stage held: never released after the reset
    r, _ = mk(name); r.handshake(); r.b.bus_reset(); r.b.enumerate()
    got = r.send("1 HELLO", "2 PING", passes=4)
    out["a"] = [Radio.code(l) for l in got]
    check(out["a"][-2:] == ["SESSION", "PING"], "no-latch reset", got=out["a"])
    r, _ = mk(name); r.handshake(); stale_then(r, 4); r.b.line_state(False); r.b.line_state(True)
    r.b.inject_bus_reset(2, "reset_in_discard"); r.run(1)
    check("reset_in_discard" in r.b.fired, "injection did not fire", fired=r.b.fired)
    r.b.ring.clear(); r.b.configured = False; r.b.enumerate()     # (no-op where the ISR already emptied the ring)
    got = r.send("1 HELLO", "2 PING", passes=4)
    out["b"] = [Radio.code(l) for l in got]
    check(out["b"][-2:] == ["SESSION", "PING"], "reset inside the discard", got=out["b"])
    r, _ = mk(name); h = r.handshake(); r0 = r.restarts
    r.b.host_write(frame(f"5 APPLY {h}").encode() + b"\r\n" + b"7 PI"); r.run(2)
    r.b.bus_reset(); r.b.enumerate(); r.run(6)
    out["c"] = r.restarts - r0
    check(out["c"] == 0, "stage released after a reset", restarts=out["c"])
    return out


def case_c3_replug(name):
    """Review A3 (realistic form): unplug and replug while the port stays open. A replug is a USB bus reset followed by
    enumeration; the driver may or may not send DTR=0 first. Authorization invalid; HELLO required; duplicate memory
    cleared."""
    out = {}
    for dtr0 in (False, True):
        r, _ = mk(name); r.handshake(); r.send("9 STATUS")
        r.b.connected = False; r.b.bus_reset(); r.b.enumerate(dtr_zero_first=dtr0)
        if dtr0: r.b.line_state(True)
        got = r.send("10 ARM n1 60 PMRF", passes=4)
        codes = [Radio.code(l) for l in got]
        out[f"dtr0={dtr0}"] = codes
        check(codes and codes[-1] == "NEED_HELLO", "ARM accepted without HELLO after a replug", codes=codes)
    return out


def case_c4_lifecycle(name):
    """Every lifecycle change: no reply formatted for the earlier connection reaches the new one; HELLO required."""
    out = {}
    for ev in ("dtr_fall_rise", "usb_absent_observed", "unconfigured", "bus_reset"):
        r, _ = mk(name); r.handshake(); n0 = len(r.lines)
        r.b.rate = 0; r.b.host_write(frame("50 STATUS").encode() + b"\r\n"); r.run(2)
        if ev == "dtr_fall_rise": r.b.line_state(False); r.b.line_state(True)
        elif ev == "usb_absent_observed": r.b.line_state(False); r.run(1); r.b.line_state(True)
        elif ev == "unconfigured": r.b.configured = False; r.run(1); r.b.configured = True
        elif ev == "bus_reset": r.b.bus_reset(); r.b.enumerate()
        r.b.rate = 64; r.b.host_in.clear(); n1 = len(r.lines)
        got = r.send("51 ARM n1 60 PMRF", passes=4)
        old = [l for l in r.lines[n1:] if Radio.seq(l) == 50]
        codes = [Radio.code(l) for l in got]
        out[ev] = codes
        check(not old, "a reply of the earlier connection was delivered", old=old)
        check(codes and codes[-1] == "NEED_HELLO", "handshake not required", codes=codes)
    return out


def case_c6_before_dtr(name):
    """Bytes written while DTR is low are never executed; the connection starts at the DTR rise (HELLO answered)."""
    r, _ = mk(name); r.handshake(); r.b.line_state(False); r.run(2)
    r.b.ring += (frame("60 PING") + "\r\n").encode()
    r.b.line_state(True); got = r.send("61 HELLO", passes=4)
    seqs = [Radio.seq(l) for l in got]
    check(60 not in seqs and 61 in seqs, "pre-DTR bytes", seqs=seqs)
    return {}


def case_c5_irq_dtr_in_read(name):
    """DTR fall delivered as an interrupt inside the read of an APPLY line (located at the usb_cdcacm_rx call, by
    symbol): the APPLY never restarts the radio."""
    out = {}
    for nth in (1, 5, 15):
        r, _ = mk(name); h = r.handshake(); r0 = r.restarts
        r.b.host_write(frame(f"5 APPLY {h}").encode() + b"\r\n"); r.b.deliver()
        r.b.inject_dtr(nth, False, f"fall@{nth}")
        r.run(3); r.b.line_state(True); r.run(3)
        check(f"fall@{nth}" in r.b.fired, "injection did not fire", fired=r.b.fired)
        out[nth] = r.restarts - r0
        check(out[nth] == 0, "APPLY restarted across a DTR fall inside its read", restarts=out[nth])
    return out


# ======================================================================================================================
# F: duplicates, ordering, session isolation, malformed
# ======================================================================================================================
def case_duplicates(name):
    r, _ = mk(name); h = r.handshake(); r0 = r.restarts
    r.send(f"5 APPLY {h}", passes=4)
    rep = r.send(f"5 APPLY {h}")
    reuse = r.send("5 APPLY 00000000")
    st1 = r.send("6 STATUS"); st2 = r.send("6 STATUS")
    check(Radio.code(rep[-1]) == "APPLIED_RX04;rep=1" and Radio.field(rep[-1], "exp") == "RX04", "replay", rep=rep)
    check(Radio.code(reuse[-1]) == "SEQ_REUSED", "seq reuse", got=reuse)
    check(Radio.code(st1[-1]).startswith("STATUS") and Radio.code(st2[-1]).startswith("STATUS"), "STATUS re-executed")
    check(r.restarts - r0 == 1, "duplicate APPLY restarted again", restarts=r.restarts - r0)
    # R-07: an ARM retransmission after another command is executed again: defined answer ALREADY_ARMED
    r.send("7 PING"); a = r.send("2 ARM n1 60 PMRF")
    check(Radio.code(a[-1]) == "ALREADY_ARMED", "ARM retransmission after another command", got=a)
    return {}


def case_duplicate_staged(name):
    """A retransmitted APPLY while staged: replayed (;rep=1), never a second stage or restart."""
    r, _ = mk(name); h = r.handshake(); r0 = r.restarts
    a = frame(f"5 APPLY {h}").encode() + b"\r\n"
    r.b.host_write(a + a + b"7 PI"); r.run(4)
    r.b.host_write(b"NG*00\r\n"); r.run(4)
    codes = [Radio.code(l) for l in r.lines if Radio.seq(l) == 5]
    check(codes[-2:] == ["APPLIED_RX04", "APPLIED_RX04;rep=1"], "replay while staged", codes=codes)
    check(r.restarts - r0 == 1, "restarts", restarts=r.restarts - r0)
    return {}


def case_session_isolation(name):
    """Under backpressure, no reply carries another session's s=; replies stay in order."""
    r, _ = mk(name); r.handshake(); n0 = len(r.lines)
    r.b.rate = 8
    r.b.host_write(b"".join(frame(x).encode() + b"\r\n" for x in ["20 PING", "21 HELLO", "22 PING"]))
    r.run(40); drain(r)
    got = [(Radio.seq(l), Radio.code(l), Radio.field(l, "s")) for l in r.lines[n0:]]
    check(got == [(20, "PING", "1"), (21, "SESSION", "2"), (22, "PING", "2")], "session fields/order", got=got)
    return {}


def case_overlong(name):
    r, _ = mk(name); r.handshake(); n0 = len(r.lines)
    r.b.host_write(b"Z" * 200 + b"\r\n" + frame("30 PING").encode() + b"\r\n"); r.run(8)
    codes = [Radio.code(l) for l in r.lines[n0:]]
    check(codes == ["LINE_TOO_LONG", "PING"], "overlong", codes=codes)
    return {}


# ======================================================================================================================
CASES = {}
for tm in ("cap", "ring"):
    for rate in RATES:
        for rev in REVS:
            CASES[f"B1_r01_{tm}_rate{rate}_{rev}"] = (case_r01, dict(tx_model=tm, rate=rate, rev=rev))
for e in (9, 10, 99, 100):
    for rate in RATES:
        CASES[f"B2_r01_epoch{e}_rate{rate}"] = (case_r01, dict(tx_model="cap", rate=rate, rev="STOP", e=e))
for s in (9, 10):
    for rate in RATES:
        CASES[f"B2_r01_session{s}_rate{rate}"] = (case_r01, dict(tx_model="cap", rate=rate, rev="STOP", s=s))
for s in (99, 100):
    for rate in (0, 8, 64):
        CASES[f"B2_r01_session{s}_rate{rate}"] = (case_r01, dict(tx_model="cap", rate=rate, rev="STOP", s=s))
CASES["B7_inflight_stop"] = (case_r01_inflight, {})
for m in MECH:
    CASES[f"B3_before_{m}"] = (case_mech, dict(m=m, when="before"))
    CASES[f"B4_after_{m}"] = (case_mech, dict(m=m, when="after"))
for rev in REVS:
    CASES[f"B4_between_calls_{rev}"] = (case_between_calls, dict(rev=rev))
CASES.update({
    "B5_fragmented_stop": (case_fragmented_stop, {}), "B5_fragmented_apply": (case_fragmented_apply, {}),
    "B5_coalesced": (case_coalesced, {}), "B5_continuous": (case_continuous, {}),
    "B6_host_stops_resumes": (case_host_stops, dict(resume=True)), "B6_host_stops_link": (case_host_stops, dict(resume=False)),
    "B8_radio_change_staged": (case_radio_change_staged, {}),
    "B8_bind_without_restart": (case_bind_without_restart, {}),
    "D2_autobind_arm": (case_autobind_arm, {}), "D5_autobind_turns_on": (case_autobind_turns_on, {}),
    "D3_wait_bind_flag_owned": (case_wait_bind_flag_owned, {}),
    "C1_reset_after_latch": (case_c1_reset_after_latch, {}), "C2_reset_variants": (case_c2_reset_variants, {}),
    "C3_replug": (case_c3_replug, {}), "C4_lifecycle": (case_c4_lifecycle, {}), "C5_irq_dtr_in_read": (case_c5_irq_dtr_in_read, {}),
    "C6_before_dtr": (case_c6_before_dtr, {}),
    "F1_duplicates": (case_duplicates, {}), "F1_duplicate_staged": (case_duplicate_staged, {}),
    "F3_session_isolation": (case_session_isolation, {}), "F5_overlong": (case_overlong, {}),
})


def run_one(args):
    img, case = args
    fn, kw = CASES[case]
    BOARDS.clear()
    def cost():
        return max((max(b.svc_counts) for b in BOARDS if b.svc_counts), default=0)
    try:
        d = fn(img, **kw); d = dict(d or {}); d["max_instr_per_call"] = cost(); return img, case, "PASS", d
    except Fail as e:
        return img, case, "FAIL", str(e)
    except Exception:
        return img, case, "ERROR", traceback.format_exc()[-1500:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", nargs="*", default=[n for n in IMAGES if IMAGES[n][0].exists()])
    ap.add_argument("--cases", nargs="*"); ap.add_argument("--jobs", type=int, default=2); ap.add_argument("--json")
    ap.add_argument("--expected", default=str(HERE / "usbctl3_expected_failures.json"))
    ap.add_argument("--from-json", help="classify a stored run (as written by --json) instead of executing the cases")
    a = ap.parse_args()
    cases = [c for c in CASES if not a.cases or any(c.startswith(p) for p in a.cases)]
    if a.from_json:
        stored = json.loads(Path(a.from_json).read_text())
        res = [(i, c, stored[i][c]["verdict"], stored[i][c]["detail"]) for i in a.images if i in stored for c in cases if c in stored[i]]
    else:
        for img in a.images: elf_path(img)
        work = [(i, c) for i in a.images for c in cases]
        with multiprocessing.Pool(a.jobs) as p:
            res = list(p.imap(run_one, work, chunksize=1))
    exp = json.loads(Path(a.expected).read_text()) if Path(a.expected).exists() else {}
    bad = 0; table = {}
    for img, case, verdict, d in res:
        table.setdefault(img, {})[case] = {"verdict": verdict, "detail": d}
        historical = case in exp.get(img, {}).get("fail", [])
        role = IMAGES[img][2]
        if verdict != "PASS" and not historical:
            tag = "NEW-REGRESSION" if role == "historical" else "CANDIDATE-FAIL"; bad += 1
        elif verdict == "PASS" and historical:
            tag = "UNEXPECTED-PASS"; bad += 1
        else:
            tag = "expected-historical" if historical else "ok"
        if verdict != "PASS" or tag != "ok":
            print(f"{verdict:5} {tag:20} {img:7} {case}  {str(d)[:220]}")
    for img in a.images:
        t = table.get(img, {}); n = len(t); f = sum(v["verdict"] != "PASS" for v in t.values())
        costs = [(v["detail"]["max_instr_per_call"], c) for c, v in t.items() if isinstance(v["detail"], dict)]
        worst = max(costs) if costs else (0, "-")
        print(f"== {img}: {n - f}/{n} PASS, {f} FAIL; max instructions per service call over passing cases: {worst[0]} ({worst[1]})")
    if a.json: Path(a.json).write_text(json.dumps(table, indent=1, default=str) + "\n")
    print("RESULT:", "OK" if not bad else f"{bad} unexpected outcome(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
