#!/usr/bin/env python3
"""Receiver step model and per-trial predictions for the frozen-gap blackout trials of HOPDIAG 3.4.1 mode S comp 2
(SR 0 0 0 G, TMAP 8 8 8 8) on identity 08 00 92 (selector 2: V13 order = ASC = receiver cycle; V11 order = TABLE).
Trial geometry (from F35_hopdiag_core.h 3.4.1): the frozen gap starts at TX index 0 of the measurement block, so the
last anchor packet is the 2nd slot of the anchor dwell at TX index ai and the time from it to the end of the gap is
L = (7 - 2*ai) * 3.97 + G ms. After the gap the schedule resumes at TX index 0 (slot k = 0 is the first packet).
A model is (T0, D): the receiver leaves the anchor T0 ms after the last received anchor packet and then steps one
channel of its cycle every D ms."""
S = 3.97
HOP = [[12, 42, 27, 57], [15, 45, 30, 61], [18, 49, 33, 65], [21, 52, 36, 68], [24, 55, 39, 71]]
V13 = [[0, 1, 2, 3], [0, 3, 1, 2], [0, 2, 1, 3], [0, 3, 2, 1]]
ORD = {'ASC': [0, 1, 2, 3], 'TABLE': [0, 2, 1, 3], 'DESC': [0, 3, 2, 1], 'REV': [0, 3, 1, 2]}
ORD_INDEX = {'ASC': 0, 'TABLE': 2, 'DESC': 5, 'REV': 4}             # HOPDIAG C_ORDER values
MODELS = {'M40': (41.7, 39.7), 'M32': (31.76, 31.76), 'H_T32_D40': (31.76, 39.7), 'H_T42_D32': (41.7, 31.76)}

def ident(b):
    s = sum(b) & 0xFF; row = HOP[s % 5]; return row, [row[i] for i in V13[s & 3]], sorted(row)
ROW, CYC, RANKS = ident((0x08, 0x00, 0x92))

def on(t, T0, D):
    return 0 if t < T0 else (1 + int((t - T0) // D)) % 4

def txo(order):
    return [RANKS[i] for i in ORD[order]]

def tx_channel(order, k):
    return txo(order)[(k % 8) // 2]

def candidates(order, anchor, G, T0, D, n=3, kmax=400):
    """First n slots k >= 0 after the end of the gap at which the receiver is predicted to be listening on the channel
    then transmitted (reply opportunities), for an anchor and frozen gap G (ms)."""
    o = txo(order); ai = o.index(anchor); L = (7 - 2 * ai) * S + G; out = []
    for k in range(kmax):
        st = (CYC.index(o[(k % 8) // 2]) - CYC.index(anchor)) % 4
        if on(L + k * S, T0, D) == st:
            out.append(k)
            if len(out) == n: break
    return out
