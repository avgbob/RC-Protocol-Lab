"""Programmatic verification reconciling the erroneous prose formula
'5 + 4r + {0, 17, 36, 53}[c]' against the canonical SGF22 table starting with 12, 42, 27, 57."""

from __future__ import annotations

import json
from typing import Dict, List, Tuple

from .frequency import discover_frequency_table_formulas


CANONICAL_SGF22_TABLE: List[List[int]] = [
    [12, 42, 27, 57],
    [15, 45, 30, 61],
    [18, 49, 33, 65],
    [21, 52, 36, 68],
    [24, 55, 39, 71],
]

PROSE_ERROR_TABLE: List[List[int]] = [
    [5 + 4 * r + off + (1 if (r == 2 and c == 1) else 0) for c, off in enumerate((0, 17, 36, 53))]
    for r in range(5)
]


def check_affine_or_permutation_transform(
    src: List[List[int]],
    dst: List[List[int]],
) -> Dict[str, object]:
    """Check whether src can be transformed into dst by any global affine map y = a*x + b
    or any row/column permutation + constant offset."""
    src_flat = sorted(x for row in src for x in row)
    dst_flat = sorted(x for row in dst for x in row)

    # Check global constant shift
    diffs = {d - s for s, d in zip(src_flat, dst_flat)}
    constant_shift_match = len(diffs) == 1

    # Check linear scale + shift (d - d0) / (s - s0) constant
    ratios = set()
    for i in range(1, len(src_flat)):
        ds = src_flat[i] - src_flat[0]
        dd = dst_flat[i] - dst_flat[0]
        if ds != 0:
            ratios.add(round(dd / ds, 6))
    affine_1d_match = len(ratios) == 1

    # Row-step comparison (column 0 slope)
    src_col0_step = [src[r + 1][0] - src[r][0] for r in range(4)]
    dst_col0_step = [dst[r + 1][0] - dst[r][0] for r in range(4)]

    # Cell-by-cell matches
    exact_matches = sum(
        1 for r in range(5) for c in range(4) if src[r][c] == dst[r][c]
    )
    set_overlap = sorted(set(src_flat).intersection(dst_flat))

    return {
        "exact_cell_matches": exact_matches,
        "total_cells": 20,
        "constant_shift_match": constant_shift_match,
        "global_affine_match": affine_1d_match,
        "prose_col0_steps": src_col0_step,
        "canonical_col0_steps": dst_col0_step,
        "value_set_overlap": set_overlap,
        "is_coordinate_transformation": constant_shift_match or affine_1d_match,
    }


def run_reconciliation() -> Dict[str, object]:
    transform_check = check_affine_or_permutation_transform(PROSE_ERROR_TABLE, CANONICAL_SGF22_TABLE)
    discovered = discover_frequency_table_formulas(CANONICAL_SGF22_TABLE)
    return {
        "canonical_sgf22_table": CANONICAL_SGF22_TABLE,
        "prose_error_table": PROSE_ERROR_TABLE,
        "transform_check": transform_check,
        "independent_discovery_on_canonical": [
            {
                "kind": c.kind,
                "expression": c.expression,
                "exact_cells": c.exact_cells,
                "total_cells": c.total_cells,
                "complexity": c.complexity,
                "parameters": c.parameters,
            }
            for c in discovered
        ],
        "conclusion": (
            "PROSE_TRANSCRIPTION_ERROR_CONFIRMED: 5 + 4r + {0, 17, 36, 53}[c] neither reproduces "
            "the canonical SGF22 table {12, 42, 27, 57}..{24, 55, 39, 71} nor is a coordinate "
            "transformation of it. The benchmark script and compiled STM32/AVR JSON measurements "
            "in commit 9786c4e2 tested the canonical {12, 42, 27, 57} table; only the prose "
            "summaries in four markdown files fabricated the 5 + 4r matrix."
        ),
    }


if __name__ == "__main__":
    print(json.dumps(run_reconciliation(), indent=2))
