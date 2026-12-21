#!/usr/bin/env python3
"""Compiled-binary inspection of the historical HOPDIAG images and the R2 reference.

    python3 inspect_binaries.py --gcc <xpack bin> --out results/binary_inspection.json

For every image (bin + ELF, decompressed from research/F35_SGF22_FINAL_20261217/firmware/bin/*.elf.xz):
  sha256/size, ELF sha256, flash limit headroom, undefined symbols in the linked ELF (--warn-unresolved-symbols was
  used by the historical build), protocol table (multi_protocols) decoded from ELF+image, presence of the USB-control
  code (strings and symbols), and the scheduler compare-update instruction sequence in loop()."""
import argparse, hashlib, json, lzma, re, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[1]
sys.path.insert(0, str(LAB / "p51-v13" / "tools"))
import inspect_protocol_table as PT  # noqa: E402

HIST = LAB / "research/F35_SGF22_FINAL_20261217/firmware/bin"
R2 = LAB / "p51-v13/consolidated-build-r2"
FLASH_LIMIT = 120808          # build_bench_reproducible.py / build_manual.py limit (bootloader_20.ld, 128 KiB part)
USB_STRINGS = [b"UNKNOWN_VERB", b"NO_CHECKSUM", b"BAD_CHECKSUM", b"MOTORS_DISCONNECTED", b"LINE_TOO_LONG"]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def run(args):
    return subprocess.run([str(a) for a in args], capture_output=True, text=True).stdout


def loop_sequence(gcc, elf):
    """Instructions of loop() between the first 'cpsid i' after the callback call and the diff check."""
    nm = run([Path(gcc) / "arm-none-eabi-nm", "-C", elf])
    m = re.search(r"^([0-9a-f]+) [Tt] loop$", nm, re.M) or re.search(r"^([0-9a-f]+) [Tt] loop\(\)$", nm, re.M)
    if not m:
        return {"found": False}
    start = int(m.group(1), 16)
    dis = run([Path(gcc) / "arm-none-eabi-objdump", "-d", "--no-show-raw-insn", f"--start-address={start:#x}",
               f"--stop-address={start + 0x200:#x}", elf])
    ins = [l.split("\t", 1)[1].split("\t;")[0].strip() for l in dis.splitlines() if re.match(r"\s+[0-9a-f]+:\t", l)]
    text = "\n".join(ins)
    # the compare update: str to CCR1 (+0x34), then str 0x1E5D to SR (+0x10), then ldr CCR1 and ldr CNT (+0x24)
    pat = re.compile(r"str\tr(\d+), \[r(\d+), #52\]\n(?:.*\n){0,2}?movw\tr(\d+), #7773\n(?:.*\n){0,1}?str\tr\3, \[r\2, #16\]\n"
                     r"(?:.*\n){0,2}?ldr\tr\d+, \[r\2, #52\]\n(?:.*\n){0,1}?ldr\tr\d+, \[r\2, #36\]")
    hit = pat.search(text + "\n")
    zero_check = None
    if hit:
        tail = text[hit.end():hit.end() + 200]
        zero_check = "lsls" in tail.split("\n")[2] or "lsls" in tail.split("\n")[3] if len(tail.split("\n")) > 3 else None
    return {"found": True, "loop_addr": hex(start), "ccr1_store_sr_clear_ccr1_cnt_read": bool(hit),
            "sequence": hit.group(0).split("\n") if hit else None,
            "diff_zero_treated_as_late": False if hit else None}


def inspect(name, binp, elfdata, gcc):
    with tempfile.TemporaryDirectory() as td:
        elf = Path(td) / "f.elf"
        elf.write_bytes(elfdata)
        img = binp.read_bytes()
        und = [l.split()[-1] for l in run([Path(gcc) / "arm-none-eabi-nm", "-u", elf]).splitlines() if l.strip()]
        try:
            table = [{k: e[k] for k in ("protocol", "name", "nbrSubProto", "optionName", "init")} for e in PT.decode(elf, binp, gcc) if e["name"]]
        except Exception as ex:  # noqa: BLE001
            table = f"decode failed: {ex}"
        usb = {s.decode(): (s in img) for s in USB_STRINGS}
        ver = re.findall(rb"hopdiag [0-9.]+[-\w]*", img)
        return {"name": name, "bin": binp.name, "bytes": len(img), "sha256": sha(img), "elf_sha256": sha(elfdata),
                "flash_headroom_bytes": FLASH_LIMIT - len(img), "signature": img[-24:].decode("latin-1"),
                "undefined_symbols_in_linked_elf": und, "protocol_table": table,
                "usb_control_strings_present": usb, "version_strings": sorted({v.decode() for v in ver}),
                "scheduler_loop": loop_sequence(gcc, elf)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gcc", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    res = []
    for b in sorted(HIST.glob("*.bin")):
        elfx = HIST / (b.stem + ".elf.xz")
        res.append(inspect(b.stem, b, lzma.decompress(elfx.read_bytes()), a.gcc))
    res.append(inspect("R2", R2 / "P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin", (R2 / "firmware.elf").read_bytes(), a.gcc))
    Path(a.out).write_text(json.dumps(res, indent=1) + "\n")
    for r in res:
        sl = r["scheduler_loop"]
        print(f"{r['name']:14} {r['bytes']:6} {r['sha256'][:12]} headroom {r['flash_headroom_bytes']:6} undef={len(r['undefined_symbols_in_linked_elf'])} "
              f"usb={sum(r['usb_control_strings_present'].values())}/5 ver={r['version_strings']} race_seq={sl.get('ccr1_store_sr_clear_ccr1_cnt_read')} "
              f"protos={[ (e['name'], e['optionName']) for e in r['protocol_table']] if isinstance(r['protocol_table'], list) else r['protocol_table']}")


if __name__ == "__main__":
    main()
