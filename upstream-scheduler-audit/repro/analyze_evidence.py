#!/usr/bin/env python3
"""Independent evidence scripts for the upstream scheduler audit.

Does not import the previous IV or hopdiag-usb-audit tools.

  python3 analyze_evidence.py images
  python3 analyze_evidence.py hopdiag33
  python3 analyze_evidence.py periods

Paths are relative to the RC-Protocol-Lab checkout (two levels up from this file)
and the sibling DIY-Multiprotocol-TX-Module clone, or via --lab / --upstream.
"""
import argparse, collections, hashlib, json, lzma, re, tarfile
from io import BytesIO
from pathlib import Path

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from elftools.elf.elffile import ELFFile

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[1]


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def load_elf(path: Path):
    raw = path.read_bytes()
    if path.suffix == ".xz":
        raw = lzma.decompress(raw)
    return raw, ELFFile(BytesIO(raw))


def loop_disasm(elf: ELFFile):
    sym = None
    for s in elf.get_section_by_name(".symtab").iter_symbols():
        if s.name == "loop":
            sym = s["st_value"] & ~1
            break
    if sym is None:
        return None
    text = elf.get_section_by_name(".text")
    blob = text.data()
    base = text["sh_addr"]
    code = blob[sym - base: sym - base + 0x500]
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    ins = list(md.disasm(code, sym))
    # Find the CCR1 += ; movw #0x1E5D ; STR SR ; LDR CCR1 ; LDR CNT sequence.
    hit = None
    for i, ins_i in enumerate(ins):
        if ins_i.mnemonic == "movw" and ins_i.op_str.endswith("#0x1e5d"):
            window = ins[max(0, i - 6): i + 8]
            text_w = [(hex(x.address), x.mnemonic, x.op_str) for x in window]
            prev = ins[i - 1] if i else None
            nxt = ins[i + 1] if i + 1 < len(ins) else None
            # str to [rN, #0x34] immediately before movw, str of the movw dest to [rN, #0x10] after
            ccr_before = prev and prev.mnemonic == "str" and "#0x34" in prev.op_str
            sr_after = nxt and nxt.mnemonic == "str" and "#0x10" in nxt.op_str
            # following ldr #0x34 and ldr #0x24
            rest = " ".join(x.mnemonic + " " + x.op_str for x in ins[i + 1: i + 6])
            ldrs = "#0x34" in rest and "#0x24" in rest
            # late test: lsls of diff then bpl / tst #0x8000, and no cmp #0 on the diff before the branch
            after = ins[i + 1: i + 90]
            mn = [x.mnemonic + " " + x.op_str for x in after]
            has_bpl = any(x.mnemonic == "bpl" for x in after)
            has_8000 = any("#0x8000" in x.op_str for x in after)
            has_period_lsl = any(x.mnemonic == "lsls" and "#0x10" in x.op_str for x in after)
            # diff==0 is a dedicated late path only if the bpl that tests diff's sign
            # lands on `cmp <diff>, #0` / `beq`. Other cmp #0 in loop() are unrelated.
            diff_zero = False
            for k, ins_k in enumerate(after):
                if ins_k.mnemonic == "lsls" and "#0x10" in ins_k.op_str and k + 1 < len(after) and after[k + 1].mnemonic == "bpl":
                    try:
                        tgt = int(after[k + 1].op_str.split("#")[-1], 0)
                    except ValueError:
                        continue
                    at = [x for x in ins if x.address == tgt]
                    nxt = [x for x in ins if x.address > tgt][:1]
                    if at and at[0].mnemonic == "cmp" and at[0].op_str.endswith("#0") and nxt and nxt[0].mnemonic.startswith("beq"):
                        diff_zero = True
                    break
            hit = {
                "movw_addr": hex(ins_i.address),
                "window": text_w,
                "ccr_store_then_movw_0x1e5d_then_sr_store": bool(ccr_before and sr_after and ldrs),
                "late_test_is_sign_bit_and_period_high_bit": bool(has_bpl and (has_8000 or has_period_lsl)),
                "diff_zero_is_its_own_late_path": diff_zero,
                "following": mn[:12],
            }
            break
    return {"loop": hex(sym), "sequence": hit}


