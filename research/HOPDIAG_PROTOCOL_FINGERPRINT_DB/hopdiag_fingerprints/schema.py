"""Machine-readable schema, provenance, and epistemic status types for HOPDIAG fingerprints."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

DATABASE_SCHEMA_VERSION = "1.0.0"

# Feature epistemic statuses (strictly separated)
CONFIRMED_CONSTANT = "CONFIRMED_CONSTANT"
RUNTIME_GENERATED = "RUNTIME_GENERATED"
IMPLEMENTATION_ASSUMPTION = "IMPLEMENTATION_ASSUMPTION"
UNKNOWN = "UNKNOWN"

VALID_FEATURE_STATUSES = {
    CONFIRMED_CONSTANT,
    RUNTIME_GENERATED,
    IMPLEMENTATION_ASSUMPTION,
    UNKNOWN,
}

# Observation / validation epistemic statuses
MEASURED = "MEASURED"
DERIVED = "DERIVED"
INFERRED = "INFERRED"
UNRESOLVED = "UNRESOLVED"

VALID_OBSERVATION_STATUSES = {MEASURED, DERIVED, INFERRED, UNRESOLVED}


@dataclass(frozen=True)
class Provenance:
    """Exact source reference for an extracted feature."""

    commit: str
    file: str
    line: int
    function: str = "<file-scope>"
    snippet: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "commit": self.commit,
            "file": self.file,
            "line": self.line,
            "function": self.function,
            "snippet": self.snippet,
        }


@dataclass
class FeatureField:
    """Single extracted feature with epistemic status and source provenance."""

    value: Any
    status: str
    provenance: List[Provenance] = field(default_factory=list)
    notes: str = ""

    def __post_init__(self) -> None:
        if self.status not in VALID_FEATURE_STATUSES:
            raise ValueError(f"Invalid feature status: {self.status}")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "value": self.value,
            "status": self.status,
            "provenance": [p.to_dict() for p in self.provenance],
            "notes": self.notes,
        }


@dataclass
class UnknownCaptureObservation:
    """Partial/incomplete measured observations from an unknown transmitter capture.

    Missing (None / empty) fields are NEVER treated as contradictions by the similarity engine.
    """

    capture_id: str
    startup_freqs_mhz: List[float] = field(default_factory=list)
    operational_freqs_mhz: List[float] = field(default_factory=list)
    bitrate_kbps: Optional[float] = None
    modulation: Optional[str] = None
    operational_period_us: Optional[float] = None
    operational_period_tolerance_pct: float = 20.0
    bind_period_us: Optional[float] = None
    raw_prefix_hex: Optional[str] = None
    alt_alignment_pattern_hex: Optional[str] = None
    stable_raw_bytes_min: Optional[int] = None
    stable_raw_bytes_max: Optional[int] = None
    packet_len_bytes: Optional[int] = None
    changing_regions_on_single_control: Optional[int] = None
    repeatable_center_packets: Optional[bool] = None
    signal_disappears_on_tx_off: Optional[bool] = None
    detected_framing: Optional[str] = None
    detected_scrambling: Optional[str] = None
    detected_crc: Optional[str] = None
    detected_fec: Optional[str] = None
    single_structured_packet: Optional[bool] = None
    observed_burst_repeat_count: Optional[int] = None
    sync_word_strips_preamble: bool = False
    unstripped_preamble_710f55_present: Optional[bool] = None
    decoder_rejected_families: List[str] = field(default_factory=list)
    raw_packets_hex: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
