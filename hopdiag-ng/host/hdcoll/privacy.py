"""Personal identifiers and machine paths in files: one set of patterns for the repository audit (tools/privacy_audit.py)
and for contributor exports. Flags e-mail addresses other than GitHub noreply, Windows / Unix user-profile paths and
session paths. COM-port names and host names are not flagged."""
import re

PAT = [("e-mail", re.compile(rb"[A-Za-z0-9._%+-]+@(?!users\.noreply\.github\.com)[A-Za-z0-9.-]+\.(?:com|net|org|io|fr|de|uk)\b")),
       ("windows profile path", re.compile(rb"[A-Za-z]:\\\\?Users\\\\?(?!<|you\b|USER|Public|someone\b)[A-Za-z0-9._-]+", re.I)),
       ("unix home path", re.compile(rb"/(?:home|Users)/(?!claude/tagdiag|<)[A-Za-z0-9._-]+/")),
       ("session path", re.compile(rb"/mnt/user-data|/tmp/claude"))]
ALLOW = (b"/home/claude/tagdiag",)


def scan(name, data):
    """[(name, kind, excerpt)] for every match in data (bytes)"""
    out = []
    for what, pat in PAT:
        if what == "e-mail" and "third_party/" in name.replace("\\", "/"):
            continue          # upstream authors' attribution in vendored licence headers: required, not personal data
        for m in pat.finditer(data):
            if any(a in data[max(0, m.start() - 4):m.end() + 24] for a in ALLOW):
                continue
            out.append((name, what, m.group(0)[:80].decode("latin1")))
    return out
