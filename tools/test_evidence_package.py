#!/usr/bin/env python3
"""The evidence tool, through its command line, on made-up session folders.   python3 tools/test_evidence_package.py"""
import hashlib, os, shutil, subprocess, sys, tempfile, unittest, zipfile
from pathlib import Path

TOOL = Path(__file__).resolve().parent / "evidence_package.py"


def run(*a):
    p = subprocess.run([sys.executable, "-I", "-S", str(TOOL), *map(str, a)], capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class Evidence(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.d = Path(t.name) / "bench PC"; self.s = self.d / "session 1"
        (self.s / "raw").mkdir(parents=True); (self.d / "workbench").mkdir()
        (self.s / "raw/usb_rx.bin").write_bytes(bytes(range(256)) * 40); (self.s / "events.jsonl").write_bytes(b'{"t":1}\r\n')
        (self.s / "empty.log").write_bytes(b""); (self.s / "Prüfung.txt").write_bytes(b"ok\n"); (self.d / "workbench/run.json").write_bytes(b"{}\n")
        self.z = self.d / "evidence.zip"

    def build(self, *more):
        before = {p: sha(p) for p in self.d.rglob("*") if p.is_file()}
        r = run("build", self.s, self.d / "workbench", "--out", self.z, *more)
        self.assertEqual({p: sha(p) for p in before}, before, "the session's own files were changed")
        return r

    def rewrite(self, change):
        """The same ZIP with changed contents and a matching own hash, so that only the inner check can find the fault."""
        with zipfile.ZipFile(self.z) as z: c = {i.filename: z.read(i) for i in z.infolist()}
        change(c)
        with zipfile.ZipFile(self.z, "w") as z: [z.writestr(n, b) for n, b in c.items()]
        return run("verify", self.z, "--sha256", sha(self.z))

    def test_build_then_verify_elsewhere(self):
        rc, out = self.build(); self.assertEqual(rc, 0, out); self.assertIn(sha(self.z), out)
        other = self.d.parent / "other"; other.mkdir()
        for n in ("evidence.zip", "evidence.zip.sha256"): shutil.copy(self.d / n, other / n)
        shutil.rmtree(self.s)
        rc, out = run("verify", other / "evidence.zip"); self.assertEqual((rc, "VERIFIED: 5 files" in out), (0, True), out)
        with zipfile.ZipFile(self.z) as z:
            self.assertEqual(set(z.namelist()), {"session 1/raw/usb_rx.bin", "session 1/events.jsonl", "session 1/empty.log", "session 1/Prüfung.txt", "workbench/run.json", "SHA256SUMS"})
            self.assertEqual(z.read("session 1/events.jsonl"), b'{"t":1}\r\n')

    def test_altered_byte(self):
        self.build(); rc, out = self.rewrite(lambda c: c.update({"session 1/raw/usb_rx.bin": b"\x01" + c["session 1/raw/usb_rx.bin"][1:]}))
        self.assertEqual((rc, "altered: session 1/raw/usb_rx.bin" in out), (1, True), out)

    def test_missing_file(self):
        self.build(); rc, out = self.rewrite(lambda c: c.pop("session 1/empty.log")); self.assertEqual((rc, "missing: session 1/empty.log" in out), (1, True), out)

    def test_unlisted_file(self):
        self.build(); rc, out = self.rewrite(lambda c: c.update({"session 1/extra.txt": b""})); self.assertEqual((rc, "not listed: session 1/extra.txt" in out), (1, True), out)

    def test_no_list(self):
        self.build(); rc, out = self.rewrite(lambda c: c.pop("SHA256SUMS")); self.assertEqual((rc, "SHA256SUMS is missing" in out), (1, True), out)

    def test_file_and_list_changed_together(self):
        """Contents and list agree, so only the ZIP's own hash shows it."""
        self.build(); own = sha(self.z)
        def change(c):
            c["workbench/run.json"] = b"[]\n"
            c["SHA256SUMS"] = c["SHA256SUMS"].replace(hashlib.sha256(b"{}\n").hexdigest().encode(), hashlib.sha256(b"[]\n").hexdigest().encode())
        self.assertEqual(self.rewrite(change)[0], 0)
        for a in ([], ["--sha256", own]):
            rc, out = run("verify", self.z, *a); self.assertEqual((rc, "its SHA-256 differs" in out), (1, True), out)

    def test_every_damaged_position(self):
        self.build(); good = self.z.read_bytes(); own = sha(self.z)
        for i in range(0, len(good), max(1, len(good) // 40)):
            self.z.write_bytes(good[:i] + bytes([good[i] ^ 0x10]) + good[i + 1:]); rc, out = run("verify", self.z, "--sha256", own)
            self.assertEqual((rc, "Traceback" in out), (1, False), (i, out))

    def test_own_hash_is_needed(self):
        self.build(); Path(str(self.z) + ".sha256").unlink(); rc, out = run("verify", self.z); self.assertEqual((rc, "own hash is missing" in out), (1, True), out)

    def test_nothing_is_overwritten(self):
        self.build(); h = sha(self.z); rc, out = self.build(); self.assertEqual((rc, "never overwritten" in out, sha(self.z)), (1, True, h), out)

    def test_refused_inputs(self):
        (self.d / "none").mkdir()
        for a in ([self.d / "none", "--out", self.z], [self.d / "absent", "--out", self.z], [self.s, self.s, "--out", self.z],
                  [self.s, "--out", self.s / "x.zip"], [self.s, "--out", self.d / "x.tar"], [self.s, "--out", self.z, "--checklist", self.d / "absent.md"]):
            rc, out = run("build", *a); self.assertEqual((rc, "FAILED" in out, "Traceback" in out), (1, True, False), (a, out))
        if os.name == "posix":
            (self.s / "link").symlink_to("/etc/hostname"); rc, out = run("build", self.s, "--out", self.z); self.assertEqual((rc, "a link" in out), (1, True), out)
        self.assertEqual([p.name for p in self.d.glob("*.zip*")], [])

    def test_checklist_shows_what_is_open(self):
        c = self.d / "list 5.md"; c.write_text("- [x] raw bytes\n- [ ] second computer\n", encoding="utf-8")
        rc, out = self.build("--checklist", c); self.assertEqual((rc, "open entries in the checklist: 1" in out, "second computer" in out, "raw bytes" in out), (0, True, True, False), out)
        with zipfile.ZipFile(self.z) as z: self.assertIn("CHECKLIST.md", z.namelist())


if __name__ == "__main__":
    unittest.main()
