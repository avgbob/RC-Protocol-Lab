#!/usr/bin/env python3
"""Pack the evidence of a bench session into one ZIP with hashes, and verify such a ZIP on any computer.

    py tools\\evidence_package.py build  <session folder> [<another folder> ...] --out <name>.zip [--checklist <file>]
    py tools\\evidence_package.py verify <name>.zip [--sha256 <hash>]

build   reads the folders and changes nothing in them. The ZIP holds every file under its folder's name, and SHA256SUMS over
        all of them. The hash of the ZIP itself is written beside it as <name>.zip.sha256 and printed. --checklist adds the
        filled-in evidence list and counts the entries still open ("- [ ]").
verify  fails on an altered byte, a missing file and an unlisted file. The ZIP's own hash comes from --sha256 or the .sha256
        file beside it. Without either it fails, because nothing then ties the ZIP to the one that was made.
It shows that the files are the ones that were packed. It says nothing about what they prove.
Exit code: 0 verified, 1 not. Standard library only."""
import argparse
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import sys
import zipfile

SUMS = "SHA256SUMS"
CHUNK = 1 << 20


class Bad(Exception):
    pass


def digest(f):
    h = hashlib.sha256()
    for part in iter(lambda: f.read(CHUNK), b""): h.update(part)
    return h.hexdigest()


def file_digest(path):
    with open(path, "rb") as f: return digest(f)


def unsafe(name):
    """A name that can't be unpacked to the same place on every computer."""
    p = PurePosixPath(name)
    return (not name or p.is_absolute() or ".." in p.parts or p.as_posix() != name or re.search(r'[\x00-\x1f\\:*?"<>|]', name) is not None)


def collect(folders, checklist):
    files = []
    for folder in folders:
        root = Path(folder).resolve()
        if not root.is_dir(): raise Bad(f"not a folder: {folder}")
        n = len(files)
        def stop(e): raise Bad(f"can't read {e.filename}: {e.strerror}")
        for base, dirs, names in os.walk(root, onerror=stop):
            for d in dirs + names:
                if (Path(base) / d).is_symlink(): raise Bad(f"a link, not a file: {Path(base) / d}")
            for name in names: files.append((f"{root.name}/{(Path(base) / name).relative_to(root).as_posix()}", Path(base) / name))
        if len(files) == n: raise Bad(f"no files in {folder}")
    if checklist:
        if not Path(checklist).is_file(): raise Bad(f"no such file: {checklist}")
        files.append(("CHECKLIST" + Path(checklist).suffix, Path(checklist).resolve()))
    seen = {SUMS.lower(): SUMS}
    for name, _ in files:
        if unsafe(name): raise Bad(f"this name can't be unpacked on every computer: {name!r}")
        if name.lower() in seen: raise Bad(f"two files with the same name: {seen[name.lower()]} and {name}")
        seen[name.lower()] = name
    return sorted(files)


def build(folders, out, checklist=None):
    out = Path(out).resolve(); side = Path(str(out) + ".sha256")
    if out.suffix.lower() != ".zip": raise Bad("--out must end in .zip")
    for p in (out, side):
        if p.exists(): raise Bad(f"{p} exists already; evidence is never overwritten")
    for folder in folders:
        if out.is_relative_to(Path(folder).resolve()): raise Bad("write the ZIP outside the session's folders")
    files = collect(folders, checklist); part = Path(str(out) + ".part"); sums = []
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
            for name, path in files:
                h = hashlib.sha256()
                with open(path, "rb") as src, z.open(zipfile.ZipInfo.from_file(path, name, strict_timestamps=False), "w", force_zip64=True) as dst:
                    for block in iter(lambda: src.read(CHUNK), b""): h.update(block); dst.write(block)
                sums.append(f"{h.hexdigest()}  {name}\n")
            z.writestr(SUMS, "".join(sums).encode("utf-8"))
        for (name, path), line in zip(files, sums):
            if file_digest(path) != line[:64]: raise Bad(f"{name} changed while it was being packed: end the session first")
        whole = file_digest(part)
        check(part, whole)
        os.replace(part, out)
    finally:
        if part.exists(): part.unlink()
    side.write_bytes(f"{whole}  {out.name}\n".encode("utf-8"))
    return whole, len(files)


