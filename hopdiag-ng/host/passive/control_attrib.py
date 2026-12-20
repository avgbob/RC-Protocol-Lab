"""Control attribution below the byte level (deterministic, receive-only analysis of frames captured while the operator
holds each control at stated positions).

For every declared control, every candidate field is tested: single bits, bit runs of 2..16 bits in little-endian and
big-endian bit order (which covers nibbles, bytes, 10/11/12-bit packed values and 16-bit values across two bytes), read
unsigned and two's-complement. A field FOLLOWS a control when its value at each held position is a tight cluster, the
clusters of the extreme positions are separated, and the cluster medians are monotonic in the stick position (with three
or more positions; two positions only show that it changes). Among overlapping candidates the widest field whose every
part follows the control is kept. A field that follows two controls is a MIX. Counters, frame checks (sum / xor) and
bits that change with a control without a monotonic value (FLAGS) are reported separately, as are bytes that vary but
are not explained.

Causation vs coincidence: a field is REPRODUCED only when a repeated position (the control moved away and back) gives the
same cluster again; otherwise it is reported as following the control once. When the evidence cannot separate the
readings (two positions only; signed vs offset; a mix vs a coincidence), the analysis returns the next control
experiment that would."""
from __future__ import annotations

from collections import Counter

NORM = {"oneway": {"rest": 0.0, "quarter": 0.25, "half": 0.5, "full": 1.0},
        "centred": {"left": -1.0, "half_left": -0.5, "rest": 0.0, "half_right": 0.5, "right": 1.0}}
EXTRA_STEPS = {"oneway": [("quarter", "a QUARTER")], "centred": [("half_left", "HALF LEFT"), ("half_right", "HALF RIGHT")]}
WIDTHS = (1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 16)


def _bit(p, i, order):
    if order == "le":                     # bit i of the frame read as a little-endian integer
        return (p[i >> 3] >> (i & 7)) & 1
    return (p[i >> 3] >> (7 - (i & 7))) & 1   # MSB-first stream


def field_value(p, start, width, order):
    if order == "le":
        v = 0
        for k in range(width):
            v |= _bit(p, start + k, "le") << k
        return v
    v = 0
    for k in range(width):
        v = (v << 1) | _bit(p, start + k, "be")
    return v


def _signed(v, w):
    return v - (1 << w) if w > 1 and v >= 1 << (w - 1) else v


