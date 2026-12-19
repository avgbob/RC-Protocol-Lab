#!/usr/bin/env python3
"""Real frozen evidence -> protocol assessment -> existing codec/scheduler round-trip.

Usage: test_protocol_spec.py BUILD_DIRECTORY [EXAMPLE_OUTPUT_DIRECTORY]
The build directory is produced by tools/build_tx_offline.py with --mpmv2.
"""
import copy
import ctypes
import json
from pathlib import Path
import subprocess
import sys
import tempfile

if len(sys.argv) < 2:
    raise SystemExit(f"Usage: {Path(__file__).name} BUILD_DIRECTORY; see docs/TX_OFFLINE_API.md")

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "host/hdcoll"), str(ROOT / "host/tx"), str(ROOT / "host/imports"),
                str(ROOT / "host/xn297probe"), str(ROOT / "host/passive"), str(ROOT / "tools")]
import bridge
import protocol_spec as spec
import api as tx_api
import store
import runner
import flow
import engine
import xn297probe as codec
import xn297_py as blind_decoder
import inspect_irx4_image as firmware

build = Path(sys.argv[1]).resolve()
manifest = json.loads((build / "manifest.json").read_text(encoding="utf-8"))
assert manifest["hardware_tx_enabled"] is False
assert all(bridge.sha((build / name).read_bytes()) == digest for name, digest in manifest["artifacts"].items())
codec._L = ctypes.CDLL(str(build / "libxn297probe.dll"))
codec._L.xp_encode.restype = ctypes.c_int
codec._L.xp_probe.restype = ctypes.c_int
codec.BACKEND = "frame.c"
collection = store.Store(tempfile.mkdtemp(prefix="hdng_protocol_spec_")).create("Protocol compiler regression", controls=[("throttle", "oneway"), ("steering", "centred")])
examples = {}

# Imported payloads: independent discovery, explicit source-profile choice, no guessing.
from corpus_sources import manifest as load_manifest, verified_bytes
source_items = load_manifest()["items"]
f35_item = next(i for i in source_items if i["path"].endswith("1231_36495742_TX1_080092_XN297Dump_AUTO_2026-10-02.1.txt"))
f35_path = Path(tempfile.mkdtemp(prefix="hdng_historical_input_")) / "historical_input.txt"
f35_path.write_bytes(verified_bytes(f35_item))
sources = {
    "f35_v13": f35_path,
    "sgf22_f22": ROOT / "tests/fixtures/historical_xn297dump/542_hexwell_GiornoMessed_AUTO_dump.txt",
}
for selected, path in sources.items():
    rx = flow.import_dump(collection, str(path), user_labels="Bayang")
    analysis = Path(rx.latest_analysis()).name
    report = spec.assess(rx, analysis, selected)
    assert spec.validate(report) and report["decision"] == "source-regression-only" and report["candidate"] is None
    assert report["source"]["evidence_level"] == "payload" and report["identification"]["unknown_alternative"]
    assert report["hardware_capability"]["status"] == "unvalidated"
    assert {"framing", "check_coverage", "fields", "timing"} <= {m["property"] for m in report["missing_information"] if "offline-candidate" in m["blocks"]}
    assert all(m["capture_request"]["active"] is False and m["capture_request"]["acquisition"]["params"] == {} for m in report["missing_information"])
    # Source-only VM profile is compiled independently of the imported observations.
    expectation, blob = spec.source_profile(selected)
    assert blob == (build / (selected + ".hdp")).read_bytes()
    print(selected, "recorded-payload assessment:", report["decision"], "alternatives", len(report["identification"]["consistent"]),
          "missing", len(report["missing_information"]))
    examples[selected] = report

# Existing source-derived scheduler + XN297 TX encoder -> actual discovery decoder.
for selected, sub, ident, throttle_pos in [("f35_v13", 5, "000008B1", 1), ("sgf22_f22", 0, "00002F6A", 4), ("sgf22_j20", 2, "00002F6A", 4)]:
    args = [str(build / "engine_host.exe"), str(build / (selected + ".hdp")), str(sub), ident, "0", "80", "0", "0", "-1", "0", "0"]
    first = subprocess.run(args, capture_output=True, text=True, check=True)
    second = subprocess.run(args, capture_output=True, text=True, check=True)
    assert first.stdout == second.stdout and "faults=0" in first.stderr and "motor_nonsafe=0" in first.stderr
    addr, channel, cfg, last = None, None, None, None
    frames = []
    pid = 0
    for line in first.stdout.splitlines():
        words = line.split()
        kind = words[1]
        if kind == "CFG":
            cfg = int(words[2])
        elif kind == "TXADDR":
            addr = bytes.fromhex("".join(words[2:]))
        elif kind == "RFCH":
            channel = int(words[2])
        elif kind in ("TX", "TXE"):
            enhanced = kind == "TXE"
            assert not enhanced or words[2] == "0"
            payload = bytes.fromhex("".join(words[3 if enhanced else 2:]))
            assert cfg & 1 and addr is not None and channel is not None and payload[throttle_pos] == 0
            air = codec.encode(addr, enhanced, bool(cfg & 2), payload, pid=pid)
            pid = (pid + 1) % 4
            last = (payload, addr, enhanced, air)
        elif kind == "RESEND":
            assert last is not None
        else:
            continue
        if kind in ("TX", "TXE", "RESEND"):
            payload, address, enhanced, air = last
            compare = lambda m: m["addr"] == address.hex() and m["enhanced"] == enhanced and m["payload"] == payload.hex()
            assert any(compare(m) for m in codec.probe(air)) and any(compare(m) for m in blind_decoder.probe(air))
            frames.append({"at_us": int(words[0]), "ch": channel, "payload_hex": payload.hex(), "coded_hex": air.hex()})
    assert frames
    print(selected, "source-only simulated sends/resends decoded:", len(frames))

