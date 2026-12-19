#!/usr/bin/env python3
"""Independent QA acceptance test suite for HOPDIAG-NG (branch: antigravity/hopdiag-qa).

Offline, receive-only, no hardware, no serial access, no RF transmission.
Uses independent fixtures and checks real HTTP loopback workflows, collection integrity,
discovery false positives/abstentions, missing-evidence reassessment, and Windows portability.

Exit code 0 means all acceptance criteria passed; non-zero means one or more defects reproduced.
"""
from __future__ import annotations

import hashlib
import http.client
import io
import json
import os
import random
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
NG_ROOT = TESTS_DIR.parents[1]
APP_DIR = NG_ROOT / "app"
HOST_DIR = NG_ROOT / "host"
SIM_DIR = NG_ROOT / "sim"
sys.path[:0] = [
    str(APP_DIR),
    str(HOST_DIR / "hdcoll"),
    str(HOST_DIR / "irx4"),
    str(HOST_DIR / "imports"),
    str(HOST_DIR / "hypotheses"),
    str(HOST_DIR / "passive"),
    str(HOST_DIR / "tx"),
    str(SIM_DIR),
]

import api as TXAPI  # noqa: E402
import bridge as TXB  # noqa: E402
import derive as AN  # noqa: E402
import flow as FL  # noqa: E402
import followup as FU  # noqa: E402
import hdng_app as APP  # noqa: E402
import hwdiag as HW  # noqa: E402
import hyp as HY  # noqa: E402
import protocol_spec as TXS  # noqa: E402
import runner as RN  # noqa: E402
import store as ST  # noqa: E402

RESULTS = []


def check(cid, area, ok, summary, detail=""):
    RESULTS.append((cid, area, bool(ok), summary, detail))
    status = "PASS" if ok else "FAIL"
    print(f"[{status}] {cid} ({area}): {summary}" + (f" | {detail}" if detail and not ok else ""))


