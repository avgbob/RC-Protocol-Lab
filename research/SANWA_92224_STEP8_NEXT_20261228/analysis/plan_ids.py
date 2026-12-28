#!/usr/bin/env python3
"""Identities for PLAN.md.

X is the XOR of the four identity bytes. c = X & 63.
On every c where bit 4 of X is set, the two shift guesses agree:
  shift = 2 * (c >> 5)     which is 0 for c in 16..31 and 2 for c in 48..63
They disagree on c in 0..15 and 32..47, and those c values have bit 4 clear.
"""


def x_of(bs):
    x = 0
    for b in bs:
        x ^= b
    return x


def shifts(c):
    return (c >> 4) - 1, 2 * (c >> 5)


CASES = [
    ("Aero #2, captured, bound", [0x2F, 0x9B, 0x50, 0x33], 23645085),
    ("Aero #1, captured, not bound on this receiver", [0xDA, 0xC9, 0x51, 0x33], 23601500),
    ("RDS 8000, captured, not bound on this receiver", [0x71, 0xEA, 0xD5, 0x19], 23717555),
    ("Step 8 part C, bound", [0x2F, 0x5B, 0x50, 0x33], 23645085),
    ("mint c=17, shift 0", [0x2F, 0x1D, 0x50, 0x33], 23645085),
    ("mint c=50, shift 2", [0x2F, 0x3E, 0x50, 0x33], 23645085),
    ("reject c=9, Step 8 part D", [0x2F, 0x05, 0x50, 0x33], 23645085),
    ("c=41, Step 8 part B, already dark", [0x2F, 0xA5, 0x50, 0x33], 23645085),
    ("free bytes, same X as the c=17 mint", [0x01, 0x02, 0x03, 0x51], 23645085),
]


def main():
    disagree = [c for c in range(64) if shifts(c)[0] != shifts(c)[1]]
    legal = [c for c in range(64) if (c & 16) and shifts(c)[0] == shifts(c)[1]]
    assert disagree == list(range(0, 16)) + list(range(32, 48))
    assert legal == list(range(16, 32)) + list(range(48, 64))
    assert all((c & 16) == 0 for c in disagree)
    print("shift guesses disagree on c", f"{disagree[0]}..{disagree[15]} and {disagree[16]}..{disagree[-1]}")
    print("bit 4 set, and the guesses agree, on c", f"{legal[0]}..{legal[15]} and {legal[16]}..{legal[-1]}")
    print()
    print(f"{'case':<56} {'bytes':<14} {'X':>4} {'c':>3} {'b4':>3} {'b6':>3} {'sh':>3} {'period'}")
    for name, bs, period in CASES:
        x = x_of(bs)
        c = x & 63
        a, b = shifts(c)
        sh = str(a) if a == b else f"{a}/{b}"
        print(f"{name:<56} {' '.join(f'{b:02X}' for b in bs):<14} {x:02X} {c:3d} {(x>>4)&1:3d} {(x>>6)&1:3d} {sh:>3} {period}")


if __name__ == "__main__":
    main()
