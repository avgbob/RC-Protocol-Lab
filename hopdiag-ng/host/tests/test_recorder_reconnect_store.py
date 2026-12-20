"""Runner reconnect reuses Duet's continuous reader and raw store."""
import os
import sys
from types import SimpleNamespace

H = os.path.join(os.path.dirname(__file__), "..")
for d in ("hdcoll", "passive", "irx4", "blindrf", "hypotheses"):
    sys.path.insert(0, os.path.join(H, d))
import instrument  # noqa: E402
import runner  # noqa: E402

link = SimpleNamespace(reader=SimpleNamespace(connected=True))
old = instrument.Irx4Instrument


class FakeInstrument:
    def __init__(self, got_link, experimental=False):
        assert got_link is link
        self.identity = {"hdng-rx": "1", "fw": "0.3.1", "tx": "never"}
        self.phase = None


try:
    instrument.Irx4Instrument = FakeInstrument
    r = runner.Runner.__new__(runner.Runner)
    r.link = link
    r.experimental = False
    r._rec = SimpleNamespace(phase="link_rest", inner=None)
    r._own = lambda *_: (_ for _ in ()).throw(AssertionError("reconnect opened a new handle"))
    got = r._open_irx4(reopen=True)
    assert got is r._rec.inner and got.phase == "link_rest"
    assert r.link is link
finally:
    instrument.Irx4Instrument = old
print("PASS: reconnect reuses one reader/store and verifies the receiver again")