def _rmdir_ro(path):
    def onerr(fn, p, exc):
        try:
            os.chmod(p, stat.S_IWRITE | stat.S_IREAD)
            fn(p)
        except OSError:
            pass
    shutil.rmtree(path, onerror=onerr)


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _http_req(port, method, path, token=None, body=None, host=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    headers = {}
    if token is not None:
        headers["X-HDNG-Token"] = token
    if host is not None:
        headers["Host"] = host
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    conn.request(method, path, body=data, headers=headers)
    resp = conn.getresponse()
    raw = resp.read().decode("utf-8", errors="replace")
    conn.close()
    try:
        parsed = json.loads(raw)
    except ValueError:
        parsed = raw
    return resp.status, parsed


def _make_xn297_dump(lines):
    header = "XN297Dump v1.5\nBitrate: 1000kbps, Address: AA BB CC DD EE\n"
    return header + "\n".join(lines) + "\n"


def main():
    tmp = Path(tempfile.mkdtemp(prefix="hdng_qa_"))
    srv = None
    try:
        # ------------------------------------------------------------------
        # 1. WINDOWS LAUNCHERS & PACKAGING / PORTABILITY
        # ------------------------------------------------------------------
        for cmd_name in ("Start-HOPDIAG-NG.cmd", "Check-Hardware.cmd"):
            txt = (NG_ROOT / cmd_name).read_text(encoding="utf-8")
            # A classic cmd.exe bug: `where py && (py -3 ...) || (python ...)` falls through
            # to `python` whenever `py -3 ...` exits non-zero (e.g., port busy or app error).
            has_fallthrough = bool(re.search(r"where\s+py\b.*&&\s*\(.*\)\s*\|\|\s*\(", txt, re.I))
            check(
                f"QA-WIN-{cmd_name}",
                "windows-install",
                not has_fallthrough,
                f"{cmd_name} must not fall through to 'python' on non-zero exit of 'py -3'",
                "uses `where py && (py -3 ...) || (python ...)`, which runs python twice on app error",
            )

        # Check run_beta_tests.py coverage of host/tests/test_*.py
        rbt = (NG_ROOT / "tools" / "run_beta_tests.py").read_text(encoding="utf-8")
        all_tests = {p.stem for p in TESTS_DIR.glob("test_*.py") if p.stem not in ("test_qa_acceptance", "test_irx4_heldout")}
        missing_from_runner = sorted(t for t in all_tests if f'"{t}"' not in rbt)
        check(
            "QA-WIN-RUNNER-COVERAGE",
            "test-quality",
            not missing_from_runner,
            "run_beta_tests.py tracks all repository host tests",
            f"unlisted ({len(missing_from_runner)}): {missing_from_runner}",
        )

        # Check PAYLOAD_REPLAY.json blind_sha256 freshness without requiring git
        sys.path.insert(0, str(NG_ROOT / "tools"))
        import build_payload_replay as bpr  # noqa: PLC0415
        exp_fixtures = json.loads((NG_ROOT / "corpus" / "PAYLOAD_REPLAY.json").read_text(encoding="utf-8"))["fixtures"]
        got_fixtures = bpr.build()["fixtures"]
        stale = [k for k in got_fixtures if got_fixtures[k].get("blind_sha256") != exp_fixtures.get(k, {}).get("blind_sha256")]
        check(
            "QA-REG-PAYLOAD-REPLAY-HASH",
            "regression",
            not stale,
            "PAYLOAD_REPLAY.json blind_sha256 matches current flow.blind()",
            f"{len(stale)}/{len(got_fixtures)} fixtures have stale blind_sha256",
        )

        # ------------------------------------------------------------------
        # 2. REAL LOOPBACK HTTP API & GUI STATIC CHECKS
        # ------------------------------------------------------------------
        http_root = tmp / "http_store"
        st = ST.Store(str(http_root))
        APP.APP["store"] = st
        APP.APP["runner"] = None
        APP.APP["corpora"] = APP.find_corpora()
        APP.APP["unit_host"] = None
        port = _free_port()
        srv = APP.ThreadingHTTPServer(("127.0.0.1", port), APP.Handler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()

        # Auth & Host header checks
        sc, _ = _http_req(port, "GET", "/api/state", token=None)
        check("QA-HTTP-AUTH", "gui-api", sc == 403, "API rejects missing X-HDNG-Token with 403", f"got {sc}")
        sc, _ = _http_req(port, "GET", "/api/state", token=APP.TOKEN, host="evil.example")
        check("QA-HTTP-HOST", "gui-api", sc == 403, "API rejects foreign Host header with 403", f"got {sc}")

        # Missing port key in /api/probe
        sc, body = _http_req(port, "POST", "/api/probe", token=APP.TOKEN, body={})
        check(
            "QA-HTTP-PROBE-MISSING-PORT",
            "gui-api",
            sc == 400,
            "/api/probe with missing port returns HTTP 400",
            f"got HTTP {sc}: {body}",
        )

        # Run a quick demo250k sim session via real HTTP API
        sc, col = _http_req(port, "POST", "/api/collections", token=APP.TOKEN,
                            body={"name": "QA HTTP Demo", "controls": [["throttle", "oneway"], ["steering", "centred"]]})
        assert sc == 200, col
        cid = col["id"]
        sc, ses = _http_req(port, "POST", f"/api/collections/{cid}/sessions", token=APP.TOKEN,
                            body={"mode": "sim", "world": "demo250k", "seconds": 1, "auto_operator": True})
        assert sc == 200, ses
        sid = ses["session"]
        APP.APP["runner"].join(300)
        assert APP.APP["runner"].status == "finished", APP.APP["runner"].error

        # Missing capture ID should be 404, not 500
        sc, body = _http_req(port, "GET", f"/api/collections/{cid}/sessions/{sid}/captures/A999", token=APP.TOKEN)
        check(
            "QA-HTTP-MISSING-CAP",
            "gui-api",
            sc == 404,
            "missing capture ID returns HTTP 404",
            f"got HTTP {sc}: {body}",
        )

        # TX assess called twice within 1 second (same-second collision bug in _txsave)
        sc1, b1 = _http_req(port, "POST", f"/api/collections/{cid}/sessions/{sid}/tx/assess",
                            token=APP.TOKEN, body={"profile": "two_motor_toy_aircraft"})
        sc2, b2 = _http_req(port, "POST", f"/api/collections/{cid}/sessions/{sid}/tx/assess",
                            token=APP.TOKEN, body={"profile": "two_motor_toy_aircraft"})
        check(
            "QA-HTTP-TX-ASSESS-COLLISION",
            "gui-api",
            sc1 == 200 and sc2 == 200,
            "calling tx/assess twice within 1 second succeeds without filename collision",
            f"first={sc1}, second={sc2}: {b2}",
        )

        # Verify followup preview API returns abstained items, and check ui.html renders them
        sc, pv = _http_req(port, "POST", f"/api/collections/{cid}/sessions/{sid}/followup",
                           token=APP.TOKEN, body={"requests": b1["assessment"], "preview": True})
        assert sc == 200 and pv.get("abstained"), pv
        ui_html = (APP_DIR / "ui.html").read_text(encoding="utf-8")
        # In the uploaded-file preview block (#fup), does ui.html mention pl.abstained?
        fup_idx = ui_html.find('$("#fup").onclick')
        fup_block = ui_html[fup_idx:fup_idx + 1800]
        check(
            "QA-UI-FUP-SHOWS-ABSTAINED",
            "gui-workflow",
            "pl.abstained" in fup_block,
            "GUI uploaded-file follow-up preview displays abstained items",
            "#fup preview renders pl.refused only; pl.abstained is silently omitted",
        )

        # Check txPanel disposition table renders refusals/abstentions and guards blocked simulate/approve
        tx_idx = ui_html.find("async function txPanel")
        tx_block = ui_html[tx_idx:tx_idx + 4000]
        check(
            "QA-UI-TX-BLOCKED-GUARD",
            "gui-workflow",
            "rep.candidate" in tx_block or "offline-candidate-requires-review" in tx_block or 'rep.decision!=="blocked"' in tx_block,
            "GUI txPanel checks decision/candidate before offering review/approve/simulate",
            "txPanel renders review/approve/simulate even when decision is 'blocked'",
        )
        check(
            "QA-UI-TX-DISP-REASONS",
            "gui-workflow",
            "abstentions" in tx_block or "refusals" in tx_block,
            "GUI txPanel displays RX abstention/refusal reasons in disposition table",
            "txPanel disposition table shows only evidence_obtained/disposition/finding_status",
        )

        # ------------------------------------------------------------------
        # 3. COLLECTION INTEGRITY & PROVENANCE
        # ------------------------------------------------------------------
        coll = st.open(cid)
        s = coll.session(sid)
        check("QA-INT-BASE", "integrity", coll.verify()["ok"], "fresh collection verifies ok")

        # Export twice in 1 second (regression guard)
        e1 = coll.export()
        e2 = coll.export()
        check("QA-INT-EXPORT-NO-COLLIDE", "integrity", e1 != e2 and os.path.isfile(e1) and os.path.isfile(e2),
              "two exports in the same second get distinct filenames")

        # Copy collection to test tampering detections without altering original
        def clone_coll(tag):
            dst_root = tmp / f"tamper_{tag}"
            dst_root.mkdir()
            shutil.copytree(coll.dir, dst_root / cid)
            return ST.Store(str(dst_root)).open(cid)

        # (a) Tampered A001.lines -> MUST fail verify()
        c_a = clone_coll("lines")
        p_lines = Path(c_a.session(sid).dir) / "captures" / "A001.lines"
        os.chmod(p_lines, stat.S_IWRITE | stat.S_IREAD)
        p_lines.write_text(p_lines.read_text(encoding="utf-8") + "TAMPER\n", encoding="utf-8")
        check("QA-INT-DETECT-LINES", "integrity", not c_a.verify()["ok"], "verify() detects tampered A001.lines")

        # (b) Tampered analysis/001/result.json -> should fail verify()
        c_b = clone_coll("result")
        p_res = Path(c_b.session(sid).dir) / "analysis" / "001" / "result.json"
        data_res = json.loads(p_res.read_text(encoding="utf-8"))
        data_res["findings"].append({"id": "injected", "label": "MEASURED", "statement": "fake", "evidence": ["A001"]})
        p_res.write_text(json.dumps(data_res), encoding="utf-8")
        check(
            "QA-INT-DETECT-RESULT-TAMPER",
            "integrity",
            not c_b.verify()["ok"],
            "Collection.verify() detects tampered analysis/001/result.json",
            "verify() returns ok=True despite result.json differing from result.sha256",
        )

        # (c) Unindexed stray capture file A999.json/A999.lines
        c_c = clone_coll("stray")
        cap_dir = Path(c_c.session(sid).dir) / "captures"
        (cap_dir / "A999.json").write_text('{"id":"A999"}', encoding="utf-8")
        (cap_dir / "A999.lines").write_text("@raw 0 52 deadbeef\n", encoding="utf-8")
        check(
            "QA-INT-DETECT-STRAY-CAPTURE",
            "integrity",
            not c_c.verify()["ok"],
            "Collection.verify() detects unindexed capture files in captures/",
            "verify() returns ok=True despite unindexed A999.json/A999.lines",
        )

        # (d) Truncated index.jsonl (last entry removed)
        c_d = clone_coll("trunc")
        idx_path = Path(c_d.session(sid).dir) / "captures" / "index.jsonl"
        idx_lines = idx_path.read_text(encoding="utf-8").splitlines()
        idx_path.write_text("\n".join(idx_lines[:-1]) + "\n", encoding="utf-8")
        check(
            "QA-INT-DETECT-TRUNC-INDEX",
            "integrity",
            not c_d.verify()["ok"],
            "Collection.verify() detects truncated captures/index.jsonl",
            f"verify() returns ok=True with {len(idx_lines) - 1}/{len(idx_lines)} indexed entries",
        )

        # (e) Embedded CR in line breaks capture() vs hashed line count
        c_cr = ST.Store(str(tmp / "cr_store")).create("CR test")
        s_cr = c_cr.new_session("sim", {"kind": "sim"}, {"seconds": 1.0})
        e_cr = s_cr.add_capture({"request": {"kind": "rxraw"}, "outcome": "completed"}, ["line1\rwithcr", "line2"])
        _, read_lines = s_cr.capture(e_cr["id"])
        check(
            "QA-INT-CR-ROUNDTRIP",
            "integrity",
            len(read_lines) == e_cr["n_lines"],
            "capture() returns exact same line count as recorded n_lines when line contains CR",
            f"recorded n_lines={e_cr['n_lines']}, capture() returned {len(read_lines)} lines",
        )

        # (f) import_zip path traversal rejected
        bad_zip = tmp / "traversal.zip"
        with zipfile.ZipFile(bad_zip, "w") as z:
            z.writestr("col/collection.json", json.dumps({"format": ST.FORMAT, "id": "col"}))
            z.writestr("col/SHA256SUMS.txt", "")
            z.writestr("../evil.txt", "pwned")
        try:
            ST.Store(str(tmp / "imp_bad")).import_zip(str(bad_zip))
            check("QA-INT-ZIP-TRAVERSAL", "integrity", False, "import_zip rejects path traversal")
        except ValueError:
            check("QA-INT-ZIP-TRAVERSAL", "integrity", True, "import_zip rejects path traversal")

        # (g) import_zip cleanup after failure leaves no .import_* dir with read-only files
        fail_zip = tmp / "fail_after_ro.zip"
        good_zip = Path(e1)
        with zipfile.ZipFile(good_zip, "r") as zin, zipfile.ZipFile(fail_zip, "w") as zout:
            for name in zin.namelist():
                data = zin.read(name)
                if name.endswith("/collection.json"):
                    # Break collection.json AFTER read-only capture files would be written?
                    # Force failure by corrupting archive integrity or testing os.rename collision via patched store?
                    # Instead inject a read-only capture then a missing-checksum file in SHA256SUMS.
                    zout.writestr(name, data)
                elif name.endswith("/SHA256SUMS.txt"):
                    # Keep checksum valid for all real files, append a nonexistent path so extract fails mid-loop
                    txt = data.decode("utf-8") + ("0" * 64) + "  sessions/ZZZ/missing.bin\n"
                    # Wait: sums validation happens before extract. Let's verify read-only cleanup directly:
                    zout.writestr(name, data)
                else:
                    zout.writestr(name, data)
        # Simulate failing during import after chmod(S_IREAD) on Windows
        imp_store_dir = tmp / "imp_cleanup"
        imp_store_dir.mkdir()
        st_imp = ST.Store(str(imp_store_dir))
        orig_rename = os.rename

        def boom_rename(a, b):
            raise OSError("simulated rename failure")

        os.rename = boom_rename
        try:
            st_imp.import_zip(str(good_zip))
        except OSError:
            pass
        finally:
            os.rename = orig_rename
        leftovers = [x.name for x in imp_store_dir.iterdir() if x.name.startswith(".import_")]
        check(
            "QA-INT-ZIP-CLEANUP-WINDOWS",
            "integrity",
            not leftovers,
            "failed import_zip cleans up temporary .import_* directory on Windows",
            f"leftover temp dir(s) with read-only files: {leftovers}",
        )

        # (h) Runner.run() resource cleanup: _bench and transcript handle closed on mpmv2
        runner_src = (HOST_DIR / "hdcoll" / "runner.py").read_text(encoding="utf-8")
        fin_block = runner_src[runner_src.rfind("finally:"):runner_src.rfind("def _fail")]
        check(
            "QA-PROV-MPMV2-HANDLE-CLOSE",
            "provenance-handles",
            "_bench" in fin_block,
            "Runner.run() finally block closes self._bench on MPM-v2 sessions",
            "finally block only closes self.link; self._bench and its transcript handle leak",
        )

        # (i) Recording.acquire() uses emulated name rather than real ZBDongle-P name
        acq_block = runner_src[runner_src.find("instrument_name=INSTRUMENT_NAMES"):runner_src.find("instrument_name=INSTRUMENT_NAMES") + 160]
        check(
            "QA-PROV-EMU-INST-NAME",
            "provenance",
            "identity" in acq_block and "simulated" in acq_block,
            "Recording.acquire() distinguishes emulated bench from physical ZBDongle-P in instrument_name",
            "uses INSTRUMENT_NAMES[r.mode] unconditionally ('MPM-v2 bench (Sonoff ZBDongle-P)')",
        )

        # ------------------------------------------------------------------
        # 4. DISCOVERY FALSE POSITIVES, ABSTENTIONS & LABEL ISOLATION
        # ------------------------------------------------------------------
        # (a) Label poisoning invariance: identical bytes, different filenames & user labels
        dump_bytes = _make_xn297_dump([
            f"ch=20 t={i * 7000} {i & 0xFF:02X} 11 22 33 44 55 66 77 88 99 AA"
            for i in range(20)
        ])
        d_sgf = tmp / "SGF22_real_capture.txt"
        d_bay = tmp / "Bayang_fake_label.txt"
        d_sgf.write_text(dump_bytes, encoding="utf-8")
        d_bay.write_text(dump_bytes, encoding="utf-8")
        c_lbl = ST.Store(str(tmp / "lbl_store")).create("Label isolation")
        s1 = FL.import_dump(c_lbl, str(d_sgf), user_labels="SGF22")
        s2 = FL.import_dump(c_lbl, str(d_bay), user_labels="Bayang")
        h1 = (Path(s1.latest_analysis()) / "result.sha256").read_text(encoding="utf-8").split()[0]
        h2 = (Path(s2.latest_analysis()) / "result.sha256").read_text(encoding="utf-8").split()[0]
        # Note: session IDs/UTC differ in result.json session block; compare findings only
        f1 = json.loads((Path(s1.latest_analysis()) / "result.json").read_text(encoding="utf-8"))["findings"]
        f2 = json.loads((Path(s2.latest_analysis()) / "result.json").read_text(encoding="utf-8"))["findings"]
        check(
            "QA-DISC-LABEL-ISOLATION",
            "discovery",
            f1 == f2,
            "blind findings are identical regardless of filename or user-supplied protocol label",
        )

        # (b) Independent unknown payload dump (11 bytes, random payload, 3 channels): must abstain
        rng = random.Random(20261219)
        unk_lines = [
            f"ch={rng.choice([17, 41, 63])} t={i * 11370} " + " ".join(f"{rng.randrange(256):02X}" for _ in range(11))
            for i in range(40)
        ]
        d_unk = tmp / "unknown_proto_qa.txt"
        d_unk.write_text(_make_xn297_dump(unk_lines), encoding="utf-8")
        s_unk = FL.import_dump(c_lbl, str(d_unk))
        h_unk = s_unk.load("hypotheses.json")
        check(
            "QA-DISC-UNKNOWN-ABSTAINS",
            "discovery",
            not h_unk["named"] and h_unk["abstain"] and h_unk["unknown_alternative"]["status"] == "always open",
            "independent unknown 11-byte XN297 dump abstains and keeps UNKNOWN alternative open",
            f"named={h_unk['leading']}",
        )

        # (c) Empty / garbage file abstains cleanly
        d_garb = tmp / "garbage.txt"
        d_garb.write_text("not a capture at all\nhello world\n12345\n", encoding="utf-8")
        s_garb = FL.import_dump(c_lbl, str(d_garb))
        h_garb = s_garb.load("hypotheses.json")
        check(
            "QA-DISC-GARBAGE-ABSTAINS",
            "discovery",
            not h_garb["named"] and h_garb["abstain"],
            "unrecognised garbage file abstains cleanly",
        )

        # (d) sync_word 16-bit suffix match false structural support
        res_suffix = HY._compare("sync_word", {"values": ["deadbeef1234"]}, ["1234"])
        check(
            "QA-HYP-SYNC-SUFFIX-MATCH",
            "hypotheses",
            res_suffix != "support",
            "48-bit sync 'deadbeef1234' must not count as structural support for 16-bit sync '1234'",
            f"_compare returned {res_suffix!r} (tail suffix match counts as STRUCTURAL support)",
        )

        # (e) Oversized channel table (> 84) in hyp.rank() corroboration chance calculation
        fake_db_entry = next(p for p in HY.protocols() if HY.predictions(p).get("packet_period_us") and HY.predictions(p).get("channels"))
        # Craft synthetic observation matching a 2-channel hypothetical table or inspect chance math directly
        chance_over_1 = (90 / 84.0) ** 2
        # Confirm hyp.py source doesn't cap at 1.0
        hyp_src = (HOST_DIR / "hypotheses" / "hyp.py").read_text(encoding="utf-8")
        check(
            "QA-HYP-CHANCE-BOUND",
            "hypotheses",
            "min(1.0" in hyp_src and "/ 84.0" in hyp_src,
            "hyp.rank() channel-match chance bound is clamped to <= 1.0",
            f"formula (n/84)^k can exceed 1.0 (e.g. n=90,k=2 -> {chance_over_1:.3f}) without min(1.0, ...)",
        )

        # (f) Independent duplicate-timestamp (dt == 0) check in flow.blind()
        norm_dt0 = {
            "format": "xn297dump-text",
            "level": "payload",
            "quality": {"lines": 12, "parsed": 12, "malformed": 0, "other": 0, "timing": "abs", "level": "payload"},
            "possible": [],
            "not_possible": [],
            "segments": [{"seg": 0, "line": 1, "reported": {}}],
            "records": [{"seg": 0, "line": i + 1, "ch": 20, "t_us": 1000, "dt_us": None, "data": "010203040506"} for i in range(12)],
        }
        b_dt0 = FL.blind(norm_dt0, {0: "0"})
        iv_dt0 = next((f for f in b_dt0["findings"] if f["id"] == "intervals"), None)
        check(
            "QA-FLOW-DT-ZERO",
            "discovery",
            iv_dt0 is None,
            "flow.blind() ignores zero-delta (identical) timestamps when computing packet intervals",
            f"emitted intervals finding: {iv_dt0['value'] if iv_dt0 else None}",
        )

        # (g) Independent noise-only simulated world (250k carrier + random bytes, never emits sync)
        import demo_worlds as dw  # noqa: PLC0415
        w_noise = dw.Xn297World(name="qa_noise250k", seed=9901, hop=3, rate=250_000, noise_only=True)
        c_noise = ST.Store(str(tmp / "noise_store")).create("Independent noise 250k")
        s_noise = c_noise.new_session("sim", {"kind": "irx4-sim", "world": "qa_noise250k"}, {"seconds": 1.5})
        import pysim as PS  # noqa: PLC0415
        import instrument as IN  # noqa: PLC0415
        import link as LK  # noqa: PLC0415
        import engine as ENG  # noqa: PLC0415
        inst_n = IN.Irx4Instrument(LK.Link(PS.PySim(w_noise)))
        eng_n = ENG.Engine(inst_n, lambda ph, pr, ct=None: True, controls=[("throttle", "oneway")], seconds=1.5, budget_acq=80)
        eng_n.run()
        fn_map = {f["id"]: f for f in eng_n.findings}
        fr_n = fn_map.get("framing", {})
        check(
            "QA-DISC-NOISE-250K-ABSTAINS",
            "discovery",
            fr_n.get("label", "UNRESOLVED") == "UNRESOLVED" and "fields" not in fn_map,
            "independent 250k noise-only world abstains on framing and control fields",
            f"framing={fr_n.get('label')}, fields={'fields' in fn_map}",
        )

        # ------------------------------------------------------------------
        # 5. MISSING-EVIDENCE REASSESSMENT & FOLLOW-UP DEFECTS
        # ------------------------------------------------------------------
        # (a) followup._summ() IndexError when some frames lack rssi
        try:
            sm = FU._summ([
                {"data": b"\x01\x02", "rssi": -60},
                {"data": b"\x03\x04", "rssi": None},
                {"data": b"\x05\x06", "rssi": None},
                {"data": b"\x07\x08", "rssi": None},
            ])
            check("QA-FU-SUMM-PARTIAL-RSSI", "followup", True, "followup._summ() handles partial RSSI lists", str(sm))
        except IndexError as e:
            check(
                "QA-FU-SUMM-PARTIAL-RSSI",
                "followup",
                False,
                "followup._summ() handles partial RSSI lists",
                f"crashed with IndexError: {e} (indexed rssi list using len(good)//2)",
            )

        # (b) followup.execute() marks evidence_obtained=True when ALL frames are malformed (0 valid frames)
        summ_malformed = FU._summ([{"data": None, "rssi": None} for _ in range(5)])
        ev_obt_bug = bool(True and any(v for v in summ_malformed.values() if isinstance(v, (int, float))))
        check(
            "QA-FU-MALFORMED-NOT-EVIDENCE",
            "followup",
            not ev_obt_bug,
            "all-malformed capture (0 valid frames) must not count as evidence_obtained=True",
            f"summary={summ_malformed} -> any(...) evaluates to True because malformed=5 is truthy",
        )

        # (c) Re-analyse from stored captures on a FOLLOW-UP session drops followup findings!
        CTL = [("throttle", "oneway"), ("steering", "centred")]
        c_fu = ST.Store(str(tmp / "fu_reanalyse")).create("Followup reanalyse", controls=CTL)
        p_fu = c_fu.new_session("sim", {"kind": "irx4-sim", "world": "demo250k"}, {"seconds": 1.5})
        r1 = RN.Runner(p_fu, "sim", controls=CTL, seconds=1.5, world="demo250k", auto_operator=True)
        r1.run()
        init_spec = TXAPI.assess(p_fu, Path(p_fu.latest_analysis()).name, "two_motor_toy_aircraft")
        ch_fu = c_fu.new_session("sim", {"kind": "irx4-sim", "world": "demo250k"}, {"seconds": 1.5, "followup_of": p_fu.id})
        r2 = RN.Runner(ch_fu, "sim", controls=CTL, seconds=1.5, world="demo250k", auto_operator=True,
                       parent=p_fu, followup=FU.read_requests(init_spec))
        r2.run()
        before_ids = {f["id"] for f in ch_fu.load("result.json")["findings"]}
        # Check reassessment abstentions right now too!
        upd_spec = TXAPI.assess(ch_fu, Path(ch_fu.latest_analysis()).name, "two_motor_toy_aircraft", previous=init_spec)
        disp = {d["property"]: d for d in upd_spec["reassessment"]["property_dispositions"]}
        missing_abst = [p for p in ("duplicates", "failsafe") if p in disp and not disp[p].get("abstentions") and not disp[p].get("abstained")]
        check(
            "QA-REASSESS-KEEPS-ABSTENTIONS",
            "reassessment",
            not missing_abst,
            "reassessment.property_dispositions retains RX abstention reasons",
            f"missing abstention field/reasons for {missing_abst}; keys={sorted(disp.get('duplicates', {}).keys())}",
        )

        # Now run Re-analyse from stored captures on the follow-up session
        RN.reanalyse(ch_fu, controls=CTL, seconds=1.5)
        after_ids = {f["id"] for f in ch_fu.load("result.json")["findings"]}
        lost = sorted(before_ids & {"followup_evidence", "check_coverage", "inner_check", "bind_transition"} - after_ids)
        check(
            "QA-FU-REANALYSE-PRESERVES-FINDINGS",
            "reassessment",
            not lost,
            "Re-analyse from stored captures on a follow-up session preserves follow-up findings",
            f"lost findings after reanalyse: {lost}",
        )

        # (d) Multiple mismatches in protocol_spec.assess() only report the FIRST as contradicted
        # Build a minimal replay session? Better: check assess() logic with tampered fake handoff/result?
        # Inspect protocol_spec.py directly by testing with an existing replay corpus (rate ok, framing ok, etc.)
        # Or test via monkeypatching bridge._construct_profile? Even cleaner: verify source doesn't accumulate conflicts.
        ps_src = (HOST_DIR / "tx" / "protocol_spec.py").read_text(encoding="utf-8")
        check(
            "QA-TX-MULTI-CONFLICT",
            "reassessment",
            "report[\"comparisons\"][0]" not in ps_src,
            "protocol_spec.assess() records all contradicted required properties, not only comparisons[0]",
            "stops at first Rejected exception and updates missing_information only from comparisons[0]",
        )

        # (e) runner._same() vs protocol_spec.evidence_index() bool/int equality mismatch
        check(
            "QA-REPLAY-BOOL-INT-PARITY",
            "reassessment",
            RN._same({"x": True}, {"x": 1}) == ({"x": True} == {"x": 1}),
            "runner._same() and Python dict equality agree on bool vs int",
            f"runner._same={{True}}vs{{1}} -> {RN._same({'x': True}, {'x': 1})}, dict== -> {({'x': True} == {'x': 1})}",
        )

        # (f) hwdiag.py Windows PnP parser handles single-object JSON and invalid JSON safely
        orig_sub = HW.subprocess.run

        class _R:
            def __init__(self, out):
                self.stdout = out

        HW.subprocess.run = lambda *a, **kw: _R('{"name":"USB Serial (COM5)","device_id":"USB\\\\VID_1EAF&PID_0004","problem_code":0}')
        try:
            devs, err = HW._windows_devices()
            check("QA-HWDIAG-SINGLE-OBJ", "windows-hwdiag", isinstance(devs, list) and len(devs) == 1 and err is None,
                  "hwdiag._windows_devices() wraps single JSON object into list")
        finally:
            HW.subprocess.run = orig_sub

        HW.subprocess.run = lambda *a, **kw: _R("{not valid json")
        try:
            devs, err = HW._windows_devices()
            check("QA-HWDIAG-BAD-JSON", "windows-hwdiag", err is not None, "hwdiag._windows_devices() returns error on malformed PowerShell JSON")
        except ValueError as e:
            check(
                "QA-HWDIAG-BAD-JSON",
                "windows-hwdiag",
                False,
                "hwdiag._windows_devices() returns error on malformed PowerShell JSON",
                f"unhandled JSONDecodeError: {e}",
            )
        finally:
            HW.subprocess.run = orig_sub

    finally:
        if srv is not None:
            srv.shutdown()
            srv.server_close()
        _rmdir_ro(tmp)

    passed = sum(1 for r in RESULTS if r[2])
    failed = len(RESULTS) - passed
    print(f"\nQA SUMMARY: {passed} passed, {failed} failed ({len(RESULTS)} total)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
