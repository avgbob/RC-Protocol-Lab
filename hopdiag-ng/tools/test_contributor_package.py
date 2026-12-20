#!/usr/bin/env python3
"""Tests the built contributor package itself (not the development tree):

  python3 tools/test_contributor_package.py PACKAGE.zip

  1. unzips it into an empty folder; every file against SHA256SUMS.txt;
  2. firmware: HDNG031.bin is the 0.3.1 build (SHA-256, size), EdgeTX accepts it for an external module, its own check
     script says OK; no other firmware image in the package;
  3. no transmit / clone pathway: no TX service, no MPM-v2 bench adapter or tools, no full collections page; the
     recorder page holds no serial, flashing or sending code;
  4. the packaged application in contributor mode (simulated module): the whole guided workflow driven over HTTP
     exactly as the page drives it (prompts answered by kind, one optional control skipped), other routes refused,
     one contribution ZIP downloaded and checked (every attempt, its quality, the notes);
  5. the packaged tests: the frozen S03 physical regression and the contributor workflow test (retry path)."""
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

R = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
FW_SHA = "d852e201b1afcae492f6a38d81d88d95423b6fec57dd28274f92416e846c0790"
fails = 0


def check(ok, msg):
    global fails
    print(("PASS " if ok else "FAIL ") + msg, flush=True)
    fails += not ok


