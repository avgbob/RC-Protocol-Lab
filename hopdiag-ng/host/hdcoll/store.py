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
    except (FileNotFoundError, NotADirectoryError, PermissionError, ValueError):
        return default            # also: a stray file in the collections folder, or an unreadable one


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

    def import_zip(self, path):
        """import a collection export made by Collection.export(). Every file is checked against the export's
        SHA256SUMS before anything is kept; an existing collection is never overwritten (the copy gets a new id)."""
        import shutil
        import tempfile
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            tops = {n.split("/", 1)[0] for n in names}
            if len(tops) != 1 or any(n.startswith(("/", "\\")) or ".." in n.split("/") or ":" in n for n in names):
                raise ValueError("not a collection export (unexpected paths)")
            top = tops.pop()
            if "%s/collection.json" % top not in names or "%s/SHA256SUMS.txt" % top not in names:
                raise ValueError("not a collection export (no collection.json / SHA256SUMS.txt)")
            sums = dict((l.split("  ", 1)[1], l.split("  ", 1)[0]) for l in z.read("%s/SHA256SUMS.txt" % top).decode("utf-8").splitlines() if "  " in l)
            bad = [rel for rel, h in sums.items() if hashlib.sha256(z.read("%s/%s" % (top, rel))).hexdigest() != h]
            if bad:
                raise ValueError("export is damaged: %d file(s) do not match their checksum (%s)" % (len(bad), bad[0]))
            meta = json.loads(z.read("%s/collection.json" % top).decode("utf-8"))
            if meta.get("format") != FORMAT:
                raise ValueError("not a collection export (format)")
            cid, n = meta["id"], 1
            while os.path.exists(os.path.join(self.root, cid)):
                n += 1
                cid = "%s-import%d" % (meta["id"], n)
            tmp = tempfile.mkdtemp(prefix=".import_", dir=self.root)
            try:
                for rel in sums:
                    dst = os.path.join(tmp, *rel.split("/"))
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    with open(dst, "wb") as f:
                        f.write(z.read("%s/%s" % (top, rel)))
                    if "/captures/A" in "/" + rel:
                        os.chmod(dst, stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)
                os.makedirs(os.path.join(tmp, "exports"), exist_ok=True)
                os.makedirs(os.path.join(tmp, "sessions"), exist_ok=True)
                os.rename(tmp, os.path.join(self.root, cid))
            except Exception:
                shutil.rmtree(tmp, ignore_errors=True)
                raise
        c = Collection(self, cid)
        c._update("imported from %s (original id %s)" % (os.path.basename(path), meta["id"]), id=cid, archived=False)
        v = c.verify()
        if not v["ok"]:
            raise ValueError("imported collection fails its capture hash check")
        return c

    def open(self, cid):
        if not re.fullmatch(r"[A-Za-z0-9._-]+", cid) or not os.path.isfile(os.path.join(self.root, cid, "collection.json")):
            raise KeyError("no such collection: %s" % cid)
        return Collection(self, cid)


TX_PROFILES = ("frsky-qx7", "generic-2stick")          # app/ux/transmitter.js PROFILES
TX_ORDERS = ("AETR", "TAER", "RETA")                    # app/ux/transmitter.js CHANNEL_ORDERS


