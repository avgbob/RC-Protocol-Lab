"""Pure-Python public API for HOPDIAG's deterministic experiment planner (zero AI/LLM involvement)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from .decoders import (
    decode_a7105,
    decode_bk2425_esb,
    decode_cc2500,
    decode_hs6200,
    decode_lt8900,
    decode_nrf24_esb,
    decode_nrf24_sb,
    decode_ssv7241,
    decode_xn297_enhanced,
    decode_xn297_normal,
)
from .extractor import extract_database, write_database_artifacts
from .schema import DATABASE_SCHEMA_VERSION, UnknownCaptureObservation
from .similarity import propose_next_acquisition as _propose_next
from .similarity import query_similarity as _query_similarity

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "database" / "protocol_fingerprints.json"


def load_database(path: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
    """Load the versioned protocol fingerprint database from disk."""
    p = Path(path) if path else DEFAULT_DB_PATH
    return json.loads(p.read_text(encoding="utf-8"))


def regenerate_database(
    upstream_dir: Union[str, Path],
    out_dir: Optional[Union[str, Path]] = None,
    commit_override: Optional[str] = None,
) -> Dict[str, Any]:
    """Deterministically regenerate the fingerprint database from an upstream MultiProtocol checkout."""
    db = extract_database(Path(upstream_dir), commit_override=commit_override)
    if out_dir is not None:
        write_database_artifacts(db, Path(out_dir))
    return db


def query_similarity(
    observation: Union[UnknownCaptureObservation, Dict[str, Any]],
    db: Optional[Dict[str, Any]] = None,
    top_k: int = 10,
) -> Dict[str, Any]:
    """Rank candidate protocols and RF framing families for a partial unknown-TX capture."""
    database = db if db is not None else load_database()
    obs = (
        observation
        if isinstance(observation, UnknownCaptureObservation)
        else UnknownCaptureObservation(**observation)
    )
    return _query_similarity(database, obs, top_k=top_k)


def propose_next_acquisition(
    observation: Union[UnknownCaptureObservation, Dict[str, Any]],
    db: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Return the highest-separation next RF acquisition for HOPDIAG's planner."""
    report = query_similarity(observation, db=db, top_k=8)
    return report["next_distinguishing_acquisition"]


def decode_bitstream(
    raw: bytes,
    decoder: str,
    **kwargs: Any,
) -> List[Any]:
    """Dispatch an offline raw bitstream to any supported RF framing decoder.

    Supported decoder names:
      nrf24_sb, nrf24_esb, xn297_normal, xn297_enhanced, ssv7241, bk2425_esb,
      hs6200, lt8900, cc2500, a7105
    """
    dispatch = {
        "nrf24_sb": decode_nrf24_sb,
        "nrf24_esb": decode_nrf24_esb,
        "xn297_normal": decode_xn297_normal,
        "xn297_enhanced": decode_xn297_enhanced,
        "ssv7241": decode_ssv7241,
        "bk2425_esb": decode_bk2425_esb,
        "hs6200": decode_hs6200,
        "lt8900": decode_lt8900,
        "cc2500": decode_cc2500,
        "a7105": decode_a7105,
    }
    key = decoder.lower()
    if key not in dispatch:
        raise ValueError(f"Unknown decoder '{decoder}'. Supported: {sorted(dispatch.keys())}")
    return dispatch[key](raw, **kwargs)