def expected_hash(path, given):
    if given: text = given
    else:
        side = Path(str(path) + ".sha256")
        if not side.is_file(): raise Bad(f"the ZIP's own hash is missing: give --sha256, or put {side.name} beside it")
        text = (side.read_text(encoding="utf-8").split() or [""])[0]
    if not re.fullmatch(r"[0-9a-fA-F]{64}", text): raise Bad("the ZIP's own hash isn't a SHA-256")
    return text.lower()


def check(path, whole):
    """Raises Bad with every fault found; returns the number of files."""
    faults = []
    if file_digest(path) != whole: faults.append("the ZIP isn't the one that was made: its SHA-256 differs")
    try:
        with zipfile.ZipFile(path) as z:
            names = [i.filename for i in z.infolist()]
            for n in sorted({n for n in names if names.count(n) > 1}): faults.append(f"twice in the ZIP: {n}")
            if SUMS not in names: raise Bad("\n".join(faults + [f"{SUMS} is missing"]))
            listed = {}
            for line in z.read(SUMS).decode("utf-8").split("\n"):
                if not line: continue
                m = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
                if not m or m[2] in listed: faults.append(f"{SUMS} has a bad line: {line!r}"); continue
                listed[m[2]] = m[1]
            if not listed: faults.append(f"{SUMS} lists nothing")
            present = set(names) - {SUMS}
            for n in sorted(present | set(listed)):
                if unsafe(n): faults.append(f"unsafe name: {n!r}")
                if n not in listed: faults.append(f"not listed: {n}")
                elif n not in present: faults.append(f"missing: {n}")
                else:
                    try:
                        with z.open(n) as f: same = digest(f) == listed[n]
                    except Exception: same = False          # a damaged entry can fail in zlib, in the CRC or in the header
                    if not same: faults.append(f"altered: {n}")
    except (zipfile.BadZipFile, UnicodeDecodeError, OSError) as e: faults.append(f"can't be read: {e}")
    if faults: raise Bad("\n".join(faults))
    return len(listed)


def rehearsals(names): return sorted({n.rsplit("/", 1)[0] for n in names if n.endswith("/REHEARSAL-NOT-HARDWARE.txt")})


def say_rehearsals(path):
    with zipfile.ZipFile(path) as z: found = rehearsals(z.namelist())
    for n in found: print(f"NOTE: {n} is an EMULATED REHEARSAL, not a hardware result")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="do", required=True)
    b = sub.add_parser("build"); b.add_argument("folder", nargs="+"); b.add_argument("--out", required=True); b.add_argument("--checklist")
    v = sub.add_parser("verify"); v.add_argument("zip"); v.add_argument("--sha256")
    a = ap.parse_args(argv)
    try:
        if a.do == "build":
            whole, n = build(a.folder, a.out, a.checklist)
            print(f"{n} files packed and verified\n{whole}  {Path(a.out).name}"); say_rehearsals(a.out)
            if a.checklist:
                still = [line.strip() for line in Path(a.checklist).read_text(encoding="utf-8", errors="replace").splitlines() if re.match(r"\s*[-*] \[ \]", line)]
                print(f"open entries in the checklist: {len(still)}"); [print("  " + s) for s in still]
            else: print("no checklist given")
        else:
            n = check(a.zip, expected_hash(a.zip, a.sha256)); print(f"VERIFIED: {n} files and the ZIP's own hash"); say_rehearsals(a.zip)
    except (Bad, OSError) as e:
        print("FAILED\n" + "\n".join("  " + s for s in str(e).split("\n"))); return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
