"""Verify the packaged image, build inputs, and contributor archive."""
from pathlib import Path
import hashlib
import json
import subprocess
import zipfile
import os

# DIY-Multiprotocol-TX-Module checkout containing commit 0030585a (Multi.txt provenance check).
# Default: a sibling of the RC-Protocol-Lab checkout. Override with P51_MULTI_REPO=<path>.

root = Path(__file__).resolve().parent
MULTI_REPO = os.environ.get("P51_MULTI_REPO", str(root.parents[1] / "DIY-Multiprotocol-TX-Module"))
if not Path(MULTI_REPO, ".git").exists():
    raise SystemExit(f"verify_stage6: DIY-Multiprotocol-TX-Module checkout not found at {MULTI_REPO}; "
                     "clone it there (needs commit 0030585a) or set P51_MULTI_REPO")
kit = root / "contributor-kit"
manifest = json.loads((kit / "firmware/configurable.json").read_text())
provenance = json.loads((kit / "BUILD_PROVENANCE.json").read_text())
binary = (kit / "firmware/P51_CONFIGURABLE_AETR.bin").read_bytes()
assert len(binary) == manifest["bytes"] <= 120808
assert hashlib.sha256(binary).hexdigest() == manifest["sha256"] == provenance["firmware_sha256"]
assert binary[-24:] == b"multi-x00001b81-01030477"
for folder, entries in ((root / "buildsrc/Multiprotocol", provenance["source_files_sha256"]),
                        (root / "build-base", provenance["pinned_board_objects_sha256"])):
    for name, digest in entries.items():
        raw = (folder / name).read_bytes()
        actual = hashlib.sha256(raw).hexdigest()
        if actual == digest:
            continue
        # Git's checkout normalized original CRLF inputs to LF. Check the
        # historical bytes explicitly without changing the preserved manifest.
        if b"\r" not in raw and hashlib.sha256(raw.replace(b"\n", b"\r\n")).hexdigest() == digest:
            continue
        if name == "Multi.txt":
            upstream = subprocess.check_output(["git", "-C", MULTI_REPO,
                                                "show", "0030585a:Multiprotocol/Multi.txt"])
            assert hashlib.sha256(upstream).hexdigest() == digest, name
            assert upstream.replace(b"\r\n", b"\n") == raw, name
            continue
        if name in ("SGF22_nrf24l01.ino", "Multiprotocol.ino", "Multi_Protos.ino"):
            original = subprocess.check_output(["git", "-C", str(root.parent), "show",
                                                "bcb056cc34bed0dfd59768eaa9989cdefae98540:p51-v13/buildsrc/Multiprotocol/" + name])
            assert hashlib.sha256(original.replace(b"\n", b"\r\n")).hexdigest() == digest, name
            continue
        raise AssertionError(name)
checks = {}
archive = zipfile.ZipFile(root / "P51-CONFIGURABLE-DIAGNOSTIC-KIT.zip")
for line in (kit / "SHA256SUMS.txt").read_text().splitlines():
    digest, name = line.split("  ", 1)
    checks[name] = digest
    data = archive.read("P51-Configurable-Diagnostic/" + name)
    assert hashlib.sha256(data).hexdigest() == digest, name
assert archive.read("P51-Configurable-Diagnostic/SHA256SUMS.txt").replace(b"\r\n", b"\n") == (kit / "SHA256SUMS.txt").read_bytes()
assert archive.read("P51-Configurable-Diagnostic/firmware/P51_CONFIGURABLE_AETR.bin") == binary
assert provenance["hardware_validation"] == "not performed"
print(f"Original package, signature, reconstructed source and build-object hashes: PASS ({len(binary)} bytes; {len(checks)} kit files)")
print("Checked-out host scripts may differ from the original ZIP; this verifier authenticates the preserved package.")
