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
        want = {n: h for n, h in tree.items() if (under(n, B.COPY) and not under(n, B.LEAVE_OUT)) or n == "tools/evidence_package.py"}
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
        for n in ("hopdiag-ng/Check-Hardware.cmd", "hopdiag-ng/host/irx4/hwdiag.py", "hopdiag-ng/tools/edgetx_multi_check.py", "tools/evidence_package.py", "hopdiag-ng/host/p51ctl_link.py",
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
        for words in ("unicorn", "requirements-emulator.txt"): self.assertIn(words, a["error"]["message"])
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
