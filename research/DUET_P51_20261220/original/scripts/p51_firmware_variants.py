#!/usr/bin/env python3
"""Step 4: inventory of SGF22/F35 firmware source variants across the DIY-Multiprotocol fork's branches (source only:
nothing is compiled or flashed). For every branch, the SGF22_nrf24l01.ino blob is read from git and the F35 bind
parameters are extracted by pattern; values the pattern cannot find are reported as null, not guessed.

usage: python3 -I p51_firmware_variants.py BARE_REPO_DIR OUT_JSON
"""
import json
import re
import subprocess
import sys

G, OUT = sys.argv[1:3]


def git(*a):
    return subprocess.run(["git", "-C", G] + list(a), capture_output=True, text=True).stdout


def num(src, name):
    m = re.search(r"#define\s+%s\s+(\d+)" % name, src)
    return int(m.group(1)) if m else None


heads = [l.split() for l in git("for-each-ref", "--format=%(refname:short) %(objectname) %(committerdate:short)",
                                 "refs/heads", "refs/tags").splitlines()]
blobs, rows = {}, []
for ref, sha, date in heads:
    blob = git("rev-parse", "-q", "--verify", ref + ":Multiprotocol/SGF22_nrf24l01.ino").strip()
    if not blob:
        continue
    if blob not in blobs:
        src = git("cat-file", "-p", blob)
        has_f35 = "F35" in src
        blobs[blob] = {
            "lines": src.count("\n"),
            "has_f35": has_f35,
            "f35_bind_period": num(src, "SGF22_F35_BIND_PERIOD"),
            "f35_data_period": num(src, "SGF22_F35_DATA_PERIOD"),
            "f35_a1_count": num(src, "SGF22_F35_A1_COUNT"),
            "f35_rx_window_us": num(src, "F35_RX_WINDOW_US"),
            "f35_tx_timeout_us": num(src, "F35_TX_TIMEOUT_US"),
            "f35_first_poll_us": num(src, "F35_FIRST_POLL_US"),
            "f35_bind_channel": num(src, "SGF22_F35_BIND_RF_CHANNEL"),
            "a0_ack_listen": bool(re.search(r"ReadEnhancedPayload\(packet_in,\s*0\)", src)),
            "listens_during_a1": bool(re.search(r"A1[^\n]*\n(?:[^\n]*\n){0,12}[^\n]*RX_EN", src)) and "CONFIRM" in src and "5X" in src,
            "identity_rule_55_id_00_id_crc8": ("rx_tx_addr[0] = 0x55" in src and "crc8_update" in src),
            "a1_after_ack_return_us": (lambda m: int(m.group(1)) if m else None)(
                re.search(r"F35_CONFIRM_A1;\s*\n\s*bind_counter = SGF22_F35_A1_COUNT;\s*\n\s*return (\d+);", src)),
            "mentions_p51": bool(re.search(r"P-?51", src)),
            "mentions_stock_handshake": "STOCK_HANDSHAKE" in src,
        }
    rows.append({"ref": ref, "commit": sha, "date": date, "sgf22_blob": blob})
json.dump({"refs": rows, "variants": blobs}, open(OUT, "w"), indent=1)
for b, v in blobs.items():
    refs = [r["ref"] for r in rows if r["sgf22_blob"] == b]
    print(b[:10], json.dumps(v), refs)
