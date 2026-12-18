#!/usr/bin/env python3
"""HOPDIAG-NG profile compiler, validator and disassembler (Phase 1).

  hdprof.py compile PROFILE.json -o OUT.hdp [--c-array NAME]   JSON profile -> binary profile (format 1)
  hdprof.py check PROFILE.json                                 schema + semantic checks, no output
  hdprof.py dis OUT.hdp                                         binary -> readable listing
  hdprof.py hash OUT.hdp                                        CRC-32 and SHA-256 of a binary profile

The binary layout and every limit are the ones the firmware decoder (firmware/hdng.c, hd_profile_decode) enforces;
the firmware re-validates every blob, so this compiler is a convenience, never a safety boundary.
Deterministic: the same JSON always gives the same bytes (no timestamps, sorted nothing implicit).
"""
import argparse, hashlib, json, os, re, struct, sys, zlib

FORMAT = 1
MAGIC = 0x504E4448
NREG, NTAB, TABLEN, NPROG, MAX_PROG, MAX_CODE, NSTATE, MAX_PAYLOAD, MAX_HOPS, PROFILE_MAX = 64, 8, 32, 16, 96, 512, 16, 32, 16, 2560
DELAY_MIN, DELAY_MAX = 20, 30000

OPS = ["END", "LDI", "MOV", "ADD", "ADDI", "AND", "ANDI", "OR", "ORI", "XOR", "XORI", "SHLI", "SHRI", "MODI", "LUT",
       "CH8", "CHPOS", "SWB", "CHGT", "CMOV", "STB", "STBI", "CRC8", "SKIPZ", "SKIPNZ", "CMPEQ", "CMPEQI", "CMPLTI",
       "CMPGEI", "HOPS", "RXB", "DEC", "MULI", "SUB", "RFSETUP", "ADDRTX", "ADDRRX", "RFCH", "MODE", "ISRX", "RXREAD",
       "BINDDONE", "SETBC", "DECBC", "GOTO", "DELAY", "ELAPSED", "CALL", "BINDSTART"]
OPC = {n: i for i, n in enumerate(OPS)}
# operand signatures: R register, I imm8, T table, S state, L forward label, P program, C logical control, X aux switch,
# W imm16 (fills b,c), N small count, G crc config, M radio mode
SIG = {"END": "", "LDI": "RI", "MOV": "RR", "ADD": "RRR", "SUB": "RRR", "AND": "RRR", "OR": "RRR", "XOR": "RRR",
       "CMPEQ": "RRR", "CMOV": "RRR", "ADDI": "RRI", "ANDI": "RRI", "ORI": "RRI", "XORI": "RRI", "SHLI": "RRI",
       "SHRI": "RRI", "MODI": "RRI", "MULI": "RRI", "CMPEQI": "RRI", "CMPLTI": "RRI", "CMPGEI": "RRI", "LUT": "RRT",
       "CH8": "RC", "CHPOS": "RC", "SWB": "RX", "CHGT": "RCI", "STB": "IR", "STBI": "II", "CRC8": "RRNG",
       "SKIPZ": "RL", "SKIPNZ": "RL", "HOPS": "RRT", "RXB": "RI", "DEC": "R", "RFSETUP": "RN", "ADDRTX": "RN",
       "ADDRRX": "RNN", "RFCH": "R", "MODE": "M", "ISRX": "R", "RXREAD": "NN", "BINDDONE": "", "SETBC": "W",
       "DECBC": "R", "GOTO": "S", "DELAY": "W", "ELAPSED": "W", "CALL": "P", "BINDSTART": ""}
SPECIAL = {"hopidx": 48, "binding": 49, "v1": 50, "v2": 51, "tset": 52, "tlost": 53, "rssi": 54, "rxlen": 55,
           "tevent": 56, "tourpos": 57, "zero": 58, "nhops": 59, "rfch": 60, "tclr": 61}
