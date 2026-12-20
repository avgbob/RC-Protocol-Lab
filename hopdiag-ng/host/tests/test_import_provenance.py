"""An imported file's provenance comes from the importer's declaration (Grok cfa5d7d, ACC-09/11): SIMULATED when declared,
RECORDED-but-undeclared otherwise, and an invalid declaration is refused."""
import os, sys, tempfile
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("hdcoll", "imports", "passive", "hypotheses", "instruments"):
    sys.path.insert(0, os.path.join(H, d))
import store, flow, derive, contract  # noqa: E402

DUMP = "XN297 dump, address length=5, bitrate=250K\n" + "".join(
    "RX on channel: %d, Time: %dus P: 80 80 00 80 B1 29 B2 82 40 40 40 00 00 00 %02X %02X\n" % (69, 5000, i, (0x4E + i) & 0xFF)
    for i in range(40))
fails = 0
def check(c, m):
    global fails
    print(("ok   " if c else "FAIL ") + m); fails += 0 if c else 1

with tempfile.TemporaryDirectory() as t:
    f = os.path.join(t, "d.txt"); open(f, "w").write(DUMP)
    c = store.Store(os.path.join(t, "s")).create("prov")
    s1 = flow.import_dump(c, f, provenance="SIMULATED")
    check(derive.provenance(s1)[0] == "SIMULATED", "declared SIMULATED -> SIMULATED")
    cid = s1.captures()[0]["id"] if hasattr(s1, "captures") and s1.captures() else None
    if cid:
        env = contract.envelopes(s1, cid) if hasattr(contract, "envelopes") else None
        if env:
            check(all(e.get("provenance") == "SIMULATED" for e in (env if isinstance(env, list) else env[0])), "envelopes SIMULATED")
    s2 = flow.import_dump(c, f)
    p2 = derive.provenance(s2)
    check(p2[0] == "RECORDED" and "did not declare" in p2[1], "undeclared -> RECORDED, stated as undeclared")
    s3 = flow.import_dump(c, f, provenance="recorded")
    check(derive.provenance(s3)[0] == "RECORDED" and "did not declare" not in derive.provenance(s3)[1], "declared RECORDED")
    try:
        flow.import_dump(c, f, provenance="HARDWARE-VALIDATED"); check(False, "invalid declaration refused")
    except ValueError:
        check(True, "invalid declaration refused")
print("FAILURES: %d" % fails); sys.exit(1 if fails else 0)
