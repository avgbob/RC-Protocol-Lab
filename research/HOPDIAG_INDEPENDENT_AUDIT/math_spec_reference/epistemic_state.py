"""Area 5 reference: three orthogonal epistemic axes plus provenance, and the invariant validator.

Axis 1  MeasurementUncertainty  - the signal was observed inside the envelope; a parameter has finite precision or a
                                  discrete ambiguity (rate interval, harmonic factor set, sync alignment, ...).
Axis 2  InstrumentLimitation    - the hardware/firmware envelope prevented an observation.
Axis 3  CorpusLimitation        - an offline corpus or capture lacks a state, is truncated, or has undeclared origin.
Provenance                      - RECORDED_HARDWARE | EMULATED_SIMULATED | IMPORTED_UNVERIFIED_PROVENANCE.

Each axis is its own enum and its own list on a capture/finding: a value of one axis cannot be stored in another
(validate() rejects it), so "no signal because the instrument cannot demodulate 2 Mbit/s" can never be reported as
"no signal on the air", and a missing corpus state can never be reported as "an experiment ran and saw 0 frames".
JSON shape: to_json() -> hdng-epistemic-state/1, designed to sit beside hdng-session/1 findings and to map onto
hdng-observation-envelope-v1 (outcome, provenance) fields.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Sequence


class MeasurementUncertainty(str, Enum):
    RATE_INTERVAL_BPS = "rate_interval_bps"
    PERIOD_REVISIT_US = "period_revisit_us"                 # with harmonic_factor_set
    HARMONIC_FACTOR_SET = "harmonic_factor_set"
    SYNC_ALIGNMENT_UNCERTAINTY_BITS = "sync_alignment_uncertainty_bits"
    CRC_UNRESOLVED_VARYING_PAYLOAD = "crc_unresolved_varying_payload"
    CHECK_POLY_ONLY = "check_poly_only"
    BIT_ERROR_RATE_EST = "bit_error_rate_est"
    CHANNEL_SET_LOWER_BOUND = "channel_set_lower_bound"


class InstrumentLimitation(str, Enum):
    CAPABILITY_REFUSED = "CAPABILITY_REFUSED"
    OUT_OF_ENVELOPE_RATE = "OUT_OF_ENVELOPE_RATE"
    OUT_OF_ENVELOPE_MODULATION = "OUT_OF_ENVELOPE_MODULATION"
    EMPTY_AIR_NO_SIGNAL = "EMPTY_AIR_NO_SIGNAL"            # instrument working inside its envelope, nothing on the air
    SINGLE_CHANNEL_DWELL_ONLY = "SINGLE_CHANNEL_DWELL_ONLY"


class CorpusLimitation(str, Enum):
    CORPUS_GAP_MISSING_STATE = "CORPUS_GAP_MISSING_STATE"
    PARTIAL_TRUNCATED_CAPTURE = "PARTIAL_TRUNCATED_CAPTURE"
    PROVENANCE_UNDECLARED = "PROVENANCE_UNDECLARED"


class Provenance(str, Enum):
    RECORDED_HARDWARE = "RECORDED_HARDWARE"
    EMULATED_SIMULATED = "EMULATED_SIMULATED"
    IMPORTED_UNVERIFIED_PROVENANCE = "IMPORTED_UNVERIFIED_PROVENANCE"


class CaptureOutcome(str, Enum):
    COMPLETED = "COMPLETED"            # ran inside the envelope (frames may be 0: then EMPTY_AIR may apply)
    REFUSED = "REFUSED"                # instrument/host refused: frames is None
    CORPUS_GAP = "CORPUS_GAP"          # offline: the state was never recorded; nothing ran; frames is None
    NO_RESPONSE = "NO_RESPONSE"
    DEVICE_ERROR = "DEVICE_ERROR"


LABELS = ("MEASURED", "DERIVED", "INFERRED", "UNRESOLVED")
PRIMARY = ("NONE", "MEASUREMENT_UNCERTAIN", "INSTRUMENT_LIMITED", "CORPUS_GAP", "EMPTY_AIR", "UNDERDETERMINED")


@dataclass
class Capture:
    capture_id: str
    outcome: CaptureOutcome
    provenance: Provenance
    frames: Optional[int]                                   # None unless outcome == COMPLETED
    instrument_limitations: List[InstrumentLimitation] = field(default_factory=list)
    corpus_limitations: List[CorpusLimitation] = field(default_factory=list)
    statement: str = ""


@dataclass
class Finding:
    finding_id: str
    label: str
    value: dict
    capture_ids: List[str]
    measurement_uncertainty: Dict[str, object] = field(default_factory=dict)   # keys: MeasurementUncertainty values
    quantity: str = ""                                                        # e.g. "packet_period_us", "revisit_us"


@dataclass
class EvidenceItem:
    entry: str
    block: str
    polarity: str            # "support" | "contradiction"
    capture_ids: List[str]


@dataclass
class IdentificationState:
    tier: str                                 # NAMED | TIE_GROUP | ABSTAIN
    named: Optional[str]
    primary_limitation: str
    evidence: List[EvidenceItem] = field(default_factory=list)
    decisive_blocks_from_present_states: bool = True
    probability: Optional[float] = None
    calibration_certificate: Optional[dict] = None


@dataclass
class EpistemicState:
    captures: List[Capture]
    findings: List[Finding]
    identification: Optional[IdentificationState] = None

    def to_json(self) -> str:
        def enc(o):
            if isinstance(o, Enum):
                return o.value
            raise TypeError(type(o))
        return json.dumps({"format": "hdng-epistemic-state/1", **asdict(self)}, default=enc, sort_keys=True, indent=1)


# ----------------------------------------------------------------------------- importer default
def import_provenance(declared: Optional[str], attestation: Optional[dict] = None) -> tuple:
    """Dump importer rule: RECORDED_HARDWARE only with a verified attestation (instrument id + raw-artifact SHA-256 +
    signature checked by the caller); a SIMULATED declaration is honoured; everything else is
    IMPORTED_UNVERIFIED_PROVENANCE, with PROVENANCE_UNDECLARED when nothing was declared.
    Returns (Provenance, [CorpusLimitation])."""
    d = (declared or "").strip().upper()
    if d in ("SIMULATED", "EMULATED_SIMULATED"):
        return Provenance.EMULATED_SIMULATED, []
    if d in ("RECORDED", "RECORDED_HARDWARE") and attestation and attestation.get("verified") is True \
            and attestation.get("raw_artifact_sha256") and attestation.get("instrument_id"):
        return Provenance.RECORDED_HARDWARE, []
    if not d:
        return Provenance.IMPORTED_UNVERIFIED_PROVENANCE, [CorpusLimitation.PROVENANCE_UNDECLARED]
    return Provenance.IMPORTED_UNVERIFIED_PROVENANCE, []


# ----------------------------------------------------------------------------- invariants
CERT_MIN_SESSIONS = 500
CERT_MAX_ECE = 0.05


def validate(state: EpistemicState) -> List[str]:
    """Returns the list of violated invariants (empty = valid). Codes are stable for tests and CI."""
    v: List[str] = []
    caps = {c.capture_id: c for c in state.captures}
    for c in state.captures:
        if not isinstance(c.outcome, CaptureOutcome) or not isinstance(c.provenance, Provenance):
            v.append("E0_TYPE:%s" % c.capture_id)
        if any(not isinstance(x, InstrumentLimitation) for x in c.instrument_limitations):
            v.append("E6_AXIS_CONFLATED:%s:instrument_limitations" % c.capture_id)
        if any(not isinstance(x, CorpusLimitation) for x in c.corpus_limitations):
            v.append("E6_AXIS_CONFLATED:%s:corpus_limitations" % c.capture_id)
        if c.outcome == CaptureOutcome.CORPUS_GAP:
            if c.frames is not None:
                v.append("E1_CORPUS_GAP_HAS_FRAMES:%s" % c.capture_id)
            if CorpusLimitation.CORPUS_GAP_MISSING_STATE not in c.corpus_limitations:
                v.append("E1_CORPUS_GAP_UNLABELLED:%s" % c.capture_id)
            if "experiment run" in c.statement.lower() or "frames: 0" in c.statement.lower():
                v.append("E1_CORPUS_GAP_REPORTED_AS_RUN:%s" % c.capture_id)
        if c.outcome in (CaptureOutcome.REFUSED, CaptureOutcome.NO_RESPONSE, CaptureOutcome.DEVICE_ERROR) and c.frames is not None:
            v.append("E1_NOT_RUN_HAS_FRAMES:%s" % c.capture_id)
        if c.outcome == CaptureOutcome.COMPLETED and c.frames is None:
            v.append("E1_COMPLETED_WITHOUT_COUNT:%s" % c.capture_id)
        if InstrumentLimitation.EMPTY_AIR_NO_SIGNAL in c.instrument_limitations and \
                (c.outcome != CaptureOutcome.COMPLETED or c.frames not in (0, None)):
            v.append("E7_EMPTY_AIR_REQUIRES_COMPLETED_ZERO:%s" % c.capture_id)
    usable = {cid for cid, c in caps.items() if c.outcome == CaptureOutcome.COMPLETED}
    for f in state.findings:
        if f.label not in LABELS:
            v.append("E0_LABEL:%s" % f.finding_id)
        if any(k not in {m.value for m in MeasurementUncertainty} for k in f.measurement_uncertainty):
            v.append("E6_AXIS_CONFLATED:%s:measurement_uncertainty" % f.finding_id)
        if f.label in ("MEASURED", "DERIVED"):
            if not f.capture_ids:
                v.append("E2_UNEVIDENCED_%s:%s" % (f.label, f.finding_id))
            bad = [cid for cid in f.capture_ids if cid not in usable]
            if bad:
                v.append("E2_CITES_NON_COMPLETED:%s:%s" % (f.finding_id, ",".join(bad)))
        if f.quantity == "packet_period_us" and f.label == "MEASURED":
            hs = f.measurement_uncertainty.get(MeasurementUncertainty.HARMONIC_FACTOR_SET.value)
            if hs is None or len(hs) != 1:
                v.append("E8_PACKET_PERIOD_MEASURED_WITH_UNRESOLVED_L:%s" % f.finding_id)
    idn = state.identification
    if idn is not None:
        for ev in idn.evidence:
            bad = [cid for cid in ev.capture_ids if cid not in usable]
            if bad or not ev.capture_ids:
                v.append("E3_EVIDENCE_FROM_NON_COMPLETED:%s:%s" % (ev.entry, ",".join(bad) or "none"))
        if idn.primary_limitation not in PRIMARY:
            v.append("E0_PRIMARY:%s" % idn.primary_limitation)
        if idn.primary_limitation == "EMPTY_AIR" and (idn.tier != "ABSTAIN" or idn.named):
            v.append("E5_EMPTY_AIR_NAMED")
        if idn.primary_limitation in ("INSTRUMENT_LIMITED", "CORPUS_GAP") and idn.tier == "NAMED" \
                and not idn.decisive_blocks_from_present_states:
            v.append("E5_NAMED_ON_MISSING_OBSERVATIONS")
        if idn.probability is not None:
            cert = idn.calibration_certificate or {}
            if not (cert.get("prior_stated") and int(cert.get("heldout_live_sessions", 0)) >= CERT_MIN_SESSIONS
                    and float(cert.get("ece", 1.0)) <= CERT_MAX_ECE):
                v.append("E9_PROBABILITY_WITHOUT_CALIBRATION")
    return v
