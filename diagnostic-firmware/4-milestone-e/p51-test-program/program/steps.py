"""The test list as data, and what the results mean. No screen, no module: everything here can be read and tested alone.

A step is one connection attempt with one ID. `after` names what the plane has to have done just before it:
  "worked"   it has just taken 090013 (step 1 or 10a); otherwise that is done again first
  "waiting"  step 2 has just failed and the plane is still plugged in; otherwise step 2 is done again first"""

STOCK_ROW = [21, 52, 36, 68]


def _s(key, id_, bind=True, a1=14, replug=True, row=None, order=None, after=None, part="main", ids=None):
    return {"key": key, "id": id_, "bind": bind, "a1": a1, "replug": replug, "row": row, "order": order, "after": after, "part": part, "ids": ids or [id_]}


STEPS = [
    _s("1", "090013"),
    _s("2", "090013", bind=False, after="worked"),
    _s("3", "090013", replug=False, after="waiting"),
    _s("4", "410017"),
    _s("5", "09000B"),
    _s("6", "090013"),
    _s("7", "41000F", row=3, order=0, part="extra"),
    _s("8a", "090007", part="extra"),
    _s("8b", "090003", part="extra"),
    _s("8c", "09000F", part="extra"),
    _s("9a", "090018", part="extra"),
    _s("9b", "090009", part="extra"),
    _s("9c", "09000E", part="extra"),
    _s("10a", "090013", part="extra"),
    _s("10b", "090013", a1=1, after="worked", part="extra"),
    # an ID that the plane has never had: a repeat takes the next one. All four use the stock channels in the stock order.
    _s("10c", "0A0012", a1=1, part="extra", ids=["0A0012", "0B0011", "0C0010", "0D000F"]),
    _s("11", "41000F", part="extra"),
]
BY_KEY = {s["key"]: s for s in STEPS}
ORDER = [s["key"] for s in STEPS]


def outcome(attempts, key):
    """"yes" | "no" (the plane connected or didn't, in valid attempts), "mixed", "unclear" (the program and the person disagreed twice), or
    None (not done). Step 1 is where the setup is put right, so there the last valid attempt counts."""
    mine = [a for a in attempts if a["step"] == key]
    got = [a["result"] for a in mine if a["valid"]]
    if got:
        return got[-1] if key == "1" or len(set(got)) == 1 else "mixed"
    return "unclear" if sum(a["why"] == "disagree" for a in mine) >= 2 else None


def next_step(attempts, extra=True):
    """The key of the next step, or None when nothing is left. Step 1 has to work before anything else is asked."""
    o = {k: outcome(attempts, k) for k in ORDER}
    if o["1"] != "yes":
        return "1"
    for k in ORDER[1:]:
        if BY_KEY[k]["part"] == "extra" and (not extra or o["6"] != "yes"):
            return None
        if k == "3" and o["2"] != "no" or k in ("10b", "10c") and o["10a"] != "yes":
            continue
        if o[k] is None:
            return k
    return None


def _confirmed(attempts, key):
    """Did a later step work? Without that, a failure can also mean an empty battery."""
    last = max((i for i, a in enumerate(attempts) if a["step"] == key and a["valid"]), default=len(attempts))
    return any(a["valid"] and a["result"] == "yes" for a in attempts[last + 1:])


def rate(attempts, key):
    got = [a["good_answers_per_s"] for a in attempts if a["step"] == key and a["valid"] and a["result"] == "yes"]
    return got[-1] if got else None


