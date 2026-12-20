"""Closing checks (2026-12-20): 50/51 reply positions in the bind timelines, and a static read of the
P51_V13_DIAGNOSTIC_KIT zip (listing, checksums, event names in each firmware image). Reads data only;
runs nothing from the kit.
usage: python3 -I p51_closing_checks.py DATA_DIR KIT_ZIP OUT_JSON"""
import csv, hashlib, json, os, re, sys, zipfile

EVENTS = ["IDENT", "A0_TX_TIMEOUT", "A0_LISTEN", "ACK_EMPTY", "A0_CONTINUE", "A0_POST_ACK",
          "A1_SEND", "A1_TX_TIMEOUT", "A1_REPLY", "FLIGHT_START", "OP_REPLY"]

def reply_positions(data_dir):
    out = []
    bind = os.path.join(data_dir, "bind")
    for name in sorted(os.listdir(bind)):
        if not name.endswith(".bind_timeline.csv"):
            continue
        rows = list(csv.DictReader(open(os.path.join(bind, name))))
        confirms = [r for r in rows if r["cls"] == "CONFIRM_5X"]
        if not confirms:
            continue
        a0 = [int(r["slot"]) for r in rows if r["cls"] == "A0"]
        a1 = [int(r["slot"]) for r in rows if r["cls"] == "A1"]
        acks = [int(r["slot"]) for r in rows if r["cls"] == "BIND_EMPTY"]
        for r in confirms:
            s = int(r["slot"])
            last_a0 = max([x for x in a0 if x < s], default=None)
            first_a1 = min(a1) if a1 else None
            # earliest possible A1 start: slot after the last logged A0 before the first logged A1
            lo = (max([x for x in a0 if first_a1 is None or x < first_a1], default=None))
            earliest = None if lo is None else lo + 1
            latest = first_a1 if first_a1 is not None else None
            idx = None
            if earliest is not None and latest is not None:
                idx = [s - latest + 1, s - earliest + 1]   # 1-based A1 number of the reply slot
            out.append({"episode": name.replace(".bind_timeline.csv", ""), "payload": r["payload"],
                        "reply_slot": s, "offset_after_slot_us": float(r["offset_us"]),
                        "tx_in_reply_slot": r.get("after_slot_cls") or "unobserved",
                        "logged_ack_slots": acks, "last_logged_A0_slot_before": last_a0,
                        "first_logged_A1_slot": first_a1, "A1_slots_logged_before_reply": len([x for x in a1 if x <= s]),
                        "A1_number_of_reply_slot_range_1based": idx,
                        "identity_bytes_in_reply": r["payload"][6:12] if len(r["payload"]) == 12 else None})
    return out

def kit(zip_path):
    z = zipfile.ZipFile(zip_path)
    info = {"sha256": hashlib.sha256(open(zip_path, "rb").read()).hexdigest(),
            "entries": len(z.infolist()), "unpacked_bytes": sum(i.file_size for i in z.infolist()),
            "files": [i.filename for i in z.infolist()], "checksums": {}, "firmware": {}}
    top = z.infolist()[0].filename.split("/")[0]
    for line in z.read(top + "/SHA256SUMS.txt").decode().splitlines():
        if line.strip():
            d, p = line.split(None, 1); p = p.strip().lstrip("*")
            info["checksums"][p] = hashlib.sha256(z.read(top + "/" + p)).hexdigest() == d
    for i in z.infolist():
        if i.filename.endswith(".bin"):
            data = z.read(i)
            strings = set(m.decode() for m in re.findall(rb"[A-Z0-9_]{4,}", data))
            fmt = re.findall(rb"P,%u,[^\x00]{0,40}", data)
            info["firmware"][os.path.basename(i.filename)] = {
                "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                "events_present": [e for e in EVENTS if e in strings],
                "event_line_format": [f.decode(errors="replace") for f in fmt],
                "ends_with_signature": data.rstrip(b"\x00\xff")[-24:].decode(errors="replace")}
        if i.filename.endswith(".json") and "/firmware/" in i.filename:
            j = json.loads(z.read(i))
            j.pop("board_package", None)   # local machine path, not needed
            info.setdefault("build_manifests", {})[os.path.basename(i.filename)] = j
    info["contains_run_logs"] = any(n.endswith(("usb.raw", "chunks.jsonl", "timestamped.txt", "summary.json"))
                                    for n in info["files"])
    info["contains_firmware_source"] = any(n.endswith((".ino", ".h", ".c", ".cpp", ".patch", ".diff"))
                                           for n in info["files"])
    return info

def main():
    data_dir, kit_zip, out = sys.argv[1:4]
    res = {"confirm_replies": reply_positions(data_dir), "kit": kit(kit_zip)}
    json.dump(res, open(out, "w"), indent=1)
    for r in res["confirm_replies"]:
        print(r)
    k = res["kit"]
    print("kit", k["sha256"], k["entries"], k["unpacked_bytes"], "run logs:", k["contains_run_logs"],
          "source:", k["contains_firmware_source"], "checksums ok:", all(k["checksums"].values()))
    for n, f in k["firmware"].items():
        print(n, f["bytes"], f["events_present"], f["event_line_format"], f["ends_with_signature"])
    for n, m in k.get("build_manifests", {}).items():
        print(n, m.get("v13_commit"), m.get("diagnostic_sha256"))

main()
