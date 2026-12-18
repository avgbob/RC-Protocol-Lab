# Technical Integration Specification for Claude's HOPDIAG / HOPDIAG-NG Platform

## 1. Purpose & Boundary Contract

This package (`hopdiag_fingerprints`) is a **zero-dependency, pure-Python 3 standard library** host-side module designed to plug directly into:
1. **HOPDIAG's deterministic discovery engine** (`research/hopdiag-deterministic-discovery`, `hopdiag_discovery`), and
2. **Claude's HOPDIAG-NG blind auto-discovery pipeline** (`research/hopdiag-ng-auto-discover`, `hopdiag-ng/host/autodiscover/`).

It requires **no LLM, no neural network, no network access, and no RF hardware** at query or decode time, and makes **zero modifications** to HOPDIAG firmware or upstream MultiProtocol.

## 2. Public Python API (`hopdiag_fingerprints.api`)

```python
from hopdiag_fingerprints import (
    DATABASE_SCHEMA_VERSION,
    load_database,
    regenerate_database,
    query_similarity,
    propose_next_acquisition,
    decode_bitstream,
)
```

### 2.1 `load_database(path=None) -> dict`
Loads the versioned `database/protocol_fingerprints.json` (`schema_version: "1.0.0"`, `upstream_commit: "85810ab2a5cf90950368b2d89505864676cbc62d"`).

### 2.2 `query_similarity(observation, db=None, top_k=10) -> dict`
Accepts either an `UnknownCaptureObservation` dataclass or a plain JSON-serializable `dict`:

```python
report = query_similarity({
    "capture_id": "BENCH_RUN_01",
    "startup_freqs_mhz": [2450.0],
    "operational_freqs_mhz": [2452.0],
    "bitrate_kbps": 250.0,
    "operational_period_us": 5000.0,
    "raw_prefix_hex": "CD CF CF CF CF",
    "alt_alignment_pattern_hex": "E7",
    "stable_raw_bytes_min": 34,
    "stable_raw_bytes_max": 35,
    "changing_regions_on_single_control": 2,
})
```

Returns:
- `classification`: `"KNOWN_PROTOCOL_MATCH" | "KNOWN_FAMILY_VARIANT" | "KNOWN_PHY_UNKNOWN_PROTOCOL" | "UNKNOWN_PHYSICAL_LAYER"`
- `ranked_protocol_candidates`: list of candidates with `rank_score`, `support_ratio`, `supporting_observations`, `contradictory_observations`, `missing_evidence`, `predicted_unmeasured_characteristics`
- `ranked_framing_encoding_candidates`: protocol-independent ranking of RF framing families
- `next_distinguishing_acquisition`: `{action, priority, rationale, separates, estimated_cost}`

### 2.3 `decode_bitstream(raw: bytes, decoder: str, **kwargs) -> list`
Offline bitstream decoder dispatch supporting:
`nrf24_sb`, `nrf24_esb`, `xn297_normal`, `xn297_enhanced`, `ssv7241`, `bk2425_esb`, `hs6200`, `lt8900`, `cc2500`, `a7105`.

### 2.4 `regenerate_database(upstream_dir, out_dir=None, commit_override=None) -> dict`
Deterministically regenerates `protocol_fingerprints.json`, `protocol_fingerprints.csv`, and `database_summary.json` whenever upstream MultiProtocol adds or modifies protocols.

## 3. Recommended Integration Points with `hopdiag-ng/host/autodiscover/`

1. **Replace hand-maintained static signature JSONs** (`signatures/sgf22_family.json`) with `load_database()` as the baseline 107-protocol / 280-subtype corpus, keeping bench-refined files as overlay overrides.
2. **Feed `AUTO` scan summaries into `query_similarity()`** during Phase 1 passive sweep so HOPDIAG-NG automatically ranks both protocol candidates and RF framing families before selecting Phase 2 active probes.
3. **Wire `decode_bitstream()` into offline capture post-processing** so raw 250 kbps / 1 Mbps / 500 kbps captures are tested across all 8 bit shifts against `ssv7241`, `nrf24_esb`, `nrf24_sb`, `xn297_normal`, `xn297_enhanced`, `hs6200`, `lt8900`, `cc2500`, and `a7105` without requiring a per-protocol firmware build.
4. **Consume `next_distinguishing_acquisition`** directly in HOPDIAG's `MinimaxSeparationPlanner` as a cost-tagged candidate experiment.

## 4. Versioning & CI Regeneration Policy
- Bump `DATABASE_SCHEMA_VERSION` (SemVer) on breaking JSON schema changes.
- Record `metadata.upstream_commit` (full 40-char SHA) on every regeneration; never mix features from unpinned commits.
- Verify byte-identical determinism via `python3 -m unittest discover -s tests -v`.
