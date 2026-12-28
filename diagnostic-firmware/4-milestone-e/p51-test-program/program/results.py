"""The results file: P51-results-<date>.zip with results.json, usb.log and summary.txt. It names no computer, user, port or folder."""
import datetime
import json
import re
import zipfile

import steps as S

PLACE = re.compile(r"\\\\[.?]\\\S+|\b[A-Za-z]:[\\/][^'\"]*|/(?:dev|home|Users|mnt|tmp|root|var)/[^\s'\":]*|\bCOM\d+\b")
WORD = {"yes": "connected", "no": "not connected", "mixed": "different each time", "unclear": "unclear", None: "not done"}


def clean(text):
    """without the names of ports and folders"""
    return PLACE.sub("(removed)", text)


class Log:
    """The journal of p51ctl_link.Link: every line to and from the module, cleaned. Goes on in the same file after a restart."""

    def __init__(self, path):
        self.f = open(path, "a", encoding="utf-8", newline="\n", buffering=1)       # what was said is on the disk, even if the program is killed

    def write(self, text):
        self.f.write(clean(text))

    def flush(self):
        self.f.flush()

    def close(self):
        self.f.close()


def as_json(state, version, simulated):
    done = [dict(a) for a in state["attempts"]]
    return {"format": "p51-test/1", "program": version, "module": "simulated" if simulated else "real", "fw": state.get("firmware"),
            "extra_part": state.get("extra", False), "steps": done, "outcomes": {k: S.outcome(done, k) for k in S.ORDER}, "conclusions": S.conclusions(done), "problem": state.get("problem")}


def summary(r):
    """Plain text for a forum post"""
    out = ["P-51 connection test, program %s, firmware %s%s" % (r["program"], r["fw"] or "unknown", ", SIMULATED MODULE AND PLANE: not a real result" if r["module"] == "simulated" else ""), ""]
    if r["problem"]:
        out += ["The program itself had a problem during this test. The details are in results.json, under \"problem\".", ""]
    for c in r["conclusions"]:
        out.append("- %s: %s" % (c["topic"][0].upper() + c["topic"][1:], c["text"]))
    out += ["", "Steps (battery unplugged before each one, except step 3):"]
    for a in r["steps"]:
        ch = ",".join(map(str, a["channels"]))
        how = "bind calls, %d confirmation%s" % (a["confirmations_asked"], "" if a["confirmations_asked"] == 1 else "s") if a["bind_calls"] else "no bind calls"
        if a["valid"]:
            got = WORD[a["result"]]
            if a["bind_calls"]:
                got += ", calls %s" % ("answered" if a["bind_answered"] else "not answered")
            if a["result"] == "yes":
                got += ", %.0f good answers a second" % a["good_answers_per_s"]
            got += ", light: %s" % a["person"]["light"]
        else:
            got = "doesn't count (%s)" % (a["why"] or "").replace("_", " ")
        out.append("%-4s %s on %s, %s: %s" % (a["step"], a["id"], ch, how, got))
    return "\n".join(out) + "\n"


def write(folder, state, version, simulated, log=None):
    """Writes the zip into `folder` and gives its path"""
    r = as_json(state, version, simulated)
    now = datetime.datetime.now()
    path = folder / ("P51-results-%s.zip" % now.strftime("%Y-%m-%d"))
    if path.exists():
        path = folder / ("P51-results-%s.zip" % now.strftime("%Y-%m-%d-%H%M%S"))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("results.json", json.dumps(r, indent=1) + "\n")
        z.writestr("usb.log", clean(log.read_text(encoding="utf-8")) if log and log.exists() else "")
        z.writestr("summary.txt", summary(r))
    return path
