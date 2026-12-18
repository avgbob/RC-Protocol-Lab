"""HOPDIAG-NG acquisition-to-discovery pipeline (host only). Stages are separate modules; the mathematics comes from
the vendored deterministic discovery engine (third_party/hopdiag_discovery, unmodified)."""
import os
import sys
_here = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.join(_here, "..", "third_party"), os.path.join(_here, "..", "instruments")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
