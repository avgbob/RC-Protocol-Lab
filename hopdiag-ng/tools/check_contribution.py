#!/usr/bin/env python3
"""Re-checks a contribution saved by the toy aircraft recorder page (sniffer_web + XN297Dump addition).

  python3 tools/check_contribution.py FILE.zip|FILE.txt [--json]

For every recording with an "@check" line, the recording's device lines are checked again with the Python reference
implementation (host/hdcoll/capture_check.py), with the same context the page used (the "context" list of the @check
line). The Python result must equal the page's (JavaScript) result field for field. Prints one line per recording, the
agreement, and which required steps are still missing. Exit 1 on any disagreement."""
import json
import os
import sys
import zipfile

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(H, "host", "hdcoll"))
import capture_check as CC  # noqa: E402

REQUIRED = ("tx_alone", "bind", "link_rest")
REQUIRED_CONTROLS = ("throttle", "aileron", "elevator")


def read(path):
    if path.endswith(".zip"):
        z = zipfile.ZipFile(path)
        names = [n for n in z.namelist() if n.endswith(".txt")]
        if len(names) != 1:
            raise SystemExit("expected one .txt inside the zip, found %s" % names)
        return z.read(names[0]).decode("utf-8")
    return open(path, encoding="utf-8", newline="").read()


def segments(text):
    header, segs, cur = {}, [], None
    for l in text.splitlines():
        if cur is None and l.startswith("# ") and ":" in l:
            k, v = l[2:].split(":", 1)
            header[k.strip()] = v.strip()
            continue
        if l.startswith("@step "):
            p = l.split(" ", 2)
            cur = {"step": int(p[1]), "title": p[2] if len(p) > 2 else "", "device": [], "check": None, "marks": []}
            segs.append(cur)
            continue
        if cur is None:
            continue
        if l.startswith("@check "):
            cur["check"] = json.loads(l[7:])
        elif l.startswith(("@system ", "@note ", "@time ")):
            k, v = l[1:].split(" ", 1)
            cur[k] = v
        elif l.startswith("@mark "):
            cur["marks"].append(l)
        elif not l.startswith("@"):
            cur["device"].append(l)
    return header, segs


def recheck(text):
    header, segs = segments(text)
    by_key = {(s["step"], s.get("time")): s for s in segs}
    done, rows = {}, []
    for s in sorted([s for s in segs if s["check"]], key=lambda s: s.get("time") or ""):
        c = s["check"]
        ctx = []
        missing = []
        for ref in c.get("context", []):
            k = (ref["step"], ref["time"])
            if k in done:
                ctx.append(done[k])
            else:
                missing.append(k)
        dev = "\n".join(s["device"]) + "\n"
        r = CC.check(dev, c["step"], control=c.get("control"), context=ctx)
        done[(s["step"], s.get("time"))] = r
        mine = CC.golden(r)
        page = {k: c.get(k) for k in mine}
        rows.append({"step": s["step"], "title": s["title"], "check_step": c["step"], "control": c.get("control"),
                     "page": page, "python": mine, "agree": page == mine and not missing, "context_missing": missing,
                     "packets": r["summary"]["packets"], "spec_page": c.get("spec"), "spec_python": CC.SPEC["version"]})
    ok_steps = {(x["check_step"], x["control"]) for x in rows if x["python"]["verdict"] in ("valid", "instrument-limited")}
    todo = [st for st in REQUIRED if not any(k[0] == st for k in ok_steps)] + \
           ["control:" + c for c in REQUIRED_CONTROLS if ("control", c) not in ok_steps]
    return {"header": header, "rows": rows, "agree": all(x["agree"] for x in rows), "still_needed": todo}


if __name__ == "__main__":
    res = recheck(read(sys.argv[1]))
    if "--json" in sys.argv:
        print(json.dumps(res, indent=1, default=str))
    else:
        h = res["header"]
        print("aircraft: %s | radio: %s | %s" % (h.get("aircraft", "?"), h.get("radio", "?"), h.get("capture-check", "?")))
        for x in res["rows"]:
            print("%-2s step %d %-38s %-18s %s%s" % ("ok" if x["agree"] else "XX", x["step"], x["title"][:38], x["python"]["verdict"],
                                                  ", ".join(x["python"]["reasons"]) or "-",
                                                  "" if x["agree"] else "   page: %s" % x["page"]))
        print("page and Python agree: %s | still needed: %s" % (res["agree"], ", ".join(res["still_needed"]) or "nothing"))
    sys.exit(0 if res["agree"] else 1)