def validate_transmitter(c):
    if not isinstance(c, dict):
        raise ValueError("transmitter configuration must be an object")
    if c.get("profile") not in TX_PROFILES:
        raise ValueError("unknown transmitter profile")
    mode = c.get("mode")
    if mode is not None and mode not in (1, 2, 3, 4):
        raise ValueError("stick mode must be 1-4 or unset")
    order = c.get("channelOrder")
    if order is not None and order not in TX_ORDERS:
        raise ValueError("unknown channel order")
    module = str(c.get("module") or "")
    if len(module) > 40:
        raise ValueError("module name too long")
    custom = c.get("custom") or {}
    if not isinstance(custom, dict) or len(custom) > 16:
        raise ValueError("custom mapping must be an object of at most 16 controls")
    clean = {}
    for k, v in custom.items():
        if not re.fullmatch(r"[a-z0-9]{1,20}", str(k)) or not isinstance(v, dict) or v.get("stick") not in ("left", "right") \
                or v.get("axis") not in ("x", "y"):
            raise ValueError("custom mapping entries are {stick: left|right, axis: x|y} for lower-case control names")
        clean[k] = {"stick": v["stick"], "axis": v["axis"]}
    return {"profile": c["profile"], "mode": mode, "channelOrder": order, "module": module, "custom": clean}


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

    def set_transmitter(self, config):
        """BR-1: the transmitter the operator says they hold, recorded with the Collection (operator-declared; the
        firmware never sees it). Validated against the profiles of app/ux/transmitter.js."""
        cfg = validate_transmitter(config)
        rec = {"config": cfg, "recorded_utc": utc(), "state": "operator-declared",
               "note": "what the operator says they hold; used only to draw requested movements; not firmware-confirmed"}
        return self._update("transmitter configuration recorded", transmitter=rec)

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
            "transmitter": self.meta().get("transmitter"),     # BR-1 snapshot at session creation (operator-declared)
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
        """integrity of the whole collection (DEF-09):
        - every indexed capture: record and raw lines present and matching their recorded SHA-256;
        - the capture index: parseable, ids unique and contiguous (A001, A002, ...), so a removed last line or a
          renumbering is visible; every capture file on disk is in the index (no stray or orphaned capture);
        - every frozen analysis: result.json matches its sealed result.sha256 (a missing seal is reported).
        -> {"ok", "captures", "altered", "missing", "unindexed", "index_problems", "analyses", "analysis_problems"}"""
        out = {"captures": 0, "altered": [], "missing": [], "unindexed": [], "index_problems": [], "analyses": 0,
               "analysis_problems": []}
        for s in self.sessions():
            ip = os.path.join(s.dir, "captures", "index.jsonl")
            entries = []
            try:
                with open(ip, encoding="utf-8") as f:
                    for k, l in enumerate(f, 1):
                        if not l.strip():
                            continue
                        try:
                            entries.append(json.loads(l))
                        except ValueError:
                            out["index_problems"].append("%s: index line %d is not valid JSON" % (s.id, k))
            except FileNotFoundError:
                pass
            ids = [e.get("id") for e in entries]
            if len(set(ids)) != len(ids):
                out["index_problems"].append("%s: duplicate capture ids in the index" % s.id)
            want = ["A%03d" % (i + 1) for i in range(len(ids))]
            if ids != want:
                out["index_problems"].append("%s: capture ids are not contiguous from A001 (%s)" % (s.id, ", ".join(
                    str(x) for x in ids[:3]) + ("..." if len(ids) > 3 else "")))
            for e in entries:
                for suffix, key in ((".json", "record_sha256"), (".lines", "lines_sha256")):
                    p = os.path.join(s.dir, "captures", e["id"] + suffix)
                    if not os.path.isfile(p):
                        out["missing"].append("%s/%s%s" % (s.id, e["id"], suffix))
                    elif sha256_file(p) != e.get(key):
                        out["altered"].append("%s/%s%s" % (s.id, e["id"], suffix))
                out["captures"] += 1
            cd = os.path.join(s.dir, "captures")
            known = set(ids)
            if os.path.isdir(cd):
                for name in sorted(os.listdir(cd)):
                    m = re.fullmatch(r"(A\d{3,5})\.(json|lines)", name)
                    if m and m.group(1) not in known:
                        out["unindexed"].append("%s/%s" % (s.id, name))
            ad = os.path.join(s.dir, "analysis")
            for a in (sorted(os.listdir(ad)) if os.path.isdir(ad) else []):
                d = os.path.join(ad, a)
                if not os.path.isdir(d):
                    continue
                out["analyses"] += 1
                rj, rs = os.path.join(d, "result.json"), os.path.join(d, "result.sha256")
                if not os.path.isfile(rj):
                    out["analysis_problems"].append("%s/analysis/%s: result.json missing" % (s.id, a))
                elif not os.path.isfile(rs):
                    out["analysis_problems"].append("%s/analysis/%s: not sealed (result.sha256 missing)" % (s.id, a))
                else:
                    sealed = open(rs, encoding="utf-8").read().split()
                    if not sealed or sealed[0] != sha256_file(rj):
                        out["analysis_problems"].append("%s/analysis/%s: result.json does not match its seal" % (s.id, a))
        out["ok"] = not (out["altered"] or out["missing"] or out["unindexed"] or out["index_problems"] or out["analysis_problems"])
        out["checked"] = utc()
        return out

    def export(self, privacy=True, extra=None):
        """zip of the whole collection with SHA256SUMS.txt. Paths inside are relative; nothing outside the collection
        folder is included. privacy: every file is scanned for personal identifiers and machine paths (privacy.py) and the
        findings are listed in EXPORT.json (nothing is altered: raw captures are immutable). extra: more keys for
        EXPORT.json. Returns the zip path."""
        import privacy as _P   # noqa: PLC0415  same folder
        v = self.verify()
        found = []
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
                    if privacy:
                        with open(p, "rb") as src:
                            found += _P.scan(rel, src.read())
                    z.write(p, "%s/%s" % (self.id, rel))
                    sums.append("%s  %s" % (sha256_file(p), rel))
            z.writestr("%s/SHA256SUMS.txt" % self.id, "\n".join(sums) + "\n")
            info = {"format": "hdng-collection-export/1", "exported": utc(), "verify": v, "files": len(sums)}
            if privacy:
                info["privacy_scan"] = {"patterns": [w for w, _ in _P.PAT], "findings": [{"file": f, "kind": k, "excerpt": e} for f, k, e in found]}
            info.update(extra or {})
            z.writestr("%s/EXPORT.json" % self.id, json.dumps(info, indent=1))
        self.last_export_privacy = found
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
        lines = [str(l) for l in lines]
        if any("\n" in l for l in lines):
            raise ValueError("a capture line contains a line feed; the instrument layer must split lines first")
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
        # read back exactly what was written: lines end in "\n" only, and a "\r" inside a line is data (DEF-17)
        with open(os.path.join(self.dir, "captures", cid + ".lines"), encoding="utf-8", newline="") as f:
            text = f.read()
        lines = text.split("\n")
        if lines and lines[-1] == "":
            lines.pop()
        return rec, lines

    def compare(self, a, b):
        """byte-by-byte comparison of the frames of two raw captures of this session (read-only)"""
        out = {"a": a, "b": b, "captures": {}}
        cols = {}
        for cid in (a, b):
            rec, lines = self.capture(cid)
            fr = [bytes.fromhex(l.split()[3]) for l in lines if l.startswith("@raw") and len(l.split()) > 3]
            out["captures"][cid] = {"frames": len(fr), "distinct": len(set(fr)), "phase": rec.get("phase"), "chip": rec.get("chip"),
                                    "request": {k: rec.get("request", {}).get(k) for k in ("ch", "rate", "sync", "len")}}
            n = min((len(f) for f in fr), default=0)
            cols[cid] = [sorted(((sum(1 for f in fr if f[i] == v), v) for v in {f[i] for f in fr}), reverse=True) for i in range(n)]
        rows = []
        for i in range(min(len(cols[a]), len(cols[b]))):
            ca, cb = cols[a][i], cols[b][i]
            kind = "same constant" if len(ca) == 1 and len(cb) == 1 and ca[0][1] == cb[0][1] else \
                "constant in both, different value" if len(ca) == 1 and len(cb) == 1 else \
                "varies in both" if len(ca) > 1 and len(cb) > 1 else "constant in one, varies in the other"
            rows.append({"byte": i, "kind": kind, "a": ["%02x" % v for _, v in ca[:4]], "a_values": len(ca),
                         "b": ["%02x" % v for _, v in cb[:4]], "b_values": len(cb)})
        out["bytes"] = rows
        out["note"] = "bytes are as captured after the sync (not decoded). The four most frequent values are listed."
        return out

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
