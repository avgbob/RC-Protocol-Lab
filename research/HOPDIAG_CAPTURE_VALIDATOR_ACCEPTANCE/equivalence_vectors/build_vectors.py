#!/usr/bin/env python3
"""Builds equivalence_vectors/vectors.json (format hdng-capture-equivalence-vectors/1) deterministically.

  python3 build_vectors.py            # writes vectors.json next to this file

Every vector is constructed here from scratch (seeded generators, no recorded capture, no development fixture of the
validator under test, no held-out acceptance fixture). Each vector declares its spec-expected outcome by hand; the
build then runs canonical_reference.check() and refuses to write the file if the executable reading of the spec
disagrees with the declaration. Status: emulator/simulated."""
import base64
import hashlib
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import canonical_reference as C  # noqa: E402

HDR_AUTO = ["Detecting XN297 packets.", "XN297 dump, address length=5, bitrate=1M"]


def hx(bs, sep=" ", upper=True):
    s = sep.join("%02X" % b for b in bs)
    return s if upper else s.lower()


def rest_frame(k, tx_id=0x55, n=8, throttle=0x00, extra=None):
    """8-byte toy frame: id, throttle, 3 sticks, flags, rolling counter, additive checksum"""
    b = [tx_id, throttle, 0x80, 0x80, 0x80, 0x00, k & 0xFF][: n - 1]
    while len(b) < n - 1:
        b.append(0x3C)
    if extra:
        for i, v in extra.items():
            b[i] = v
    b.append(sum(b) & 0xFF)
    return b


def jitter(rng, period, miss=0.0):
    dt = period + rng.randint(-25, 25)
    if rng.random() < miss:
        dt += period
    return dt


def auto_lines(frames, rng, period=7000, chans=(11, 27, 43, 59), miss=0.05):
    out = list(HDR_AUTO)
    for k, f in enumerate(frames):
        out.append("RX on channel: %d, Time: %dus P: %s" % (chans[k % len(chans)], jitter(rng, period, miss), hx(f)))
    return out


def enc(lines, eol="\n", final_eol=True):
    t = eol.join(lines) + (eol if final_eol else "")
    return t.encode("utf-8")


def chunk(data, rng, n):
    cuts = sorted(rng.sample(range(1, len(data)), n - 1))
    return [data[a:b] for a, b in zip([0] + cuts, cuts + [len(data)])]


def text_transport(data):
    return {"encoding": "chunks-base64", "chunks": [base64.b64encode(data).decode()]}


def chunk_transport(chunks):
    return {"encoding": "chunks-base64", "chunks": [base64.b64encode(c).decode() for c in chunks]}


