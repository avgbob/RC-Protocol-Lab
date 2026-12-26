#!/usr/bin/env python3
"""The test program: a small page in the browser, served by this program to this computer only (127.0.0.1). Nothing goes to the internet.

    python app.py                                             on a real module
    python app.py --simulated "channels decide" reconnects    on the simulated module with a made-up plane (needs the repository; planes.py)

While the page is open the program runs. When the page is closed it lets go of the module, saves and ends."""
import argparse
import hmac
import json
import os
import secrets
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
if (HERE / "p51ctl_link.py").exists():                       # the Windows program: everything is in one folder
    sys.path.insert(0, str(HERE))
else:
    ROOT = HERE.parents[1]
    sys.path[:0] = [str(HERE)] + [str(ROOT / p) for p in ("milestone-e/backend", "milestone-e/reference", "hopdiag-ng/host")]

import engine as E  # noqa: E402
import finder as F  # noqa: E402
import results as R  # noqa: E402
import steps as S  # noqa: E402

PAGE_GONE_S = 20                        # a page that is reloaded, or a computer that was busy, comes back within this time
START = ("Please check these five things first:\n• The propeller is off the plane.\n• The plane is held down and can't roll away.\n• The throttle stick is all the way down.\n"
         "• The plane's own transmitter is switched off.\n• You have kept your module's own firmware, so that you can go back to it later.")
SETUP = ("• Connect the module at the back of the radio to this computer with a USB cable.\n• Switch the radio on and make a new model for this test.\n"
         "• In the model's settings, set the external module to MULTI, protocol SGF22, subtype F35.\n• Set the receiver number to 5 and the option value to 2. Switch \"Bind on channel\" (autobind) off.\n• Don't press Bind.\n"
         "From now on the radio is sending. This computer can't end that; only switching off the radio does.")


class Gone(BaseException):
    """The page was closed."""


def version():
    f = HERE / "VERSION.txt"
    return f.read_text(encoding="utf-8").strip() if f.exists() else "development"


def folders():
    """(where the program keeps its place, where the results go)"""
    if sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders") as k:
                desk = Path(winreg.QueryValueEx(k, "Desktop")[0])
        except OSError:
            desk = Path.home()
        return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "P51 test", desk if desk.is_dir() else Path.home()
    return Path.home() / ".p51-test", Path.home()


class Screen:
    """The engine's `person`: what the page shows, and what was pressed on it. The page and the engine run in different threads."""

    def __init__(self, press=None):
        self.c = threading.Condition()
        self.n, self.now, self.answers, self.pressed, self.stopped = 0, {}, None, None, False
        self.pages, self.left, self.press_hook = 0, time.monotonic(), press

    # ---- for the engine
    def show(self, screen):
        s = dict(screen)
        if s["name"].startswith("trouble:"):
            s["title"], s["text"] = F.WORDS[s["name"][8:]]
            s["text"] += "\nThis page goes on by itself when it is put right."
        k = s.get("step")
        if k:
            main = [x for x in S.ORDER if S.BY_KEY[x]["part"] == "main"]
            s["progress"] = [main.index(k) + 1, len(main)] if k in main else [S.ORDER.index(k) + 1, len(S.ORDER)]
        with self.c:
            self.n += 1
            self.now, self.pressed = s, None
            self.c.notify_all()

    def live(self, answers):
        with self.c:
            if answers != self.answers:
                self.answers = answers
                self.c.notify_all()

    def here(self):
        if not self.pages and time.monotonic() - self.left > PAGE_GONE_S:
            raise Gone

    def answer(self):
        self.here()
        with self.c:
            a, self.pressed = self.pressed, None
        if a is not None and self.press_hook:
            self.press_hook(self.now["name"], a)
        return a

    def stop(self):
        self.here()
        with self.c:
            s, self.stopped = self.stopped, False
        return s

    def wait(self, seconds):
        time.sleep(seconds)

    def ask(self, **screen):
        """for the screens before and after the test. STOP there is the answer "stop"."""
        self.show(dict({"text": "", "picture": "", "buttons": [], "step": None}, **screen))
        while True:
            a = "stop" if self.stop() else self.answer()
            if a:
                return a
            time.sleep(.05)

    # ---- for the page
    def press(self, n, button):
        with self.c:
            if n == self.n and any(button == b[0] for b in self.now.get("buttons", [])):      # a second click, or a page that is behind, does nothing
                self.pressed = button

    def press_stop(self):
        with self.c:
            self.stopped = True

    def page(self, d):
        with self.c:
            self.pages += d
            self.left = time.monotonic()


