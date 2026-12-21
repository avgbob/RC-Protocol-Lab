#!/usr/bin/env python3
"""Decode the compiled MULTI protocol table (multi_protocols[]) from a linked ELF and its .bin image.

    python3 tools/inspect_protocol_table.py <firmware.elf> <image.bin> --gcc <xpack .../bin>
    python3 tools/inspect_protocol_table.py - <image.bin>          # SGF22 entry from the image alone

struct __attribute__((__packed__)) mm_protocol_definition (Multiprotocol.h 571-582), 19 bytes:
  uint8 protocol; const char* ProtoString; const char* SubProtoString;
  uint8 nbrSubProto:4, optionType:4; uint8 failSafe:1, chMap:1, rfSwitch:2; Init; CallBack
GCC (arm-none-eabi, little endian) allocates bit-fields from the least significant bit.
Prints JSON with every entry; exit 2 if the SGF22 entry cannot be located.
"""
import argparse
import json
import struct
import subprocess
import sys
from pathlib import Path

FLASH_BASE = 0x08002000      # -DVECT_TAB_ADDR=0x8002000, bootloader_20.ld; checked against the ELF below
OPTION_NAMES = {0: "OPTION_NONE", 1: "OPTION_OPTION", 2: "OPTION_RFTUNE", 3: "OPTION_VIDFREQ", 4: "OPTION_FIXEDID",
                5: "OPTION_TELEM", 6: "OPTION_SRVFREQ", 7: "OPTION_MAXTHR", 8: "OPTION_RFCHAN", 9: "OPTION_RFPOWER",
                10: "OPTION_WBUS"}


def symbols(elf, nm):
    out = {}
    for line in subprocess.check_output([nm, "-S", "-C", str(elf)], text=True).splitlines():
        parts = line.split(None, 3)
        if len(parts) == 4:
            out[parts[3]] = (int(parts[0], 16), int(parts[1], 16))
    return out


def cstring(image, addr):
    off = addr - FLASH_BASE
    if not 0 <= off < len(image):
        return None
    end = image.index(b"\0", off)
    return image[off:end].decode("latin-1")


def decode(elf, binary, gcc):
    nm = str(Path(gcc) / "arm-none-eabi-nm")
    sym = symbols(elf, nm)
    image = Path(binary).read_bytes()
    # sanity: the reset vector in the image points into the ELF's text
    reset = struct.unpack_from("<I", image, 4)[0]
    assert FLASH_BASE <= reset < FLASH_BASE + len(image), hex(reset)
    addr, size = sym["multi_protocols"]
    assert size % 19 == 0, size
    by_addr = {a & ~1: name for name, (a, s) in sym.items()}
    entries = []
    for i in range(size // 19):
        raw = image[addr - FLASH_BASE + 19 * i: addr - FLASH_BASE + 19 * (i + 1)]
        proto, p_str, p_sub, b9, b10, init, cb = struct.unpack("<BIIBBII", raw)
        entries.append({
            "index": i, "protocol": proto, "name": cstring(image, p_str), "nbrSubProto": b9 & 0x0F,
            "optionType": b9 >> 4, "optionName": OPTION_NAMES.get(b9 >> 4, "?"), "failSafe": b10 & 1,
            "chMap": (b10 >> 1) & 1, "rfSwitch": (b10 >> 2) & 3,
            "init": by_addr.get(init & ~1), "callback": by_addr.get(cb & ~1), "raw": raw.hex(),
        })
    return entries


def decode_bin(binary, proto_name="SGF22", proto_id=97):
    """ELF-free decode of one table entry from the flashable image itself.

    Locates the NUL-terminated name string in flash, then the unique 19-byte entry whose protocol
    byte and ProtoString pointer match it.  Used on committed artifacts, where no ELF is shipped."""
    image = Path(binary).read_bytes()
    needle = proto_name.encode() + b"\0"
    hits = []
    pos = image.find(needle)
    while pos >= 0:
        if pos == 0 or image[pos - 1] == 0:
            ptr = struct.pack("<I", FLASH_BASE + pos)
            k = image.find(bytes([proto_id]) + ptr)
            while k >= 0:
                hits.append(k)
                k = image.find(bytes([proto_id]) + ptr, k + 1)
        pos = image.find(needle, pos + 1)
    if len(hits) != 1:
        raise SystemExit(f"{proto_name}: expected exactly one table entry, found {len(hits)}")
    proto, p_str, p_sub, b9, b10, init, cb = struct.unpack_from("<BIIBBII", image, hits[0])
    return {"offset": hits[0], "address": FLASH_BASE + hits[0], "protocol": proto, "nbrSubProto": b9 & 0x0F,
            "optionType": b9 >> 4, "optionName": OPTION_NAMES.get(b9 >> 4, "?"),
            "raw": image[hits[0]:hits[0] + 19].hex()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("elf", help="firmware.elf, or '-' to decode the SGF22 entry from the .bin alone")
    ap.add_argument("bin")
    ap.add_argument("--gcc")
    a = ap.parse_args()
    if a.elf == "-":
        print(json.dumps(decode_bin(a.bin), indent=1))
        return
    entries = decode(a.elf, a.bin, a.gcc)
    print(json.dumps(entries, indent=1))
    if not any(e["init"] == "SGF22_init()" for e in entries):
        sys.exit(2)


if __name__ == "__main__":
    main()