READONLY = {49, 55, 58, 59, 60}
CONTROLS = {"ail": 0, "ele": 1, "thr": 2, "rud": 3, **{"ch%d" % i: i - 1 for i in range(5, 17)}}
AUX = {"ch%d" % i: i - 5 for i in range(5, 13)}
MODES = {"off": 0, "tx": 1, "rx": 2}
KINDS = {"send": 1, "wait_tx": 2, "listen": 3, "resend": 4, "rxwin": 5, "idle": 6}
SFLAGS = {"variant": 0x01, "poll": 0x02, "clamp": 0x04, "abort": 0x08, "maskable": 0x10, "rxon": 0x20}
FAMILIES = {"sim_raw": 0, "xn297": 1, "nrf24": 2, "cc2500": 3, "a7105": 4, "cyrf6936": 5}
CAPS = {"tx": 1, "rx": 2, "tx_complete": 4, "resend": 8, "variant1": 16, "wake": 32, "rssi": 64, "ack_payload": 128}


class ProfileError(Exception):
    pass


def num(tok, what):
    try:
        v = int(tok, 0)
    except ValueError:
        raise ProfileError("%s: not a number: %r" % (what, tok))
    return v


def compile_profile(src, base_dir="."):
    """Returns (blob, listing). Raises ProfileError with a precise location on any error."""
    if src.get("format") != "hdng-profile/1":
        raise ProfileError("format must be 'hdng-profile/1'")
    pid = src["id"]
    if not re.fullmatch(r"[a-z0-9_]{1,15}", pid):
        raise ProfileError("id must be 1..15 of [a-z0-9_]")
    regs = dict(SPECIAL)
    reg_init = [0] * NREG
    for r in src.get("registers", []):
        name, at = r["name"], r["at"]
        n = len(r.get("init", [0])) if r.get("init") else r.get("size", 1)
        if name in regs or name in CONTROLS or name in MODES:
            raise ProfileError("register name clash: %s" % name)
        if not (0 <= at and at + n <= 48):
            raise ProfileError("register %s at r%d size %d outside r0..r47" % (name, at, n))
        regs[name] = at
        for i, v in enumerate(r.get("init", [])):
            if not 0 <= v <= 255:
                raise ProfileError("register %s init value %r" % (name, v))
            reg_init[at + i] = v
    for k, v in src.get("special_init", {}).items():
        if k not in SPECIAL or SPECIAL[k] in READONLY:
            raise ProfileError("special_init: %s is not a writable special register" % k)
        reg_init[SPECIAL[k]] = v
    tables = src.get("tables", {})
    tnames = list(tables)
    if len(tnames) > NTAB:
        raise ProfileError("too many tables")
    for t, vals in tables.items():
        if not 1 <= len(vals) <= TABLEN or any(not 0 <= v <= 255 for v in vals):
            raise ProfileError("table %s: 1..%d bytes 0..255" % (t, TABLEN))
    progs = src["programs"]
    pnames = list(progs)
    states = src["states"]
    snames = [s["name"] for s in states]
    if len(pnames) > NPROG or not 1 <= len(snames) <= NSTATE:
        raise ProfileError("program/state count")
    if len(set(snames)) != len(snames):
        raise ProfileError("duplicate state name")

    def reg(tok, ctx, write=False):
        t = tok.lower()
        m = re.fullmatch(r"r(\d+)", t)
        if m:
            i = int(m.group(1))
        elif "+" in t:
            b, o = t.split("+", 1)
            i = reg(b, ctx) + num(o, ctx)
        elif t in regs:
            i = regs[t]
        else:
            raise ProfileError("%s: unknown register %r" % (ctx, tok))
        if not 0 <= i < NREG:
            raise ProfileError("%s: register %r out of range" % (ctx, tok))
        if write and i in READONLY:
            raise ProfileError("%s: register %r is read-only" % (ctx, tok))
        return i

    code, listing, prog_len = [], [], []
    for pn in pnames:
        lines = [l.split(";")[0].strip() for l in progs[pn]]
        lines = [l for l in lines if l]
        labels, body = {}, []
        for l in lines:
            if l.endswith(":"):
                labels[l[:-1].strip()] = len(body)
            else:
                body.append(l)
        if len(body) > MAX_PROG:
            raise ProfileError("program %s: %d instructions > %d" % (pn, len(body), MAX_PROG))
        for i, l in enumerate(body):
            ctx = "program %s line %d '%s'" % (pn, i, l)
            parts = l.split(None, 1)
            op = parts[0].upper()
            if op not in SIG:
                raise ProfileError("%s: unknown operation" % ctx)
            args = [a.strip() for a in parts[1].split(",")] if len(parts) > 1 else []
            sig = SIG[op]
            if len(args) != len(sig):
                raise ProfileError("%s: expects %d operands (%s)" % (ctx, len(sig), sig))
            f = []
            for j, (kind, a) in enumerate(zip(sig, args)):
                if kind == "R":
                    f.append(reg(a, ctx, write=(j == 0 and op not in ("STB", "SKIPZ", "SKIPNZ", "ADDRTX", "ADDRRX", "RFCH", "HOPS", "RFSETUP"))))
                elif kind in "IN":
                    v = num(a, ctx)
                    if not 0 <= v <= 255:
                        raise ProfileError("%s: immediate out of range" % ctx)
                    f.append(v)
                elif kind == "T":
                    if a not in tnames:
                        raise ProfileError("%s: unknown table %r" % (ctx, a))
                    f.append(tnames.index(a))
                elif kind == "S":
                    if a not in snames:
                        raise ProfileError("%s: unknown state %r" % (ctx, a))
                    f.append(snames.index(a))
                elif kind == "P":
                    if a not in pnames:
                        raise ProfileError("%s: unknown program %r" % (ctx, a))
                    f.append(pnames.index(a))
                elif kind == "L":
                    if a not in labels:
                        raise ProfileError("%s: unknown label %r" % (ctx, a))
                    d = labels[a] - (i + 1)
                    if d <= 0:
                        raise ProfileError("%s: label must be forward (programs never loop)" % ctx)
                    f.append(d)
                elif kind == "C":
                    if a.lower() not in CONTROLS:
                        raise ProfileError("%s: unknown control %r" % (ctx, a))
                    f.append(CONTROLS[a.lower()])
                elif kind == "X":
                    if a.lower() not in AUX:
                        raise ProfileError("%s: unknown switch %r" % (ctx, a))
                    f.append(AUX[a.lower()])
                elif kind == "M":
                    f.append(MODES[a.lower()])
                elif kind == "G":
                    f.append(num(a, ctx))
                elif kind == "W":
                    v = num(a, ctx)
                    if not 0 <= v <= 0xFFFF:
                        raise ProfileError("%s: 16-bit immediate out of range" % ctx)
                    f += [0, v & 0xFF, v >> 8]
            if op == "CRC8":
                f = [f[0], f[1], (f[3] << 4) | f[2]]
            while len(f) < 3:
                f.append(0)
            if op == "HOPS" and f[2] + 1 >= len(tnames):
                raise ProfileError("%s: HOPS needs the permutation table right after the row table" % ctx)
            code.append(bytes([OPC[op]] + f[:3]))
            listing.append("%-10s %3d  %s" % (pn, i, l))
        prog_len.append(len(body))
    if len(code) > MAX_CODE:
        raise ProfileError("profile code %d > %d instructions" % (len(code), MAX_CODE))

    def sidx(n, ctx, allow_none=False):
        if n is None and allow_none:
            return 0xFF
        if n not in snames:
            raise ProfileError("%s: unknown state %r" % (ctx, n))
        return snames.index(n)

    def pidx(n):
        return 0xFF if n is None else pnames.index(n)

    sbytes = b""
    for s in states:
        ctx = "state %s" % s["name"]
        flags = 0
        for fl in s.get("flags", []):
            flags |= SFLAGS[fl]
        for p in ("prog", "prog2"):
            if s.get(p) is not None and s[p] not in pnames:
                raise ProfileError("%s: unknown program %r" % (ctx, s[p]))
        sbytes += struct.pack("<8B4H", KINDS[s["kind"]], flags, pidx(s.get("prog")), pidx(s.get("prog2")),
                              sidx(s["next"], ctx), sidx(s.get("alt"), ctx, True), s.get("len", 0), 0,
                              s["d1"], s.get("d2", 0), s.get("d3", 0), s.get("period", 0))
        sbytes += b"\0\0\0\0"   # reserved, keeps 20-byte records
    motor = 0x04
    for m in src.get("motor_controls", ["thr"]):
        motor |= 1 << CONTROLS[m]
    crcs = src.get("crc", [])
    if len(crcs) > 4:
        raise ProfileError("at most 4 CRC configurations")
    crcb = b"".join(struct.pack("<4B", c["poly"], c.get("init", 0), c.get("xorout", 0), 0) for c in crcs)
    crcb += b"\0" * (16 - len(crcb))
    nhops = src["nhops"]
    if not 1 <= nhops <= MAX_HOPS:
        raise ProfileError("nhops")
    ap = src.get("abort_prog")
    be = src["backend"]
    if be["family"] not in FAMILIES:
        raise ProfileError("unknown backend family %r" % be["family"])
    req = 0
    for cap in be.get("capabilities", []):
        req |= CAPS[cap]
    need = 0
    for s_ in states:
        fl = s_.get("flags", [])
        k = s_["kind"]
        need |= (CAPS["variant1"] if "variant" in fl else 0) | (CAPS["tx"] if k == "send" else 0) | \
            (CAPS["tx_complete"] if k == "wait_tx" else 0) | (CAPS["rx"] if k in ("listen", "rxwin") else 0) | \
            (CAPS["resend"] if k == "resend" else 0)
    if need & ~req:
        missing = [c for c, v in CAPS.items() if v & need & ~req]
        raise ProfileError("states use capabilities not declared in backend.capabilities: %s" % ", ".join(missing))
    body = pid.encode().ljust(16, b"\0")
    body += struct.pack("<10BH", nhops, len(snames), len(pnames), len(tnames), motor & 0xFF, motor >> 8,
                        src.get("safe_value", 0), pnames.index(src["init_prog"]), pidx(ap), 0, src.get("abort_period", 0))
    body += struct.pack("<BI3x", FAMILIES[be["family"]], req)
    body += bytes(reg_init) + crcb
    for t in tnames:
        body += bytes([len(tables[t])]) + bytes(tables[t])
    off = 0
    for n in prog_len:
        body += bytes([n]) + b"".join(code[off:off + n])
        off += n
    body += sbytes
    total = 12 + len(body)
    if total > PROFILE_MAX:
        raise ProfileError("profile %d bytes > %d" % (total, PROFILE_MAX))
    blob = struct.pack("<IBBHI", MAGIC, FORMAT, 0, total, zlib.crc32(body) & 0xFFFFFFFF) + body
    return blob, listing


