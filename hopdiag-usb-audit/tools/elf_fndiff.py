#!/usr/bin/env python3
"""Function-by-function comparison of two linked images, independent of layout.

Each function's disassembly is normalised: every address (branch target, literal-pool word, PC-relative load) is
replaced by symbol+offset using the image's own symbol table, so a function compares equal when it executes the
same instructions on the same objects, even if those objects moved.

    python3 elf_fndiff.py --a r2.elf --b ctl.elf --gcc <xpack bin> [--out diff.json]
Prints functions only in A, only in B, and changed. Used for Phase I case C (control compiled in)."""
import argparse, bisect, json, re, subprocess
from pathlib import Path


CLONE = re.compile(r"\.(constprop|part|isra)\.\d+")


def norm(n):
    """GCC numbers its clones per translation unit (.constprop.24 vs .constprop.26): the number is not semantic."""
    return CLONE.sub(r".\1.N", n)


def symbols(nm, elf):
    s = []
    for l in subprocess.run([nm, "-C", "-S", elf], capture_output=True, text=True).stdout.splitlines():
        m = re.match(r"([0-9a-f]{8}) ([0-9a-f]{8}) (\w) (.*)$", l)
        if m: s.append((int(m.group(1), 16), int(m.group(2), 16), m.group(3), norm(m.group(4))))
    return sorted(s)


def functions(gcc, elf):
    nm = str(Path(gcc) / "arm-none-eabi-nm"); od = str(Path(gcc) / "arm-none-eabi-objdump")
    syms = symbols(nm, elf)
    starts = [a for a, *_ in syms]

    def name(addr):
        i = bisect.bisect_right(starts, addr) - 1
        while i >= 0:
            a, sz, t, n = syms[i]
            if a <= addr < a + max(sz, 1): return f"{n}+{addr - a:#x}" if addr != a else n
            if a < addr - 0x10000: break
            i -= 1
        return None

    fn = {}
    dis = subprocess.run([od, "-d", "-C", "--no-show-raw-insn", elf], capture_output=True, text=True).stdout
    cur = None; body = []
    for l in dis.splitlines():
        m = re.match(r"^([0-9a-f]{8}) <(.*)>:$", l)
        if m:
            if cur: fn[cur] = body
            cur, body = norm(m.group(2)), []
            continue
        m = re.match(r"^\s+([0-9a-f]+):\s+(.*)$", l)
        if not m or not cur: continue
        ins = re.sub(r"\s*;.*$", "", m.group(2)).strip()
        ins = re.sub(r"<[^>]*>", "", ins)

        def rep(mm):
            v = int(mm.group(1), 16); n = name(v)
            return f"<{n}>" if n else ("<addr>" if 0x08000000 <= v < 0x08080000 or 0x20000000 <= v < 0x20010000 else mm.group(0))
        ins = re.sub(r"\b(?:0x)?([0-9a-f]{7,8})\b", rep, ins)
        body.append(ins)
    if cur: fn[cur] = body
    return fn


def table_words(gcc, elf, table):
    """A data table of code addresses (vector table, init array) resolved to symbol names."""
    from elftools.elf.elffile import ELFFile
    syms = symbols(str(Path(gcc) / "arm-none-eabi-nm"), elf)
    by = {a: n for a, sz, t, n in syms}
    if table == "__frame_dummy_init_array_entry":     # sizeless: use the linker's init-array bounds
        out = subprocess.run([str(Path(gcc) / "arm-none-eabi-nm"), elf], capture_output=True, text=True).stdout
        b = {l.split()[2]: int(l.split()[0], 16) for l in out.splitlines() if len(l.split()) == 3}
        ent = (b["__init_array_start"], b["__init_array_end"] - b["__init_array_start"])
    else:
        ent = [x for x in syms if x[3] == table][0]
    with open(elf, "rb") as f:
        e = ELFFile(f)
        for sec in e.iter_sections():
            a0 = sec["sh_addr"]
            if sec["sh_type"] != "SHT_NOBITS" and a0 <= ent[0] < a0 + sec["sh_size"]:
                raw = sec.data()[ent[0] - a0: ent[0] - a0 + ent[1]]
                break
    w = [int.from_bytes(raw[i:i + 4], "little") for i in range(0, len(raw) - 3, 4)]
    return [by.get(v & ~1, hex(v) if v < 0x08000000 or v > 0x20010000 else "?") for v in w]


PADDING = re.compile(r"^(movs\tr0, r0|nop)$")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--a", required=True); ap.add_argument("--b", required=True)
    ap.add_argument("--gcc", required=True); ap.add_argument("--out")
    x = ap.parse_args()
    A, B = functions(x.gcc, x.a), functions(x.gcc, x.b)
    tables = ("__stm32_vector_table", "__frame_dummy_init_array_entry")
    strip = lambda b: b[:len(b) - next((i for i, l in enumerate(reversed(b)) if not PADDING.match(l)), 0)]   # alignment padding
    common = set(A) & set(B) - set(tables)
    res = {"only_a": sorted(set(A) - set(B)), "only_b": sorted(set(B) - set(A)),
           "changed": sorted(n for n in common if strip(A[n]) != strip(B[n])),
           "same": len([n for n in common if strip(A[n]) == strip(B[n])]),
           "data_tables_equal": {t: table_words(x.gcc, x.a, t) == table_words(x.gcc, x.b, t) for t in tables}}
    if x.out: Path(x.out).write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
