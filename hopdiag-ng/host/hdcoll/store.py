"""Collections: the local, offline evidence store of an investigation.

  <root>/<collection id>/
      collection.json                     name, description, declared controls, archive flag (editable metadata)
      sessions/<session id>/
          session.json                    how the session was acquired (instrument identity, mode, settings, status)
          captures/A001.json              one acquisition: request, outcome, chip, settings, replies, UTC  } IMMUTABLE
          captures/A001.lines             the instrument's lines for it, verbatim                           } IMMUTABLE
          captures/index.jsonl            append-only: id, SHA-256 of both files, duplicate_of
          operator.jsonl                  append-only: every operator prompt and the answer
          transcript.log                  append-only: every line sent to and received from the instrument
          annotations.jsonl               append-only: operator notes (never change a capture)
          analysis/<n>/...                DERIVED and reproducible: engine result, inventory, reports
          analysis/<n>/comparison.json    known-protocol comparison, written after and apart from the blind result
      exports/                            zip exports with a SHA-256 manifest

Rules enforced here:
  * a capture file is created once (exclusive create), made read-only, and its hash is recorded at once; there is
    no API to modify or delete one. verify() recomputes every hash.
  * sessions never share a captures folder or a time line. Each session has its own instrument clock.
  * identical capture content inside a collection is recorded as duplicate_of and counted once in summaries.
  * nothing leaves the computer: there is no network code in this module."""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import stat
import zipfile

FORMAT = "hdng-collection/1"


def utc():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _stamp():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _slug(name):
    s = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-").lower()[:40]
    return s or "collection"


def _write_json(path, obj, exclusive=False):
    tmp = path + ".tmp"
    if exclusive and os.path.exists(path):
        raise FileExistsError(path)
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, sort_keys=True, default=str)
    os.replace(tmp, path)


def _read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def _append(path, obj):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, sort_keys=True, default=str) + "\n")


def _jsonl(path):
    try:
        with open(path, encoding="utf-8") as f:
            return [json.loads(l) for l in f if l.strip()]
    except FileNotFoundError:
        return []


class Store:
    def __init__(self, root):
        self.root = os.path.abspath(root)
        os.makedirs(self.root, exist_ok=True)

    def list(self, include_archived=True):
        out = []
        for d in sorted(os.listdir(self.root)):
            c = _read_json(os.path.join(self.root, d, "collection.json"))
            if c and c.get("format") == FORMAT and (include_archived or not c.get("archived")):
                c["sessions"] = len(Collection(self, d).sessions())
                out.append(c)
        return sorted(out, key=lambda c: c["created"], reverse=True)

    def create(self, name, description="", controls=None):
        name = name.strip()
        if not name:
            raise ValueError("a collection needs a name")
        cid = "%s-%s" % (_stamp(), _slug(name))
        d = os.path.join(self.root, cid)
        os.makedirs(os.path.join(d, "sessions"), exist_ok=False)
        os.makedirs(os.path.join(d, "exports"))
        _write_json(os.path.join(d, "collection.json"), {
            "format": FORMAT, "id": cid, "name": name, "description": description, "controls": controls or [],
            "created": utc(), "archived": False, "history": [{"utc": utc(), "event": "created"}]}, exclusive=True)
        return Collection(self, cid)

    def open(self, cid):
        if not re.fullmatch(r"[A-Za-z0-9._-]+", cid) or not os.path.isfile(os.path.join(self.root, cid, "collection.json")):
            raise KeyError("no such collection: %s" % cid)
        return Collection(self, cid)


