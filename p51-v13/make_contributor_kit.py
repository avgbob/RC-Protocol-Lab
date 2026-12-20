#!/usr/bin/env python3
"""Package existing signed binaries and the read-only Windows terminal launcher."""
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

HERE = Path(__file__).resolve().parent
KIT = HERE / "contributor-kit"
OUT = HERE / "P51_V13_DIAGNOSTIC_KIT_20261220.zip"
VARIANTS = ("stock-handshake", "generated", "stock-id", "confirm-listen")


def main():
    firmware = KIT / "firmware"
    firmware.mkdir(parents=True, exist_ok=True)
    sums = []
    for variant in VARIANTS:
        name = f"P51_V13_{variant.upper().replace('-', '_')}_AETR.bin"
        source = HERE / "dist" / name
        manifest = HERE / "dist" / f"{variant}.json"
        info = json.loads(manifest.read_text(encoding="utf-8"))
        data = source.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        assert digest == info["sha256"], name
        assert data[-24:] == b"multi-x00001b81-01030477", name
        assert len(data) < 120808, name
        shutil.copyfile(source, firmware / name)
        shutil.copyfile(manifest, firmware / manifest.name)
        sums.append(f"{digest}  firmware/{name}")
    (KIT / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="ascii")
    files = sorted(p for p in KIT.rglob("*") if p.is_file() and "__pycache__" not in p.parts
                   and "captures" not in p.parts and p.name != "test_simulated.py"
                   and not p.name.startswith("P51-Diagnostic-Export-"))
    with zipfile.ZipFile(OUT, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in files:
            relative = path.relative_to(KIT).as_posix()
            item = zipfile.ZipInfo("P51-V13-Diagnostic/" + relative, (2026, 12, 20, 12, 0, 0))
            item.compress_type = zipfile.ZIP_DEFLATED
            item.external_attr = 0o644 << 16
            archive.writestr(item, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(OUT) as archive:
        assert len(archive.namelist()) == len(files)
        for name in archive.namelist():
            assert archive.read(name) == (KIT / name.split("/", 1)[1]).read_bytes()
    print(f"{OUT}  SHA-256 {hashlib.sha256(OUT.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
