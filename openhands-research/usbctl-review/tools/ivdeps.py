"""Locate the independent-verification (IV) emulator modules this review depends on.

Pinned dependency (the exact code the 2026-12-21 review ran):
    branch  claude/independent-research-verification
    commit  7cb16db36e31ff5fd8c03b89ed90640eae9a1ae5
    files   independent-verification/tools/iv_ctl_emu.py    blob a1fe008375bd54060c894401a4d21964c9a1eb2b
            independent-verification/tools/iv_spec_model.py blob e09d2c3980a0de92f67fd30653477917d2203c66

Resolution order:
  1. $IV_TOOLS (a directory containing the two files)
  2. <this review>/deps/iv-7cb16db/   (created by setup_deps.sh)
Later IV commits (25fb0c0 onward) changed iv_ctl_emu.py; they are NOT the pinned dependency. The blob check below
refuses a mismatching copy unless IV_ALLOW_UNPINNED=1."""
import hashlib, os, sys
from pathlib import Path

PIN_COMMIT = "7cb16db36e31ff5fd8c03b89ed90640eae9a1ae5"
PIN_BLOBS = {"iv_ctl_emu.py": "a1fe008375bd54060c894401a4d21964c9a1eb2b",
             "iv_spec_model.py": "e09d2c3980a0de92f67fd30653477917d2203c66"}
REVIEW = Path(__file__).resolve().parent.parent
DEFAULT = REVIEW / "deps" / f"iv-{PIN_COMMIT[:7]}"


def git_blob(p):
    d = p.read_bytes(); return hashlib.sha1(b"blob %d\0" % len(d) + d).hexdigest()


def iv_tools():
    d = Path(os.environ.get("IV_TOOLS") or DEFAULT).resolve()
    missing = [f for f in PIN_BLOBS if not (d / f).is_file()]
    if missing:
        sys.exit(f"IV dependency not found in {d} ({', '.join(missing)}). Run setup_deps.sh or set IV_TOOLS.")
    bad = [f for f, b in PIN_BLOBS.items() if git_blob(d / f) != b]
    if bad and os.environ.get("IV_ALLOW_UNPINNED") != "1":
        sys.exit(f"{d}: {', '.join(bad)} differ from the pinned commit {PIN_COMMIT}. Set IV_ALLOW_UNPINNED=1 to override.")
    if str(d) not in sys.path: sys.path.insert(0, str(d))
    return d
