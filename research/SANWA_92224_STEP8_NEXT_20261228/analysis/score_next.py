#!/usr/bin/env python3
"""Score the Step 8 follow-ups.

The five rules are the ones still consistent with the Step 8 log.
The weights are a stated weighting, not a measurement. The flat
prior is reported as well, and it ties the two one-bind tests.
"""

from math import log2

RULES = (
    "H1_any_seed_high_free_rx13",
    "H2_any_seed_high_xor_rx13",
    "H3_only_aero_seed_high_free",
    "H4_only_aero_seed_high_xor",
    "H5_A5_wants_mult21",
)

# Any low-6 seed binds on multiplier 13 shift 0; high bits are free.
# Any seed binds on 13/0, but the two high bits must differ.
# Only low-6 = 011011, and the high bits are free.
# Only 0x5B and 0x9B.
# 0xA5 selects multiplier 21 (shift not further specified).
WEIGHTS = {
    "H1_any_seed_high_free_rx13": 0.50,
    "H2_any_seed_high_xor_rx13": 0.15,
    "H3_only_aero_seed_high_free": 0.15,
    "H4_only_aero_seed_high_xor": 0.10,
    "H5_A5_wants_mult21": 0.10,
}

# Which rules predict a solid light and moving servos.
BINDS = {
    "E_A5_13_0": {
        "H1_any_seed_high_free_rx13",
        "H2_any_seed_high_xor_rx13",
    },
    "E_1B_13_0": {
        "H1_any_seed_high_free_rx13",
        "H3_only_aero_seed_high_free",
        "H5_A5_wants_mult21",
    },
    "E_A5_21_0": {
        "H5_A5_wants_mult21",
    },
}


def entropy(weights):
    weights = list(weights)
    total = sum(weights)
    if total <= 0:
        return 0.0
    acc = 0.0
    for weight in weights:
        if weight > 0:
            p = weight / total
            acc -= p * log2(p)
    return acc


def score(weights, success):
    w_s = sum(weights[name] for name in success)
    w_f = sum(weights.values()) - w_s
    h_s = entropy(weights[name] for name in weights if name in success)
    h_f = entropy(weights[name] for name in weights if name not in success)
    remaining = w_s * h_s + w_f * h_f
    n_s = sum(1 for name in weights if name in success)
    n_f = len(weights) - n_s
    return {
        "p_bind": w_s / sum(weights.values()),
        "ig": entropy(weights.values()) - remaining,
        "worst_mass": max(w_s, w_f) / sum(weights.values()),
        "worst_count": max(n_s, n_f),
        "bind_leaves": n_s,
        "nobind_leaves": n_f,
    }


def main():
    assert abs(sum(WEIGHTS.values()) - 1.0) < 1e-9
    assert set(WEIGHTS) == set(RULES)
    flat = {name: 1.0 / len(RULES) for name in RULES}
    print("weighted prior entropy {:.3f} bits".format(entropy(WEIGHTS.values())))
    print("flat prior entropy     {:.3f} bits".format(entropy(flat.values())))
    print()
    print("{:12} {:>8} {:>8} {:>8} {:>8} {:>6} {:>6}".format(
        "experiment", "IG_w", "worst_w", "IG_flat", "worst_n", "bind", "nobind"))
    for name, success in BINDS.items():
        w = score(WEIGHTS, success)
        f = score(flat, success)
        print("{:12} {:8.3f} {:8.2f} {:8.3f} {:8d} {:6d} {:6d}".format(
            name, w["ig"], w["worst_mass"], f["ig"], f["worst_count"],
            w["bind_leaves"], w["nobind_leaves"]))


if __name__ == "__main__":
    main()