def cmd_images(args):
    hist = LAB / "research/F35_SGF22_FINAL_20261217/firmware/bin"
    rows = []
    bins = sorted(hist.glob("*.bin"))
    r2bin = LAB / "p51-v13/consolidated-build-r2/P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin"
    r2elf = LAB / "p51-v13/consolidated-build-r2/firmware.elf"
    pairs = [(p.stem, p, hist / (p.stem + ".elf.xz")) for p in bins]
    pairs.append(("R2", r2bin, r2elf))
    tfix = LAB / "hopdiag-usb-audit/fw/images/tfix/firmware.elf.xz"
    if tfix.exists():
        pairs.append(("TFIX1_LAB_NOT_UPSTREAM", None, tfix))
    for name, binf, elff in pairs:
        raw, elf = load_elf(elff)
        seq = loop_disasm(elf)
        row = {
            "name": name,
            "elf_sha256": sha256(raw),
            "elf_bytes": len(raw),
            "bin_sha256": sha256(binf.read_bytes()) if binf else None,
            "bin_bytes": binf.stat().st_size if binf else None,
            "loop": seq,
        }
        rows.append(row)
        ok = seq and seq["sequence"] and seq["sequence"]["ccr_store_then_movw_0x1e5d_then_sr_store"]
        print(f"{name:24} race_order={ok} signbit_late={seq and seq['sequence'] and seq['sequence']['late_test_is_sign_bit_and_period_high_bit']}")
    out = HERE.parent / "logs" / "image_sequences.json"
    out.write_text(json.dumps(rows, indent=1) + "\n")
    print("wrote", out, "n", len(rows))


def cmd_hopdiag33(args):
    tar_path = LAB / "research/F35_SGF22_FINAL_20261217/raw/f35bridge_tree_20261217.tar.xz"
    member = "f35bridge/hopdiag33/lab/bench-1217-v33/raw_20261217_123617.log"
    # Also hash the firmware image that the session names.
    img = LAB / "research/F35_SGF22_FINAL_20261217/firmware/bin/HOPDIAG33_USB.bin"
    O = []  # (slot, dev)
    W = []  # (slot, t_us) tour anchors, second numeric field used previously was not assumed: parse explicitly
    # Sample a header and one of each record so the format is recorded, not assumed.
    samples = {"O": None, "W": None, "header": []}
    nlines = 0
    with tarfile.open(tar_path) as tf:
        info = tf.getmember(member)
        f = tf.extractfile(info)
        raw = f.read()
    text = raw.decode("latin-1")
    for line in text.splitlines():
        nlines += 1
        if nlines <= 8:
            samples["header"].append(line[:240])
        if samples["O"] is None and " O," in line:
            samples["O"] = line[:240]
        if samples["W"] is None and " W," in line:
            samples["W"] = line[:300]
        mo = re.search(r" O,\d+,(\d+),(-?\d+)\*", line)
        if mo:
            O.append((int(mo.group(1)), int(mo.group(2))))
        mw = re.search(r" W,\d+,(\d+),(?:[^,]*,){7}(\d+),", line)
        if mw:
            W.append((int(mw.group(1)), int(mw.group(2))))
    by_slot = dict(O)
    events = [(s, d) for s, d in O if d > 30000]
    # Pre-registered checks (chosen from the mechanism, before looking at the band):
    #   E1 every event slot has an immediately previous O record
    #   E2 event_dev + previous_dev is 32767 or 32768
    #   E3 the tour that contains the event is the long one, and the next tour is normal
    enriched = []
    for s, d in events:
        prev = by_slot.get(s - 1)
        enriched.append({
            "slot": s,
            "dev_us": d,
            "prev_slot_dev_us": prev,
            "sum_us": None if prev is None else d + prev,
            "slot_mod_8": s % 8,
            "prev_mod_8": (s - 1) % 8,
        })
    ts = sorted(W)  # tour index, module timestamp
    # Timestamp is not the sort key; file order is. Recompute in file order.
    # W was appended in file order; do not sort by the tour index if there are resets.
    deltas = [W[i + 1][1] - W[i][1] for i in range(len(W) - 1)]
    band = [d for d in deltas if 30000 <= d <= 34000]
    revolution = [(i, d) for i, d in enumerate(deltas) if 60000 <= d <= 70000]
    # Neighbours of each revolution-sized tour, in file order.
    neigh = []
    for i, d in revolution:
        neigh.append({
            "index": i,
            "tour_us": d,
            "prev_tour_us": deltas[i - 1] if i else None,
            "next_tour_us": deltas[i + 1] if i + 1 < len(deltas) else None,
        })
    res = {
        "log_member": member,
        "log_bytes": len(raw),
        "log_sha256": sha256(raw),
        "log_lines": nlines,
        "image_HOPDIAG33_USB_sha256": sha256(img.read_bytes()) if img.exists() else None,
        "samples": samples,
        "n_O": len(O),
        "n_W": len(W),
        "n_events_dev_gt_30000": len(events),
        "events": enriched,
        "all_sums_are_32767_or_32768": all(e["sum_us"] in (32767, 32768) for e in enriched),
        "n_tour_deltas": len(deltas),
        "tour_delta_mode_30_to_34ms": collections.Counter(band).most_common(4),
        "n_tours_30_to_34ms": len(band),
        "revolution_tours": neigh,
        "n_tours_shorter_than_20ms": sum(1 for d in deltas if 0 <= d < 20000),
        "note": "O deviations and W timestamp deltas are separate series. They are not joined on slot number: the O slot and the W tour index are different counters. Counts are logged lines, not failure rates. The 323-328 us cluster is reported as the raw preceding values; it is not a pre-registered test.",
    }
    out = HERE.parent / "logs" / "hopdiag33_reanalysis.json"
    out.write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({k: res[k] for k in (
        "n_O", "n_W", "n_events_dev_gt_30000", "events", "all_sums_are_32767_or_32768",
        "tour_delta_mode_30_to_34ms", "n_tours_30_to_34ms", "revolution_tours",
        "n_tours_shorter_than_20ms", "log_sha256")}, indent=1))
    print("wrote", out)


