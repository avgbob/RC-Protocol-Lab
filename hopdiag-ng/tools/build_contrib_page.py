#!/usr/bin/env python3
"""Builds the contributor recording page: Raphael Coeffic's sniffer_web page (contrib/sniffer_web/upstream/index.html,
mpm-v2 commit 374a1d4, unmodified) plus the HOPDIAG-NG XN297Dump listen-only addition and the capture check.

  python3 tools/build_contrib_page.py OUT.html

Every edit is anchored on text that must occur exactly once in the upstream page; the build stops if an anchor is
missing, so a changed upstream page is noticed instead of patched blindly."""
import hashlib
import json
import os
import sys

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UP = os.path.join(H, "contrib", "sniffer_web", "upstream", "index.html")
UP_SHA = "d84fb5d2263eeec9fda3558c64da065223bf0c6ec7832bca949aefe45a9b6cf2"
ADDON = os.path.join(H, "contrib", "sniffer_web", "xn297_addon.js")
CCJS = os.path.join(H, "contrib", "web", "capture_check.js")
SPEC = os.path.join(H, "host", "hdcoll", "capture_check_spec.json")


def edit(s, old, new, count=1):
    n = s.count(old)
    if n != count:
        raise SystemExit("anchor found %d times (expected %d): %r" % (n, count, old[:80]))
    return s.replace(old, new)