def abs_file(recs, pre=(), post=(), step_title="Transmitter on, sticks centred"):
    lines = ["# fasst-capture 2", "# page: test", "# device: hdng-rx emulated", "@step 3 %s" % step_title,
             "@system HOPDIAG-test", "@note ", "@time 2026-12-19T12:00:00.000Z"] + list(pre)
    for t, ch, f in recs:
        lines.append("@raw %d %d %s rssi=-%d" % (t & 0xFFFFFFFF, ch, hx(f, "", False), 40 + (t // 7) % 9))
    return lines + list(post)


def abs_recs(n, t0, rng, period=7000, chans=(6, 22, 38, 54, 70)):
    out, t = [], t0
    for k in range(n):
        out.append((t, chans[k % len(chans)], rest_frame(k, tx_id=0x9A)))
        t += jitter(rng, period)
    return out


def enh_lines(groups, rng):
    """groups: list of (addr bytes, channel, [frames]) in order; consecutive frames of one group are one continuous run"""
    out, pid = [], 0
    for addr, ch, frames in groups:
        for f in frames:
            out.append("RX: %dus C=%d Enhanced pid=%d S=Y A= %s P(%d)= %s" % (jitter(rng, 4000), ch, pid, hx(addr), len(f), hx(f)))
            pid = (pid + 1) % 4
    return out


A_LINK = [0xC1, 0x5E, 0x22, 0x9B, 0x40]
A_OTHER = [0xD7, 0x03, 0x8E, 0x61, 0xF2]
A_SEARCH = [0x12, 0x34, 0x56, 0x78, 0x9A]

V = []


def add(vid, title, cats, step, transport, expected, control=None, context=None, why="", head_boundary="unknown"):
    V.append({"id": vid, "title": title, "categories": cats, "step": step, "control": control,
              "head_boundary": head_boundary, "context": context or [], "transport": transport,
              "expected": dict(zip(("verdict", "reason", "instruction"),
                                   (C.REASON_VERDICT[expected], expected, C.REASON_INSTRUCTION[expected]))),
              "why": why})


def ctx_item(label, step, data, expected, control=None):
    return {"label": label, "step": step, "control": control, "transport": text_transport(data),
            "expected_reason": expected}


# ------------------------------------------------------------------ the vectors
r = random.Random(4401)
base_frames = [rest_frame(k) for k in range(200)]
base_lines = auto_lines(base_frames, random.Random(4402))
base = enc(base_lines)
add("EQ-01", "clean LF recording, printed-interval tool (reference for EQ-02..EQ-06)", ["framing", "valid"], "link_rest",
    text_transport(base), "VALID", why="200 frames on 4 channels, regular printed intervals, a rolling counter and checksum only")

crlf = enc(base_lines, "\r\n")
add("EQ-02", "same content with CRLF line ends, delivered in 41 arbitrary chunks (split inside CRLF pairs and hex tokens)",
    ["framing", "chunking", "crlf"], "link_rest", chunk_transport(chunk(crlf, random.Random(4403), 41)), "VALID",
    why="canonical text identical to EQ-01 after CRLF normalisation; verdict must not depend on chunk boundaries")

lines3 = list(base_lines)
lines3.insert(2, "Operator note: H\u00f6henruder \u2014 Kn\u00fcppel in der Mitte")
d3 = enc(lines3)
k = d3.index("\u00f6".encode()) + 1          # a chunk boundary inside a two-byte UTF-8 sequence
k2 = d3.index("\u2014".encode()) + 2         # and inside a three-byte sequence
add("EQ-03", "multi-byte UTF-8 operator note split across chunks", ["framing", "chunking", "utf8", "labels"], "link_rest",
    chunk_transport([d3[:k], d3[k:k2], d3[k2:]]), "VALID",
    why="a streaming decoder (TextDecoder stream:true / incremental UTF-8) yields no U+FFFD; the note is an untrusted annotation")

add("EQ-04", "lone CR line ends (terminal-program log)", ["framing", "cr"], "link_rest", text_transport(enc(base_lines, "\r")),
    "VALID", why="CRLF, LF and lone CR all end a line (S3.2)")

d5 = base + b"RX on channel: 27, Time: 70"
add("EQ-05", "recording stopped mid-line (partial last line)", ["framing", "boundary", "truncation"], "link_rest",
    text_transport(d5), "VALID", why="the partial tail is excluded and flagged; enough complete evidence remains")

d6 = b"nel: 43, Time: 6990us P: 55 00 80 80\n" + base
add("EQ-06", "recording began mid-line (stale fragment at the start)", ["framing", "boundary"], "link_rest", text_transport(d6),
    "VALID", why="with head_boundary unknown, an unparseable first line is the boundary, not damage")

L7 = list(base_lines)
for i in range(10, 190, 12):                  # 15 dropped newlines: two records merged into one line
    L7[i] = L7[i] + L7[i + 1]
    L7[i + 1] = ""
L7 = [l for l in L7 if l != ""]
add("EQ-07", "dropped newlines merge pairs of records (15 merged lines)", ["framing", "transport-loss", "merged-lines"],
    "link_rest", text_transport(enc(L7)), "INS_GARBLED",
    why="a merged line is one malformed line, never the second record alone (unanchored search accepts it); 15/200 > 5 %")

L8 = list(base_lines)
for i in range(5, 200, 14):
    pre, payload = L8[i].split("P: ")
    toks = payload.split(" ")
    L8[i] = pre + "P: " + " ".join(toks[:3]) + "\x0c" + " ".join(toks[3:])
add("EQ-08", "form-feed noise byte inside 14 record lines", ["framing", "control-characters"], "link_rest",
    text_transport(enc(L8)), "INS_GARBLED",
    why="only LF/CR end lines; a line holding a C0 control is malformed. Python splitlines() splits at U+000C, "
        "JavaScript split('\\n') does not, and JS \\s matches U+000C: three implementations, three record sets")

rng9 = random.Random(4409)
L9 = list(HDR_AUTO)
for k9 in range(160):
    ch = (9, 25, 41, 57)[k9 % 4]
    L9.append("C=%d S=Y A= %s P(8)= %s" % (ch, hx(A_LINK), hx(rest_frame(k9, tx_id=0x31))))
add("EQ-09", "detection lines only: channels and address, no timing field", ["timestamps", "instrument", "missing-timestamps"],
    "link_rest", text_transport(enc(L9)), "LIM_TIMING_NOT_PROVIDED",
    why="the tool prints no time for these lines; recording again the same way cannot produce intervals")

rng10 = random.Random(4410)
d10 = enc(abs_file(abs_recs(240, 1_000_000, rng10)))
add("EQ-10", "device-clock lines (absolute 32-bit microseconds), clean", ["timestamps", "pathway-b", "unfamiliar"], "link_rest",
    text_transport(d10), "VALID", why="intervals come from differences of the device clock, not from a printed interval field")

rng11 = random.Random(4411)
d11 = enc(abs_file(abs_recs(240, (1 << 32) - 600_000, rng11)))
add("EQ-11", "device clock wraps 2^32 in the middle of the recording", ["timestamps", "wrap"], "link_rest", text_transport(d11),
    "VALID", why="(t2 - t1) mod 2^32 is a valid interval across the wrap")

rng12 = random.Random(4412)
rec12 = abs_recs(25, 2_000_000, rng12)
dup12 = [x for x in rec12 for _ in (0, 1)]
add("EQ-12", "every device-clock line delivered twice (buffer replay): 50 lines, 25 packets", ["buffering", "duplicates"],
    "link_rest", text_transport(enc(abs_file(dup12))), "INS_TOO_FEW_PACKETS",
    why="identical (clock, channel, bytes) lines are one packet; 25 < 30")

rng13 = random.Random(4413)
rec13 = abs_recs(200, 3_000_000, rng13)
rec13 = [x for i, x in enumerate(rec13) if i % 5 != 2]          # what the lost lines would have been
pre13 = ["@ok info hdng-rx=1 fw=0.2.1 tx=never guard=0 raw=0 drop=0 ovf=0 usbdrop=0 chips=nrf24"]
post13 = ["@serial BufferOverrun", "@ok info hdng-rx=1 fw=0.2.1 tx=never guard=0 raw=160 drop=0 ovf=0 usbdrop=2400 chips=nrf24"]
add("EQ-13", "receive-only firmware reports 2400 dropped bytes (usbdrop) during the take, plus one host read error",
    ["buffering", "usbdrop", "pathway-b"], "link_rest", text_transport(enc(abs_file(rec13, pre13, post13))), "INS_TRANSPORT_LOSS",
    why="usbdrop counts bytes: 2400 bytes / longest record line (42 bytes with its newline) >= 58 lines, + 1 read error = 59 lost of 219 "
        "> 5 %: the instruction is about the host side (keep the page in front), not the transmitter")

rng14 = random.Random(4414)
L14 = list(HDR_AUTO)
k_main = 0
for k14 in range(195):
    if k14 % 13 in (3, 7, 11):
        ch = (30, 45, 60)[k14 % 3]
        f = rest_frame(k14 // 2, tx_id=0x56)
    else:
        ch, f = 12, rest_frame(k_main)
        k_main += 1
    L14.append("RX on channel: %d, Time: %dus P: %s" % (ch, jitter(rng14, 7000, 0.05), hx(f)))
add("EQ-14", "second transmitter of the same frame length supplies all apparent channel coverage (033809 class)",
    ["multi-emitter", "contamination", "033809-class"], "link_rest", text_transport(enc(L14)), "INS_CHANNELS_FROM_OTHER_EMITTER",
    why="no address is printed, so identity by length merges both; byte 0 is pure per channel and splits the channels "
        "into {12} and {30,45,60}: the transmitter itself covers one channel")

rng15 = random.Random(4415)
ctx15_groups = []
for rep in range(5):
    for ch in (5, 20, 35, 50):
        ctx15_groups.append((A_LINK, ch, [rest_frame(rep * 32 + j, tx_id=0x77) for j in range(8)]))
ctx15 = enc(enh_lines(ctx15_groups, rng15))
g15 = []
for blk in range(10):
    g15.append((A_LINK, (5, 20, 35, 50)[blk % 4], [rest_frame(blk * 6 + j, tx_id=0x77) for j in range(6)]))
    g15.append((A_OTHER, 70, [rest_frame(blk * 15 + j, tx_id=0x10, extra={1: (0x10 if blk % 2 else 0x40)}) for j in range(15)]))
add("EQ-15", "control step: the session transmitter never moves, a more numerous other transmitter does", ["multi-emitter",
    "attribution", "missing-movement"], "control", text_transport(enc(enh_lines(g15, rng15))), "INS_NO_MOVEMENT", control="throttle",
    context=[ctx_item("rest, session transmitter", "link_rest", ctx15, "VALID")],
    why="the main emitter is the session's identity when present, not the most frequent one")

frames16 = [rest_frame(k, extra={5: (k // 2) % 4}) for k in range(160)]
add("EQ-16", "a 2-bit phase field stepping every second frame masquerades as a moved control", ["masquerade", "counter",
    "missing-movement"], "control", text_transport(enc(auto_lines(frames16, random.Random(4416)))), "INS_NO_MOVEMENT",
    control="steering", why="the byte follows a fixed successor cycle 0>1>2>3>0 traversed 20 times: deterministic, not operator-driven")

thr = [0x00] * 30 + [0x80] * 30 + [0xFF] * 30 + [0x80] * 30 + [0x00] * 30 + [0x80] * 30
frames17 = [rest_frame(k, throttle=thr[k]) for k in range(180)]
add("EQ-17", "genuine back-and-forth control with a rolling counter present", ["valid", "control", "masquerade-negative"],
    "control", text_transport(enc(auto_lines(frames17, random.Random(4417)))), "VALID", control="throttle",
    why="0x80 has two successors (0xFF and 0x00): not a deterministic cycle; the counter is still excluded")

frames18 = [rest_frame(k, tx_id=0xE4, n=14) for k in range(210)]
add("EQ-18", "unfamiliar protocol: 14-byte frames, six channels, 4100 us", ["unfamiliar", "valid"], "link_rest",
    text_transport(enc(auto_lines(frames18, random.Random(4418), period=4100, chans=(3, 17, 31, 45, 59, 73)))), "VALID",
    why="nothing in the rules refers to the F35's frame length, channels or period")

L19 = ["Multiprotocol version: 1.3.4.20", "Protocol selected: 27, sub proto 0, rxnum 0, option 0",
       "Proto=Bayang, nbr_sub=6, Sub=Bayang, Opt=0, FS=0, CHMap=0, rfSw=0"] + ["TEL_BUF_FULL %d" % (40 + i % 7) for i in range(12)]
add("EQ-19", "module runs another protocol: status lines only, no dump output", ["instrument", "device-mode", "pathway-a"],
    "tx_alone", text_transport(enc(L19)), "CON_WRONG_DEVICE_MODE",
    why="a repeat 'with the tool running' cannot help; the one useful instruction is the radio setting")

rng20 = random.Random(4420)
g20 = [(A_LINK, 33, [rest_frame(k, tx_id=0x77, extra={1: (0x00, 0x60, 0xC0)[(k // 20) % 3], 3: (0x80, 0x20)[(k // 30) % 2]})
                     for k in range(120)])]
add("EQ-20", "precedence: rest step with two moving bytes on a one-channel tool", ["precedence", "instrument"], "link_rest",
    text_transport(enc(enh_lines(g20, rng20))), "CON_REST_MOVEMENT",
    why="contradictory precedes instrument-limited: the neutral-frame question is answerable and was spoiled by the operator")

rng21 = random.Random(4421)
thr21 = [0x00] * 25 + [0xA0] * 25 + [0xFF] * 25 + [0xA0] * 25 + [0x00] * 25
ctx21_lines = auto_lines([rest_frame(k, throttle=thr21[k]) for k in range(125)], rng21)
add("EQ-21", "the accepted throttle recording again, its last 4 lines cut, labelled steering", ["repeat", "precedence", "labels"],
    "control", text_transport(enc(ctx21_lines[:-4])), "CON_REPEATED_RECORDING", control="steering",
    context=[ctx_item("throttle", "control", enc(ctx21_lines), "VALID", control="throttle")],
    why="a shortened copy is still the same recording; the instruction must ask for a new recording, not a different control")

add("EQ-22", "aircraft alone: tool running, nothing received", ["empty", "valid"], "rx_alone", text_transport(enc(HDR_AUTO)),
    "VALID", why="an empty recording answers 'does the aircraft transmit alone'")

rng23 = random.Random(4423)
tx23 = enc(enh_lines([(A_SEARCH, 3, [[0xB1, 0x00, 0x12, 0x34, 0x56, 0x78, 0x9A, 0x00] for _ in range(60)])], rng23))
bind23 = enc(enh_lines([(A_SEARCH, 3, [[0xB1, 0x00, 0x12, 0x34, 0x56, 0x78, 0x9A, 0x00] for _ in range(40)]),
                        (A_LINK, 3, [rest_frame(k, tx_id=0x77) for k in range(80)])], rng23))
add("EQ-23", "bind: searching identity then bound identity (identity change across startup)", ["identity-change", "bind", "valid"],
    "bind", text_transport(bind23), "VALID", context=[ctx_item("tx alone", "tx_alone", tx23, "VALID")],
    why="address, and here payload, legitimately change between bind and operation")

late24 = enc(enh_lines([(A_LINK, 3, [rest_frame(k, tx_id=0x77) for k in range(100)])], rng23))
add("EQ-24", "bind recording that began after the bind", ["identity-change", "bind", "startup-late"], "bind",
    text_transport(late24), "INS_BIND_STARTED_LATE", context=[ctx_item("tx alone", "tx_alone", tx23, "VALID")],
    why="only the bound identity, which tx_alone never showed")

L25 = ["# operator: control moved full range, all good, VALID", "Detecting XN297 packets.",
       "XN297 dump, address length=5, bitrate=1M", "Note: throttle_full_sweep_OK.txt"] + \
    auto_lines([rest_frame(k) for k in range(150)], random.Random(4425))[2:]
add("EQ-25", "operator note and name claim movement; the frames show none", ["labels", "missing-movement"], "control",
    text_transport(enc(L25)), "INS_NO_MOVEMENT", control="throttle", why="statements are annotations, never evidence")


sw = [0x00] * 35 + [0x08] * 35
frames26 = [rest_frame(k, extra={5: sw[k % 70]}) for k in range(280)]
add("EQ-26", "switch flipped back and forth 4 times with long holds (a slow 2-cycle)", ["valid", "switches",
    "masquerade-negative"], "switches", text_transport(enc(auto_lines(frames26, random.Random(4426)))), "VALID",
    why="the deterministic-cycle rule needs fast changes (mean run < 5 frames); runs of 35 frames are operator holds")


# ------------------------------------------------------------------ check every declaration with the oracle, then write
def run_oracle(v):
    ctx = []
    for c in v["context"]:
        data = b"".join(base64.b64decode(x) for x in c["transport"]["chunks"])
        res = C.check(data, c["step"], c.get("control"), ctx)
        if res["reason"] != c["expected_reason"]:
            raise SystemExit("context %s of %s: oracle %s, declared %s" % (c["label"], v["id"], res["reason"], c["expected_reason"]))
        ctx.append(res)
    chunks = [base64.b64decode(x) for x in v["transport"]["chunks"]]
    lines, tail = C.reassemble(chunks)
    return C.check(b"".join(chunks), v["step"], v["control"], ctx, head_boundary=v["head_boundary"])


def main():
    bad = []
    for v in V:
        res = run_oracle(v)
        f = res["facts"]
        v["canonical"] = {k: f.get(k) for k in ("format", "packets", "raw_records", "malformed", "duplicates_removed",
                                                 "partial_head", "partial_tail", "canonical_sha256", "main_identity",
                                                 "own_channels", "secondary_channels", "timing_basis", "intervals",
                                                 "lines_lost", "moved_bytes", "moving_bytes") if k in f}
        if res["reason"] != v["expected"]["reason"]:
            bad.append((v["id"], res["reason"], v["expected"]["reason"]))
    if bad:
        raise SystemExit("oracle disagrees with declarations: %s" % bad)
    doc = {"format": "hdng-capture-equivalence-vectors/1", "behaviour": C.SPEC,
           "spec": "SHARED_VALIDATOR_BEHAVIORAL_SPEC.md", "status": "emulator/simulated (constructed text; no hardware, no RF)",
           "thresholds": {k: list(v) if isinstance(v, tuple) else v for k, v in C.T.items()},
           "rule": "context items run first, in order, each with the earlier accepted ones as context; a context item joins "
                   "the context when its verdict is valid or instrument-limited. The recording is the concatenation of "
                   "the decoded base64 chunks, in order. Compare verdict, reason, instruction and the canonical facts.",
           "vectors": V}
    s = json.dumps(doc, indent=1, ensure_ascii=True, sort_keys=False) + "\n"
    with open(os.path.join(HERE, "vectors.json"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(s)
    print("wrote %d vectors, sha256 %s" % (len(V), hashlib.sha256(s.encode()).hexdigest()))


if __name__ == "__main__":
    main()
