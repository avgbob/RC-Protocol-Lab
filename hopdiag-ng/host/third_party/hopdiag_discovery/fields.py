"""Modules 3, 8, 9, 10, 11, 12, 13: Field, bitfield, signed/unsigned, packed control,
scaling/inversion, trim, feature/mode flags, and conditional field discovery."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class ByteFieldSummary:
    index: int
    is_constant: bool
    unique_count: int
    min_val: int
    max_val: int
    active_bitmask: int
    likely_kind: str  # "CONSTANT", "FLAGS_OR_MODE", "ANALOG_8BIT", "COUNTER_OR_CHECKSUM"


@dataclass(frozen=True)
class PackedFieldCandidate:
    bit_offset: int
    bit_width: int
    endianness: str  # "little" or "big"
    min_val: int
    max_val: int
    unique_count: int
    monotonic_score: float


@dataclass(frozen=True)
class SignedInterpretation:
    encoding: str  # "unsigned", "twos_complement", "sign_magnitude", "offset_binary"
    decoded_min: int
    decoded_max: int
    center_value: float
    linearity_r2: float
    inverted: bool


@dataclass(frozen=True)
class ConditionalFieldRule:
    target_byte: int
    condition_byte: int
    condition_value: int
    variance_when_true: float
    variance_when_false: float


def analyze_byte_fields(payloads: Sequence[bytes]) -> List[ByteFieldSummary]:
    """Identify constant vs variable bytes, active bitmasks, and coarse field classes."""
    if not payloads:
        return []
    length = min(len(p) for p in payloads)
    summaries: List[ByteFieldSummary] = []
    for idx in range(length):
        vals = [p[idx] for p in payloads]
        uniq = sorted(set(vals))
        mask = 0
        base = vals[0]
        for v in vals[1:]:
            mask |= v ^ base
        if len(uniq) == 1:
            kind = "CONSTANT"
        elif len(uniq) <= 4 and bin(mask).count("1") <= 3:
            kind = "FLAGS_OR_MODE"
        elif len(uniq) >= 8 and (max(vals) - min(vals)) >= 20:
            kind = "ANALOG_8BIT"
        else:
            kind = "COUNTER_OR_CHECKSUM"
        summaries.append(
            ByteFieldSummary(
                index=idx,
                is_constant=(len(uniq) == 1),
                unique_count=len(uniq),
                min_val=min(vals),
                max_val=max(vals),
                active_bitmask=mask,
                likely_kind=kind,
            )
        )
    return summaries


def extract_bitfields(payloads: Sequence[bytes]) -> Dict[int, List[Tuple[int, int]]]:
    """Partition each variable byte into contiguous active bit-ranges (lsb, width)."""
    summaries = analyze_byte_fields(payloads)
    result: Dict[int, List[Tuple[int, int]]] = {}
    for s in summaries:
        if s.active_bitmask == 0:
            continue
        ranges: List[Tuple[int, int]] = []
        bit = 0
        while bit < 8:
            if (s.active_bitmask >> bit) & 1:
                start = bit
                while bit < 8 and ((s.active_bitmask >> bit) & 1):
                    bit += 1
                ranges.append((start, bit - start))
            else:
                bit += 1
        result[s.index] = ranges
    return result


def _pearson_r2(xs: Sequence[float], ys: Sequence[float]) -> Tuple[float, float]:
    """Return (r^2, slope) for linear fit y = a + b*x."""
    n = len(xs)
    if n < 2:
        return 0.0, 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx == 0 or syy == 0:
        return 0.0, 0.0
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    slope = sxy / sxx
    r = sxy / ((sxx * syy) ** 0.5)
    return r * r, slope


def infer_signed_and_scaling(
    raw_values: Sequence[int],
    reference_positions: Sequence[float],
    bit_width: int = 8,
) -> SignedInterpretation:
    """Compare unsigned, two's-complement, sign-magnitude, and offset-binary encodings
    against known reference stick positions (e.g. -1.0, 0.0, +1.0)."""
    half = 1 << (bit_width - 1)
    full = 1 << bit_width
    mag_mask = half - 1

    decoders = {
        "unsigned": lambda v: float(v),
        "twos_complement": lambda v: float(v - full if v >= half else v),
        "sign_magnitude": lambda v: float(-(v & mag_mask) if (v & half) else (v & mag_mask)),
        "offset_binary": lambda v: float(v - half),
    }

    best: Optional[SignedInterpretation] = None
    for name, fn in decoders.items():
        decoded = [fn(v) for v in raw_values]
        r2, slope = _pearson_r2(reference_positions, decoded)
        cand = SignedInterpretation(
            encoding=name,
            decoded_min=int(min(decoded)),
            decoded_max=int(max(decoded)),
            center_value=round(sum(decoded) / len(decoded), 3),
            linearity_r2=round(r2, 6),
            inverted=(slope < 0),
        )
        if best is None or cand.linearity_r2 > best.linearity_r2 + 1e-6:
            best = cand
    assert best is not None
    return best


def detect_packed_controls(
    payloads: Sequence[bytes],
    reference_positions: Sequence[float],
    widths: Sequence[int] = (10, 11, 12, 16),
) -> List[PackedFieldCandidate]:
    """Scan contiguous bitstreams (little-endian and big-endian) for packed multi-byte controls."""
    if not payloads or len(payloads) != len(reference_positions):
        return []
    nbytes = min(len(p) for p in payloads)
    total_bits = nbytes * 8
    candidates: List[PackedFieldCandidate] = []

    for endian in ("little", "big"):
        ints = [int.from_bytes(p[:nbytes], endian) for p in payloads]
        for width in widths:
            if width > total_bits:
                continue
            mask = (1 << width) - 1
            for offset in range(0, total_bits - width + 1, 2):
                vals = [(x >> offset) & mask for x in ints]
                uniq = len(set(vals))
                if uniq < 3:
                    continue
                r2, _ = _pearson_r2(reference_positions, [float(v) for v in vals])
                if r2 >= 0.96:
                    candidates.append(
                        PackedFieldCandidate(
                            bit_offset=offset,
                            bit_width=width,
                            endianness=endian,
                            min_val=min(vals),
                            max_val=max(vals),
                            unique_count=uniq,
                            monotonic_score=round(r2, 6),
                        )
                    )
    candidates.sort(key=lambda c: (-c.monotonic_score, -c.unique_count, c.bit_offset))
    return candidates[:8]


def detect_trim_encoding(
    baseline_payloads: Sequence[bytes],
    step_payloads: Sequence[Tuple[int, bytes]],
) -> List[Dict[str, object]]:
    """Detect trim fields by correlating signed trim click counts against byte/nibble deltas."""
    if not baseline_payloads or not step_payloads:
        return []
    base = baseline_payloads[0]
    nbytes = len(base)
    clicks = [float(c) for c, _ in step_payloads]
    findings: List[Dict[str, object]] = []

    for idx in range(nbytes):
        vals = [float(p[idx]) for _, p in step_payloads]
        if len(set(vals)) < 2:
            continue
        r2, slope = _pearson_r2(clicks, vals)
        if r2 >= 0.95:
            findings.append(
                {
                    "byte_index": idx,
                    "scope": "full_byte",
                    "step_per_click": round(slope, 4),
                    "r2": round(r2, 6),
                    "neutral_value": base[idx],
                }
            )
            continue
        # Check low/high nibbles independently
        for nib_name, shift in (("low_nibble", 0), ("high_nibble", 4)):
            nvals = [float((p[idx] >> shift) & 0x0F) for _, p in step_payloads]
            if len(set(nvals)) < 2:
                continue
            nr2, nslope = _pearson_r2(clicks, nvals)
            if nr2 >= 0.95:
                findings.append(
                    {
                        "byte_index": idx,
                        "scope": nib_name,
                        "step_per_click": round(nslope, 4),
                        "r2": round(nr2, 6),
                        "neutral_value": (base[idx] >> shift) & 0x0F,
                    }
                )
    return findings


def detect_conditional_fields(payloads: Sequence[bytes]) -> List[ConditionalFieldRule]:
    """Find bytes whose variance turns on/off conditioned on another discrete mode/flag byte."""
    if len(payloads) < 6:
        return []
    nbytes = min(len(p) for p in payloads)
    rules: List[ConditionalFieldRule] = []
    for cond_idx in range(nbytes):
        cond_vals = sorted({p[cond_idx] for p in payloads})
        if not (2 <= len(cond_vals) <= 4):
            continue
        for cval in cond_vals:
            grp_true = [p for p in payloads if p[cond_idx] == cval]
            grp_false = [p for p in payloads if p[cond_idx] != cval]
            if len(grp_true) < 3 or len(grp_false) < 3:
                continue
            for tgt_idx in range(nbytes):
                if tgt_idx == cond_idx:
                    continue
                vt = [p[tgt_idx] for p in grp_true]
                vf = [p[tgt_idx] for p in grp_false]
                var_t = sum((x - sum(vt) / len(vt)) ** 2 for x in vt) / len(vt)
                var_f = sum((x - sum(vf) / len(vf)) ** 2 for x in vf) / len(vf)
                if var_t > 1.0 and var_f == 0.0:
                    rules.append(
                        ConditionalFieldRule(
                            target_byte=tgt_idx,
                            condition_byte=cond_idx,
                            condition_value=cval,
                            variance_when_true=round(var_t, 4),
                            variance_when_false=0.0,
                        )
                    )
    return rules