def _stats(vals):
    v = sorted(vals)
    n = len(v) - 1
    return v[n // 2], v[(3 * n) // 4] - v[n // 4]


def _counter(seq, w=8):
    """share of consecutive differences equal to the most common non-zero difference (mod 2^w)"""
    d = [(b - a) % (1 << w) for a, b in zip(seq, seq[1:])]
    if len(d) < 8:
        return 0.0, None
    c = Counter(x for x in d if x)
    if not c:
        return 0.0, None
    step, n = c.most_common(1)[0]
    return n / len(d), step


def analyse(per_step, controls, length, min_frames=5, known_checks=None, byte_fields=None):
    """per_step: {"rest": [plaintexts], "throttle=half": [...], "throttle=full#2": [...], ...} (#k = a repeat)
    controls: [(name, kind)]. known_checks: [{"bytes": [...], "check": name}] established elsewhere (an embedded CRC):
    those bytes are a check, never a control field. byte_fields: {control: [bytes]} from the whole-byte attribution:
    a control whose bytes are known but whose encoding no rule explains is reported as unresolved, not replaced by a
    field found in some other byte. Returns a dict with fields, mixes, flags, counters, checks, unexplained and
    requests."""
    # proportional controls only (one-way / self-centring): switches, buttons and trims are attributed at byte level by
    # the engine's guided steps, they have no value scale here
    controls = [(c, k) for c, k in controls if k in NORM]
    per_step = {key: v for key, v in per_step.items() if key == "rest" or key.split("=", 1)[0] in dict(controls)}
    per_step, dropped = dict(per_step), []
    for key in [k for k in per_step if "#" in k]:
        orig = per_step.get(key.split("#")[0])
        if orig is not None and list(per_step[key]) == list(orig):
            # a repeat that is frame-for-frame the original is the same recording served twice, not a repetition
            dropped.append({"step": key, "reason": "identical to %s frame for frame (the same recording served twice): "
                                                   "not an independent repetition" % key.split("#")[0]})
            del per_step[key]
    pts_all = [p[:length] for v in per_step.values() for p in v if len(p) >= length]
    nbits = 8 * length
    steps = {}
    for key, frames in per_step.items():
        fr = [p[:length] for p in frames if len(p) >= length]
        if len(fr) < min_frames:
            continue
        if key == "rest":
            for c, kind in controls:
                steps.setdefault(c, []).append(("rest", NORM[kind]["rest"], fr, False))
            continue
        c, pos = key.split("=", 1)
        rep = "#" in pos
        pos = pos.split("#")[0]
        kind = dict(controls).get(c)
        if kind and pos in NORM[kind]:
            steps.setdefault(c, []).append((pos, NORM[kind][pos], fr, rep))
    # counters and checks over all frames (byte level), read in capture order within each step
    counters, checks = [], []
    for i in range(length):
        shares = []
        for frames in per_step.values():
            seq = [p[i] for p in frames if len(p) > i]
            if len(seq) >= 9:
                shares.append(_counter(seq))
        good = [s for s in shares if s[0] >= 0.8]
        if shares and len(good) >= max(1, len(shares) // 2):
            counters.append({"byte": i, "step": Counter(s[1] for s in good).most_common(1)[0][0],
                             "share": round(min(s[0] for s in good), 2)})
    cbytes = {c["byte"] for c in counters}
    for i in range(length):
        others = [j for j in range(length) if j != i]
        if not pts_all or len({p[i] for p in pts_all}) < 3:
            continue
        tests = [("sum8 of all other bytes", lambda p: sum(p[j] for j in others) & 0xFF),
                 ("xor8 of all other bytes", lambda p: _xor(p, others))]
        for k in range(2, i + 1):          # over the k bytes just before it
            tests += [("sum8 of bytes %d..%d" % (i - k, i - 1), lambda p, k=k: sum(p[i - k:i]) & 0xFF),
                      ("xor8 of bytes %d..%d" % (i - k, i - 1), lambda p, k=k: _xor(p, range(i - k, i)))]
        for name, f in tests:
            ok = sum(1 for p in pts_all if f(p) == p[i]) / len(pts_all)
            if ok >= 0.97:
                checks.append({"byte": i, "check": name, "share": round(ok, 3)})
                break
    for kc in known_checks or []:
        for bi in kc.get("bytes") or []:
            if 0 <= bi < length and bi not in {c["byte"] for c in checks}:
                checks.append({"byte": bi, "check": kc.get("check"), "source": kc.get("source", "established elsewhere")})
    xbytes = cbytes | {c["byte"] for c in checks}

    def follows(c, start, w, order, signed):
        pts = steps.get(c) or []
        if len(pts) < 2:
            return None
        meds, spreads, by_pos = [], [], {}
        for pos, x, fr, rep in pts:
            vals = [field_value(p, start, w, order) for p in fr]
            if signed:
                vals = [_signed(v, w) for v in vals]
            m, iqr = _stats(vals)
            if w <= 2 and Counter(vals).most_common(1)[0][1] < 0.8 * len(vals):
                return None           # a bit that is not steady inside a held position follows nothing
            by_pos.setdefault(pos, []).append(m)
            meds.append((x, m, rep, pos))
            spreads.append(iqr)
        pos_med = sorted({(x, by_pos[pos][0]) for x, m, rep, pos in meds})
        xs = [x for x, _ in pos_med]
        ms = [m for _, m in pos_med]
        lo, hi = ms[xs.index(min(xs))], ms[xs.index(max(xs))]
        d = abs(hi - lo)
        if d == 0 or d < 0.5 * max(spreads) or d < 1:
            return None
        inc = all(b > a for a, b in zip(ms, ms[1:]))
        dec = all(b < a for a, b in zip(ms, ms[1:]))
        mono = (inc or dec) if len(ms) >= 3 else None
        if w == 1 and len(ms) >= 3 and not mono and (all(b >= a for a, b in zip(ms, ms[1:])) or all(b <= a for a, b in zip(ms, ms[1:]))):
            mono = "step"                       # a bit that switches once along the stick travel: a flag
        if mono is False:
            return {"monotonic": False, "medians": dict(zip(map(str, xs), ms))}
        reps = [(pos, ms_) for pos, ms_ in by_pos.items() if len(ms_) >= 2]
        reproduced = bool(reps) and all(abs(a - b) <= max(1, 0.5 * max(spreads)) for _, v in reps for a, b in zip(v, v[1:]))
        return {"monotonic": mono, "inverted": dec if mono else (hi < lo), "span": d, "positions": len(ms),
                "medians": {str(x): m for x, m in zip(xs, ms)}, "reproduced": reproduced, "repeats": [p for p, _ in reps]}

    fields, flags, requests, unresolved_enc = [], [], [], []

    def have_all_extra(c, kind):
        return all(p in {q for q, _, _, _ in steps.get(c, [])} for p, _ in EXTRA_STEPS[kind])
    for c, kind in controls:
        cands = []
        for order in ("le", "be"):
            for w in WIDTHS:
                for start in range(0, nbits - w + 1):
                    if w >= 8 and order == "le" and start % 8 and w != 10 and w != 11 and w != 12:
                        continue          # whole bytes / 16-bit values start on byte boundaries; packed 10..12-bit anywhere
                    span_bytes = {b // 8 for b in range(start, start + w)}
                    if span_bytes & xbytes:
                        continue
                    for signed in ((False, True) if w >= 4 else (False,)):
                        r = follows(c, start, w, order, signed)
                        if r and r["monotonic"] is not False:
                            cands.append((w, start, order, signed, r))
        # every part of a kept field must follow the control on its own (a wider field must not swallow constant or
        # unrelated bits): keep candidates whose high and low halves both change, then the maximal ones
        def bits(cd):
            w, s, o, _, _ = cd
            return {(o, b) for b in range(s, s + w)} if o == "le" else {("be", b) for b in range(s, s + w)}

        def phys(cd):           # physical bit positions (byte, bit in byte) for overlap tests across orders
            w, s, o, _, _ = cd
            out = set()
            for b in range(s, s + w):
                out.add((b >> 3, b & 7) if o == "le" else (b >> 3, 7 - (b & 7)))
            return out
        # physical bits that change at all while this control is moved (and rest)
        # a bit "changes with the control" when its majority value differs between held positions (jitter of a
        # neighbouring value inside one position does not count)
        def majority(fr, i):
            ones = sum((p[i >> 3] >> (i & 7)) & 1 for p in fr)
            return 1 if 2 * ones > len(fr) else 0
        varies = {(i >> 3, i & 7) for i in range(nbits)
                  if len({majority(fr, i) for _, _, fr, _ in steps.get(c, [])}) > 1}

        def lsb_first(cd):      # the candidate's physical bits, least significant first
            w, s, o, _, _ = cd
            if o == "le":
                return [((b >> 3), b & 7) for b in range(s, s + w)]
            return [((b >> 3), 7 - (b & 7)) for b in range(s + w - 1, s - 1, -1)]
        good = []
        for cd in cands:
            w, s, o, sg, r = cd
            if w >= 2:
                bl = [b in varies for b in lsb_first(cd)]
                top = max(i for i, v in enumerate(bl) if v) if any(bl) else -1
                if top < w - 1:
                    continue      # constant bits above the highest changing bit (or a sign bit that never changes)
                low = min(i for i, v in enumerate(bl) if v)
                if low > 0 and (s % 8 or low >= 8):
                    continue      # constant low bits: accepted only within the first byte of a byte-aligned field
                if sum(1 for v in bl[low:top] if not v) >= 2:
                    continue      # constant bits inside the field: two values side by side, not one number
                if w > 8 and s % 8 == 0:
                    segs = [(s + k, min(8, w - k)) for k in range(0, w, 8)] if o == "le" else \
                           [(s + k, min(8, w - k)) for k in range(0, w, 8)]
                    parts = [any((q := follows(c, a_, n_, o, x)) and q["monotonic"] is True for x in (False, True))
                             for a_, n_ in segs]
                    if sum(parts) >= 2:
                        continue  # each byte follows on its own: two fields (or a mix), not one wide value
            good.append(cd)
        # simplest encoding first: more positions explained, strictly monotonic, byte-aligned start, wider, unsigned
        good.sort(key=lambda cd: (-(cd[4]["positions"]), -int(cd[4]["monotonic"] is True), -int(cd[1] % 8 == 0 and cd[2] == "le"),
                                  -int(cd[1] % 8 == 0), -cd[0], cd[3]))
        chosen = []
        for cd in good:
            if any(phys(cd) <= phys(k) or (phys(cd) & phys(k)) for k in chosen):
                continue
            chosen.append(cd)
        for w, s, o, sg, r in chosen:
            if w == 1 or r["monotonic"] == "step":
                flags.append({"control": c, "bit": {"byte": s >> 3, "bit": (s & 7) if o == "le" else 7 - (s & 7)},
                              "set_at": r["medians"], "reproduced": r["reproduced"]})
                continue
            byte_lo, byte_hi = s // 8, (s + w - 1) // 8
            fields.append({"control": c, "bit_order": "little-endian" if o == "le" else "big-endian (MSB first)",
                           "start_bit": s, "width_bits": w, "bytes": list(range(byte_lo, byte_hi + 1)),
                           "signed": sg, "inverted": bool(r["inverted"]), "monotonic": r["monotonic"],
                           "values_by_position": r["medians"], "positions_measured": r["positions"],
                           "reproduced_by_repeat": r["reproduced"], "status": "REPRODUCED" if r["reproduced"] and r["monotonic"] is True else
                           "FOLLOWS" if r["monotonic"] is True else "CHANGES (two positions)" if r["monotonic"] is None else "STEP"})
        mine = [f for f in fields if f["control"] == c]
        own = set((byte_fields or {}).get(c) or []) - xbytes
        if own and not any(set(f["bytes"]) & own for f in mine):
            # the whole-byte attribution says which byte carries this control; no encoding rule explains it. Report
            # that (with the values) instead of a field elsewhere; flags inside that byte are part of the same value
            vals = {}
            for pos, x, fr, rep in steps.get(c, []):
                if not rep:
                    vals.setdefault(pos, [Counter(p[b] for p in fr).most_common(2) for b in sorted(own)])
            unresolved_enc.append({"control": c, "bytes": sorted(own), "values_by_position": {
                pos: [["%02x x%d" % (v, n) for v, n in mc] for mc in v] for pos, v in vals.items()},
                "why": "byte(s) %s change with %s, but no tested encoding (bit order, width, sign, inversion) is "
                       "monotonic over the held positions; the step may mix frames from more than one stick position, "
                       "or the value continues in bits outside these bytes" % (sorted(own), c)})
            for f in [f for f in fields if f["control"] == c and not set(f["bytes"]) & own]:
                fields.remove(f)          # a field elsewhere is not this control's value while its own byte is open
            for x in [x for x in flags if x["control"] == c and x["bit"]["byte"] in own]:
                flags.remove(x)
            mine = []
            if not have_all_extra(c, kind):
                requests.append({"control": c, "action": "intermediate_positions", "positions": [p for p, _ in EXTRA_STEPS[kind]],
                                 "why": "byte(s) %s follow %s but the encoding is not explained; more held positions "
                                        "decide" % (sorted(own), c)})
            continue
        if not mine:
            requests.append({"control": c, "action": "repeat_steps", "positions": [p for p, _ in EXTRA_STEPS[kind]],
                             "why": "no field follows %s yet" % c})
        measured_pos = {p for p, _, _, _ in steps.get(c, [])}
        have_extra = all(p in measured_pos for p, _ in EXTRA_STEPS[kind])
        if any(f["positions_measured"] < 3 for f in mine) and not have_extra:
            requests.append({"control": c, "action": "intermediate_positions", "positions": [p for p, _ in EXTRA_STEPS[kind]],
                             "why": "two held positions show that a field changes, not whether it is linear, signed or "
                                    "offset; an intermediate position decides"})
        adj = [(a, b) for a in mine for b in mine if a is not b and a["bit_order"] == b["bit_order"] and
               a["start_bit"] + a["width_bits"] == b["start_bit"]]
        if adj and not have_extra and not any(q["control"] == c and q["action"] == "intermediate_positions" for q in requests):
            requests.append({"control": c, "action": "intermediate_positions", "positions": [p for p, _ in EXTRA_STEPS[kind]],
                             "why": "adjacent bits following %s may be one packed value or two fields; an intermediate "
                                    "position decides (a carry between them shows one value)" % c})
        if mine and not any(f["reproduced_by_repeat"] for f in mine):
            requests.append({"control": c, "action": "repeat_position", "positions": [_extreme(kind)],
                             "why": "a field seen once could be a coincidence (another state changing at the same "
                                    "time); moving the control away and back must give the same value again"})
    # mixes: physical bits claimed by two controls
    mixes = []
    for a in fields:
        for b in fields:
            if a["control"] < b["control"] and set(a["bytes"]) & set(b["bytes"]):
                mixes.append({"controls": [a["control"], b["control"]], "bytes": sorted(set(a["bytes"]) & set(b["bytes"]))})
    explained = xbytes | {i for f in fields for i in f["bytes"]} | {f["bit"]["byte"] for f in flags}
    varying = [i for i in range(length) if pts_all and len({p[i] for p in pts_all}) > 1]
    explained |= {i for u in unresolved_enc for i in u["bytes"]}
    return {"fields": fields, "mixes": mixes, "flags": flags, "counters": counters, "checks": checks,
            "unresolved_encodings": unresolved_enc, "repeats_not_independent": dropped,
            "unexplained_varying_bytes": [i for i in varying if i not in explained], "requests": requests,
            "frames": len(pts_all), "steps": {c: [(p, x, len(fr), rep) for p, x, fr, rep in v] for c, v in steps.items()}}


def _xor(p, idx):
    x = 0
    for j in idx:
        x ^= p[j]
    return x


def _extreme(kind):
    return "full" if kind == "oneway" else "right"
