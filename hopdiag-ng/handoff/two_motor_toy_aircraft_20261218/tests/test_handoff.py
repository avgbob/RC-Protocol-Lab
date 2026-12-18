#!/usr/bin/env python3
"""Host-side encoder/decoder and claim tests for the handoff package (no radio, no firmware).

  python tests/test_handoff.py        (from the package folder, inside the repository)

Each test names the HANDOFF.md claim it checks."""
import hashlib
import json
import os
import sys
import unittest

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.join(PKG, "..", "..")
sys.path[:0] = [PKG, os.path.join(REPO, "host", "encoding"), os.path.join(REPO, "host", "third_party")]
import codec as C  # noqa: E402

def ld(p):
    with open(os.path.join(PKG, p), encoding="utf-8") as fh:
        return json.load(fh)
FR = ld("evidence/observed_frames.json")["frames"]
VEC = ld("vectors/reference_vectors.json")["vectors"]
H = bytes.fromhex


def frames(kind=None):
    return [f for f in FR if kind is None or f["kind"] == kind]


class Codec(unittest.TestCase):
    def test_c1_reference_vectors_encode(self):            # claim 2.1-2.3
        for v in VEC:
            pt = H(v["plaintext_15b_hex"])
            self.assertEqual(C.encode_block(pt).hex().upper(), v["coded_30b_hex"], v["name"])
            self.assertEqual(C.on_air(pt).hex().upper(), v["on_air_36b_hex"], v["name"])

    def test_c2_reference_vectors_decode(self):
        for v in VEC:
            pt, err, ok = C.decode_block(H(v["coded_30b_hex"]))
            self.assertEqual((pt.hex().upper(), err, ok), (v["plaintext_15b_hex"], 0, True), v["name"])

    def test_c3_every_captured_frame_reencodes_byte_identical(self):   # claim 2.3, all 448 distinct frames
        for f in FR:
            self.assertEqual(C.encode_block(H(f["plaintext"])).hex().upper(), f["captured_block_hex"])

    def test_c4_decoder_corrects_errors(self):
        rng = __import__("random").Random(7)
        for f in FR[:60]:
            blk = bytearray(H(f["captured_block_hex"]))
            for _ in range(2):                              # two separated single-bit errors
                k = rng.randrange(0, 120)
                blk[k // 8 + (0 if k < 60 else 8)] ^= 1 << (k % 8)
            pt, err, ok = C.decode_block(bytes(blk))
            self.assertTrue(ok and pt.hex().upper() == f["plaintext"] and err >= 1)

    def test_c5_cross_implementation_agreement(self):     # independent codec vs repository codec vs Grok decoder
        import primitives as P
        spec = P.FramingSpec(preamble=H("AA"), address=H("E6E7E7E7E7"), outer=P.CrcSpec(0x1021, 0xFFFF, False))
        for f in FR:
            pt = H(f["plaintext"])
            r = P.encode_frame(pt[:13], spec)
            self.assertEqual(r["whitened"], C.encode_block(pt))
            d = P.decode_block(r["whitened"], spec)
            self.assertTrue(d["ok"] and d["plaintext"] == pt)


class Checks(unittest.TestCase):
    def test_k1_outer_crc_all_frames(self):               # claim 3.1
        for f in FR:
            pt = H(f["plaintext"])
            self.assertEqual(C.outer_check(pt[:13]), pt[13:15])

    def test_k2_outer_crc_effective_init_without_address(self):
        for f in FR[:50]:
            pt = H(f["plaintext"])
            self.assertEqual(C.crc16_ccitt(pt[:13], init=0x130F), pt[13] << 8 | pt[14])

    def test_k3_inner_modbus_on_every_transmitter_frame(self):   # claim 3.2
        tx = [f for f in FR if f["kind"] != "receiver"]
        self.assertGreater(len(tx), 400)
        for f in tx:
            pt = H(f["plaintext"])
            self.assertEqual(C.crc16_modbus(pt[5:12]), pt[1] << 8 | pt[12])

    def test_k4_receiver_additive_check(self):            # claim 3.3, three receivers
        rx = frames("receiver")
        self.assertEqual(sorted(f["plaintext"][6:12] for f in rx), ["63E1E7", "7825AB", "FDB451"])
        for f in rx:
            pt = H(f["plaintext"])
            self.assertEqual(C.receiver_additive(pt), pt[6])
            self.assertEqual(pt[7:13], bytes(6))
            self.assertNotEqual(C.crc16_modbus(pt[5:12]), pt[1] << 8 | pt[12])   # receiver frames carry no inner CRC

    def test_k5_builders_reproduce_captures(self):
        F = {f["plaintext"] for f in FR}
        self.assertIn(C.receiver_frame(H("FDB451")).hex().upper(), F)
        self.assertIn(C.tx_bind_frame(H("1AFD28"), bytes([52, 55, 77, 81]), H("EDEDED")).hex().upper(), F)
        self.assertIn(C.tx_bind_frame(H("43446B"), bytes([51, 54, 76, 80]), H("63E1E7")).hex().upper(), F)
        self.assertIn(C.tx_operational_frame(H("85C53D"), 0xFD, 0x80, 0x80, 0xF3).hex().upper(), F)
        self.assertIn(C.tx_operational_frame(H("17B179"), 0x59, 0x80, 0x80, 0x80).hex().upper(), F)


class Relations(unittest.TestCase):
    PAIRS = [("22E456", "63E1E7", "85C53D"), ("1AFD28", "FDB451", "17B179")]

    def observed_ids(self):
        return {f["fields"]["pt2_4"] for f in frames("tx_operational")}

    def test_r1_operational_id_bytewise_sum(self):        # claim 4.1, two independent pairings
        for tx, rx, op in self.PAIRS:
            self.assertEqual(C.operational_id(H(tx), H(rx)).hex().upper(), op)
            self.assertIn(op, self.observed_ids())

    def test_r2_competing_models_refuted(self):           # claim 4.1: 24-bit add with carry, XOR
        for tx, rx, op in self.PAIRS:
            t, r = int(tx, 16), int(rx, 16)
            self.assertNotEqual("%06X" % ((t + r) & 0xFFFFFF), op)
            self.assertNotEqual("%06X" % (t ^ r), op)
        # little-endian carry on pairing 1 gives the same as big-endian here (86C63D) - also refuted
        self.assertEqual("%06X" % ((0x22E456 + 0x63E1E7) & 0xFFFFFF), "86C63D")

    def test_r3_operational_ids_only_known(self):
        self.assertEqual(self.observed_ids(), {"85C53D", "17B179"})

    def test_r4_receiver_id_independent_of_transmitter(self):    # claim 4.2: 63E1E7 paired with TX1 and TX2
        paired = {f["fields"]["pt2_4"]: f["fields"]["pt9_11"] for f in frames("tx_bind_paired")}
        self.assertEqual(paired, {"22E456": "63E1E7", "43446B": "63E1E7"})

    def test_r5_channel_tables_same_offsets(self):        # claim 4.3
        tabs = {tuple(f["fields"]["pt5_8"]) for f in FR if f["kind"].startswith("tx_bind")}
        self.assertEqual(tabs, {(52, 55, 77, 81), (51, 54, 76, 80)})
        offs = {tuple(x - t[0] for x in t) for t in tabs}
        self.assertEqual(offs, {(0, 3, 25, 29)})

    def test_r6_operational_constant_bytes(self):         # claim 2.4: pt6, pt7 constant; tail mostly 002060
        ops = frames("tx_operational")
        self.assertEqual({tuple(f["fields"]["pt5_8"][1:3]) for f in ops}, {(128, 128)})
        tails = {}
        for f in ops:
            tails[f["fields"]["pt9_11"]] = tails.get(f["fields"]["pt9_11"], 0) + f["count"]
        self.assertEqual(set(tails), {"002060", "0020A0", "001F60"})
        self.assertGreater(tails["002060"] / sum(tails.values()), 0.98)


class Predictions(unittest.TestCase):
    def test_p1_rx3_frozen_prediction(self):               # section 5, P1/P2
        frozen = "99C71625A188AD4C4D432B27069162502ABEB41BB6B05DF1E69A3C839A4F"
        rx3 = [f for f in frames("receiver") if "FDB451" in f["plaintext"]][0]
        self.assertEqual(rx3["captured_block_hex"], frozen)
        self.assertEqual(rx3["plaintext"][12:14], "AA")          # additive check predicted in advance
        self.assertEqual("%06X" % int(bytes((o - t) & 0xFF for o, t in zip(H("17B179"), H("1AFD28"))).hex(), 16), "FDB451")

    def test_p2_open_predictions_are_untested(self):      # section 5, P5/P6 remain open
        ids = {f["fields"]["pt2_4"] for f in frames("tx_operational")}
        self.assertNotIn("A62552", ids)
        self.assertNotIn("BB6916", ids)
        self.assertEqual(C.operational_id(H("43446B"), H("63E1E7")).hex().upper(), "A62552")
        self.assertEqual(C.operational_id(H("43446B"), H("7825AB")).hex().upper(), "BB6916")


class Provenance(unittest.TestCase):
    def test_v1_sources_exist_and_hash(self):
        import gzip
        for s in ld("evidence/sources.json")["sources"]:
            p = os.path.join(REPO, s["path"])
            with open(p, "rb") as fh:
                raw = fh.read()
            data = gzip.decompress(raw) if p.endswith(".gz") else raw
            self.assertIn(s["sha256_content"], (hashlib.sha256(data).hexdigest(), hashlib.sha256(raw).hexdigest()), s["id"])

    def test_v2_every_claim_has_evidence(self):
        prov = ld("provenance.json")["claims"]
        known = {s["id"] for s in ld("evidence/sources.json")["sources"]}
        for c in prov:
            self.assertIn(c["status"], ("CONFIRMED", "INFERRED", "UNRESOLVED"))
            self.assertTrue(c["evidence"], c["id"])
            for e in c["evidence"]:
                if "capture" in e:
                    self.assertIn(e["capture"], known, (c["id"], e))


if __name__ == "__main__":
    unittest.main(verbosity=1)
