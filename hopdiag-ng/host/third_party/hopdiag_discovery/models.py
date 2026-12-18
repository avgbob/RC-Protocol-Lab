"""Core data models for deterministic protocol discovery and experiment planning."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple


class EvidenceKind(str, Enum):
    HISTORICAL_REPLAY = "HISTORICAL_REPLAY"
    SYNTHETIC_SIMULATION = "SYNTHETIC_SIMULATION"
    PROSPECTIVE_VALIDATION = "PROSPECTIVE_VALIDATION"


class CertaintyLabel(str, Enum):
    MEASURED = "MEASURED"
    DERIVED = "DERIVED"
    SIMULATED = "SIMULATED"
    INFERRED = "INFERRED"
    UNRESOLVED = "UNRESOLVED"


class PlannerStatus(str, Enum):
    CONTINUE = "CONTINUE"
    CONVERGED = "CONVERGED"
    NEEDS_CONFIRMATION = "NEEDS_CONFIRMATION"
    CONFIRMED = "CONFIRMED"
    ABSTAIN_UNRESOLVABLE = "ABSTAIN_UNRESOLVABLE"
    MODEL_MISSPECIFICATION = "MODEL_MISSPECIFICATION"
    BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED"


@dataclass(frozen=True)
class PacketRecord:
    """Single observed RF or SPI frame."""

    timestamp_us: int
    channel: int
    address: bytes
    payload: bytes
    direction: str = "TX"  # "TX" or "RX"
    pid: Optional[int] = None
    crc_ok: bool = True
    enhanced: bool = False
    bitrate_kbps: Optional[int] = None
    rssi: Optional[int] = None
    phase_tag: str = ""
    meta: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ExperimentCost:
    """Resource and operational cost of executing one candidate experiment."""

    estimated_time_s: float = 30.0
    operator_actions: int = 1
    power_cycles: int = 0
    captures: int = 1
    setup_effort: float = 1.0  # dimensionless effort weight >= 0


@dataclass(frozen=True)
class ExperimentSpec:
    """Generic executable experiment specification."""

    exp_id: str
    kind: str  # e.g. "identity_row_probe", "retain_one_traversal", "guided_stick", "blackout_gap"
    description: str
    parameters: Dict[str, Any]
    cost: ExperimentCost
    required_capabilities: Tuple[str, ...] = ()
    safety_tags: Tuple[str, ...] = ("bench_only", "motors_disconnected")
    unsafe_reason: Optional[str] = None
    is_confirmation: bool = False


@dataclass(frozen=True)
class ExperimentOutcome:
    """Observed outcome from executing an ExperimentSpec."""

    exp_id: str
    observed_value: Any
    uncertainty_set: Tuple[Any, ...] = ()  # if non-empty, all values consistent with measurement noise
    valid: bool = True
    quality_notes: Tuple[str, ...] = ()
    evidence_kind: EvidenceKind = EvidenceKind.SYNTHETIC_SIMULATION
    rx_confirmed: bool = False


@dataclass
class Hypothesis:
    """Single competing mathematical hypothesis in the version space."""

    hyp_id: str
    family: str
    description: str
    params: Dict[str, Any]
    predict_fn: Callable[[ExperimentSpec], Tuple[Any, ...]]
    # Optional explicit calibrated prior/likelihood metadata. None means uncalibrated.
    calibrated_prior: Optional[float] = None
    complexity: int = 1
    metadata: Dict[str, Any] = field(default_factory=dict)

    def predict(self, exp: ExperimentSpec) -> Tuple[Any, ...]:
        """Return tuple of predicted observable outcomes (len > 1 represents model ambiguity)."""
        return self.predict_fn(exp)


@dataclass(frozen=True)
class SelectionExplanation:
    """Human-readable deterministic explanation for why an experiment was chosen."""

    chosen_exp_id: str
    planner_name: str
    score: float
    surviving_before: int
    outcome_partition: Dict[str, List[str]]
    worst_case_remaining: int
    expected_remaining: float
    information_gain_bits: Optional[float]
    cost: ExperimentCost
    runner_up_summary: List[str]
    rationale: str


@dataclass
class PlannerStepResult:
    """Result of one planner decision step."""

    status: PlannerStatus
    selected_experiment: Optional[ExperimentSpec]
    explanation: Optional[SelectionExplanation]
    surviving_hypotheses: List[str]
    eliminated_hypotheses: List[str]
    warnings: List[str] = field(default_factory=list)
    diagnostics: Dict[str, Any] = field(default_factory=dict)
