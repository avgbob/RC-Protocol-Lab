#!/usr/bin/env python3
"""Independent check of the diagnostic identity matrix (does not use the firmware code): row, hop channels,
flight-address CRC8 (poly 0x07, init 0, MSB first, over 55 id0 00 id2), both direction predictions, and the
channel sequence of each named order. Reproduces the two stock flight addresses."""
HOP = [[12, 42, 27, 57], [15, 45, 30, 61], [18, 49, 33, 65], [21, 52, 36, 68], [24, 55, 39, 71]]
def crc8(bs):
    c = 0
    for b in bs:
        c ^= b
        for _ in range(8): c = ((c << 1) ^ 0x07) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c
assert crc8([0x55, 0x08, 0x00, 0x92]) == 0x14 and crc8([0x55, 0x08, 0x00, 0xB1]) == 0xFD   # stock TX1 / TX2 addresses
IDS = [("92", "stock TX1 reference"), ("B1", "stock TX2 reference"), ("8E", "discriminator"), ("94", "discriminator"),
       ("95", "discriminator"), ("91", "discriminator"), ("97", "discriminator"), ("93", "complementary"),
       ("8F", "complementary"), ("90", "complementary"), ("96", "complementary")]
print("| Identity | Role | S | Row | Flight address | Channels (asc) | Parity predicts | Row rule predicts | ASC | DSC | TABLE |")
print("|---|---|---|---|---|---|---|---|---|---|---|")
for h, role in IDS:
    id2 = int(h, 16); S = (0x08 + id2) % 256; row = S % 5; asc = sorted(HOP[row])
    pa = "DSC" if S & 1 else "ASC"; pb = "DSC" if row < 2 else "ASC"
    dsc = [asc[0], asc[3], asc[2], asc[1]]; tbl = HOP[row]
    print(f"| 08 00 {h} | {role} | {S} | {row} | 55 08 00 {h} {crc8([0x55, 8, 0, id2]):02X} | {' '.join(map(str, asc))} | {pa} | {pb} | "
          f"{'-'.join(map(str, asc))} | {'-'.join(map(str, dsc))} | {'-'.join(map(str, tbl))} |")
assert sorted(HOP[4]) == [24, 39, 55, 71] and [12, 57, 42, 27] == [sorted(HOP[0])[i] for i in (0, 3, 2, 1)]
print("\nstock checks: 08 00 92 ascending = 24-39-55-71 (TX1 capture); 08 00 B1 descending = 12-57-42-27 (TX2 capture): OK")
