"""Check every receiver-number vector against the V13 source's CRC and hop rules."""
from pathlib import Path
import re

source = (Path(__file__).parent / "buildsrc/Multiprotocol/SGF22_nrf24l01.ino").read_text()
rows = re.findall(
    r"\{0x([0-9A-F]{2}), 0x([0-9A-F]{2}),\s*(\d+),\s*(true|false),\s*(true|false),\s*(true|false),\s*(true|false)\s*\}",
    source,
)
assert len(rows) == 10, rows   # RX00-RX08 plus conditional RX09 (consolidated image)
assert "const uint8_t sum = rx_tx_addr[1] + rx_tx_addr[2] + rx_tx_addr[3]" in source
assert "SGF22_set_hops(sum, 0)" in source
assert "row[order[sum & 3][i]]" in source
assert "crc8_polynomial = 0x07" in source
assert "F35_send_bind(0xA1)" in source
assert "bind_counter = p51_config.a1_count" in source

hop = [(12, 42, 27, 57), (15, 45, 30, 61), (18, 49, 33, 65),
       (21, 52, 36, 68), (24, 55, 39, 71)]
order = [(0, 1, 2, 3), (0, 3, 1, 2), (0, 2, 1, 3), (0, 3, 2, 1)]
expected = [
    ("550800148f", (21, 52, 36, 68), 14, False, False, False),
    ("55090013f1", (21, 52, 36, 68), 14, False, False, False),
    ("55090013f1", (21, 52, 36, 68), 28, False, False, False),
    ("55090013f1", (21, 52, 36, 68), 28, True, False, False),
    ("55090013f1", (21, 52, 36, 68), 28, True, True, False),
    ("5541000f72", (12, 42, 27, 57), 14, False, False, False),
    ("5541000f72", (12, 42, 27, 57), 28, True, True, False),
    ("55090013f1", (21, 52, 36, 68), 0, False, False, True),
    ("550800148f", (21, 52, 36, 68), 0, False, False, True),
    ("550800148f", (21, 52, 36, 68), 14, False, False, False),   # RX09: RX00 + cold_a1
]
cold = [False] * 9 + [True]
for receiver, (row, want) in enumerate(zip(rows, expected)):
    high, low, count, listen, grid, reconnect, cold_a1 = row
    assert (cold_a1 == "true") == cold[receiver], (receiver, cold_a1)
    addr = [0x55, int(high, 16), 0, int(low, 16)]
    crc = 0
    for byte in addr:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ (0x07 if crc & 0x80 else 0)) & 0xff
    total = sum(addr[1:]) & 0xff
    channels = tuple(hop[total % 5][i] for i in order[total & 3])
    got = (bytes(addr + [crc]).hex(), channels, int(count),
           listen == "true", grid == "true", reconnect == "true")
    assert got == want, (receiver, got, want)
    print(f"RX{receiver:02d}: {got[0]} row={total % 5} selector={total & 3} hops={channels} A1={count}")