def disassemble(blob):
    magic, fmt, _, total, crc = struct.unpack_from("<IBBHI", blob, 0)
    out = ["magic %08X format %d length %d crc32 %08X (%s)" % (magic, fmt, total, crc,
           "ok" if zlib.crc32(blob[12:]) & 0xFFFFFFFF == crc else "BAD")]
    pid = blob[12:28].rstrip(b"\0").decode()
    nh, ns, npg, nt, mlo, mhi, safe, ip, ap, _, aper = struct.unpack_from("<10BH", blob, 28)
    out.append("id %s hops %d states %d programs %d tables %d motor mask %04X safe %d init P%d abort %s/%d us" %
               (pid, nh, ns, npg, nt, mlo | mhi << 8, safe, ip, "P%d" % ap if ap != 255 else "-", aper))
    fam, req = struct.unpack_from("<BI", blob, 40)
    out.append("backend family %s, capabilities %s" % ({v: k for k, v in FAMILIES.items()}.get(fam, fam),
               ",".join(c for c, v in CAPS.items() if v & req)))
    regs = blob[48:112]
    out.append("reg init: " + " ".join("r%d=%02X" % (i, v) for i, v in enumerate(regs) if v))
    o = 128
    for t in range(nt):
        n = blob[o]; out.append("T%d [%d] %s" % (t, n, " ".join("%02X" % b for b in blob[o + 1:o + 1 + n]))); o += 1 + n
    rn = {v: k for k, v in SPECIAL.items()}
    for g in range(npg):
        n = blob[o]; o += 1
        out.append("P%d (%d instructions)" % (g, n))
        for i in range(n):
            op, a, b, c = blob[o:o + 4]; o += 4
            out.append("  %3d %-8s %3d %3d %3d %s" % (i, OPS[op] if op < len(OPS) else "?%d" % op, a, b, c,
                       ("; " + rn[a]) if a in rn and SIG.get(OPS[op] if op < len(OPS) else "", "")[:1] == "R" else ""))
    kn = {v: k for k, v in KINDS.items()}
    for s in range(ns):
        k, fl, p1, p2, nx, alt, ln, _, d1, d2, d3, per = struct.unpack_from("<8B4H", blob, o); o += 20
        out.append("S%d %-7s flags %02X prog %s/%s next S%d alt %s len %d d %d/%d/%d period %d" %
                   (s, kn.get(k, "?"), fl, p1 if p1 != 255 else "-", p2 if p2 != 255 else "-", nx,
                    "S%d" % alt if alt != 255 else "-", ln, d1, d2, d3, per))
    return "\n".join(out)