def conclusions(attempts):
    """[{topic, code, text}]. `code` is for tests and programs. "cant-tell" is an answer too: nothing is concluded from a step that was invalid,
    unclear or not done."""
    o = {k: outcome(attempts, k) for k in ORDER}
    works = lambda k: o[k] == "yes"                                                      # noqa: E731
    fails = lambda k: o[k] == "no" and _confirmed(attempts, k)                           # noqa: E731
    known = lambda k: works(k) or fails(k)                                               # noqa: E731
    out = []

    def say(topic, code, text):
        out.append({"topic": topic, "code": code, "text": text})

    # ---- what decides
    if not works("1"):
        say("what decides", "cant-tell", "Can't tell: the ID that is known to work (090013) didn't connect, so the setup has to be put right first.")
        return out
    took_41 = any(a["step"] in ("7", "11") and a["valid"] and a["answers_to_radio_after"] >= 5 for a in attempts)
    if o["6"] == "no":
        say("what decides", "cant-tell", "Can't tell: 090013 worked at the start and not at the end of the main part, so steps 4 and 5 don't count.")
    elif not works("6") or not known("4") or not known("5"):
        say("what decides", "cant-tell", "Can't tell: steps 4, 5 and 6 don't all have a clear result.")
    elif works("4") and not works("5"):
        if works("7"):
            say("what decides", "channels-any-id", "The channels decide, not the ID: the plane listens on the stock channels 21, 52, 36, 68 whatever its ID is. 41000F works there too.")
        elif fails("7") and not took_41:
            say("what decides", "channels-own-ids-only", "The plane takes only IDs whose own channels are the stock ones: 410017 works, 09000B and 41000F don't, and 41000F fails on the stock channels too.")
        elif fails("7"):
            say("what decides", "cant-tell", "Can't tell: only 410017 worked in steps 4 and 5, which points to the channels, but the plane took 41000F and used that ID's own channels.")
        else:
            say("what decides", "channels", "The channels decide, not the start of the ID: 410017 on the stock channels works, 09000B on other channels doesn't. Whether other IDs work on the stock channels is still open.")
    elif works("5") and not works("4"):
        say("what decides", "start-of-id", "The start of the ID decides, not the channels: 09000B works on other channels, 410017 doesn't work on the stock ones.")
    elif works("4") and works("5"):
        if works("11"):
            say("what decides", "any-id", "Every ID in the main part works, and this time 41000F works too. Its earlier failure had another cause.")
        elif o["11"] == "no":
            say("what decides", "only-41000F", "Neither the channels nor the start of the ID is the problem. Of the IDs that differ in both, only 41000F fails, and it failed again.")
        else:
            say("what decides", "not-channels-not-start", "Neither the channels nor the start of the ID alone is the problem: 410017 and 09000B both work. 41000F wasn't tried again.")
    else:
        say("what decides", "both-matter", "Both matter: neither 410017 on the stock channels nor 09000B on other channels works, and 090013 still does.")
    rows = [k for k in ("8a", "8b", "8c") if works(k)]
    if out[-1]["code"].startswith(("channels", "both-matter")) and rows:
        say("doubt", "doesnt-fit", "That isn't the whole story: %s worked on channels that aren't the stock ones." % ", ".join(BY_KEY[k]["id"] for k in rows))
    if out[-1]["code"] in ("start-of-id", "any-id", "only-41000F", "not-channels-not-start") and any(fails(k) for k in ("8a", "8b", "8c")):
        say("doubt", "doesnt-fit", "That isn't the whole story: %s failed on other channels." % ", ".join(BY_KEY[k]["id"] for k in ("8a", "8b", "8c") if fails(k)))

    # ---- coming back after power-off
    if works("2"):
        say("coming back", "by-itself", "After its battery was unplugged, the plane reconnects by itself, without bind calls. So the earlier failure without calls had another cause.")
    elif fails("2") and works("3"):
        say("coming back", "waits-for-calls", "After its battery was unplugged, the plane doesn't connect without bind calls, and bind calls bring it back. So firmware can send them by itself at every start, and nobody has to press Bind.")
    elif fails("2") and fails("3"):
        say("coming back", "calls-not-enough", "After its battery was unplugged, the plane didn't connect without bind calls, and calls without another replug didn't bring it back.")
    else:
        say("coming back", "cant-tell", "Can't tell how the plane comes back after its battery was unplugged: step 2 or 3 has no clear result.")

    # ---- memory
    if works("10a") and o["10b"] in ("yes", "no") and o["10c"] in ("yes", "no"):
        b, c = works("10b"), works("10c")
        g = " This reading is a guess."
        if b and not c:
            say("memory", "remembers", "One confirmation is enough for the ID it had last and not for a new one, so it seems to remember its last ID." + g)
        elif b and c:
            say("memory", "one-is-enough", "One confirmation is enough for any ID, so this test can't show whether it remembers." + g)
        elif not c:
            if works("2"):
                say("memory", "cant-tell", "Can't tell: it reconnects without calls, but one confirmation didn't bring back its last ID.")
            elif _confirmed(attempts, "10c"):
                say("memory", "forgets", "One confirmation isn't enough even for the ID it had last, so it seems to need the full bind each time." + g)
            else:
                say("memory", "forgets-unchecked", "One confirmation wasn't enough even for the ID it had last. It may need the full bind each time, or the battery was empty by then: no later step worked." + g)
        else:
            say("memory", "cant-tell", "Can't tell: one confirmation was enough for a new ID and not for its last one, which makes no sense.")
    else:
        say("memory", "cant-tell", "Can't tell whether it remembers its last ID: step 10 has no complete result.")

    # ---- the other channel rows and orders, one line for each group that was tried
    def each(keys, names):
        d = []
        for k, n in zip(keys, names):
            d.append("%s (%s) %s" % (BY_KEY[k]["id"], n, "works" if works(k) else "doesn't work" if fails(k) else "no clear result"))
        return "; ".join(d)
    if any(o[k] for k in ("8a", "8b", "8c")):
        good = "".join("y" if works(k) else "n" if fails(k) else "?" for k in ("8a", "8b", "8c"))
        say("other channels", "rows-" + good, "Other channels: " + each(("8a", "8b", "8c"), ("15, 45, 30, 61", "18, 49, 33, 65", "24, 55, 39, 71")) + ".")
    if any(o[k] for k in ("9a", "9b", "9c")):
        good = "".join("y" if works(k) else "n" if fails(k) else "?" for k in ("9a", "9b", "9c"))
        t = "Stock channels in another order: " + each(("9a", "9b", "9c"), ("order 1", "order 2", "order 3")) + "."
        r1 = rate(attempts, "1")
        r = [(BY_KEY[k]["id"], rate(attempts, k)) for k in ("9a", "9b", "9c") if rate(attempts, k)]
        if r1 and r:
            t += " Good answers a second: 090013 %.0f, %s." % (r1, ", ".join("%s %.0f" % x for x in r))
        say("other orders", "orders-" + good, t)
    return out