class Program:
    def __init__(self, state_dir, out_dir, simulated=None):
        self.dir, self.out, self.simulated, self.module = state_dir, out_dir, simulated, None
        self.dir.mkdir(parents=True, exist_ok=True)
        self.token, self.over = secrets.token_hex(16), threading.Event()
        self.screen = Screen(self.sim_press if simulated else None)
        self.file, self.state = None, {"attempts": [], "simulated": bool(simulated)}
        if simulated:
            import planes
            import sim
            self.module = sim.Module(planes.Plane(*simulated))

    def sim_press(self, name, button):
        if name in ("unplug", "plug") and button == "done":
            self.module.plane.battery(name == "plug")

    # ---- the place where the test stands
    def load(self):
        try:
            s = json.loads((self.dir / "state.json").read_text(encoding="utf-8"))
            assert isinstance(s["attempts"], list)
            if not s.get("complete") and bool(s.get("simulated")) == bool(self.simulated):
                return s
        except (OSError, ValueError, KeyError, AssertionError, TypeError):
            pass
        return self.fresh()

    def fresh(self):
        (self.dir / "usb.log").unlink(missing_ok=True)
        return {"attempts": [], "simulated": bool(self.simulated)}

    def save(self):
        t = self.dir / "state.new"
        t.write_text(json.dumps(self.state), encoding="utf-8")
        os.replace(t, self.dir / "state.json")               # whole, or not at all

    def connect(self):
        if self.simulated:
            return F.connect(self.log, ports=lambda: [("simulated", F.MODULE)], serial_factory=lambda *a, **k: self.module.open_port(serial=True))
        return F.connect(self.log)

    # ---- from the first screen to the last
    def work(self):
        try:
            self.test()
        except Gone:
            pass
        except BaseException:                                # noqa: BLE001  said on the screen, and kept
            self.trouble(traceback.format_exc())
        finally:
            self.over.set()

    def test(self):
        self.state, self.log = self.load(), None
        on = bool(self.state["attempts"])
        text = ("Welcome back. The test goes on where it stopped.\n" if on else "Thank you for helping! The first part takes about 10 minutes.\n") + START
        b = [("yes", "Yes, all five are true"), ("no", "Not now")] + ([("new", "Start from the beginning")] if on else [])
        a = self.screen.ask(name="start", title="Is everything safe?", text=text, picture="check", buttons=b)
        if a in ("no", "stop"):
            return self.end("Nothing was changed", "You can start this program again at any time.", saved=False)
        if a == "new":
            self.state = self.fresh()
        if self.screen.ask(name="setup", title="Set up the radio", text=SETUP, picture="radio", buttons=[("done", "It is set up")]) == "stop":
            return self.end("Nothing was changed", "You can start this program again at any time.", saved=False)
        self.log = R.Log(self.dir / "usb.log")
        try:
            E.Run(self.connect, self.screen, self.state, self.save).go()
        finally:
            self.log.close()
        self.state["complete"] = self.state["extra"] and S.outcome(self.state["attempts"], "1") == "yes" and S.next_step(self.state["attempts"]) is None
        self.save()
        self.results()

    def results(self):
        if not any(a["ended"] for a in self.state["attempts"]):
            return self.end("Nothing was tested", "No step was finished, so there is no results file.", saved=False)
        self.file = R.write(self.out, self.state, version(), self.simulated, self.dir / "usb.log")
        self.end("Finished. Thank you!", "Now switch off the radio and unplug the plane's battery.\nThe results are in one file%s. Please send it to the person who gave you this program:\n%s" % (" on your desktop" if sys.platform == "win32" and self.out != Path.home() else "", self.file.name))

    def end(self, title, text, saved=True):
        b = ([("open", "Show me the file")] if saved else []) + [("close", "Close the program")]
        while self.screen.ask(name="end", title=title, text=text, picture="done" if saved else "", buttons=b) == "open":
            if sys.platform == "win32":
                subprocess.Popen(["explorer", "/select,", str(self.file)])
        self.screen.show({"name": "closed", "title": "The program is closed", "text": "You can close this page.", "picture": "", "buttons": [], "step": None})
        time.sleep(1)

    def trouble(self, text):
        try:
            (self.dir / "problem.txt").write_text(R.clean(text), encoding="utf-8")
            self.state["problem"] = R.clean(text)
            self.save()
            self.file = R.write(self.out, self.state, version(), self.simulated, self.dir / "usb.log")
            self.end("The program had a problem", "This is not your fault. Please switch off the radio and unplug the plane's battery.\nWhat was done so far is saved. Please send this file to the person who gave you this program:\n" + self.file.name)
        except BaseException:                                # noqa: BLE001
            pass