def check_schema(src):
    try:
        import jsonschema
    except ImportError:
        return "jsonschema not installed: schema check skipped"
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "..", "schema", "hdng-profile-1.schema.json")) as f:
        jsonschema.validate(src, json.load(f))
    return "schema ok"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    c = sp.add_parser("compile"); c.add_argument("src"); c.add_argument("-o", required=True); c.add_argument("--c-array")
    k = sp.add_parser("check"); k.add_argument("src")
    d = sp.add_parser("dis"); d.add_argument("bin")
    h = sp.add_parser("hash"); h.add_argument("bin")
    a = ap.parse_args()
    try:
        if a.cmd in ("compile", "check"):
            with open(a.src) as f:
                src = json.load(f)
            print(check_schema(src), file=sys.stderr)
            blob, _ = compile_profile(src)
            if a.cmd == "check":
                print("%s: %d bytes, crc32 %08X" % (src["id"], len(blob), struct.unpack_from("<I", blob, 8)[0]))
                return 0
            with open(a.o, "wb") as f:
                f.write(blob)
            if a.c_array:
                with open(a.o + ".h", "w") as f:
                    f.write("/* generated by hdprof.py from %s, do not edit */\n" % os.path.basename(a.src))
                    f.write("static const uint8_t %s[%d] = {\n" % (a.c_array, len(blob)))
                    for i in range(0, len(blob), 16):
                        f.write("\t" + ",".join("0x%02X" % b for b in blob[i:i + 16]) + ",\n")
                    f.write("};\n")
            print("%s: %d bytes, crc32 %08X, sha256 %s" % (src["id"], len(blob), struct.unpack_from("<I", blob, 8)[0],
                  hashlib.sha256(blob).hexdigest()[:16]))
        elif a.cmd == "dis":
            print(disassemble(open(a.bin, "rb").read()))
        else:
            b = open(a.bin, "rb").read()
            print("crc32 %08X sha256 %s" % (struct.unpack_from("<I", b, 8)[0], hashlib.sha256(b).hexdigest()))
    except ProfileError as e:
        print("profile error: %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