def cmd_periods(args):
    root = Path(args.upstream) / "Multiprotocol"
    rows = []
    ret_re = re.compile(r"return\s+(\d+)\s*;")
    fn_re = re.compile(r"uint16_t\s+(\w*callback\w*)\s*\(", re.I)
    for p in sorted(root.glob("*.ino")):
        lines = p.read_text(errors="replace").splitlines()
        # track current function coarsely
        cur = None
        for i, line in enumerate(lines, 1):
            m = fn_re.search(line)
            if m:
                cur = m.group(1)
            m = ret_re.search(line)
            if not m:
                continue
            us = int(m.group(1))
            if us < 15000:
                continue
            ticks = (us << 1) & 0xFFFF
            rows.append({
                "file": p.name,
                "line": i,
                "function": cur,
                "return_us": us,
                "scheduled_ticks": ticks,
                "scheduled_us": ticks / 2,
                "shift_overflow": us >= 32768,
                "late_detect_disabled": bool(ticks & 0x8000),
                "source": line.strip(),
            })
    out = HERE.parent / "logs" / "long_returns.json"
    out.write_text(json.dumps(rows, indent=1) + "\n")
    print(f"{'file':24} {'line':5} {'us':7} {'ticks':7} {'sched_us':8} ovf late")
    for r in rows:
        print(f"{r['file']:24} {r['line']:5} {r['return_us']:7} {r['scheduled_ticks']:7} {r['scheduled_us']:8.0f} {int(r['shift_overflow'])} {int(r['late_detect_disabled'])}  {r['function']}")
    print("wrote", out, "n", len(rows))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("images")
    sub.add_parser("hopdiag33")
    p = sub.add_parser("periods")
    p.add_argument("--upstream", default="/tmp/audit/DIY-Multiprotocol-TX-Module")
    a = ap.parse_args()
    {"images": cmd_images, "hopdiag33": cmd_hopdiag33, "periods": cmd_periods}[a.cmd](a)


if __name__ == "__main__":
    main()
