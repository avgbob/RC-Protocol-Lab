#!/usr/bin/env python3
"""Runs the beta's test set and writes one line per test.   run_beta_tests.py [--out FILE] [--quick]
Tests that need the pinned mpm-v2 checkout (the earlier dongle instrument) run only when MPMV2_DIR is set.
Five F35-engine tests need host binaries built from the production driver and are listed as not run."""
import os
import subprocess
import sys
import time

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
T = os.path.join(R, "host", "tests")
BETA = ["test_irx4_link", "test_irx4_firmware_sim", "test_irx4_families", "test_report_defects", "test_collections", "test_collections_replay", "test_app_gui", "test_hypotheses", "test_identify", "test_transition_controls", "test_vendored_mpmv2", "test_contract_envelope", "test_mpmv2_session", "test_followup", "test_runner_handles", "test_caps3", "test_import_sniffer_web", "test_contributor_readiness", "test_import_provenance", "test_irx4_cyrf_dsmbind", "test_capture_check", "test_contrib_page", "test_autoloop", "test_c1_xn297_collection", "test_irx4_nonvirtual", "test_irx4_modulebay", "test_c1_hw_xn297_acceptance", "test_c1_hw_s03", "test_contrib_recorder", "test_contrib_evidence_only", "test_c1_hw_p050", "test_contrib_scan", "test_irx4_continuous", "test_frame_classes", "test_c1_hw_p051", "test_c1_hw_p052", "test_c1_hw_p51", "test_family_models"]
CORE = ["test_real_corpus_manifest", "test_import_real_dumps", "test_byte_roles", "test_capture_analysis", "test_channel_confidence", "test_channel_confidence_corpus",
        "test_emitters_synthetic", "test_encoding_vectors", "test_fec_corpus", "test_hw_fixtures", "test_hw_forensics",
        "test_instruments", "test_live_blind1_replay", "test_rx_identity", "test_tx_profile", "test_verify_ota"]
TX = ["test_tx_qa_contract", "test_payload_replay", "test_protocol_spec_schema", "test_historical_tx_assessment", "test_rx_build_inspection",
      "test_tx_followup_interop", "test_followup_improvement"]
# tests that need a locally built offline TX harness: run when its path is given
#   HDNG_UNIT_HOST=<unit_host>         test_rx_tx_bridge
#   HDNG_TX_BUILD=<build directory>    test_protocol_spec (directory from tools/build_tx_offline.py --mpmv2, MSVC)
WITH_ARG = {"test_rx_tx_bridge": "HDNG_UNIT_HOST", "test_protocol_spec": "HDNG_TX_BUILD"}
MPM = ["test_blind_staged_sim", "test_mpm_bench_capture", "test_mpmv2_pty", "test_passive_unseen_sim", "test_xn297_py"]
NEED_BIN = ["test_auto_blind_sim", "test_blind_sim", "test_discovery", "test_engine", "test_hdng_auto_cli"]
SLOW = {"test_fec_corpus", "test_emitters_synthetic", "test_live_blind1_replay", "test_blind_staged_sim", "test_passive_unseen_sim"}
quick = "--quick" in sys.argv
out = open(sys.argv[sys.argv.index("--out") + 1], "w") if "--out" in sys.argv else None
tx_acceptance = "--tx-acceptance" in sys.argv
if tx_acceptance:
    import jsonschema  # required; see requirements-test.txt
    missing = [v for v in WITH_ARG.values() if not os.environ.get(v)]
    if missing:
        raise SystemExit("Required offline build paths missing: " + ", ".join(missing))
    todo = ["test_contract_envelope"] + TX + list(WITH_ARG)
else:
    todo = BETA + CORE + TX + [t for t, v in WITH_ARG.items() if os.environ.get(v)] + (MPM if os.environ.get("MPMV2_DIR") else [])
bad = 0


def say(s):
    print(s, flush=True)
    if out:
        out.write(s + "\n")
        out.flush()


for t in todo:
    if quick and t in SLOW:
        say("SKIP  (slow, --quick)      %s" % t)
        continue
    t0 = time.time()
    args = [os.environ[WITH_ARG[t]]] if t in WITH_ARG else []
    if tx_acceptance and t == "test_contract_envelope" and not hasattr(os, "openpty"):
        args.append("--projection-only")
        say("NOTE  observation schema projection; full PTY integration requires POSIX")
    p = subprocess.run([sys.executable, os.path.join(T, t + ".py")] + args,
                       capture_output=True, text=True, timeout=3000)
    last = (p.stdout.strip().splitlines() or [""])[-1][:70]
    st = "PASS" if p.returncode == 0 and "SKIPPED" not in last else "SKIP" if p.returncode == 0 else "FAIL"
    bad += st == "FAIL" or (tx_acceptance and st == "SKIP")
    say("%-5s %4ds  %-34s %s" % (st, time.time() - t0, t, last))
    if st == "FAIL" and p.stderr:
        say(p.stderr.strip())
if tx_acceptance:
    say("FAILED: %d" % bad)
    sys.exit(1 if bad else 0)
p = subprocess.run([sys.executable, os.path.join(R, "app", "hdng_app.py"), "--self-test"], capture_output=True, text=True, timeout=900)
say("%-5s        %-34s %s" % ("PASS" if p.returncode == 0 else "FAIL", "application self-test", p.stdout.strip().splitlines()[-1]))
bad += p.returncode != 0
if not os.environ.get("MPMV2_DIR"):
    for t in MPM:
        say("NOTRUN (needs MPMV2_DIR)   %s" % t)
for t, v in WITH_ARG.items():
    if not os.environ.get(v):
        say("NOTRUN (needs %s)   %s" % (v, t))
for t in NEED_BIN:
    say("NOTRUN (needs F35 driver host binary)   %s" % t)
say("NOTE  test_irx4_heldout is a pre-registered evaluation, not a pass/fail gate: see results/irx4_candidate_20261219/")
say("FAILED: %d" % bad)
sys.exit(1 if bad else 0)