class Collection:
    def __init__(self, store, cid):
        self.store, self.id = store, cid
        self.dir = os.path.join(store.root, cid)

    # ------------------------------------------------------------------ metadata (the only editable part)
    def meta(self):
        return _read_json(os.path.join(self.dir, "collection.json"))

    def _update(self, event, **kw):
        m = self.meta()
        m.update(kw)
        m["history"].append({"utc": utc(), "event": event})
        _write_json(os.path.join(self.dir, "collection.json"), m)
        return m

    def rename(self, name):
        if not name.strip():
            raise ValueError("a collection needs a name")
        return self._update("renamed to %s" % name.strip(), name=name.strip())

    def describe(self, description=None, controls=None):
        kw = {}
        if description is not None:
            kw["description"] = description
        if controls is not None:
            kw["controls"] = controls
        return self._update("setup edited", **kw)

    def archive(self, flag=True):
        return self._update("archived" if flag else "restored", archived=bool(flag))

    # ------------------------------------------------------------------ sessions
    def sessions(self):
        d = os.path.join(self.dir, "sessions")
        return [Session(self, s) for s in sorted(os.listdir(d)) if os.path.isfile(os.path.join(d, s, "session.json"))]

    def session(self, sid):
        if not re.fullmatch(r"[A-Za-z0-9._-]+", sid) or not os.path.isfile(os.path.join(self.dir, "sessions", sid, "session.json")):
            raise KeyError("no such session: %s" % sid)
        return Session(self, sid)

    def new_session(self, mode, instrument, settings):
        n = len(self.sessions()) + 1
        sid = "S%02d-%s" % (n, _stamp())
        d = os.path.join(self.dir, "sessions", sid)
        os.makedirs(os.path.join(d, "captures"), exist_ok=False)
        os.makedirs(os.path.join(d, "analysis"))
        _write_json(os.path.join(d, "session.json"), {
            "format": "hdng-session/1", "id": sid, "collection": self.id, "created": utc(), "mode": mode,
            "instrument": instrument, "settings": settings, "status": "created", "receive_only": True,
            "hardware_validated_path": False}, exclusive=True)
        return Session(self, sid)

    def known_hashes(self, before_session=None):
        """content hash -> first capture that holds it (for duplicate marking across the collection)"""
        seen = {}
        for s in self.sessions():
            if before_session and s.id == before_session:
                break
            for e in s.index():
                if e.get("lines_sha256") and e.get("n_lines"):
                    seen.setdefault(e["lines_sha256"], "%s/%s" % (s.id, e["id"]))
        return seen

    def verify(self):
        """recompute every capture hash: -> {"captures": n, "altered": [...], "missing": [...]}"""
        out = {"captures": 0, "altered": [], "missing": []}
        for s in self.sessions():
            for e in s.index():
                for suffix, key in ((".json", "record_sha256"), (".lines", "lines_sha256")):
                    p = os.path.join(s.dir, "captures", e["id"] + suffix)
                    if not os.path.isfile(p):
                        out["missing"].append("%s/%s%s" % (s.id, e["id"], suffix))
                    elif sha256_file(p) != e[key]:
                        out["altered"].append("%s/%s%s" % (s.id, e["id"], suffix))
                out["captures"] += 1
        out["ok"] = not out["altered"] and not out["missing"]
        out["checked"] = utc()
        return out

    def export(self, privacy=True):
        """zip of the whole collection with SHA256SUMS.txt. Paths inside are relative; nothing outside the collection
        folder is included. Returns the zip path."""
        v = self.verify()
        base, n = "%s-export-%s" % (self.id, _stamp()), 1
        path = os.path.join(self.dir, "exports", base + ".zip")
        while os.path.exists(path):                 # never overwrite an earlier export
            n += 1
            path = os.path.join(self.dir, "exports", "%s-%d.zip" % (base, n))
        sums = []
        with zipfile.ZipFile(path, "x", zipfile.ZIP_DEFLATED) as z:
            for base, dirs, files in os.walk(self.dir):
                dirs.sort()
                if os.path.abspath(base) == os.path.join(self.dir, "exports"):
                    dirs[:] = []
                    continue
                for f in sorted(files):
                    if f.endswith(".tmp"):
                        continue
                    p = os.path.join(base, f)
                    rel = os.path.relpath(p, self.dir).replace(os.sep, "/")
                    z.write(p, "%s/%s" % (self.id, rel))
                    sums.append("%s  %s" % (sha256_file(p), rel))
            z.writestr("%s/SHA256SUMS.txt" % self.id, "\n".join(sums) + "\n")
            z.writestr("%s/EXPORT.json" % self.id, json.dumps({"format": "hdng-collection-export/1", "exported": utc(),
                                                                "verify": v, "files": len(sums)}, indent=1))
        return path


