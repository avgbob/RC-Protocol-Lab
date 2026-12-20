#!/usr/bin/env python3
"""Builds the contributor recorder page (app/recorder.html) served by the HOPDIAG-NG application in --contributor mode.

  python3 tools/build_recorder_page.py [--check]

The look and the step-card interface are Raphael Coeffic's sniffer_web page (contrib/sniffer_web/upstream/index.html,
mpm-v2 commit 374a1d4, GPL-3.0): its stylesheet, its status / enable / download helpers are taken from the vendored page
by exact anchors (the build stops if the upstream page changed). Nothing of the upstream page's serial, flashing, bench,
transmit or clone code is included: the recordings are made by the application's discovery engine, the page only shows
its instructions (contrib/recorder/recorder.js). --check fails when app/recorder.html is not up to date."""
import hashlib
import os
import re
import sys

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UP = os.path.join(H, "contrib", "sniffer_web", "upstream", "index.html")
UP_SHA = "d84fb5d2263eeec9fda3558c64da065223bf0c6ec7832bca949aefe45a9b6cf2"
OUT = os.path.join(H, "app", "recorder.html")
# never in the recorder page (checked on the result)
FORBIDDEN = re.compile(r"navigator\.serial|requestPort|fhtx|clone|benchCmd|enterBl|b-flash|transmit\(|\btx \d|fhgap|SANWA", re.I)

EXTRA_CSS = """
.now { position: sticky; top: 0; z-index: 2; background: var(--card); border: 2px solid var(--accent); border-radius: 10px;
       padding: 12px 16px; margin: 12px 0; box-shadow: 0 4px 14px rgba(0,0,0,.12); }
.now .prompt { font-size: 1.35rem; font-weight: 600; margin: 4px 0; }
.now .prompt.go { color: var(--ok); font-size: 1.6rem; }
.nowstep { color: var(--muted); font-size: .9em; }
.step.current { background: var(--code); border-radius: 8px; padding-left: 8px; }
.step.skipped { opacity: .6; }
.step h3::after { content: attr(data-mark); margin-left: 8px; font-weight: 400; font-size: .9em; }
.step.complete h3::after { color: var(--ok); } .step.partial h3::after, .step.insufficient h3::after { color: var(--bad); }
#termout { max-height: 22rem; overflow: auto; font-size: .78rem; white-space: pre-wrap; background: var(--code); padding: 8px; }
"""


def take(src, start, end):
    """the upstream text from `start` up to and including `end`; both must occur exactly once"""
    for a in (start, end):
        if src.count(a) != 1:
            raise SystemExit("anchor found %d times (expected 1): %r" % (src.count(a), a[:60]))
    i = src.index(start)
    j = src.index(end, i) + len(end)
    return src[i:j]


def build():
    src = open(UP, encoding="utf-8").read()
    if hashlib.sha256(src.encode("utf-8")).hexdigest() != UP_SHA:
        raise SystemExit("upstream page changed: review the anchors, then update UP_SHA")
    css = take(src, "<style>\n:root {", "a { color: var(--accent); }\n</style>")
    css = css.replace("</style>", EXTRA_CSS + "</style>")
    helpers = (take(src, "const $ = (id) => document.getElementById(id);", "const $ = (id) => document.getElementById(id);") + "\n" +
               take(src, 'function status(id, text, kind = "") {', 'function enable(id, on) { $(id).classList.toggle("off", !on); }') + "\n" +
               take(src, "function download(blob, name) {", "  setTimeout(() => URL.revokeObjectURL(a.href), 10000);\n}"))
    body = open(os.path.join(H, "contrib", "recorder", "body.html"), encoding="utf-8").read()
    js = open(os.path.join(H, "contrib", "recorder", "recorder.js"), encoding="utf-8").read()
    page = ("<!doctype html>\n<html lang=\"en\">\n<!-- Built by HOPDIAG-NG tools/build_recorder_page.py. Look and step interface: "
            "Raphael Coeffic's sniffer_web page (mpm-v2 tools/sniffer_web/index.html, commit 374a1d4, GPL-3.0): stylesheet and the "
            "status / enable / download helpers taken unchanged. Nothing of its serial, flashing or sending code. -->\n<head>\n"
            "<meta charset=\"utf-8\">\n<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            "<title>SAYZON aircraft recorder</title>\n" + css + "\n</head>\n<body>\n" + body +
            "\n<script>\n\"use strict\";\n/* from sniffer_web (unchanged) */\n" + helpers + "\n/* HOPDIAG-NG */\n" + js + "</script>\n</body>\n</html>\n")
    bad = FORBIDDEN.findall(page)
    if bad:
        raise SystemExit("forbidden code in the recorder page: %s" % sorted(set(bad)))
    return page


if __name__ == "__main__":
    page = build()
    if "--check" in sys.argv:
        cur = open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else ""
        if cur != page:
            raise SystemExit("app/recorder.html is not up to date: run tools/build_recorder_page.py")
        print("app/recorder.html up to date")
    else:
        open(OUT, "w", encoding="utf-8", newline="\n").write(page)
        print("%s  %d bytes  sha256 %s" % (OUT, len(page), hashlib.sha256(page.encode("utf-8")).hexdigest()[:16]))