def handler(prog):
    page = (HERE / "page.html").read_bytes()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def allowed(self):
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
            _, _, t = self.path.partition("?t=")
            if host == "127.0.0.1" and hmac.compare_digest(t.encode(), prog.token.encode()):
                return True
            self.send_error(403)
            return False

        def reply(self, kind, body):
            self.send_response(200)
            for k, v in (("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"), ("Referrer-Policy", "no-referrer"),
                         ("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; img-src data:; frame-ancestors 'none'")):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if not self.allowed():
                return
            what = self.path.partition("?")[0]
            if what == "/":
                self.reply("text/html; charset=utf-8", page)
            elif what == "/alive":
                self.reply("text/plain", b"p51-test")
            elif what == "/events":
                self.events()
            else:
                self.send_error(404)

        def do_POST(self):
            if not self.allowed():
                return
            n = min(int(self.headers.get("Content-Length") or 0), 1000)
            try:
                d = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return self.send_error(400)
            if self.path.startswith("/stop?"):
                prog.screen.press_stop()
            elif self.path.startswith("/press?"):
                prog.screen.press(d.get("n"), d.get("button"))
            self.reply("text/plain", b"ok")

        def events(self):
            """The page keeps this open. When it breaks, the page is gone."""
            s = prog.screen
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            s.page(+1)
            try:
                old = None
                while not prog.over.is_set():
                    with s.c:
                        new = dict(s.now, n=s.n, answers=s.answers, simulated=" / ".join(prog.simulated) if prog.simulated else None)
                        if prog.simulated:
                            new["follows"] = bool(getattr(prog.module.plane, "now", None) is not None and prog.module.plane.follows())
                        if new == old:
                            s.c.wait(.5)
                    self.wfile.write(b": still here\n\n" if new == old else b"data: " + json.dumps(new).encode() + b"\n\n")
                    self.wfile.flush()
                    old = new
            except OSError:
                pass
            finally:
                s.page(-1)
    return H


def already(folder):
    """The address of a copy that runs already, or None"""
    try:
        url = json.loads((folder / "running.json").read_text())["url"]
        ask = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        return url if ask.open(url.replace("/?t=", "/alive?t="), timeout=2).read() == b"p51-test" else None
    except (OSError, ValueError, KeyError):
        return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--simulated", nargs=2, metavar=("RULE", "MEMORY"))
    ap.add_argument("--folder", type=Path, help="keep everything here instead of the usual places")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    state, out = (a.folder, a.folder) if a.folder else folders()
    running = already(state)
    if running:
        webbrowser.open(running)
        return
    prog = Program(state, out, a.simulated)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler(prog))
    server.daemon_threads = True
    url = "http://127.0.0.1:%d/?t=%s" % (server.server_port, prog.token)
    (state / "running.json").write_text(json.dumps({"url": url}))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    if a.no_browser:
        print(url, flush=True)
    else:
        webbrowser.open(url)
    try:
        prog.work()
    finally:
        (state / "running.json").unlink(missing_ok=True)
        time.sleep(1)                                        # the page still gets the last screen
        server.shutdown()


if __name__ == "__main__":
    main()