# Independently recovered real raw evidence -> reviewed KF8XX candidate -> VM -> discovery decoder.
rx = collection.new_session("replay", {"kind": "replay", "corpus": "20261218"}, {"seconds": 4.0})
run = runner.Runner(rx, "replay", controls=[("throttle", "oneway"), ("steering", "centred")], seconds=4.0,
                    corpus=str(ROOT / "tests/acceptance_corpus/20261218"), auto_operator=True)
run.run()
assert run.status == "finished", run.error
analysis = Path(rx.latest_analysis())
report = tx_api.assess(rx, analysis.name, bridge.TEMPLATE)
assert report["decision"] == "offline-candidate-requires-review" and report["hardware_capability"]["status"] == "unsupported"
assert report["candidate"] and all("offline-candidate" not in m["blocks"] for m in report["missing_information"])
examples["kf8xx"] = report
prepared = tx_api.prepare_review(rx, analysis.name)
doc = prepared["handoff"]
for name, observation in doc["observations"].items():
    if name in report["observations"]:
        assert observation["status"] == report["observations"][name]["status"], name
approval = tx_api.approve_review(rx, analysis.name, doc, prepared["handoff_sha256"], "offline protocol regression", prepared["profile"], prepared["scope"])
tx, events = bridge.simulate(rx, analysis.name, doc, approval, build / "unit_host.exe")
service = tx_api.simulate_reviewed(rx, analysis.name, doc, approval, build / "unit_host.exe", slots=2)
assert service["frames"] == 2 and service["provenance"] == "SIMULATED" and not service["armed"]
# This is the discovery engine's actual Q8 decoder with the frozen framing cell,
# not a fresh blind discovery of an artificial transmitter.
cell = doc["observations"]["framing"]["value"]
observations = [{"data": bytes.fromhex(e["coded_hex"]), "_sync": "e7e7e7", "_aid": "SIMULATED", "ch": e["channel"], "t": e["at_us"]} for e in events]
recovered, quality = engine.Engine(object(), lambda *_: False).transfer(observations, cell)
profile, frame, evidence = bridge.reviewed_profile(rx, analysis.name, doc, approval)
assert len(recovered) == len(events) and all(r["plaintext"] == frame["plaintext"] for r in recovered)
print("KF8XX recorded replay -> reviewed source reuse -> VM -> Q8 discovery decoder:", quality["valid"], "frames")

# Additional frozen evidence can invalidate the prior candidate; no old approval carries over.
result = json.loads((analysis / "result.json").read_bytes())
next_id, directory = rx.new_analysis()
for finding in result["findings"]:
    if finding["id"] == "rate":
        finding["value"]["rate"] = 1000000
raw = json.dumps(result, sort_keys=True).encode()
(Path(directory) / "result.json").write_bytes(raw)
(Path(directory) / "result.sha256").write_text(bridge.sha(raw) + "  result.json\n", encoding="utf-8")
reassessed = tx_api.assess(rx, next_id, bridge.TEMPLATE, previous=report)
assert reassessed["decision"] == "blocked" and reassessed["candidate"] is None and reassessed["reassessment"]["previous_candidate_invalidated"]
assert reassessed["comparisons"][0]["property"] == "rate" and reassessed["comparisons"][0]["status"] == "contradicted"
# Several independent contradictions must all survive the diagnostic path.
for finding in result["findings"]:
    if finding["id"] == "framing":
        finding["value"]["coded_bytes"] = 28
    if finding["id"] == "timing":
        finding["value"]["revisit_us"] = 0
third_id, third_dir = rx.new_analysis()
raw = json.dumps(result, sort_keys=True).encode()
(Path(third_dir) / "result.json").write_bytes(raw)
(Path(third_dir) / "result.sha256").write_text(bridge.sha(raw) + "  result.json\n", encoding="utf-8")
multi = tx_api.assess(rx, third_id, bridge.TEMPLATE)
assert {"rate", "framing", "timing"} <= {c["property"] for c in multi["comparisons"] if c["status"] == "contradicted"}
assert {"rate", "framing", "timing"} <= {m["property"] for m in multi["missing_information"] if m["status"] == "contradicted"}
assert multi["candidate"] is None

assert any(m["property"] == "rate" and "offline-candidate" in m["blocks"] for m in reassessed["missing_information"])
print("Reassessment invalidates approved candidate after contradictory rate evidence")
# Validation refuses malformed contract values and active or hardcoded requests.
for mutate in (lambda r: r.update(armed=True), lambda r: r["observations"]["rate"].update(captures=[]),
               lambda r: r["missing_information"][0]["capture_request"]["acquisition"]["params"].update(ch=52),
               lambda r: r.update(hardware_capability={"status": "validated"})):
    invalid = copy.deepcopy(report)
    mutate(invalid)
    try:
        spec.validate(invalid)
    except bridge.Rejected:
        pass
    else:
        raise AssertionError("invalid contract accepted")
assert collection.verify()["ok"]
# Read-only firmware inspection uses real tracked images.
rx_bin = next((ROOT / "firmware/irx4_rx/bin").glob("*.bin"))
a = firmware.inspect(rx_bin)
assert a["signature"]["version"] == "00000000" and not a["flash_authorized"]
print("IRX4 image signature preflight verified; no images written or flashed")
if len(sys.argv) > 2:
    output = Path(sys.argv[2])
    output.mkdir(parents=True, exist_ok=False)
    for name, value in examples.items():
        (output / (name + ".example.json")).write_text(json.dumps(value, indent=2, sort_keys=True), encoding="utf-8")
print("PASS: protocol spec regression; collection", collection.dir)
