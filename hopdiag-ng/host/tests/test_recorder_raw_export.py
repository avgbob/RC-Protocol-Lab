"""The single collection ZIP preserves the continuous-reader raw store."""
import os
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "hdcoll"))
import store  # noqa: E402

with tempfile.TemporaryDirectory() as td:
    coll = store.Store(td).create("raw-export")
    session = coll.new_session("irx4", {}, {})
    with open(os.path.join(session.dir, "raw_store.jsonl"), "w", encoding="utf-8") as f:
        f.write('{"format":"hdng-raw-store/1"}\n')
    with open(os.path.join(session.dir, "bind_transition.json"), "w", encoding="utf-8") as f:
        f.write('{"a1_observed":9,"a1_count":{"exact":null}}\n')
    with zipfile.ZipFile(coll.export(privacy=False)) as archive:
        names = archive.namelist()
        assert any(n.endswith("/raw_store.jsonl") for n in names), names
        assert any(n.endswith("/bind_transition.json") for n in names), names
print("PASS: raw store and transition report included in the single export ZIP")
