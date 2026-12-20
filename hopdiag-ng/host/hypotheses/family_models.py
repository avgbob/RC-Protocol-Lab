"""Protocol-family models: the identity -> address and identity -> hop-channel calculations of validated MULTI-Module
implementations, used as TESTABLE predictions during discovery, never as facts.

A model takes what was measured (bind payloads of a transmitter's identity, a validated operational address) and
returns a prediction: the operational address it implies and the channels the link should use. Every prediction
carries its own consistency checks (a check byte that must match, a payload shape) and its source. The discovery
engine captures the predicted channels first and accepts a prediction only when the measurements confirm it; a model
that does not fit, or a prediction the air does not confirm, leaves the general discovery to do its work.

The engine itself holds no family value: all of it is here, one class per family, with its source."""
from __future__ import annotations


def _crc8(data, poly=0x07):
    c = 0
    for b in data:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ poly) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


# the SGF22 hop table (MULTI SGF22_nrf24l01.ino: SGF22_set_hops); a row is chosen by an 8-bit sum % 5
SGF22_HOP = ((0x0C, 0x2A, 0x1B, 0x39), (0x0F, 0x2D, 0x1E, 0x3D), (0x12, 0x31, 0x21, 0x41),
             (0x15, 0x34, 0x24, 0x44), (0x18, 0x37, 0x27, 0x47))


class SgfV13Identity:
    """SGF22 family with a 3-byte identity (the F35-derived model of the V13 implementation).
    Source: avgbob/DIY-Multiprotocol-TX-Module commit 0030585a9302fcad39c986c70af89b88bbd3eb58,
    Multiprotocol/SGF22_nrf24l01.ino: F35_initialize_identity(), F35_set_hops(), SGF22_set_hops().
      - bind payloads: 8 bytes, type byte A0 / A1, the identity ID0 ID1 ID2 at bytes 5..7;
      - operational address: 55 ID0 ID1 ID2 CRC8 (polynomial 0x07, initial 0, over the first four bytes);
      - s = (ID0 + ID1 + ID2) & 0xFF; operational channels = row s % 5 of the SGF22 hop table (channel MEMBERSHIP).
    The source also orders the row by s & 3 (traversal order). Prior research rates that order less certain than the
    membership, so it is returned apart as a hypothesis and never used to judge the prediction."""
    name = "sgf22-v13-identity"
    ORDER = ((0, 1, 2, 3), (0, 3, 1, 2), (0, 2, 1, 3), (0, 3, 2, 1))

    def _predict(self, ident, src, checks):
        s = sum(ident) & 0xFF
        row = list(SGF22_HOP[s % 5])
        addr = bytes([0x55]) + bytes(ident)
        addr += bytes([_crc8(addr)])
        return {"model": self.name, "from": src, "identity": bytes(ident).hex(), "operational_address": addr.hex(),
                "channels": row, "sum": s, "row": s % 5,
                "traversal_order_hypothesis": {"order": [row[i] for i in self.ORDER[s & 3]], "rule": "s & 3",
                                               "status": "less certain than the membership; not used to confirm"},
                "checks": checks, "source": "avgbob/DIY-Multiprotocol-TX-Module 0030585a SGF22_nrf24l01.ino"}

    def from_bind(self, payload):
        p = bytes(payload)
        if len(p) != 8 or p[0] not in (0xA0, 0xA1):
            return None
        return self._predict(p[5:8], "bind payload %s" % p.hex(), {"payload": "8 bytes, A0/A1 type byte"})

    def from_address(self, address_hex):
        a = bytes.fromhex(address_hex)
        if len(a) != 5 or a[0] != 0x55 or _crc8(a[:4]) != a[4]:
            return None                      # address structure / CRC8 do not match: not this family
        return self._predict(a[1:4], "operational address %s" % address_hex,
                             {"address": "55 prefix and CRC-8 (poly 0x07, init 0) check byte match (chance 1/65536)"})


class SgfClassic:
    """SGF22 family, classic sub-types (NOT the 3-byte identity model above, whose two-byte predecessor is obsolete for
    it) (12-byte payloads, fixed address, the identity in payload bytes 2..3; hop row =
    (id2 + id3) % 5 of the SGF22 table, table order). Source: MULTI SGF22_nrf24l01.ino SGF22_initialize_txid /
    SGF22_send_packet (pascallanger/DIY-Multiprotocol-TX-Module)."""
    name = "sgf22-classic"

    def from_bind(self, payload):
        p = bytes(payload)
        if len(p) != 12 or p[10:12] != b"\xaa\x55" or p[0] not in (0x5B, 0x5E, 0x61, 0xC5):
            return None
        return {"model": self.name, "from": "bind payload %s" % p.hex(), "identity": p[2:4].hex(),
                "operational_address": None, "channels": list(SGF22_HOP[(p[2] + p[3]) % 5]),
                "checks": {"payload": "12 bytes, bind marker AA 55"}}

    def from_address(self, address_hex):
        return None


MODELS = [SgfV13Identity(), SgfClassic()]


def predict(bind_payloads=(), address=None):
    """every model's prediction from the measured bind payloads and / or operational address, without duplicates"""
    out, seen = [], set()
    for m in MODELS:
        cands = [m.from_bind(p) for p in bind_payloads] + ([m.from_address(address)] if address else [])
        for c in cands:
            if c and (c["model"], tuple(c["channels"]), c["operational_address"]) not in seen:
                seen.add((c["model"], tuple(c["channels"]), c["operational_address"]))
                out.append(c)
    return out
