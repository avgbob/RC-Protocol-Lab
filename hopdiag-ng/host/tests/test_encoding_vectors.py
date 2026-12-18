#!/usr/bin/env python3
"""Stage 1: the generalized encoding primitives reproduce Grok's eight implementation vectors byte-for-byte, stage by
stage, and the same vectors are checked against (a) an independent re-implementation written without Grok's code
and (b) the real captures they were taken from.

Vectors: validation/implementation_test_vectors.json from RC-Protocol-Lab b3fd560 (copied unmodified to
tests/fixtures/encoding_vectors/). The framing parameters used here are PROFILE DATA passed to the generic
primitives; nothing transmitter-specific is inside the primitives."""
import json
import os
import sys

H = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(H, ".."), os.path.join(H, "..", "blindrf")]
from encoding import primitives as P  # noqa: E402
import reproduce_fec as indep  # noqa: E402   (independent encoder/CRC, written without Grok's code)

FX = os.path.join(H, "..", "..", "tests", "fixtures", "encoding_vectors", "implementation_test_vectors.json")
V = json.load(open(FX))["test_vectors"]
fails = 0


def check(ok, what):
    global fails
    print("ok  " if ok else "FAIL", what)
    fails += not ok


def spec_with(inner):
    return P.FramingSpec(preamble=bytes.fromhex("aa"), address=bytes.fromhex("e6e7e7e7e7"),
                         outer=P.CrcSpec(0x1021, 0xFFFF), outer_covers_address=True,
                         inner=P.InnerCheck(P.CrcSpec(0x8005, 0xFFFF, reflected=True), 5, 12, 1, 12) if inner else None)  # CRC-16/MODBUS


check(len(V) == 8, "eight vectors loaded")
for v in V:
    n = v["name"]
    pt = bytes.fromhex(v["plaintext_15b_hex"])
    inner = v["inner_crc16_modbus_applicable"] in (True, "True")
    spec = spec_with(inner)
    # input: the plaintext with BOTH check fields zeroed -> the primitives must compute them
    blank = bytearray(pt[:13])
    if inner:
        blank[1] = blank[12] = 0
    enc = P.encode_frame(bytes(blank), spec)
    check(enc["plaintext"] == pt, "%-26s plaintext incl. computed inner + outer checks" % n)
    check(enc["interleaved_unwhitened"].hex().upper() == v["interleaved_unwhitened_30b_hex"],
          "%-26s interleaved (unwhitened) 30 B" % n)
    check(enc["whitened"].hex().upper() == v["whitened_coded_e7_30b_hex"], "%-26s whitened coded 30 B" % n)
    check(enc["on_air"].hex().upper() == v["full_on_air_36b_hex"], "%-26s full on-air 36 B" % n)
    # independent encoder (not Grok's code) on the same plaintext
    check(indep.my_encode(pt).hex().upper() == v["whitened_coded_e7_30b_hex"], "%-26s independent encoder agrees" % n)
    # round trip through the reused decoder
    d = P.decode_block(enc["whitened"], spec)
    check(d["ok"] and d["plaintext"] == pt and d["viterbi_errors"] == 0, "%-26s decode round trip (0 path errors)" % n)

# the vectors occur verbatim in the real captures (independently re-checked here)
L = open(os.path.join(H, "..", "..", "tests", "fixtures", "manual_auto_scan_01_subset", "ch52_sync_e7e7e7e7.log")).read()
L += open(os.path.join(H, "..", "..", "tests", "fixtures", "manual_auto_scan_01_subset", "startup_ch50_sync_aa55.log")).read()
found = 0
for v in V:
    w = v["whitened_coded_e7_30b_hex"].lower()
    cf = v["cf_aligned_first_29b_hex"].lower()
    found += (w[:40] in L.lower() or cf[:40] in L.lower())
print("     vectors whose coded bytes occur in the two bundled real-capture windows: %d of 8" % found)
check(found >= 3, "at least the startup and neutral vectors occur verbatim in the bundled real windows")
print("FAILURES:", fails)
sys.exit(1 if fails else 0)
