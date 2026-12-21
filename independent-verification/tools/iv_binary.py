#!/usr/bin/env python3
"""Independent binary verification (different tools from hopdiag-usb-audit: pyelftools + capstone, no objdump/nm
parsing, no reuse of elf_fndiff.py).

  1. ELF <-> image: the ELF's loadable bytes plus the 24-byte MULTI signature must equal the delivered image.
  2. Function comparison against R2 at three strictness levels: exact bytes at the same address; exact bytes at any
     address; equal after relocation normalisation (branch targets and literal-pool words mapped to symbols).
  3. Static call graph (direct BL/B.W/B, and function addresses stored in literal pools as possible indirect targets)
     from every interrupt vector, from SGF22_callback and from loop: which roots reach the control code.

  python3 iv_binary.py --ref r2.elf:r2.bin --test NAME=x.elf:x.bin ... --out result.json"""
import argparse, hashlib, json, lzma, re, struct, tempfile
from pathlib import Path
from elftools.elf.elffile import ELFFile
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from capstone.arm import ARM_OP_IMM, ARM_OP_MEM, ARM_REG_PC

SIG = b"multi-x00001b81-01030477"
CLONE = re.compile(r"\.(constprop|part|isra)\.\d+")


def load(path):
    p = Path(path)
    data = lzma.decompress(p.read_bytes()) if p.suffix == ".xz" else p.read_bytes()
    f = tempfile.NamedTemporaryFile(delete=False, suffix=".elf"); f.write(data); f.close()
    return f.name