def main(zp):
    work = tempfile.mkdtemp(prefix="contrib_pkg_")
    with zipfile.ZipFile(zp) as z:
        z.extractall(work)
    top = os.path.join(work, os.listdir(work)[0])
    sums = [l.split("  ", 1) for l in open(os.path.join(top, "SHA256SUMS.txt"), encoding="utf-8").read().splitlines() if l]
    bad = [f for h, f in sums if hashlib.sha256(open(os.path.join(top, f), "rb").read()).hexdigest() != h]
    allf = [os.path.relpath(os.path.join(d, f), top).replace("\\", "/") for d, _, fs in os.walk(top) for f in fs]
    check(not bad and len(sums) == len(allf) - 1, "%d files match SHA256SUMS (%s)" % (len(sums), bad[:3]))

    # 2. firmware
    fw = os.path.join(top, "firmware", "HDNG031.bin")
    d = open(fw, "rb").read()
    check(hashlib.sha256(d).hexdigest() == FW_SHA and len(d) == 27400, "firmware is 0.3.1 eb88faa (d852e201...0790, 27,400 bytes)")
    o = subprocess.run([sys.executable, os.path.join(R, "tools", "edgetx_multi_check.py"), fw], capture_output=True, text=True).stdout
    check("ACCEPTED by EdgeTX for an external module" in o and "version 0.3.1.0" in o, "EdgeTX accepts it: " + o.strip().splitlines()[-1])
    o = subprocess.run([sys.executable, os.path.join(top, "firmware", "check_firmware.py")], capture_output=True, text=True).stdout
    check(o.strip().splitlines()[-1].startswith("OK"), "the package's own firmware check says OK")
    bins = [f for f in allf if f.lower().endswith((".bin", ".hex", ".elf"))]
    check(bins == ["firmware/HDNG031.bin"], "no other firmware image in the package: %s" % bins)
    for f in ("Start-Recorder.cmd", "README.html", "RESTORE-FIRMWARE.html", "LICENSE"):
        check(os.path.isfile(os.path.join(top, f)), "%s present" % f)

    # 3. no transmit pathway
    forb = [f for f in allf if re.search(r"(^|/)(tx|mpmv2_tools)/|hdng_tx\.py|mpmv2_bench_adapter|(^|/)ui\.html$|build_tx_offline", f)]
    check(not forb, "no TX service, bench adapter or full page: %s" % forb[:5])
    page = open(os.path.join(top, "app", "recorder.html"), encoding="utf-8").read()
    check(not re.search(r"navigator\.serial|requestPort|fhtx|benchCmd|enterBl|SANWA|fhgap", page), "recorder page: no serial, flashing or sending code")
    launcher = open(os.path.join(top, "Start-Recorder.cmd"), encoding="utf-8").read()
    check(launcher.count("--contributor") == 2, "one launcher, contributor mode")

    # 4. the packaged application, driven as the page drives it
    with socket.socket() as s_:
        s_.bind(("127.0.0.1", 0))
        port = s_.getsockname()[1]
    root = tempfile.mkdtemp(prefix="contrib_root_")
    env = dict(os.environ, PYTHONHASHSEED="0")
    p = subprocess.Popen([sys.executable, os.path.join(top, "app", "hdng_app.py"), "--contributor-simulator", "--no-browser",
                          "--http-port", str(port), "--root", root], cwd=top, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True)
    base = "http://127.0.0.1:%d" % port
    try:
        html = ""
        for _ in range(150):
            if p.poll() is not None:
                break
            try:
                html = urllib.request.urlopen(base + "/").read().decode()
                break
            except OSError:
                time.sleep(0.2)
        if not html:
            print(p.stdout.read()[-3000:] if p.poll() is not None else "no answer")
            raise SystemExit("FAIL the packaged application did not start")
        tok = re.search(r'const TOKEN = "([^"]+)"', html).group(1)
        check("SAYZON aircraft recorder" in html, "the application serves the recorder page")

        def api(path, body=None, raw=False):  # noqa: E306
            req = urllib.request.Request(base + "/api/" + path, data=json.dumps(body).encode() if body is not None else None,
                                         headers={"X-HDNG-Token": tok, "Content-Type": "application/json"},
                                         method="POST" if body is not None else "GET")
            try:
                with urllib.request.urlopen(req) as r:
                    return (r.status, r.read(), r.headers) if raw else json.loads(r.read())
            except urllib.error.HTTPError as e:
                return {"_code": e.code, **json.loads(e.read() or b"{}")}
        for path, body in (("collections", None), ("collections/x/sessions/y/tx/assess", {}), ("import", {"path": "x"})):
            r = api(path, body)
            check(r.get("_code") == 403, "refused in the contributor recorder: %s (%s)" % (path, r.get("_code")))
        pr = api("contrib/profile")
        check(pr["profile"]["id"] == "sayzon_aircraft" and pr["simulator"], "built-in profile served, nothing to configure")
        r = api("contrib/start", {"simulate": True, "props_off": False})
        check("propellers" in (r.get("error") or ""), "start refused until the propellers are confirmed off")
        r = api("contrib/start", {"simulate": True, "props_off": True, "aircraft": "SAYZON P-51 (test)", "transmitter": "stock"})
        check("session" in r, "recording started without any RF or control setting")
        t0, kinds, seen_now, skipped = time.time(), {}, 0, False
        last = None
        while time.time() - t0 < 2400:
            st = api("contrib/state")
            if st["status"] in ("finished", "stopped", "error"):
                break
            pmt = st.get("prompt")
            if pmt and (pmt["phase"], pmt["since"]) != last:
                last = (pmt["phase"], pmt["since"])
                kinds[pmt["kind"]] = kinds.get(pmt["kind"], 0) + 1
                ans = "done"
                if pmt["kind"] == "offer" and pmt["phase"] == "offer_other":
                    ans, skipped = "skip", True
                api("contrib/answer", {"answer": ans})
            time.sleep(0.15)
        check(st["status"] == "finished", "workflow finished (%s %s) in %d s" % (st["status"], st.get("error"), time.time() - t0))
        check(all(kinds.get(k) for k in ("confirm", "ready", "armed", "offer")), "prompt kinds seen: %s" % kinds)
        S = {x["id"]: x for x in st["steps"]}
        req = ("baseline", "tx_alone", "bind", "link", "throttle", "elevator", "rudder", "aileron", "final")
        check(all(S[k]["readiness"] == "complete" for k in req) and st["complete"], "required steps complete: %s" % {k: S[k]["readiness"] for k in S})
        check(S["other"]["readiness"] == "skipped" and skipped, "optional step skipped")
        check(all(S[k]["readiness"] == "complete" for k in ("switch3", "shoulder", "shoulderlong", "trimthr", "trimele", "trimrud", "trimail")),
              "optional steps recorded")
        code, data, hd = api("contrib/export", {"step_notes": {"switch3": "left top switch", "trimele": "right trim pair"}}, raw=True)
        check(code == 200 and hd.get("Content-Type") == "application/zip", "one contribution ZIP downloaded (%d bytes)" % len(data))
        zf = zipfile.ZipFile(__import__("io").BytesIO(data))
        names = zf.namelist()
        cj = [n for n in names if n.endswith("contributor.json")]
        meta = json.loads(zf.read(cj[0])) if cj else {}
        check(meta.get("complete") is True, "the file states the contribution is complete")
        check(meta.get("step_notes", {}).get("switch3") == "left top switch" and meta.get("aircraft") == "SAYZON P-51 (test)",
              "notes and aircraft in the file")
        caps = [n for n in names if re.search(r"/captures/A\d+\.lines$", n)]
        att = sum(len(s_["attempts"]) for s_ in meta.get("attempts", []))
        check(len(caps) >= 40 and att == len(caps), "every attempt in the file with its quality (%d captures, %d attempts)" % (len(caps), att))
        check(any(n.endswith("result.json") for n in names), "analysis result in the file")
    finally:
        p.terminate()
        try:
            p.wait(10)
        except subprocess.TimeoutExpired:
            p.kill()

    # 5. packaged tests
    for t in ("host/tests/test_c1_hw_s03.py", "host/tests/test_c1_hw_p050.py", "host/tests/test_c1_hw_p051.py",
              "host/tests/test_frame_classes.py", "host/tests/test_irx4_continuous.py",
              "host/tests/test_contrib_scan.py", "host/tests/test_contrib_recorder.py", "host/tests/test_contrib_evidence_only.py"):
        o = subprocess.run([sys.executable, os.path.join(top, t)], capture_output=True, text=True, cwd=top, env=env, timeout=3000)
        logdir = os.environ.get("HDNG_TEST_LOGS") or tempfile.gettempdir()
        lp = os.path.join(logdir, "package_" + os.path.basename(t).replace(".py", ".log"))
        with open(lp, "w", encoding="utf-8") as lf:      # full output kept for every run
            lf.write(o.stdout + "\n--- stderr ---\n" + o.stderr)
        print("     full log: %s" % lp)
        last = (o.stdout.strip().splitlines() or ["?"])[-1]
        check(o.returncode == 0, "packaged %s: %s" % (t, last))
        if o.returncode:
            print(o.stdout[-3000:], o.stderr[-2000:])
    print("FAILURES: %d" % fails)
    return fails


if __name__ == "__main__":
    sys.exit(1 if main(sys.argv[1]) else 0)
