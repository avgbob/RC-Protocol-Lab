#!/usr/bin/env python3
"""Scans files for personal identifiers and machine paths.   privacy_audit.py PATH [PATH...]
Flags: e-mail addresses other than GitHub noreply, Windows/Unix user-profile paths, COM-port-specific or host names
are not flagged. Exit 1 when anything is found."""
import os
import re
import sys
import zipfile

PAT = [("e-mail", re.compile(rb"[A-Za-z0-9._%+-]+@(?!users\.noreply\.github\.com)[A-Za-z0-9.-]+\.(?:com|net|org|io|fr|de|uk)\b")),
       ("windows profile path", re.compile(rb"[A-Za-z]:\\\\?Users\\\\?(?!<|you\b|USER|Public|someone\b)[A-Za-z0-9._-]+", re.I)),
       ("unix home path", re.compile(rb"/(?:home|Users)/(?!claude/tagdiag|<)[A-Za-z0-9._-]+/")),
       ("session path", re.compile(rb"/mnt/user-data|/tmp/claude"))]
ALLOW = (b"/home/claude/tagdiag",)
hits = 0


def scan(name, data):
    global hits
    for what, pat in PAT:
        if what == "e-mail" and "third_party/" in name.replace("\\", "/"):
            continue          # upstream authors' attribution in vendored licence headers: required, not personal data
        for m in pat.finditer(data):
            if any(a in data[max(0, m.start() - 4):m.end() + 24] for a in ALLOW):
                continue
            hits += 1
            print("%s: %s: %s" % (name, what, m.group(0)[:80].decode("latin1")))


for root in sys.argv[1:]:
    if root.endswith(".zip"):
        z = zipfile.ZipFile(root)
        for n in z.namelist():
            if n.endswith("/privacy_audit.py"):
                continue
            scan(root + "!" + n, z.read(n))
        continue
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for f in files:
            if f == "privacy_audit.py":          # this file holds the patterns themselves
                continue
            p = os.path.join(base, f)
            scan(os.path.relpath(p, root), open(p, "rb").read())
print("privacy audit: %d finding(s)" % hits)
sys.exit(1 if hits else 0)
