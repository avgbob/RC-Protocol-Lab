"""Build the compact, stdlib-readable prediction extract the reference model uses.

Input : the bundled hopdiag-ng fingerprint database
        (hopdiag-ng/host/third_party/hopdiag_fingerprints_db/protocol_fingerprints.json in the RC-Protocol-Lab repository;
        107 protocols, upstream pascallanger/DIY-Multiprotocol-TX-Module @ 85810ab2).
Output: data/fingerprint_predictions_85810ab2.json

Only CONFIRMED_CONSTANT database values become predictions (the same rule as hypotheses/hyp.py predictions(),
L81-L125 at 6913c56); this builder is an independent re-implementation, it does not import hopdiag-ng.

Usage: python3 build_db_extract.py <path to protocol_fingerprints.json> [output path]
"""
from __future__ import annotations

import hashlib
import json
import os
import sys

SOLID = "CONFIRMED_CONSTANT"

CHIPSET_FAMILY = {
    "NRF24_SB": ["plain_nrf24_shockburst"], "NRF24_ESB": ["plain_nrf24_shockburst"],
    "NRF250K_EMU": ["plain_nrf24_shockburst"], "CC2500_NATIVE": ["cc2500_packet"],
    "A7105_NATIVE": ["a7105_packet"], "CYRF6936_NATIVE": ["cyrf6936_packet"],
    "RF2500": ["other_rf2500"], "HS6200": ["other_hs6200"], "SSV7241": ["other_ssv7241"],
    "LT8900": ["other_lt8900"], "SX1276_LORA": ["other_sx1276_lora"],
}

# Channel tables the extractor marked CONFIRMED_CONSTANT but whose upstream source derives the channels from the
# transmitter ID at run time (audited against upstream 85810ab2). Default for every other unaudited listed table:
# PARTIAL_EXAMPLE (never a hard contradiction). FIXED_CONSTANT requires an explicit audited entry.
SOURCE_AUDITED_TABLE_CLASS = {
    "KF606": {"class": "TX_ID_DERIVED",
              "citation": "Multiprotocol/KF606_ccnrf.ino L87-L89 @ 85810ab2: hopping_frequency[0]=(rx_tx_addr[0]&0x3F)+9; "
                          "hopping_frequency[1]=hopping_frequency[0]+3 (listed channels are FORCE_KF606_ORIGINAL_ID examples)"},
}
FIXED_TABLE_ALLOWLIST: dict = {}


def _feat(p, name):
    f = p["features"].get(name) or {}
    return f.get("value"), f.get("status")


def extract(db: dict) -> dict:
    out = []
    for p in db["protocols"]:
        name = p["protocol_name"]
        pred: dict = {}
        v, s = _feat(p, "packet_timing")
        if s == SOLID and v:
            if v.get("packet_lengths_bytes"):
                pred["payload_bytes"] = sorted(set(v["packet_lengths_bytes"]))
            if v.get("periods_us"):
                pred["packet_period_us"] = sorted(set(v["periods_us"]))
        v, s = _feat(p, "modulation_phy")
        if s == SOLID and v and v.get("bitrates_kbps"):
            pred["bitrate_bps"] = sorted({int(round(b * 1000)) for b in v["bitrates_kbps"]})
        v, s = _feat(p, "frequency_hopping")
        hop_status, hop_alg = s, (v or {}).get("hopping_algorithm")
        table_class = None
        if s == SOLID and v and (v.get("channel_count_unique") or 0) >= 2 and v.get("freqs_mhz"):
            pred["channels_mhz"] = sorted(set(v["freqs_mhz"]))
            if name in SOURCE_AUDITED_TABLE_CLASS:
                table_class = SOURCE_AUDITED_TABLE_CLASS[name]["class"]
            elif name in FIXED_TABLE_ALLOWLIST:
                table_class = "FIXED_CONSTANT"
            elif hop_alg == "PER_ID_DERIVED_TABLE":
                table_class = "TX_ID_DERIVED"
            else:
                table_class = "PARTIAL_EXAMPLE"
        v, s = _feat(p, "binding")
        if s == SOLID and v and v.get("bind_freqs_mhz"):
            pred["bind_channels_mhz"] = sorted(set(v["bind_freqs_mhz"]))
        v, s = _feat(p, "packet_framing_pid_seq")
        if s == SOLID and v and v.get("framing_family") and v["framing_family"] != "UNKNOWN":
            pred["framing_family"] = v["framing_family"]
        v, s = _feat(p, "crc_checksum")
        if s == SOLID and v and v.get("mechanisms"):
            pred["check_mechanisms"] = sorted(m for m in v["mechanisms"] if m)
        v, s = _feat(p, "whitening_scrambling")
        if s == SOLID and v and v.get("algorithms"):
            pred["whitening"] = sorted(a for a in v["algorithms"] if a)
        v, s = _feat(p, "error_correction")
        if s == SOLID and v and v.get("mechanisms"):
            pred["fec"] = sorted(m for m in v["mechanisms"] if m)
        v, s = _feat(p, "preamble_sync")
        if s == SOLID and v and (v.get("sync_word_hex") or v.get("id_code_hex")):
            pred["sync_word_hex"] = (v.get("sync_word_hex") or v.get("id_code_hex")).lower()
            pred["sync_type"] = v.get("type")
        v, s = _feat(p, "rf_chipset")
        if v:
            pred["rf_chip"] = v
        v, s = _feat(p, "emulated_chipset")
        chip = (v or [None])[0] if isinstance(v, list) else v
        fam: list = []
        if s == SOLID and chip:
            if chip in ("XN297", "XN297L_ENHANCED"):
                w = set(pred.get("whitening", []))
                if "XN297_LFSR_X7_X3_1_SEED_0x71" in w:
                    fam.append("xn297_scrambled")
                if "XN297_UNSCRAMBLED" in w:
                    fam.append("xn297_unscrambled")
                if not fam:
                    fam = ["xn297_scrambled", "xn297_unscrambled"]
            else:
                fam = list(CHIPSET_FAMILY.get(chip, []))
        out.append({"name": name, "protocol_id": p.get("protocol_id"), "source_file": p.get("source_file"),
                    "emulated_chipset": chip, "families": fam, "hop_status": hop_status, "hopping_algorithm": hop_alg,
                    "channel_table_class": table_class, "predictions": pred})
    return {"format": "hdng-math-spec-db-extract/1", "upstream_repository": db["metadata"].get("upstream_repository"),
            "upstream_commit": db["metadata"].get("upstream_commit"), "protocol_count": len(out),
            "rule": "CONFIRMED_CONSTANT values only; families from emulated_chipset (+ XN297 whitening mode)",
            "source_audited_table_class": SOURCE_AUDITED_TABLE_CLASS, "protocols": out}


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    raw = open(argv[1], "rb").read()
    ex = extract(json.loads(raw))
    ex["source_db_sha256"] = hashlib.sha256(raw).hexdigest()
    dst = argv[2] if len(argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "data",
                                                      "fingerprint_predictions_85810ab2.json")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, "w", encoding="utf-8") as f:
        json.dump(ex, f, indent=1, sort_keys=True)
        f.write("\n")
    print("wrote %s (%d protocols, source sha256 %s)" % (dst, ex["protocol_count"], ex["source_db_sha256"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
