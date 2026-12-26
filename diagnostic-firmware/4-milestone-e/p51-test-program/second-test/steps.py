"""The second P-51 test: which IDs does the plane take? It replaces steps.py of the first test; it needs the engine.py from the same delivery, every other file stays as it is.

The first test (26 December 2026, one real P-51) showed that IDs starting with 08, 09 or 0A work on all five channel sets and that 41 doesn't.
The first test's engine runs this list too: `after` and `replug` mean the same as there."""


def _s(key, id_, why, long=False, part="main"):
    """Short pairing: 14 confirmations, as in the first test. Long: 28, stock timing, and the module listens for the plane's answers."""
    return {"key": key, "id": id_, "bind": True, "a1": 28 if long else 14, "full": long, "replug": True, "row": None, "order": None, "after": None,
            "part": part, "ids": [id_], "why": why}


STEPS = [
    _s("1", "090013", "known to work"),
    _s("T1", "41000F", "it failed before, but only with the short pairing; an F-35 took it with this long one", True),
    # Two opposite IDs: every bit of the ID is 0 in one and 1 in the other. In both the middle byte changes the channels.
    _s("P1", "5133D4", "all three bytes new; channels and byte sum of 410017, which failed"),
    _s("P1L", "5133D4", "the same with the long pairing", True, "more"),
    _s("P2", "AECC2B", "every bit the opposite of 5133D4"),
    _s("P2L", "AECC2B", "the same with the long pairing", True, "more"),
    # Each byte at 00 and at FF once. The sums pass 255 and come out as the factory's own, so the channels are its channels too.
    _s("E1", "00FF1D", "first byte 00, middle byte FF"),
    _s("E1L", "00FF1D", "the same with the long pairing", True, "more"),
    _s("E2", "FF1D00", "first byte FF, last byte 00"),
    _s("E2L", "FF1D00", "the same with the long pairing", True, "more"),
    _s("E3", "1D00FF", "middle byte 00, last byte FF"),
    _s("E3L", "1D00FF", "the same with the long pairing", True, "more"),
    # Only when 5133D4 or AECC2B fails both ways: smaller changes, to find the limit
    _s("T2", "0900EF", "a high last byte; the byte sum is high too", part="more"),
    _s("T2B", "0900F7", "a high last byte with a low byte sum", part="more"),
    _s("T3", "09F023", "a high middle byte; sum and channels of 090013, but only if the plane counts the middle byte", part="more"),
    _s("T3B", "090112", "090013 with one moved from the last byte to the middle one: same sum, same channels", part="more"),
    _s("T4", "000014", "a first byte below 08, without its bit 3", part="more"),
    _s("T5", "180004", "a first byte above 0F, with bit 3", part="more"),
    _s("T6", "280018", "a first byte above 1F, with bit 3; sum 64", part="more"),
    _s("T6B", "280000", "the same first byte with a lower sum", part="more"),
    _s("T7", "A00018", "a high first byte with bit 6 clear, like the first bytes that work", part="more"),
    _s("T8", "090013", "known to work, again: the battery still holds", part="more"),
]
# Every explanation here fits the first test: 08, 09 and 0A worked, 410017 and 41000F didn't. The middle byte (T3) is a question of its own.
EXPLANATIONS = [
    ("low-first", "the first byte must be low, below 10", lambda a, c: a < 0x10),
    ("below-20", "the first byte must be below about 20", lambda a, c: a < 0x20),
    ("below-40", "the first byte must be below about 40", lambda a, c: a < 0x40),
    ("bit-6", "bit 6 of the first byte must be clear", lambda a, c: not a & 0x40),
    ("bit-3", "bit 3 of the first byte must be set", lambda a, c: bool(a & 8)),
    ("only-08-0a", "the first byte must be 08, 09 or 0A", lambda a, c: 8 <= a <= 10),
    ("low-sum", "the sum of the bytes must be low, below about 50", lambda a, c: (a + c) & 255 < 0x50),
    ("lower-sum", "the sum of the bytes must be low, below about 40", lambda a, c: (a + c) & 255 < 0x40),
    ("low-last", "the last byte must stay near those tried first, 03 to 18", lambda a, c: 3 <= c <= 0x18),
    ("own-channels", "the plane works out other channels when the first byte is above 0F", lambda a, c: ((a & 15) + c) % 5 == ((a + c) & 255) % 5),
]
# A "no" with the short pairing is tried once more with the long one: it could be the pairing, or a miss.
STEPS[-1:-1] = [_s(k + "L", next(s["id"] for s in STEPS if s["key"] == k), "the same with the long pairing", True, "more")
                for k in ("T2", "T2B", "T3", "T3B", "T4", "T5", "T6", "T6B", "T7")]