class Session:
    def __init__(self, coll, sid):
        self.coll, self.id = coll, sid
        self.dir = os.path.join(coll.dir, "sessions", sid)

    def meta(self):
        return _read_json(os.path.join(self.dir, "session.json"))

    def set_status(self, status, **kw):
        m = self.meta()
        m.update(status=status, updated=utc(), **kw)
        _write_json(os.path.join(self.dir, "session.json"), m)

    def transcript_path(self):
        return os.path.join(self.dir, "transcript.log")

    # ------------------------------------------------------------------ immutable captures
    def index(self):
        return _jsonl(os.path.join(self.dir, "captures", "index.jsonl"))

    def add_capture(self, record, lines):
        """record: dict (request, outcome, ...). lines: list[str] verbatim. Returns the index entry."""
        n = len(self.index()) + 1
        cid = "A%03d" % n
        pj = os.path.join(self.dir, "captures", cid + ".json")
        pl = os.path.join(self.dir, "captures", cid + ".lines")
        text = "".join(l + "\n" for l in lines)
        with open(pl, "x", encoding="utf-8", newline="\n") as f:
            f.write(text)
        rec = dict(record, id=cid, session=self.id, utc=utc(), n_lines=len(lines),
                   lines_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest())
        with open(pj, "x", encoding="utf-8", newline="\n") as f:
            json.dump(rec, f, indent=1, sort_keys=True, default=str)
        for p in (pj, pl):
            os.chmod(p, stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)
        dup = self.coll.known_hashes().get(rec["lines_sha256"]) if lines else None
        entry = {"id": cid, "utc": rec["utc"], "kind": record.get("request", {}).get("kind"), "outcome": record.get("outcome"),
                 "phase": record.get("phase"), "n_lines": len(lines), "lines_sha256": rec["lines_sha256"],
                 "record_sha256": sha256_file(pj), "duplicate_of": dup}
        _append(os.path.join(self.dir, "captures", "index.jsonl"), entry)
        return entry

    def capture(self, cid):
        if not re.fullmatch(r"A\d{3,5}", cid):
            raise KeyError(cid)
        rec = _read_json(os.path.join(self.dir, "captures", cid + ".json"))
        if rec is None:
            raise KeyError(cid)
        with open(os.path.join(self.dir, "captures", cid + ".lines"), encoding="utf-8") as f:
            lines = f.read().splitlines()
        return rec, lines

    # ------------------------------------------------------------------ append-only logs
    def log_operator(self, phase, prompt, answer, controls=None):
        _append(os.path.join(self.dir, "operator.jsonl"), {"utc": utc(), "phase": phase, "prompt": prompt, "answer": answer,
                                                           "controls": controls})

    def operator_log(self):
        return _jsonl(os.path.join(self.dir, "operator.jsonl"))

    def annotate(self, text, capture=None, finding=None):
        text = text.strip()
        if not text:
            raise ValueError("empty note")
        a = {"utc": utc(), "text": text[:4000], "capture": capture, "finding": finding}
        _append(os.path.join(self.dir, "annotations.jsonl"), a)
        return a

    def annotations(self):
        return _jsonl(os.path.join(self.dir, "annotations.jsonl"))

    def log_progress(self, rec):
        _append(os.path.join(self.dir, "progress.jsonl"), rec)

    # ------------------------------------------------------------------ derived analyses
    def analyses(self):
        d = os.path.join(self.dir, "analysis")
        return sorted(x for x in os.listdir(d) if os.path.isdir(os.path.join(d, x)))

    def new_analysis(self):
        n = "%03d" % (len(self.analyses()) + 1)
        d = os.path.join(self.dir, "analysis", n)
        os.makedirs(d, exist_ok=False)
        return n, d

    def latest_analysis(self):
        a = self.analyses()
        return os.path.join(self.dir, "analysis", a[-1]) if a else None

    def load(self, name):
        d = self.latest_analysis()
        return _read_json(os.path.join(d, name)) if d else None
