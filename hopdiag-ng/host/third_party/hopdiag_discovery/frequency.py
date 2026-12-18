"""Modules 17 & 18: Frequency-generation formula / LUT discovery and hop permutation
/ traversal selector recovery. Zero hardcoded protocol constants."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations, permutations
from typing import Callable, Dict, List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class FrequencyFormulaCandidate:
    kind: str  # "affine_exact", "piecewise_step_offset", "lut_fallback"
    expression: str
    exact_cells: int
    total_cells: int
    max_abs_error: int
    complexity: int
    parameters: Dict[str, object]


@dataclass(frozen=True)
class RowRuleHypothesis:
    rule_id: str
    byte_subset: Tuple[int, ...]
    wrap_8bit: bool
    modulus: int
    offset: int
    description: str

    def predict_row(self, id_bytes: Sequence[int]) -> int:
        s = sum(id_bytes[i] for i in self.byte_subset)
        if self.wrap_8bit:
            s &= 0xFF
        return (s + self.offset) % self.modulus


@dataclass(frozen=True)
class TraversalSelectorHypothesis:
    rule_id: str
    byte_subset: Tuple[int, ...]
    combiner: str  # "sum", "xor"
    modulus: int
    perm_map: Dict[int, Tuple[int, ...]]  # selector_val -> 1-based rank permutation
    description: str

    def predict_rank_perm(self, id_bytes: Sequence[int]) -> Optional[Tuple[int, ...]]:
        if self.combiner == "sum":
            v = sum(id_bytes[i] for i in self.byte_subset) % self.modulus
        else:
            acc = 0
            for i in self.byte_subset:
                acc ^= id_bytes[i]
            v = acc % self.modulus
        return self.perm_map.get(v)


def discover_frequency_table_formulas(table: Sequence[Sequence[int]]) -> List[FrequencyFormulaCandidate]:
    """Bounded symbolic regression over an R x C frequency table:
    1) Exact affine model: base + a*r + col_offset[c]
    2) Piecewise single/double step-offset model: base + a*r + col_offset[c] + sum_{k in steps[c]} (r >= k)
    3) Exact ROM LUT fallback.
    Zero protocol-specific constants are hardcoded."""
    if not table or not table[0]:
        return []
    nrows = len(table)
    ncols = len(table[0])
    total = nrows * ncols
    results: List[FrequencyFormulaCandidate] = []

    # Step 1: Test linear column 0 slope a = table[1][0] - table[0][0] (if nrows >= 2)
    base = table[0][0]
    a_candidates = sorted({table[r + 1][0] - table[r][0] for r in range(nrows - 1)}) if nrows >= 2 else [0]

    for a in a_candidates:
        # Pure affine: f(r, c) = base + a*r + col_off[c] where col_off[c] = table[0][c] - base
        col_offs = [table[0][c] - base for c in range(ncols)]
        errs = [
            abs(table[r][c] - (base + a * r + col_offs[c]))
            for r in range(nrows)
            for c in range(ncols)
        ]
        exact = sum(1 for e in errs if e == 0)
        if exact == total:
            results.append(
                FrequencyFormulaCandidate(
                    kind="affine_exact",
                    expression=f"f(r, c) = {base} + {a}*r + {col_offs}[c]",
                    exact_cells=exact,
                    total_cells=total,
                    max_abs_error=0,
                    complexity=2 + ncols,
                    parameters={"base": base, "row_slope": a, "col_offsets": col_offs},
                )
            )
            continue

        # Step 2: Check monotone +1 step residuals per column:
        # residual(r, c) = table[r][c] - (base + a*r + col_offs[c])
        # Represent any non-decreasing integer step sequence starting at 0 via indicator thresholds (r >= k).
        step_terms: Dict[int, List[int]] = {}
        all_monotone_unit = True
        total_steps = 0
        for c in range(ncols):
            res = [table[r][c] - (base + a * r + col_offs[c]) for r in range(nrows)]
            if res[0] != 0:
                all_monotone_unit = False
                break
            thresholds: List[int] = []
            for r in range(1, nrows):
                diff = res[r] - res[r - 1]
                if diff < 0 or diff > 2:
                    all_monotone_unit = False
                    break
                for _ in range(diff):
                    thresholds.append(r)
            if not all_monotone_unit:
                break
            step_terms[c] = thresholds
            total_steps += len(thresholds)

        if all_monotone_unit and total_steps <= ncols * 2:
            # Verify reconstruction 100%
            ok = True
            for r in range(nrows):
                for c in range(ncols):
                    pred = base + a * r + col_offs[c] + sum(1 for k in step_terms[c] if r >= k)
                    if pred != table[r][c]:
                        ok = False
                        break
            if ok:
                col_exprs = []
                for c in range(ncols):
                    parts = [f"b0"]
                    if col_offs[c] != 0:
                        parts.append(f"+ {col_offs[c]}")
                    for k in step_terms[c]:
                        parts.append(f"+ (r >= {k})")
                    col_exprs.append(f"col[{c}] = {' '.join(parts)}")
                results.append(
                    FrequencyFormulaCandidate(
                        kind="piecewise_step_offset",
                        expression=f"b0 = {base} + {a}*r; " + "; ".join(col_exprs),
                        exact_cells=total,
                        total_cells=total,
                        max_abs_error=0,
                        complexity=2 + ncols + total_steps,
                        parameters={
                            "base": base,
                            "row_slope": a,
                            "col_offsets": col_offs,
                            "step_thresholds": step_terms,
                        },
                    )
                )

    # Always include exact LUT baseline for comparison
    results.append(
        FrequencyFormulaCandidate(
            kind="lut_fallback",
            expression=f"ROM_LUT[{nrows}][{ncols}] ({total} bytes)",
            exact_cells=total,
            total_cells=total,
            max_abs_error=0,
            complexity=total,
            parameters={"rows": nrows, "cols": ncols},
        )
    )
    results.sort(key=lambda c: (c.max_abs_error, c.complexity))
    return results


def generate_row_rule_hypotheses(
    id_length: int,
    modulus: int,
    allow_offsets: Sequence[int] = (0,),
) -> List[RowRuleHypothesis]:
    """Generate the unbiased bounded hypothesis space of modular byte-sum row rules:
    all non-empty byte subsets x {unwrapped, 8-bit wrapped} x offsets."""
    hyps: List[RowRuleHypothesis] = []
    for r in range(1, id_length + 1):
        for subset in combinations(range(id_length), r):
            for wrap in (False, True):
                # 8-bit wrap only differs from unwrapped when len(subset) >= 2
                if wrap and len(subset) == 1:
                    continue
                for off in allow_offsets:
                    sub_str = "+".join(f"id[{i}]" for i in subset)
                    expr = f"uint8({sub_str})" if wrap else f"({sub_str})"
                    if off:
                        expr = f"({expr}+{off})"
                    rid = f"row_{'w8' if wrap else 'full'}_{''.join(map(str, subset))}_m{modulus}_o{off}"
                    hyps.append(
                        RowRuleHypothesis(
                            rule_id=rid,
                            byte_subset=subset,
                            wrap_8bit=wrap,
                            modulus=modulus,
                            offset=off,
                            description=f"{expr} % {modulus}",
                        )
                    )
    return hyps


def channels_to_rank_permutation(ordered_channels: Sequence[int]) -> Tuple[int, ...]:
    """Convert a chronological channel tour into a 1-based frequency-rank permutation
    normalized so rank 1 is placed first (canonical cyclic representation)."""
    sorted_ch = sorted(ordered_channels)
    ranks = [sorted_ch.index(ch) + 1 for ch in ordered_channels]
    if 1 in ranks:
        i1 = ranks.index(1)
        ranks = ranks[i1:] + ranks[:i1]
    return tuple(ranks)


def discover_traversal_selectors(
    observations: Sequence[Tuple[Sequence[int], Tuple[int, ...]]],
    id_length: int,
    moduli: Sequence[int] = (2, 4),
) -> List[TraversalSelectorHypothesis]:
    """Search over all non-empty byte subsets x {sum, xor} x moduli to find selectors
    whose residue classes map deterministically to unique rank permutations."""
    if not observations:
        return []
    consistent: List[TraversalSelectorHypothesis] = []
    for mod in moduli:
        for combiner in ("sum", "xor"):
            for r in range(1, id_length + 1):
                for subset in combinations(range(id_length), r):
                    mapping: Dict[int, Tuple[int, ...]] = {}
                    ok = True
                    for id_bytes, rank_perm in observations:
                        if combiner == "sum":
                            v = sum(id_bytes[i] for i in subset) % mod
                        else:
                            acc = 0
                            for i in subset:
                                acc ^= id_bytes[i]
                            v = acc % mod
                        if v in mapping and mapping[v] != rank_perm:
                            ok = False
                            break
                        mapping[v] = rank_perm
                    if ok:
                        sub_str = ("+" if combiner == "sum" else "^").join(f"id[{i}]" for i in subset)
                        consistent.append(
                            TraversalSelectorHypothesis(
                                rule_id=f"sel_{combiner}_{''.join(map(str, subset))}_m{mod}",
                                byte_subset=subset,
                                combiner=combiner,
                                modulus=mod,
                                perm_map=mapping,
                                description=f"({sub_str}) % {mod} -> {len(mapping)}/{mod} classes observed",
                            )
                        )
    # Prefer smallest modulus, then full coverage of observed classes, then simpler subset
    consistent.sort(key=lambda h: (h.modulus, -len(h.perm_map), len(h.byte_subset), h.rule_id))
    return consistent
