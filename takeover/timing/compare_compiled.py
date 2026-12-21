#!/usr/bin/env python3
"""Compiled-code difference between each uninstrumented reference image and its instrumented (TI) variant.

Functions are compared by size and by their disassembly with absolute addresses and literal-pool words masked
(code moves when anything before it grows, so raw bytes differ everywhere). A function is "unchanged" when its
masked instruction stream is identical. Expected changes: p51_service (probes, report phases 4..8, snapshot),
p51_note_callback (gap probe), the USART2 handler (wrapper + renamed body). Everything else must be unchanged,
in particular loop(), SGF22_callback(), the TIMER2/TIMER3 handlers and the radio code.

    python3 takeover/timing/compare_compiled.py --dir <build_variants out> --tc <toolchain bin dir> [--json out]
"""
import argparse, json, re, subprocess, sys
from pathlib import Path

PAIRS = [("r2", "r2-ti"), ("tfix", "tfix-ti"), ("ctl-on", "ctl-ti"), ("ctl3x", "ctl3x-ti")]
EXPECTED = {"p51_service()", "p51_note_callback(unsigned short)", "__irq_usart2", "p51ti_usart2_body()"}
MUST_BE_UNCHANGED = {"loop", "SGF22_callback()", "setup", "ISR_COMPB()", "Update_All()", "protocol_init()",
                     "update_serial_data()", "__irq_usart3"}


def functions(tc, elf):
    out = subprocess.run([f"{tc}/arm-none-eabi-objdump", "-d", "-C", "--no-show-raw-insn", elf],
                         capture_output=True, text=True).stdout
    fn, cur = {}, None
    for l in out.splitlines():
        m = re.match(r"^[0-9a-f]{8} <(.*)>:$", l)
        if m:
            cur = m.group(1); fn[cur] = []; continue
        if cur and re.match(r"^\s+[0-9a-f]+:\t", l):
            ins = l.split("\t", 1)[1]
            if re.match(r"\.(word|short)\s+0x0+$", ins.strip()):
                fn[cur].append("PAD"); continue                         # zero alignment padding
            ins = re.sub(r"\b(0x)?[0-9a-f]{6,8}\b", "ADDR", ins)       # absolute targets / addresses
            ins = re.sub(r"<[^>]*>", "<SYM>", ins)
            ins = re.sub(r"\.word\s+\S+", ".word W", ins)               # literal pools
            fn[cur].append(ins)
    return fn


TABLES = ("__stm32_vector_table", "__frame_dummy_init_array_entry")


def strip_padding(ins):
    """Alignment padding after a function (nop, zero half-words) depends on the next function's address."""
    while ins and (ins[-1] == "PAD" or ins[-1].startswith("nop")):
        ins = ins[:-1]
    return ins


def table_names(tc, elf, name):
    """Address tables resolved to symbol names (Thumb bit cleared): equal lists mean equal tables up to relocation."""
    nm = subprocess.run([f"{tc}/arm-none-eabi-nm", "-C", "-S", elf], capture_output=True, text=True).stdout
    by_addr, base, size = {}, None, None
    for l in nm.splitlines():
        m = re.match(r"([0-9a-f]{8}) (?:([0-9a-f]{8}) )?(\w) (.*)$", l)
        if not m: continue
        if m.group(4) == name:
            base, size = int(m.group(1), 16), (int(m.group(2), 16) if m.group(2) else None)
        if m.group(3) in "TtWw":
            by_addr.setdefault(int(m.group(1), 16), m.group(4))
    from elftools.elf.elffile import ELFFile
    with open(elf, "rb") as fh:
        e = ELFFile(fh)
        for s in e.iter_sections():
            a0 = s["sh_addr"]
            if s["sh_size"] and a0 <= base < a0 + s["sh_size"] and s["sh_type"] != "SHT_NOBITS":
                if size is None: size = a0 + s["sh_size"] - base      # unsized label: to the end of its section
                d = s.data()[base - a0: base - a0 + size]
                break
    words = [int.from_bytes(d[i:i + 4], "little") for i in range(0, len(d), 4)]
    return [by_addr.get(w & ~1, hex(w)) for w in words]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True); ap.add_argument("--tc", required=True); ap.add_argument("--json")
    a = ap.parse_args()
    report, ok = {}, True
    for ref, ti in PAIRS:
        f0 = functions(a.tc, f"{a.dir}/{ref}/firmware.elf"); f1 = functions(a.tc, f"{a.dir}/{ti}/firmware.elf")
        added = sorted(set(f1) - set(f0)); removed = sorted(set(f0) - set(f1))
        changed = sorted(n for n in set(f0) & set(f1) if n not in TABLES and strip_padding(f0[n]) != strip_padding(f1[n]))
        tables = {}
        for tb in TABLES:
            n0, n1 = table_names(a.tc, f"{a.dir}/{ref}/firmware.elf", tb), table_names(a.tc, f"{a.dir}/{ti}/firmware.elf", tb)
            tables[tb] = {"entries": len(n0), "same_targets": n0 == n1,
                          "diff": [(i, x, y) for i, (x, y) in enumerate(zip(n0, n1)) if x != y][:8]}
            if n0 != n1: changed.append(tb)
        unexpected = [n for n in changed + added if n not in EXPECTED and not n.startswith("p51ti")]
        broken = [n for n in MUST_BE_UNCHANGED if n in f0 and f0.get(n) != f1.get(n)]
        report[ti] = {"reference": ref, "added": added, "removed": removed, "changed": changed,
                      "sizes": {n: [len(f0.get(n, [])), len(f1.get(n, []))] for n in changed + added},
                      "unexpected": unexpected, "must_be_unchanged_but_changed": broken, "tables": tables,
                      "unchanged_functions": len(set(f0) & set(f1)) - len(changed)}
        good = not unexpected and not broken and not removed
        ok &= good
        print(f"{'PASS' if good else 'FAIL'}  {ti:8} vs {ref:7} changed={changed} added={added} removed={removed} "
              f"unexpected={unexpected} broken={broken} unchanged={report[ti]['unchanged_functions']}")
    if a.json:
        Path(a.json).write_text(json.dumps(report, indent=1))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
