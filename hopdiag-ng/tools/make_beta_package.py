#!/usr/bin/env python3
"""Builds the beta zip from the files tracked by git (clean tree), with SHA256SUMS.   make_beta_package.py OUT_DIR"""
import hashlib
import os
import subprocess
import sys
import zipfile
from corpus_sources import manifest, external_payload_sources, verified_bytes

R = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
V = "0.5.2-candidate"
KEEP = ("requirements-test.txt", "app/", "corpus/", "tests/fixtures/historical_xn297dump/", "host/", "sim/", "docs/beta/", "docs/hardware/", "docs/contract/", "docs/upstream/", "docs/contributors/", "docs/PASSIVE_DISCOVERY.md", "firmware/irx4_rx/", "tests/acceptance_corpus/20261218/",
        "tools/", "profiles/", "schema/", "tests/fixtures/encoding_vectors/", "firmware/hdng.c", "firmware/hdng.h",
        "firmware/hd_rf_xn297_mpm.h", "docs/TX_HANDOFF.md", "docs/TX_OFFLINE_API.md", "Start-HOPDIAG-NG.cmd", "Check-Hardware.cmd", "THIRD_PARTY.md", "results/irx4_candidate_20261219/")
DROP = ("host/tests/", "host/third_party/grok_4eb1dee/", "firmware/irx4_rx/bin/")   # no obsolete / withdrawn images
KEEP_TESTS = ("host/tests/test_irx4", "host/tests/test_collections", "host/tests/test_app_gui", "host/tests/test_hypotheses", "host/tests/data/hypotheses/", "host/tests/test_mpmv2_session", "host/tests/test_identify", "host/tests/test_transition_controls", "host/tests/test_vendored_mpmv2", "host/tests/test_contract_envelope", "host/tests/test_followup", "host/tests/test_tx_followup_interop",
              "host/tests/test_tx_qa_contract", "host/tests/test_rx_tx_bridge", "host/tests/test_protocol_spec", "host/tests/test_historical_tx_assessment",
              "host/tests/test_rx_build_inspection", "host/tests/test_payload_replay", "host/tests/test_runner_handles", "host/tests/test_caps3", "host/tests/test_import_sniffer_web", "host/tests/test_contributor_readiness")
# the package is a pre-hardware candidate, not a beta
out = sys.argv[1]
os.makedirs(out, exist_ok=True)
files = subprocess.run(["git", "ls-files"], cwd=R, capture_output=True, text=True, check=True).stdout.split("\n")
files = [f for f in files if f and f.startswith(KEEP) and (not f.startswith(DROP) or f.startswith(KEEP_TESTS))]
name = "hopdiag-ng-collections-%s" % V
zp = os.path.join(out, name + ".zip")
sums = []
with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
    for f in sorted(files):
        data = open(os.path.join(R, f), "rb").read()
        zi = zipfile.ZipInfo("%s/%s" % (name, f), date_time=(2026, 12, 19, 0, 0, 0))
        zi.compress_type = zipfile.ZIP_DEFLATED
        zi.external_attr = 0o644 << 16
        z.writestr(zi, data)
        sums.append("%s  %s" % (hashlib.sha256(data).hexdigest(), f))
    for item in external_payload_sources(manifest()):
        f = "corpus/portable_sources/" + item["path"]
        data = verified_bytes(item)
        zi = zipfile.ZipInfo("%s/%s" % (name, f), date_time=(2026, 12, 19, 0, 0, 0))
        zi.compress_type = zipfile.ZIP_DEFLATED
        zi.external_attr = 0o644 << 16
        z.writestr(zi, data)
        sums.append("%s  %s" % (hashlib.sha256(data).hexdigest(), f))
    for extra, text in (("SHA256SUMS.txt", "\n".join(sums) + "\n"), ("LICENSE", open(os.path.join(R, "..", "LICENSE"), encoding="utf-8").read())):
        zi = zipfile.ZipInfo("%s/%s" % (name, extra), date_time=(2026, 12, 19, 0, 0, 0))
        zi.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(zi, text)
h = hashlib.sha256(open(zp, "rb").read()).hexdigest()
open(os.path.join(out, "SHA256SUMS.txt"), "w").write("%s  %s.zip\n" % (h, name))
print("%s  %s.zip  (%d files, %d bytes)" % (h, name, len(files), os.path.getsize(zp)))
