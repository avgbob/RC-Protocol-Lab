#!/usr/bin/env python3
"""Model predictions (exploratory) for anchor-only loss and broadband blackouts, V11 (SGF22 table order) against V13
(factory order = receiver cycle), per selector, averaged over anchors; uses the receiver model fitted to the retain-one
data (T0 = first step after the last received packet, D = step period)."""
import itertools, statistics as st, sys
S = 3.97
V13_IDX = [[0, 1, 2, 3], [0, 3, 1, 2], [0, 2, 1, 3], [0, 3, 2, 1]]      # table-index orders by selector

def on(t, T0, D):
    return 0 if t < T0 else (1 + int((t - T0) // D)) % 4

def latency_anchor_loss(cycle, txo, anchor, T0, D):
    """Receiver loses only the anchor; every other channel is received. Last received anchor packet = 2nd slot of its
    dwell at t = 0. Returns time (ms) of the first packet caught."""
    ai = txo.index(anchor)
    for k in range(1, 400):                       # slot k after the last anchor packet
        ch = txo[((2 * ai + 1 + k) % 8) // 2]
        if ch == anchor:
            continue                              # the anchor is lost
        step = (cycle.index(ch) - cycle.index(anchor)) % 4
        if on(k * S, T0, D) == step:
            return k * S

def latency_blackout(cycle, txo, anchor, G_slots, T0, D):
    """Everything lost for G_slots slots starting right after the last anchor packet; then every packet is received.
    Returns time from the end of the blackout to the first packet caught."""
    ai = txo.index(anchor)
    for k in range(G_slots + 1, G_slots + 400):
        ch = txo[((2 * ai + 1 + k) % 8) // 2]
        step = (cycle.index(ch) - cycle.index(anchor)) % 4
        if on(k * S, T0, D) == step:
            return (k - G_slots) * S

def run(T0=41.7, D=39.7):
    rows = []
    for sel in range(4):
        tab = [0, 1, 2, 3]                        # table indices
        cyc = V13_IDX[sel]
        for arm, txo in (('V11 TABLE', tab), ('V13', cyc)):
            al = [latency_anchor_loss(cyc, txo, a, T0, D) for a in range(4)]
            bl = [latency_blackout(cyc, txo, a, g, T0, D) for a in range(4) for g in range(0, 160)]   # 0-635 ms
            tot = [latency_blackout(cyc, txo, a, g, T0, D) + g * S for a in range(4) for g in range(0, 160)]
            rows.append((sel, arm, st.mean(al), max(al), st.mean(bl), sorted(bl)[int(.9 * len(bl))], max(bl)))
    return rows

if __name__ == '__main__':
    for T0, D in ((41.7, 39.7), (40.0, 39.7), (43.5, 39.7), (41.7, 38.5), (41.7, 41.0)):
        print(f'T0 {T0} D {D}')
        for sel, arm, alm, alx, blm, bl90, blx in run(T0, D):
            print(f'  selector {sel} {arm:9s}: anchor-only loss mean {alm:5.1f} ms (max {alx:5.1f}) | after a blackout (0-635 ms, all anchors): mean {blm:5.1f}, p90 {bl90:5.1f}, max {blx:5.1f} ms')