def build():
    src = open(UP, encoding="utf-8").read()
    if hashlib.sha256(src.encode("utf-8")).hexdigest() != UP_SHA:
        raise SystemExit("upstream page changed: review the anchors, then update UP_SHA")
    spec = json.load(open(SPEC, encoding="utf-8"))
    s = src
    s = edit(s, "<title>Futaba Sniffer</title>", "<title>Toy aircraft recorder (XN297)</title>")
    s = edit(s, "<!doctype html>\n<html lang=\"en\">", "<!doctype html>\n<html lang=\"en\">\n<!-- Built by HOPDIAG-NG tools/build_contrib_page.py from "
             "Raphael Coeffic's sniffer_web page (mpm-v2 tools/sniffer_web/index.html, commit 374a1d4, GPL-3.0) with the XN297Dump "
             "listen-only addition and the HOPDIAG-NG capture check (spec %s). -->" % spec["version"])
    s = edit(s, "<h1>Futaba Sniffer</h1>", "<h1>Toy aircraft recorder</h1>\n<p class=\"sub\"><b>For toy aircraft with an XN297-family radio "
             "(SAYZON, Park10 and similar)</b>, recorded with a MULTI-Module radio that runs the XN297Dump debug firmware. Each recording "
             "is checked as soon as it ends; you are told at once if a step has to be done again. Nothing is sent to your radio or "
             "aircraft by this page. Based on Raphael Coeffic's Futaba Sniffer, which also works here with a Sonoff stick.</p>")
    s = edit(s, "<p class=\"sub\">Records what a Futaba FASST", "<details><summary>Also: Futaba, Sanwa and Mini-Z radios with a "
             "Sonoff stick</summary>\n<p class=\"sub\">Records what a Futaba FASST")
    s = edit(s, "same stick.</p>", "same stick.</p>\n</details>")
    s = edit(s, "<h2><span class=\"num\">1</span>Plug in the stick</h2>",
             "<h2><span class=\"num\">1</span>Connect the capture device</h2>\n"
             "<p class=\"status warn\"><b>Safety first:</b> remove the propellers (or unplug the motors) before you switch the aircraft on, "
             "and keep them off for every step. Keep the aircraft on the table.</p>\n"
             "<h3>A MULTI-Module radio with the XN297Dump debug firmware</h3>\n"
             "<p>Connect the USB port <b>on the module itself</b> to this computer, switch the radio on, then choose the module.</p>\n"
             "<div class=\"row\"><button id=\"b-multi\">Choose the radio's MULTI module</button> "
             "<button class=\"plain\" id=\"b-multi-any\">It isn't in the list</button></div>\n"
             "<div class=\"status\" id=\"st-multi\"></div>\n"
             "<details open><summary>How to set up the radio (once)</summary><ol>"
             "<li>The module must run a MULTI firmware <b>debug build that includes XN297Dump</b>. This page doesn't install firmware. "
             "Whoever asked you to record can tell you how to get that build.</li>"
             "<li>On the radio, make a new model (keep your flying model as it is). In its setup choose the MULTI protocol "
             "<b>XN297Dump</b> and the sub-protocol <b>AUTO</b>.</li>"
             "<li>Select that model whenever you record. To fly again, select your normal model.</li>"
             "<li>After choosing the module above, this page says whether it sees XN297Dump output.</li></ol></details>\n"
             "<h3>Or: a Sonoff ZBDongle-P stick</h3>")
    s = edit(s, "<label for=\"f-radio\">Radio and module (e.g. \"T10CG\", \"8FG + TM-8\")</label>",
             "<label for=\"f-aircraft\">Aircraft (e.g. \"SAYZON P-51\")</label>\n<input id=\"f-aircraft\" autocomplete=\"off\">\n"
             "<label for=\"f-radio\">Radio and module (e.g. \"Taranis Q X7 + iRangeX IRX4 Plus\")</label>")
    s = edit(s, "<select id=\"f-system\">\n", "<select id=\"f-system\">\n  <option value=\"xn297\" selected>XN297 toy aircraft (MULTI XN297Dump)</option>\n")
    s = edit(s, ".done { color: var(--ok); }", ".done { color: var(--ok); }\n.step.redo h3::after { content: \" — record again\"; color: var(--bad); font-weight: 400; }")
    # record(): the listen-only path, and no bench command to a MULTI module
    s = edit(s, "async function record(step, index, li) {\n  if (running) return;\n",
             "async function record(step, index, li) {\n  if (running) return;\n"
             "  if (system().listen) return recordListen(step, index, li);\n"
             "  if (mode === \"listen\") {\n    const lv = li.querySelector(\".live\");\n"
             "    lv.textContent = \"This radio system can be decoded by the optional Sonoff stick. With a MULTI module, choose the XN297 toy aircraft system.\";\n"
             "    lv.className = \"live status\";\n    return;\n  }\n")
    # save: aircraft and capture-check version in the header
    s = edit(s, "    `# radio: ${one($(\"f-radio\").value)}`,",
             "    `# aircraft: ${one($(\"f-aircraft\").value)}`,\n    `# radio: ${one($(\"f-radio\").value)}`,\n"
             "    `# capture-check: ${CC_SPEC.result_format} spec ${CC_SPEC.version}`,")
    s = edit(s, "  const radio = $(\"f-radio\").value.trim().replace(/[^A-Za-z0-9_-]+/g, \"-\") || \"radio\";",
             "  const radio = ($(\"f-aircraft\").value.trim() || $(\"f-radio\").value.trim()).replace(/[^A-Za-z0-9_-]+/g, \"-\") || \"radio\";")
    # auto-connect at load: a MULTI module is only listened to (no bench "info" probe)
    s = edit(s, "    if (ports.length === 1 && !port) {\n      port = ports[0];\n      await afterConnect();\n    }",
             "    if (ports.length === 1 && !port) {\n      port = ports[0];\n      if (isMulti(port)) await connectListen();\n      else await afterConnect();\n    }")
    s = edit(s, "    port = null; link = null; mode = null; running = null;",
             "    port = null; link = null; mode = null; running = null; xn.onLine = null; $(\"f-system\").disabled = false;\n"
             "    status(\"st-multi\", \"\");")
    # the addition, the checker and its spec, before the page's last block
    addon_steps, addon = open(ADDON, encoding="utf-8").read().split("// @@SYSTEM-END", 1)
    addon = addon.split("\n", 1)[1]
    s = edit(s, "const system = () => SYSTEMS[$(\"f-system\").value];\n",
             "// HOPDIAG-NG: the XN297 toy aircraft system (contrib/sniffer_web/xn297_addon.js)\n" + addon_steps +
             "\nconst system = () => SYSTEMS[$(\"f-system\").value];\n")
    s = edit(s, "// ---------------------------------------------------------------------------\n\nif (!(\"serial\" in navigator)) {",
             addon + "\n// ---------------------------------------------------------------------------\n\nif (!(\"serial\" in navigator)) {")
    lib = "<script>\n/* HOPDIAG-NG capture check (contrib/web/capture_check.js) */\n" + open(CCJS, encoding="utf-8").read() + \
          "\nconst CC_SPEC = " + json.dumps(spec) + ";\n</script>\n<script>\n\"use strict\";"
    s = edit(s, "<script>\n\"use strict\";", lib)
    return s


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(H, "build", "contrib", "index.html")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    page = build()
    open(out, "w", encoding="utf-8", newline="\n").write(page)
    print("%s  %d bytes  sha256 %s" % (out, len(page), hashlib.sha256(page.encode("utf-8")).hexdigest()[:16]))
