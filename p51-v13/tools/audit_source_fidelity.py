#!/usr/bin/env python3
"""Per-file source-fidelity audit of a generated amalgamation (amalgamated.cpp) against buildsrc.

    python3 tools/audit_source_fidelity.py <amalgamated.cpp> [--src buildsrc/Multiprotocol] [--json]

Status per buildsrc .ino:
  verbatim        its '#line 1' section equals the file exactly (generated prototype block excepted)
  MISATTRIBUTED   file text is compiled verbatim, but under another file's '#line 1' marker
  STALE           a section exists but differs; the diff (buildsrc -> compiled) is printed
  MISSING         neither a section nor the verbatim text is present
plus DUPLICATED for a file whose marker appears more than once.  Exit 1 unless all verbatim.
"""
import argparse
import difflib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import build_manual as recipe  # noqa: E402


def audit(cpp, src):
    marks = list(recipe.SECTION.finditer(cpp))
    bodies = {}
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(cpp)
        body = cpp[m.end() + 1:end]
        if m["name"] == "Multiprotocol.ino":
            at, block = recipe._prototype_block(body)
            lines = body.split("\n")
            body = "\n".join(lines[:at] + lines[at + len(block):])
        bodies.setdefault(m["name"], []).append(body)
    rows = []
    for f in sorted(src.glob("*.ino")):
        text = f.read_text()
        got = bodies.get(f.name, [])
        row = {"file": f.name}
        if len(got) > 1:
            row["status"] = "DUPLICATED"
        elif got and got[0] == text + "\n":
            row["status"] = "verbatim"
        elif got and got[0].startswith(text + "\n"):
            extra = got[0][len(text) + 1:]
            row["status"] = "STALE"
            row["extra_compiled_text"] = [p.name for p in src.glob("*.ino") if p.name != f.name
                                          and p.read_text().strip("\n") and p.read_text().strip("\n") in extra]
            row["diff"] = [f"(buildsrc text intact, followed by {len(extra.splitlines())} extra compiled lines)"]
        elif got:
            row["status"] = "STALE"
            row["diff"] = [l for l in difflib.unified_diff(text.split("\n"), got[0][:-1].split("\n"),
                           "buildsrc/" + f.name, "compiled/" + f.name, n=0, lineterm="")]
        else:
            host = [n for n, b in bodies.items() if text.strip("\n") in b[0]]
            row["status"] = "MISATTRIBUTED" if host else "MISSING"
            if host:
                row["compiled_under"] = host
        rows.append(row)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cpp")
    ap.add_argument("--src", default=str(HERE / "buildsrc/Multiprotocol"))
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    rows = audit(Path(a.cpp).read_text(), Path(a.src))
    if a.json:
        print(json.dumps(rows, indent=1))
    else:
        bad = [r for r in rows if r["status"] != "verbatim"]
        print(f"{len(rows)} buildsrc .ino files; {len(rows) - len(bad)} verbatim; {len(bad)} not")
        for r in bad:
            extra = (" under " + ", ".join(r["compiled_under"])) if "compiled_under" in r else ""
            if r.get("extra_compiled_text"):
                extra += " (extra text is " + ", ".join(r["extra_compiled_text"]) + ")"
            print(f"  {r['status']:13} {r['file']}{extra}")
            for line in r.get("diff", [])[:14]:
                print("      " + line[:160])
    sys.exit(0 if all(r["status"] == "verbatim" for r in rows) else 1)


if __name__ == "__main__":
    main()
