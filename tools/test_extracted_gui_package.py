#!/usr/bin/env python3
"""The bench package, unpacked into an empty folder in a path with a space. Linux only; it doesn't show anything on Windows.

    python3 tools/test_extracted_gui_package.py [--package <zip>] [unittest options]

Needs git, and for the emulated session unicorn and pyelftools in the versions of milestone-e/requirements-emulator.txt.
The browser part needs Playwright and Chromium. The Workbench is started twice: with a Python that has neither unicorn nor
nm, and with this one. No serial port is opened."""
import hashlib, http.client, importlib.metadata, json, os, re, shutil, socket, subprocess, sys, tempfile, time, unittest, venv, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_gui_review as B   # noqa: E402

ARCHIVE = Path(sys.argv.pop(sys.argv.index("--package") + 1)).resolve() if "--package" in sys.argv else B.OUT
if "--package" in sys.argv: sys.argv.remove("--package")
WRITTEN = {"README.txt", "SHA256SUMS.txt", "Start-RC-Protocol-Lab.cmd", "requirements-emulator.txt"}      # made by the builder
APP = "hopdiag-ng/app/hdng_app.py"


def unpack(archive, folder):
    with zipfile.ZipFile(archive) as z: z.extractall(folder)
    tops = list(Path(folder).iterdir())
    assert len(tops) == 1, tops
    return tops[0]


class Server:
    def __init__(self, package, python, env, home):
        with socket.socket() as s: s.bind(("127.0.0.1", 0)); self.port = s.getsockname()[1]
        self.log = open(Path(home) / f"server-{self.port}.log", "w+")
        self.p = subprocess.Popen([str(python), str(package / APP), "--no-browser", "--http-port", str(self.port), "--root", str(Path(home) / f"data {self.port}")],
                                  cwd=home, env=env, stdout=self.log, stderr=subprocess.STDOUT)
        for _ in range(150):
            try: self.page = self.get("/"); break
            except OSError:
                if self.p.poll() is not None: break
                time.sleep(0.2)
        else: self.close()
        if self.p.poll() is not None: raise AssertionError("the app didn't start:\n" + self.output())
        self.token = re.search(r"[0-9a-f]{32}", self.page[1])[0]

    def output(self): self.log.flush(); return Path(self.log.name).read_text()

    def get(self, path):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60); c.request("GET", path); r = c.getresponse(); return r.status, r.read().decode("utf-8", "replace")

    def call(self, method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=300)
        c.request(method, "/api/workbench/" + path, json.dumps(body) if body is not None else None, {"X-HDNG-Token": self.token, "Content-Type": "application/json"})
        r = c.getresponse(); return json.loads(r.read())

    def close(self):
        if self.p.poll() is None:
            self.p.terminate()
            try: self.p.wait(20)
            except subprocess.TimeoutExpired: self.p.kill(); self.p.wait()
        self.log.close()


