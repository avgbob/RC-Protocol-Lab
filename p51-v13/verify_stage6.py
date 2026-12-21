"""Verify the packaged image, build inputs, and contributor archive."""
from pathlib import Path
import hashlib
import json
import zipfile

root = Path(__file__).resolve().parent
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
        assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == digest, name
checks = {}
for line in (kit / "SHA256SUMS.txt").read_text().splitlines():
    digest, name = line.split("  ", 1)
    checks[name] = digest
    assert hashlib.sha256((kit / name).read_bytes()).hexdigest() == digest, name
with zipfile.ZipFile(root / "P51-CONFIGURABLE-DIAGNOSTIC-KIT.zip") as archive:
    for name, digest in checks.items():
        data = archive.read("P51-Configurable-Diagnostic/" + name)
        assert hashlib.sha256(data).hexdigest() == digest, name
    assert archive.read("P51-Configurable-Diagnostic/SHA256SUMS.txt") == (kit / "SHA256SUMS.txt").read_bytes()
assert provenance["hardware_validation"] == "not performed"
print(f"Package, signature, source and build-object hashes: PASS ({len(binary)} bytes; {len(checks)} kit files)")