class Img:
    def __init__(self, elf, binp):
        self.elf = load(elf); self.bin = Path(binp).read_bytes()
        with open(self.elf, "rb") as f:
            e = ELFFile(f)
            self.segs = [(s["p_paddr"], s.data()) for s in e.iter_segments() if s["p_type"] == "PT_LOAD" and s["p_filesz"]]
            st = e.get_section_by_name(".symtab")
            self.funcs = {}; self.objs = {}; self.exact = {}
            for s in st.iter_symbols():
                t = s["st_info"]["type"]; a = s["st_value"]; n = s.name
                n = CLONE.sub(r".\1.N", n)      # GCC renumbers clones per build; the number carries no meaning
                if n and not n.startswith("$"): self.exact.setdefault(a, n)
                if t == "STT_FUNC" and s["st_size"]: self.funcs[n] = (a & ~1, s["st_size"])
                elif t == "STT_OBJECT" and s["st_size"]: self.objs[n] = (a, s["st_size"])
        lo = min(a for a, _ in self.segs); hi = max(a + len(d) for a, d in self.segs)
        img = bytearray(hi - lo)
        for a, d in self.segs: img[a - lo:a - lo + len(d)] = d
        self.lo, self.flash = lo, bytes(img)
        self.func_starts = {v[0] for v in self.funcs.values()}
        self.addr2name = sorted([(a, sz, n) for n, (a, sz) in {**self.funcs, **self.objs}.items()])
        self.md = Cs(CS_ARCH_ARM, CS_MODE_THUMB); self.md.detail = True

    def raw_matches(self):
        """The image is the linked bytes from the vector table (0x08002000, after the bootloader) plus the signature."""
        return self.flash[0x08002000 - self.lo:] + SIG == self.bin

    def at(self, a, n): return self.flash[a - self.lo:a - self.lo + n]

    def name(self, v):
        import bisect
        if v in self.exact and v not in self.func_starts: return self.exact[v]
        i = bisect.bisect_right([x[0] for x in self.addr2name], v) - 1
        if i >= 0:
            a, sz, n = self.addr2name[i]
            if a <= v < a + sz: return n if v == a else f"{n}+{v - a}"
        return None

    def _lit(self, ins):
        for op in ins.operands:
            if op.type == ARM_OP_MEM and op.mem.base == ARM_REG_PC and ins.mnemonic.startswith("ldr"):
                return ((ins.address + 4) & ~3) + op.mem.disp
        return None

    def norm(self, fn):
        """Instruction stream with literal-pool words skipped and replaced by what they point to."""
        a, sz = self.funcs[fn]; end = a + sz; lits = set(); calls = set()
        # pass 1: literal addresses referenced by pc-relative loads
        pc = a
        while pc < end:
            i = next(self.md.disasm(self.at(pc, min(4, end - pc)), pc, 1), None)
            if i is None: pc += 2; continue
            la = self._lit(i)
            if la is not None and a <= la < end: lits.add(la)
            pc += i.size
        # jump tables after tbb/tbh: data, compared as raw bytes
        tables = {}; pc = a
        while pc < end:
            i = next(self.md.disasm(self.at(pc, min(4, end - pc)), pc, 1), None)
            if i is None: pc += 2; continue
            if i.mnemonic in ("tbb", "tbh"):
                t = i.address + 4; k = 1 if i.mnemonic == "tbb" else 2; n = 0; first = end
                while t + n * k < first and t + n * k < end:
                    e = self.at(t + n * k, k); e = e[0] if k == 1 else struct.unpack("<H", e)[0]
                    first = min(first, t + 2 * e); n += 1
                n = min(n, (first - t) // k)
                if n > 0: tables[t] = (n * k + 1) & ~1; pc = t + tables[t]; continue
                pc += i.size; continue
            pc += i.size
        out = []; pc = a
        while pc < end:
            if pc in lits:
                w = struct.unpack("<I", self.at(pc, 4))[0]
                if (w & 1) and (w & ~1) in self.func_starts: n = self.name(w & ~1); calls.add(n)   # Thumb code pointer
                else: n = self.name(w)
                if not n and self.lo <= w < self.lo + len(self.flash):       # unnamed constant data: compare its content
                    d = self.at(w, 16); n = "rodata:" + d[:d.find(b"\0") + 1 if b"\0" in d else 16].hex()
                out.append(("lit", n if n else (hex(w) if not 0x20000000 <= w < 0x20010000 else "ram?"))); pc += 4; continue
            if pc in tables:
                out.append(("table", self.at(pc, tables[pc]).hex())); pc += tables[pc]; continue
            i = next(self.md.disasm(self.at(pc, min(4, end - pc)), pc, 1), None)
            if i is None: out.append(("?", pc)); pc += 2; continue
            ops = i.op_str
            for op in i.operands:
                if op.type == ARM_OP_IMM and i.mnemonic.startswith(("b", "cb")):
                    n = self.name(op.imm); ops = ops.replace(f"#{op.imm:#x}", f"<{n}>")
                    if i.mnemonic in ("bl", "blx", "b.w", "b") and n and "+" not in n: calls.add(n)
            if self._lit(i) is not None:
                ops = re.sub(r"\[pc, #-?0x[0-9a-f]+\]|\[pc, #-?\d+\]", "[pc,lit]", ops)
            out.append((i.mnemonic, ops)); pc += i.size
        return out, calls

    def vectors(self):
        a, sz = self.objs.get("__stm32_vector_table", (None, 0))
        w = struct.unpack(f"<{sz // 4}I", self.at(a, sz))
        return {self.name(x & ~1) for x in w[1:] if x & 1 and self.name(x & ~1)}


def reach(img, roots):
    graph = {}
    for f in img.funcs:
        try: graph[f] = img.norm(f)[1]
        except Exception: graph[f] = set()
    seen = set(); todo = [r for r in roots if r in graph]
    while todo:
        f = todo.pop()
        if f in seen: continue
        seen.add(f); todo += [c for c in graph.get(f, ()) if c not in seen]
    return seen


def masked(img, a, sz):
    """Fallback for functions with inline data the disassembler cannot separate: raw bytes with BL/B.W immediates
    and every aligned word that points into flash or RAM masked out."""
    b = bytearray(img.at(a, sz)); i = 0
    while i + 4 <= sz:
        h1, h2 = struct.unpack("<HH", bytes(b[i:i + 4]))
        if (h1 & 0xF800) == 0xF000 and (h2 & 0xC000) == 0xC000 or (h2 & 0xD000) == 0x9000 and (h1 & 0xF800) == 0xF000:
            b[i:i + 4] = b"\xff" * 4; i += 4; continue
        i += 2
    for i in range((4 - a % 4) % 4, sz - 3, 4):
        w = struct.unpack("<I", bytes(b[i:i + 4]))[0]
        if 0x08000000 <= w < 0x08080000 or 0x20000000 <= w < 0x20010000: b[i:i + 4] = b"\xee" * 4
    return bytes(b)


def compare(ref, x):
    res = {"exact_same_addr": [], "exact_moved": [], "equal_normalised": [], "equal_masked_raw": [], "different": [], "only_test": [], "only_ref": []}
    for f, (a, sz) in x.funcs.items():
        if f not in ref.funcs: res["only_test"].append(f); continue
        ra, rsz = ref.funcs[f]
        if ra == a and ref.at(ra, rsz) == x.at(a, sz): res["exact_same_addr"].append(f)
        elif ref.at(ra, rsz) == x.at(a, sz): res["exact_moved"].append(f)
        elif ref.norm(f)[0] == x.norm(f)[0]: res["equal_normalised"].append(f)
        elif sz == rsz and masked(ref, ra, rsz) == masked(x, a, sz): res["equal_masked_raw"].append(f)
        else: res["different"].append(f)
    res["only_ref"] = sorted(set(ref.funcs) - set(x.funcs))
    return {k: (sorted(v) if k in ("different", "only_test", "only_ref", "equal_masked_raw") else len(v)) for k, v in res.items()} | \
           {"named": {f: next((k for k, v in res.items() if isinstance(v, list) and f in v), None)
                      for f in ("loop", "_Z14SGF22_callbackv", "_Z10SGF22_initv", "_Z11p51_servicev", "_Z10Update_Allv")}}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--ref", required=True); ap.add_argument("--test", action="append", default=[])
    ap.add_argument("--out", required=True); a = ap.parse_args()
    ref = Img(*a.ref.split(":")); out = {"ref_elf_matches_image": ref.raw_matches(), "ref_sha256": hashlib.sha256(ref.bin).hexdigest()}
    for spec in a.test:
        n, rest = spec.split("=", 1); x = Img(*rest.split(":"))
        ctl = sorted(f for f in x.funcs if "p51ctl" in f or f == "_Z11p51_servicev")
        roots_cb = reach(x, ["_Z14SGF22_callbackv"]); roots_isr = reach(x, sorted(x.vectors())); roots_loop = reach(x, ["loop"])
        out[n] = {"elf_matches_image": x.raw_matches(), "sha256": hashlib.sha256(x.bin).hexdigest(), "bytes": len(x.bin),
                  "compare_to_ref": compare(ref, x), "control_functions": ctl,
                  "control_reachable_from_SGF22_callback": sorted(set(ctl) & roots_cb),
                  "control_reachable_from_interrupt_vectors": sorted(set(ctl) & roots_isr),
                  "control_reachable_from_loop": sorted(set(ctl) & roots_loop),
                  "strings_p51r2c1": SIG and (b"p51r2c1" in x.bin), "strings_SEQ_REUSED": b"SEQ_REUSED" in x.bin}
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n"); print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