BY_KEY = {s["key"]: s for s in STEPS}
ORDER = [s["key"] for s in STEPS]
PAIR, EDGES = ["P1", "P2"], ["E1", "E2", "E3"]
NEW = ["T2", "T3", "T4", "T5", "T6", "T7"]                     # one change each


def outcome(attempts, key):
    """"yes", "no", "mixed", "unclear" (the program and the person disagreed twice) or None (not done)"""
    mine = [a for a in attempts if a["step"] == key]
    got = [a["result"] for a in mine if a["valid"]]
    if got:
        return got[-1] if key == "1" or len(set(got)) == 1 else "mixed"
    return "unclear" if sum(a["why"] == "disagree" for a in mine) >= 2 else None


def next_step(attempts, extra=True):
    """The key of the next step, or None when nothing is left: seven steps when everything works. Step 1 has to work before anything else is asked."""
    o = {k: outcome(attempts, k) for k in ORDER}
    if o["1"] != "yes":
        return "1"

    def both(k):                                             # short first: a plane that remembers an ID would make a later short pairing look good
        return [k] if o[k] in (None, "yes") else [k, k + "L"]
    ask = ["T1"] + both("P1") + both("P2")
    if all("yes" in (o[p], o[p + "L"]) for p in PAIR):
        long = all(o[p] != "yes" for p in PAIR)              # both needed the long pairing: then only that one is of use
        ask += [k for e in EDGES for k in ([e + "L"] if long else both(e))]
    elif all(o[k] is not None for k in ask):
        def no(k):
            return o[k] not in (None, "yes") and o[k + "L"] not in (None, "yes")
        for k in NEW:
            ask += both(k)
            if k in ("T2", "T3") and no(k) or k == "T6" and no("T6") and no("T2"):
                ask += both(k + "B")
    if any(o[k] not in (None, "yes") for k in ask):
        ask.append("T8")
    return next((k for k in ask if o[k] is None), None)


def conclusions(attempts):
    """[{topic, code, text}]. A failure counts only if a later step worked; otherwise the battery could be empty."""
    o = {k: outcome(attempts, k) for k in ORDER}

    def result(k):
        if o[k] is None:
            return "-"
        if o[k] == "no":
            last = max(i for i, a in enumerate(attempts) if a["step"] == k and a["valid"])
            return "n" if any(a["valid"] and a["result"] == "yes" for a in attempts[last + 1:]) else "?"
        return "y" if o[k] == "yes" else "?"
    word = {"y": "works", "n": "doesn't work", "?": "has no clear result", "-": "wasn't tried"}
    out = []
    for topic, code, keys in (("New IDs", "pair", PAIR), ("Edges", "edges", EDGES)):
        r = [(k, result(k), result(k + "L")) for k in keys]
        if any(a + b != "--" for _, a, b in r):
            out.append({"topic": topic, "code": code + "-" + "+".join(a + b for _, a, b in r), "text": "; ".join("%s %s" % (BY_KEY[k]["id"], " and ".join(
                "%s with the %s pairing" % (word[x], n) for x, n in ((a, "short"), (b, "long")) if x != "-") or word["-"]) for k, a, b in r) + "."})
    c = result("T1")
    out.append({"topic": "pairing", "code": "long-pairing-" + c, "text": {
        "y": "41000F works with the long pairing. With the short one it failed in the first test.",
        "n": "41000F fails with the long pairing too. So this plane refuses it, or something other than the pairing stops it."}.get(c, "41000F with the long pairing " + word[c] + ".")})
    if all(o[k] is None for k in NEW):
        return out

    def taken(k):
        short, long = result(k), result(k + "L")
        return "y" if short == "y" else "l" if long == "y" else "n" if long == "n" else short if long == "-" and short == "-" else "?"
    word["l"] = "works, but only with the long pairing"
    got = "".join(taken(k) for k in NEW)
    more = [k for k in ("T2B", "T3B", "T6B") if o[k]]
    out.append({"topic": "IDs", "code": "ids-" + got + "".join("+%s-%s" % (k, taken(k)) for k in more),
                "text": "; ".join("%s (%s) %s" % (BY_KEY[k]["id"], BY_KEY[k]["why"], word[taken(k)]) for k in NEW + more) + "."})
    known = [(bytes.fromhex(BY_KEY[k]["id"]), taken(k)) for k in NEW + more if k[:2] != "T3" and taken(k) in "yln"]
    left = [(code, text) for code, text, rule in EXPLANATIONS if known and all(rule(i[0], i[2]) == (c != "n") for i, c in known)]
    if left:
        out.append({"topic": "rule", "code": "rule-" + "+".join(code for code, _ in left),
                    "text": ("Fits all results: " if len(left) == 1 else "These still fit all results: ") + "; or ".join(t for _, t in left) + "."})
    elif known:
        out.append({"topic": "rule", "code": "rule-none", "text": "None of these explanations fits all results."})
    return out
