#!/usr/bin/env python3
"""Scans files for personal identifiers and machine paths.   privacy_audit.py PATH [PATH...]
Patterns: host/hdcoll/privacy.py (shared with the contributor export). Exit 1 when anything is found."""
import os
import sys
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "host", "hdcoll"))
import privacy  # noqa: E402

SKIP = ("privacy_audit.py", "privacy.py")          # these files hold the patterns themselves


def main(roots):
    hits = []
    for root in roots:
        if root.endswith(".zip"):
            z = zipfile.ZipFile(root)
            for n in z.namelist():
                if n.rsplit("/", 1)[-1] in SKIP:
                    continue
                hits += privacy.scan(root + "!" + n, z.read(n))
            continue
        for base, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
            for f in files:
                if f in SKIP:
                    continue
                p = os.path.join(base, f)
                hits += privacy.scan(os.path.relpath(p, root), open(p, "rb").read())
    for h in hits:
        print("%s: %s: %s" % h)
    print("privacy audit: %d finding(s)" % len(hits))
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
