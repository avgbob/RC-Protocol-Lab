import sys, os, subprocess, collections
sys.path.insert(0, os.getcwd())
opt = sys.argv[1]
os.environ["P51_HARNESS_BUILD"] = f"/tmp/hb_{opt}"
import fwsim as f
orig = subprocess.run
def run(cmd, *a, **k):
    if cmd and cmd[0] == "g++": cmd = [opt if c == "-O1" else c for c in cmd]
    return orig(cmd, *a, **k)
f.subprocess.run = run
f.BUILD = __import__("pathlib").Path(f"/tmp/hb_{opt}") / "p51-harness"
from test_firmware_harness import events
s = f.Sim(rx=7, aircraft=f.Aircraft(accepts_identity=(9, 0x13), unusual_reply_len=2)).run(2_000_000)
print(opt, collections.Counter(e["a"] for e in events(s.capture()) if e["event"] == "OP_REPLY"))
