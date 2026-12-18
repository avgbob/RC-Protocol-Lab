#!/usr/bin/env python3
"""HOPDIAG-NG guided-capture GUI: a local web page that runs the passive discovery engine and shows, live, every
decision, acquisition and finding, and asks the operator for each action (power a device, move a control) with a
button. Receive-only. Standard library only; opens http://127.0.0.1:8765/ by default.

  python gui/guided_server.py replay tests/acceptance_corpus/20261218         (no hardware: corpus replay)
  python gui/guided_server.py live --port COM7 --mpmv2 C:\\...\\mpmv2-main  (the real bench, unmodified mpm-v2)
  options: --out DIR (run folders, default .)  --controls throttle:oneway,steering:centred  --http-port 8765
           --auto-operator (replay only: actions are confirmed automatically)"""
import argparse
import json
import os
import queue
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
HOST = os.path.join(HERE, "..", "host")
sys.path[:0] = [HOST, os.path.join(HOST, "passive"), os.path.join(HOST, "instruments"), os.path.join(HOST, "blindrf")]
import engine as E  # noqa: E402
import hdng_passive as HP  # noqa: E402
import instruments as I  # noqa: E402
import replay_run as RR  # noqa: E402

STATE = {"status": "idle", "progress": [], "prompt": None, "findings": [], "decisions": [], "acquisitions": [],
         "files": [], "mode": None, "run": None, "error": None}
ANSWERS = queue.Queue()
LOCK = threading.Lock()


def progress(rec):
    with LOCK:
        STATE["progress"].append(rec)
        STATE["progress"] = STATE["progress"][-400:]


class GuiOperator:
    def __init__(self, auto=False, remap=None):
        self.auto, self.remap = auto, remap

    def __call__(self, phase, prompt, controls=None):
        if self.remap:
            self.remap(phase, prompt, controls)
        if self.auto:
            progress({"t_s": 0, "stage": "operator", "msg": "[auto] " + prompt})
            return True
        with LOCK:
            STATE["prompt"] = {"phase": phase, "text": prompt, "since": time.time()}
        ans = ANSWERS.get()
        with LOCK:
            STATE["prompt"] = None
        progress({"t_s": 0, "stage": "operator", "msg": "%s -> %s" % (prompt, ans)})
        return ans != "skip"


def worker(a):
    try:
        out = os.path.join(a.out, "PASSIVE_%s_%s" % (a.mode.upper(), time.strftime("%Y%m%d_%H%M%S")))
        os.makedirs(out, exist_ok=False)
        STATE["run"] = out
        ctl = HP.parse_controls(a.controls)
        if a.mode == "replay":
            inst = I.ReplayInstrument(a.corpus)
            rop = RR.ReplayOperator(a.corpus)
            rop.inst = inst
            op = GuiOperator(auto=a.auto_operator, remap=rop)
        else:
            tf = open(os.path.join(out, "transcript_dongle0.log"), "x", encoding="utf-8", buffering=1)
            inst = I.LiveInstrument(HP.open_live(a.port, a.mpmv2, tf))

            def mark(phase, prompt, controls):
                inst.b.mark("operator: [%s] %s" % (phase, prompt))
            op = GuiOperator(remap=mark)
        eng = E.Engine(inst, op, controls=ctl, progress=progress, seconds=a.seconds)
        STATE["engine"] = eng
        STATE["status"] = "running"
        res = eng.run()
        if a.mode == "replay":
            res["replay"] = {"corpus": os.path.basename(os.path.abspath(a.corpus)), "operator": rop.log,
                             "segments_used": sorted("%s#%d" % k for k in inst.used)}
        STATE["files"] = HP.finish(res, out, a.corpus if a.mode == "replay" else None)
        STATE["status"] = "finished"
    except Exception as e:                       # shown on the page; the run folder keeps what was written
        STATE["status"] = "error"
        STATE["error"] = repr(e)


PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>HOPDIAG-NG guided capture</title>
<style>
:root{--bg:#f5f6f8;--card:#fff;--t:#1c2230;--m:#5b6577;--l:#dde1e8;--a:#2563eb}
@media(prefers-color-scheme:dark){:root{--bg:#12151b;--card:#1b2029;--t:#e4e8ef;--m:#98a2b3;--l:#2c3340;--a:#5b8dff}}
body{margin:0;background:var(--bg);color:var(--t);font:14px/1.45 system-ui,Segoe UI,sans-serif}
header{padding:12px 18px;border-bottom:1px solid var(--l);display:flex;gap:14px;align-items:center}
h1{font-size:17px;margin:0}main{display:grid;grid-template-columns:1.1fr 1fr;gap:12px;padding:12px 18px}
.card{background:var(--card);border:1px solid var(--l);border-radius:10px;padding:10px;overflow:auto;max-height:46vh}
.wide{grid-column:1/3;max-height:none}h2{font-size:14px;margin:0 0 6px}
.prompt{border:2px solid var(--a);border-radius:10px;padding:12px;background:var(--card);font-size:16px}
button{font-size:15px;padding:8px 16px;border-radius:8px;border:1px solid var(--a);background:var(--a);color:#fff;cursor:pointer}
button.s{background:transparent;color:var(--a)}table{border-collapse:collapse;width:100%;font-size:12.5px}
td{border-bottom:1px solid var(--l);padding:2px 5px;vertical-align:top}.lab{font-size:11px;font-weight:700;padding:1px 5px;border-radius:4px;color:#111}
.MEASURED{background:#cffafe}.DERIVED{background:#e0e7ff}.INFERRED{background:#fef3c7}.UNRESOLVED{background:#fee2e2}
.st{padding:3px 9px;border-radius:6px;font-weight:600}.running{background:#dbeafe;color:#1e3a8a}.finished{background:#dcfce7;color:#14532d}
.error{background:#fee2e2;color:#7f1d1d}.idle{background:#e5e7eb;color:#111}.m{color:var(--m)}code{font:12px Consolas,monospace}
</style></head><body>
<header><h1>HOPDIAG-NG guided capture</h1><span id="st" class="st idle">idle</span><span class="m" id="mode"></span>
<span class="m">receive-only</span><span id="files"></span></header>
<main>
<div class="wide" id="promptbox"></div>
<div class="card"><h2>Findings</h2><table id="fd"></table></div>
<div class="card"><h2>Planner decisions</h2><table id="dc"></table></div>
<div class="card wide"><h2>Activity</h2><table id="pg"></table></div>
</main>
<script>
const esc=s=>String(s??"").replace(/[&<>]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;"}[c]));
async function answer(a){await fetch("/answer",{method:"POST",body:a});}
async function tick(){
 let s; try{ s=await (await fetch("/state")).json(); }catch(e){ return; }
 const st=document.getElementById("st"); st.textContent=s.status; st.className="st "+s.status;
 document.getElementById("mode").textContent=(s.mode||"")+(s.run?"  run: "+s.run:"")+(s.error?"  "+s.error:"");
 document.getElementById("files").innerHTML=(s.files||[]).filter(f=>f.endsWith(".html")).map(f=>`<a href="/file?p=${encodeURIComponent(f)}" target="_blank">report</a>`).join(" ");
 const pb=document.getElementById("promptbox");
 if(s.prompt){ if(!pb.dataset.t||pb.dataset.t!==s.prompt.text){ pb.dataset.t=s.prompt.text;
   pb.innerHTML=`<div class="prompt"><b>Operator action</b> (${esc(s.prompt.phase)}): ${esc(s.prompt.text)}<br><br>
   <button onclick="answer('done')">Done</button> <button class="s" onclick="answer('skip')">Skip</button></div>`; } }
 else { pb.dataset.t=""; pb.innerHTML=""; }
 document.getElementById("fd").innerHTML=(s.findings||[]).map(f=>`<tr><td><span class="lab ${f.label}">${f.label}</span></td><td><b>${esc(f.id)}</b><br>${esc(f.statement)}</td></tr>`).join("");
 document.getElementById("dc").innerHTML=(s.decisions||[]).slice().reverse().map(d=>`<tr><td>${d.n}</td><td><b>${esc(d.question)}</b>: ${esc(d.choice)}<br><span class="m">${esc(d.reason)}</span></td></tr>`).join("");
 document.getElementById("pg").innerHTML=(s.progress||[]).slice(-60).reverse().map(p=>`<tr><td class="m">${esc(p.phase||"")}</td><td>${esc(p.stage)}</td><td><code>${esc(p.msg)}</code></td></tr>`).join("");
}
setInterval(tick,700); tick();
</script></body></html>"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype):
        b = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path == "/":
            return self._send(200, PAGE, "text/html; charset=utf-8")
        if self.path == "/state":
            eng = STATE.get("engine")
            with LOCK:
                s = {k: v for k, v in STATE.items() if k != "engine"}
                if eng:
                    s["findings"] = [{"id": f["id"], "label": f["label"], "statement": f["statement"]} for f in eng.findings]
                    s["decisions"] = eng.decisions[-60:]
            return self._send(200, json.dumps(s, default=str), "application/json")
        if self.path.startswith("/file?p="):
            from urllib.parse import unquote
            p = os.path.abspath(unquote(self.path[8:]))
            if STATE.get("run") and p.startswith(os.path.abspath(STATE["run"])) and os.path.isfile(p):
                return self._send(200, open(p, "rb").read(), "text/html; charset=utf-8")
            return self._send(404, "not found", "text/plain")
        self._send(404, "not found", "text/plain")

    def do_POST(self):
        if self.path == "/answer":
            n = int(self.headers.get("Content-Length", 0))
            ANSWERS.put(self.rfile.read(n).decode() or "done")
            return self._send(200, "ok", "text/plain")
        self._send(404, "not found", "text/plain")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["replay", "live"])
    ap.add_argument("corpus", nargs="?")
    ap.add_argument("--port")
    ap.add_argument("--mpmv2", default=os.environ.get("MPMV2_DIR"))
    ap.add_argument("--out", default=".")
    ap.add_argument("--controls", default="throttle:oneway,steering:centred")
    ap.add_argument("--seconds", type=float, default=4.0)
    ap.add_argument("--http-port", type=int, default=8765)
    ap.add_argument("--auto-operator", action="store_true")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    if a.mode == "live" and (not a.port or not a.mpmv2):
        raise SystemExit("live: --port and --mpmv2 are required")
    if a.mode == "replay" and not a.corpus:
        raise SystemExit("replay: corpus folder required")
    STATE["mode"] = a.mode
    srv = ThreadingHTTPServer(("127.0.0.1", a.http_port), H)
    threading.Thread(target=worker, args=(a,), daemon=True).start()
    url = "http://127.0.0.1:%d/" % a.http_port
    print("HOPDIAG-NG guided capture at", url, "(Ctrl+C to stop)")
    if not a.no_browser:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
