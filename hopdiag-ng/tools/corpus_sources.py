"""Resolve manifest identities in source trees and standalone beta packages."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def manifest(root=ROOT):
    return json.loads((root / "corpus/REAL_CAPTURE_MANIFEST.json").read_text(encoding="utf-8"))


def source_path(identity, root=ROOT):
    relative = Path(identity)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("invalid corpus identity")
    if relative.parts[0] == "hopdiag-ng":
        return root.joinpath(*relative.parts[1:])
    if relative.parts[0] != "research":
        raise ValueError("unsupported corpus identity")
    packaged = root / "corpus/portable_sources" / relative
    return packaged if packaged.is_file() else root.parent / relative


def verified_bytes(item, root=ROOT):
    path = source_path(item["path"], root)
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != item["sha256"]:
        # Git may convert text line endings on Windows. Accept only the exact sealed hash.
        data = data.replace(b"\r\n", b"\n")
    if hashlib.sha256(data).hexdigest() != item["sha256"]:
        raise ValueError("corpus source hash mismatch: " + item["path"])
    return data


def external_payload_sources(document):
    return [item for item in document["items"] if item["path"].startswith("research/") and
            "archive_path" not in item["source"] and
            (item["evidence_level"] == "decoded-payload" or item["path"].endswith("SAYZON_F35_REDISCOVERED_XN297DUMP_LOGS_20261002-03.zip"))]