class Package(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        t = tempfile.TemporaryDirectory(prefix="rc package "); cls.addClassCleanup(t.cleanup); cls.d = Path(t.name)
        (cls.d / "empty folder").mkdir(); (cls.d / "home").mkdir(); cls.home = cls.d / "home"
        cls.pkg = unpack(ARCHIVE, cls.d / "empty folder")
        cls.real = {p.relative_to(cls.pkg).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in cls.pkg.rglob("*") if p.is_file()}   # before anything runs in it
        cls.env = {"PATH": str(cls.d / "nothing here"), "HOME": str(cls.home), "PYTHONDONTWRITEBYTECODE": "1", "LANG": "C.UTF-8"}
        venv.create(cls.d / "plain python", with_pip=False, symlinks=True); cls.plain = cls.d / "plain python/bin/python3"
        cls.sums = dict(reversed(line.split("  ", 1)) for line in (cls.pkg / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines())

    def start(self, python):
        s = Server(self.pkg, python, self.env, self.home); self.addCleanup(s.close); return s

    # ---- contents
    def test_every_file_is_listed_with_its_hash(self):
        real = {n: h for n, h in self.real.items() if n != "SHA256SUMS.txt"}
        self.assertEqual({n for n in set(real) | set(self.sums) if real.get(n) != self.sums.get(n)}, set())

    def test_the_package_is_built_from_this_commit(self):
        """An older ZIP, or one built from uncommitted files, fails here."""
        tree = {}
        for line in subprocess.run(["git", "-C", str(ROOT), "ls-tree", "-r", "-z", "HEAD"], capture_output=True, text=True, check=True).stdout.split("\0"):
            if line: meta, name = line.split("\t", 1); tree[name] = meta.split()[2]
        def under(name, places): return any(name == p or name.startswith(p + "/") for p in places)
        want = {n: h for n, h in tree.items() if (under(n, B.COPY) and not under(n, B.LEAVE_OUT)) or n in {"tools/" + t for t in B.TOOLS}}
        have = {}
        for n in self.sums:
            if n in WRITTEN or n.startswith("bench-kit/"): continue
            data = (self.pkg / n).read_bytes()
            if n.endswith(".cmd"): data = data.replace(b"\r\n", b"\n")          # git keeps these with LF and checks them out with CRLF
            have[n] = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
        self.assertEqual({n for n in set(want) | set(have) if want.get(n) != have.get(n)}, set())
        self.assertEqual((self.pkg / "requirements-emulator.txt").read_bytes(), (self.pkg / "milestone-e/requirements-emulator.txt").read_bytes())

    def test_the_accepted_image_is_the_only_one(self):
        found = [i for n in self.sums for i in B.module_images(n, (self.pkg / n).read_bytes())]
        self.assertEqual(sorted(found), sorted([B.IMAGE, B.IMAGE_DIR + "/firmware.elf.xz"]))
        self.assertEqual(self.sums[B.IMAGE], "22e04745d1647f73c186cbda8ecd6a1efb98f66b64516ce9b9c463ad868cecd0")

    def test_what_the_operator_needs_is_there(self):
        for n in ("hopdiag-ng/Check-Hardware.cmd", "hopdiag-ng/host/irx4/hwdiag.py", "hopdiag-ng/tools/edgetx_multi_check.py", "tools/evidence_package.py", "tools/run_rehearsal.py", "hopdiag-ng/host/p51ctl_link.py",
                  "hopdiag-ng/app/stage_policy.example.json", "hopdiag-ng/app/ui.html", "hopdiag-ng/app/p51.html", "milestone-e/GUI_BACKEND_INTERFACE.md", "hopdiag-ng/host/third_party/mpmv2_cb6da60/lib/pyserial/serial/serialwin32.py"):
            self.assertIn(n, self.sums)
        self.assertTrue([n for n in self.sums if "/pyserial" in n and "LICENSE" in n.upper()], "pyserial's licence")
        for page in ("ui.html", "p51.html", "ux/guide.html"):
            for ref in re.findall(r"/ux/([a-z0-9_-]+\.(?:js|css))", (self.pkg / "hopdiag-ng/app" / page).read_text(encoding="utf-8")): self.assertIn("hopdiag-ng/app/ux/" + ref, self.sums)
        text = (self.pkg / "README.txt").read_text(encoding="utf-8")
        for words in (B.IMAGE, B.IMAGE_SHA256, "accepted as software, in emulation", "HW_UNVALIDATED", "requirements-emulator.txt"): self.assertIn(words, text)
        for n in re.findall(r"(?:hopdiag-ng|tools|milestone-e)\\[\w\\.-]+\.(?:py|cmd)", text): self.assertIn(n.replace("\\", "/"), self.sums)

    # ---- the tools, with a Python that has nothing installed
    def tool(self, *a): return subprocess.run([str(self.plain), *map(str, a)], cwd=self.home, env=self.env, capture_output=True, text=True)

    def test_tools_start_with_plain_python(self):
        r = self.tool(self.pkg / "hopdiag-ng/tools/edgetx_multi_check.py", self.pkg / B.IMAGE); self.assertEqual((r.returncode, B.IMAGE_SHA256 in r.stdout), (0, True), r.stdout + r.stderr)
        r = self.tool(self.pkg / "hopdiag-ng/host/irx4/hwdiag.py", "--help"); self.assertEqual(r.returncode, 0, r.stderr)
        r = self.tool(self.pkg / "tools/evidence_package.py", "build", self.pkg / "milestone-e/backend", "--out", self.home / "e.zip"); self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = self.tool(self.pkg / "tools/evidence_package.py", "verify", self.home / "e.zip"); self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = self.tool("-c", f"import sys; sys.path.insert(0, {str(self.pkg / 'hopdiag-ng/host')!r}); import p51ctl_link as L\ntry: L.SerialTransport('/dev/no-such-port')\nexcept L.PortError as e: print(e.code)")
        self.assertEqual(r.stdout.strip(), "PORT_NOT_FOUND", r.stderr)

    def test_self_test_of_the_app(self):
        r = self.tool(self.pkg / APP, "--self-test"); self.assertEqual((r.returncode, "SELF-TEST PASSED" in r.stdout), (0, True), r.stdout + r.stderr)

    # ---- the Workbench
    def test_workbench_without_unicorn_and_nm(self):
        r = self.tool("-c", "import importlib.util as u, shutil; print(u.find_spec('unicorn'), u.find_spec('elftools'), shutil.which('nm'), shutil.which('arm-none-eabi-nm'))")
        self.assertEqual(r.stdout.strip(), "None None None None")
        s = self.start(self.plain); self.assertEqual(s.page[0], 200)
        for path in ("capabilities", "candidates", "state", "runs"): a = s.call("GET", path); self.assertTrue(a.get("ok"), (path, a, s.output()))
        for port in ("COM7", "/dev/ttyACM0"):
            a = s.call("POST", "session/open", {"mode": "serial", "port": port})
            self.assertEqual((a["ok"], a["hardware"], a["error"]["code"]), (False, False, "HARDWARE_NOT_AUTHORIZED"), a)
        a = s.call("POST", "session/open", {"mode": "emulated"}); self.assertFalse(a["ok"], a)
        for words in ("install", "unicorn", "pyelftools"): self.assertIn(words, a["error"]["message"])
        self.assertNotIn("Traceback", s.output())

    def test_emulated_session_on_the_accepted_image(self):
        for name, version in re.findall(r"^([a-z]+)==([\d.]+)", (self.pkg / "requirements-emulator.txt").read_text(), re.M): self.assertEqual(importlib.metadata.version(name), version)
        s = self.start(sys.executable); a = s.call("POST", "session/open", {"mode": "emulated"}); self.assertTrue(a["ok"], (a, s.output()))
        self.assertEqual((a["image"]["binary_sha256"], a["image"]["elf_sha256"], a["capabilities"]["instrument"]["fw"], a["hardware"]), (B.IMAGE_SHA256, B.ELF_SHA256, "p51r2e3", False))
        a = s.call("POST", "candidates", {"duplicate_of": "ref-RX04", "label": "package test"}); self.assertTrue(a["ok"], a); cand = a["candidate_id"]
        a = s.call("POST", "session/arm", {"confirmations": dict.fromkeys("PMRF", True), "lease_s": 120}); self.assertEqual((a["ok"], a.get("ownership")), (True, "computer"), a)
        a = s.call("POST", "apply", {"candidate_id": cand}); self.assertEqual((a["ok"], a["final"], a["readback"]["src"]), (True, "effective", "CU"), a)
        for part in ("address", "hops", "digest"): self.assertTrue(a["readback"][part], part)
        st = s.call("GET", "state"); self.assertEqual((st["ownership"], st["effective"]["digest"]), ("computer", a["readback"]["digest"]), st)
        a = s.call("POST", "stop"); self.assertTrue(a["ok"], a); self.assertEqual(s.call("GET", "state")["ownership"], "radio")

    def test_browser(self):
        env = dict(os.environ, HDNG_TEST_ROOT=str(self.pkg))
        r = subprocess.run([sys.executable, str(ROOT / "tools/test_gui_browser.py")], cwd=self.home, env=env, capture_output=True, text=True); self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class BenchKit(unittest.TestCase):
    """The private folder, with made-up files."""
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix="rc kit "); self.addCleanup(t.cleanup); self.d = Path(t.name); self.kit = self.d / "private kit"
        (self.kit / "session-files").mkdir(parents=True); (self.kit / "bench.py").write_text("print('made up')\n"); (self.kit / "session-files/plan.json").write_text("{}\n")

    def test_kit_is_added_and_listed(self):
        p = unpack(B.build(self.d / "bench.zip", self.kit), self.d / "out"); sums = (p / "SHA256SUMS.txt").read_text()
        for n in ("bench-kit/bench.py", "bench-kit/session-files/plan.json"): self.assertEqual((p / n).read_bytes(), (self.kit / n[10:]).read_bytes()); self.assertIn(n, sums)
        self.assertIn("It is private", (p / "README.txt").read_text())

    def test_kit_never_goes_into_the_repository(self):
        with self.assertRaises(SystemExit): B.build(B.OUT, self.kit)
        with self.assertRaises(SystemExit): B.build(ROOT / "bench.zip", self.kit)
        self.assertFalse((ROOT / "bench.zip").exists())

    def test_another_image_in_the_kit_stops_the_build(self):
        (self.kit / "old.bin").write_bytes(b"\0" * 60000 + b"multi-x20000000-01030486")
        with self.assertRaises(SystemExit) as e: B.build(self.d / "bench.zip", self.kit)
        self.assertIn("bench-kit/old.bin", str(e.exception)); self.assertFalse((self.d / "bench.zip").exists())

    def test_an_empty_kit_stops_the_build(self):
        (self.d / "nothing").mkdir()
        with self.assertRaises(SystemExit): B.build(self.d / "bench.zip", self.d / "nothing")

    def test_the_public_package_names_no_kit_file(self):
        with zipfile.ZipFile(ARCHIVE) as z: self.assertEqual([n for n in z.namelist() if "bench-kit/" in n], [])


MADE_UP_SCRIPT = """import argparse, hashlib, json, os, sys
from pathlib import Path
p = argparse.ArgumentParser()
for n in ("image", "elf", "source", "data", "logdir"): p.add_argument("--" + n, type=Path, required=True)
a = p.parse_args()                      # --port isn't known here: a rehearsal that names one fails
os.environ["E1_ELF"] = str(a.elf); sys.path.insert(0, str(a.source / "milestone-e/tests"))
import test_milestone_e as T            # what the real script loads
r, b = T.mk(T.E1); fw = r.send("1 HELLO", passes=3)[-1]
steps = dict(S1="PASS", S2="NOT_ASSESSED", S3="PASS")
#CHANGE
left = sorted(k for k in os.environ if k.startswith(("BENCH_", "NM", "RC_LAB_")))
out = dict(overall="FAIL", image_sha256=hashlib.sha256(a.image.read_bytes()).hexdigest(), results=[dict(step=k, status=v) for k, v in steps.items()],
           fw=fw, elf=hashlib.sha256(a.elf.read_bytes()).hexdigest(), elf_path=str(a.elf), left=left)
(a.logdir / "sub").mkdir(); (a.logdir / "sub/raw.bin").write_bytes(b"Z,1,OK"); (a.logdir / "results.json").write_text(json.dumps(out))
sys.exit(2)
"""


class Rehearsal(unittest.TestCase):
    """tools/run_rehearsal.py from the unpacked package alone, with a made-up bench script. The real script is private."""
    @classmethod
    def setUpClass(cls):
        t = tempfile.TemporaryDirectory(prefix="rc rehearsal "); cls.addClassCleanup(t.cleanup); cls.d = Path(t.name); kit = cls.d / "kit"; kit.mkdir()
        (kit / "script.py").write_text(MADE_UP_SCRIPT); (kit / "plan.json").write_text('{"mandatory_steps": ["S1", "S2", "S3"]}'); (kit / "data.json").write_text("{}")
        (kit / "rehearsal.json").write_text(json.dumps({"format": "rc-lab-rehearsal/1", "script": "script.py", "data": "data.json", "plan": "plan.json", "results": "results.json",
                                                        "exit_code": 2, "not_assessed": ["S2"], "not_assessed_without_pseudo_terminal": ["S3"]}))
        cls.pkg = unpack(B.build(cls.d / "bench.zip", kit), cls.d / "clean folder")
        venv.create(cls.d / "plain", with_pip=False, symlinks=True)

    def setUp(self): self.out = Path(tempfile.mkdtemp(dir=self.d)) / "script out"; self.script(MADE_UP_SCRIPT)

    def script(self, text):
        """Changes the made-up script and the hash list with it."""
        f = self.pkg / "bench-kit/script.py"; f.write_text(text); s = self.pkg / "SHA256SUMS.txt"
        s.write_text(re.sub(r"(?m)^[0-9a-f]{64}(  bench-kit/script\.py)$", hashlib.sha256(f.read_bytes()).hexdigest() + r"\1", s.read_text()))

    def go(self, python=sys.executable, **env):
        e = {"PATH": str(self.d / "nothing"), "HOME": str(self.d), "PYTHONDONTWRITEBYTECODE": "1", **env}
        r = subprocess.run([str(python), str(self.pkg / "tools/run_rehearsal.py"), "--out", str(self.out)], env=e, cwd=self.d, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr

    def test_expected_result(self):
        rc, text = self.go(LC_ALL="C", BENCH_SERIAL_FACTORY="x:y", NM="/x", RC_LAB_AUTHORIZATION="/x"); self.assertEqual(rc, 0, text)
        for words in ("NOT A HARDWARE RESULT", "REHEARSAL AS EXPECTED (emulated)", "NOT_ASSESSED: S2.", "nothing about the module"): self.assertIn(words, text)
        r = json.loads((self.out / "EMULATED-results.json").read_text()); self.assertEqual((r["elf"], r["left"], "fw=p51r2e3" in r["fw"]), (B.ELF_SHA256, [], True), r)
        self.assertFalse(Path(r["elf_path"]).exists(), "the unpacked ELF stays behind")

    def test_every_file_is_marked(self):
        self.go(); names = {p.relative_to(self.out).as_posix() for p in self.out.rglob("*") if p.is_file()}
        self.assertEqual(names, {"REHEARSAL-NOT-HARDWARE.txt", "EMULATED-REHEARSAL-RESULT.json", "EMULATED-console.txt", "EMULATED-results.json", "sub/EMULATED-raw.bin"})
        self.assertIs(json.loads((self.out / "EMULATED-REHEARSAL-RESULT.json").read_text())["hardware"], False)
        t = [sys.executable, str(self.pkg / "tools/evidence_package.py")]; z = self.out.parent / "e.zip"
        for a in (["build", self.out, "--out", z], ["verify", z]): self.assertIn("EMULATED REHEARSAL, not a hardware result", subprocess.run([*t, *map(str, a)], capture_output=True, text=True).stdout)

    def test_other_results_are_not_as_expected(self):
        for change, words in (('steps["S1"] = "FAIL"', "S1: FAIL, expected PASS"), ('steps["S2"] = "PASS"', "S2: PASS, expected NOT_ASSESSED"), ('steps["S3"] = "NOT_ASSESSED"', "S3: NOT_ASSESSED, expected PASS"),
                              ('del steps["S3"]', "S3: no result"), ("sys.exit(0)", "exit code 0, expected 2"), ('sys.exit("crash")', "no result file")):
            self.script(MADE_UP_SCRIPT.replace("#CHANGE", change)); rc, text = self.go(); self.assertEqual((rc, "REHEARSAL NOT AS EXPECTED" in text, words in text), (1, True, True), (change, text)); shutil.rmtree(self.out)

    def test_it_does_not_start(self):
        rc, text = self.go(self.d / "plain/bin/python3"); self.assertEqual((rc, "unicorn 2.1.4 is needed" in text, "requirements-emulator.txt" in text), (2, True, True), text)
        extra = self.pkg / "firmware.elf"; extra.write_bytes(b"x"); rc, text = self.go(); extra.unlink(); self.assertEqual((rc, "not part of the package: firmware.elf" in text), (2, True), text)
        f = self.pkg / "milestone-e/tests/test_milestone_e.py"; good = f.read_bytes(); f.write_bytes(good + b"#"); rc, text = self.go(); f.write_bytes(good); self.assertEqual((rc, "altered: milestone-e" in text), (2, True), text)
        self.assertFalse(self.out.exists()); self.out.mkdir(); (self.out / "old").write_text("x"); rc, text = self.go(); self.assertEqual((rc, "exists already" in text), (2, True), text)
        self.out = self.pkg / "here"; rc, text = self.go(); self.assertEqual((rc, "outside the package" in text), (2, True), text)

    def test_public_package_has_no_rehearsal(self):
        p = unpack(ARCHIVE, self.d / "public"); r = subprocess.run([sys.executable, str(p / "tools/run_rehearsal.py"), "--out", str(self.out)], capture_output=True, text=True)
        self.assertEqual((r.returncode, "built without the bench kit" in r.stdout), (2, True), r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
