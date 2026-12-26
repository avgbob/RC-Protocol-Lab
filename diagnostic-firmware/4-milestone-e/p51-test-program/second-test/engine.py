"""Runs the test list on a module, without a screen of its own.

`connect()` gives an open p51ctl_link.Link or raises Trouble. `person` shows a screen and gives the button that was pressed:
  person.show(screen)   a dict: name, title, text, picture, buttons [(id, label)], step
  person.live(answers)  "yes" | "no" | None (nothing is being watched)
  person.answer()       the id of the pressed button of the screen shown last, or None
  person.stop()         True once after STOP was pressed
  person.wait(seconds)  only used while there is no module to listen to
Nothing here blocks for longer than one command, so STOP always gets through."""
import datetime
import re
import secrets

import candidates as C
import p51ctl_link as L
import steps as S

FIRMWARE = {"p51r2e3": None, "p51r2t3": "the same with three more receiver numbers"}
L.KNOWN_FW.setdefault("p51r2t3", FIRMWARE["p51r2t3"])
RADIO_RX = "RX05"                       # the receiver number that the radio is set to: an ID that the plane never answered
BIND_S, LEASE_S, RENEW_S = 20, 120, 45
WATCH_S = 20                            # without bind calls: this long after the plane was plugged in
AFTER_BIND_S = 8                        # with bind calls: this long after they ended
SURE_S = 4                              # connected for this long is enough
WINDOW_S, ENOUGH = 3.0, 5               # connected: at least ENOUGH good answers in the last WINDOW_S
PERSON_S = 600                          # nobody answers a question for this long: let go of the module
CONFIRMED = dict.fromkeys("PMRF", True)  # what ARM wants to hear. The person said yes to the one start question


class Trouble(Exception):
    """The module can't be used now. `code` picks the words on the screen (finder.WORDS)."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


class Invalid(Exception):
    """This attempt doesn't count. `code` picks the words (WHY)."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


class Finish(Exception):
    """The person wants to end here."""


WHY = {
    "stopped": "You pressed STOP.",
    "cable": "The connection to the module was lost. Look at the USB cable, and at the radio: is it still on?",
    "bind_pressed": "Something on the radio started a bind. Please don't press Bind on the radio during the test.",
    "receiver_changed": "The receiver number on the radio was changed. Please set it back to 5.",
    "option_changed": "The Option setting on the radio was changed. Please set it back to 2.",
    "protocol_changed": "Another model or protocol was chosen on the radio. Please go back to the test model.",
    "autobind": "Autobind was switched on in the radio. Please switch it off.",
    "control_ended": "The module stopped listening to the computer.",
    "refused": "The module didn't accept this step.",
    "readback": "The module didn't do what this step asked for.",
    "no_reply": "The module didn't answer.",
    "nobody": "There was no answer for ten minutes, so the computer let go of the module.",
    "closed": "The program was closed during this step.",
    "disagree": "Your answer and what the computer saw don't match.",
}
REVOKED = {"BIND": "bind_pressed", "TX": "receiver_changed", "OPTION": "option_changed", "SCOPE": "protocol_changed", "AUTOBIND": "autobind", "USB": "cable"}
ARM_TROUBLE = {"OPTION_NOT_PERMIT": "option", "NOT_P51": "protocol", "AUTOBIND": "autobind", "BIND_ACTIVE": "binding"}
STOP_TEXT = "The radio is still on and still sending. Only switching off the radio ends that."


def utc():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def candidate(step, id_):
    """`full` in a step: the long pairing, in which the module also listens for the plane's answers to the confirmations."""
    c = {"format": C.FORMAT, "identity": {"id": id_, "a0": "55"}, "overrides": {"crc": None, "row": step["row"], "order": step["order"], "hops": None},
         "bind": {"a1_count": step["a1"], "grid": step.get("full", False), "listen": step.get("full", False), "cold_a1": False, "reconnect": False}}
    assert not C.validate(c), C.validate(c)
    return c


def check(link):
    """Is the radio set up for the test? Raises Trouble. Arming for a moment is the only way to hear about protocol and autobind; it changes
    nothing that is sent."""
    if link.fw not in FIRMWARE:
        raise Trouble("firmware")
    st = link.status()
    if st is None:
        raise Trouble("silent")
    r = link.arm(secrets.token_hex(4), 5, CONFIRMED)
    link.stop()
    if r is None:
        raise Trouble("silent")
    if not r.ok:
        raise Trouble(ARM_TROUBLE.get(r.code, "refused"))
    if st["tx"] != RADIO_RX:
        raise Trouble("receiver")


class Watch:
    """What the module's log says about the plane since the step's own configuration started."""

    def __init__(self, link, start):
        self.link, self.i = link, start
        self.bind_answered, self.confirmations, self.good, self.damaged, self.lost = False, 0, 0, 0, 0
        self.flight = None                                 # host time at which control packets began
        self.recent, self.since, self.first = [], None, None  # times of good answers; connected without a break since; the first one

    def read(self):
        now, lines = self.link.transport.now(), self.link.p_lines
        while self.i < len(lines):
            f = lines[self.i].rpartition("*")[0].split(",")
            self.i += 1
            if len(f) < 7:
                continue
            ev = f[3]
            if ev == "ACK_EMPTY":
                self.bind_answered = True
            elif ev == "A1_SEND":
                self.confirmations += 1
            elif ev == "FLIGHT_START":
                self.flight = now
            elif ev == "LOG_OVERFLOW":
                self.lost += int(f[4])
            elif ev == "OP_REPLY":
                if f[4] == "255":
                    self.damaged += 1
                else:
                    self.good += 1
                    self.recent.append(now)
                    self.first = self.first or now
                    if self.flight is None:
                        self.flight = now                  # the line that says so was lost
        self.recent = [t for t in self.recent if t > now - WINDOW_S]
        if not self.connected:
            self.since = None
        elif self.since is None:
            self.since = now
        return self

    @property
    def connected(self):
        return len(self.recent) >= ENOUGH

    def sure(self):
        return self.since is not None and self.link.transport.now() - self.since >= SURE_S

    def view(self):
        """"yes" | "no" | "unsure": a few answers are neither"""
        return "yes" if self.connected else "unsure" if self.recent else "no"

    def per_second(self):
        dt = self.link.transport.now() - self.flight if self.flight is not None else 0
        return round(self.good / dt, 1) if dt > 0 else 0.0


class Run:
    """One sitting. `state` is kept between sittings: {"attempts": [...], "extra": bool, "ended": bool}; `save()` is called after every change."""

    def __init__(self, connect, person, state, save=lambda: None):
        self.connect, self.person, self.state, self.save = connect, person, state, save
        self.link = None
        self.holds = None                                  # "worked" | "waiting": what the plane did last, in this sitting
        self.plugged = None
        state.setdefault("attempts", [])
        state.setdefault("extra", False)
        state.setdefault("ended", False)
        for a in state["attempts"]:
            if a["ended"] is None:                         # the program went away in the middle
                a.update(valid=False, why="closed", ended=utc())

    # ---- waiting, always with an ear on the module
    def drop(self):
        if self.link is not None:
            link, self.link = self.link, None
            try:
                link.close()                               # STOP if the module may still be ours, then free the port
            except Exception:                              # noqa: BLE001  the port is gone; the module lets go by itself after 2 s
                pass

    def turn(self, armed=False):
        """One round: listen, keep the module awake, look for STOP and for the end of control."""
        if self.link is None:
            self.person.wait(.05)
        else:
            try:
                self.link.keepalive()
                self.link.pump(.05)
            except (OSError, L.ProtocolError):
                self.drop()
                raise Invalid("cable") from None
        if self.person.stop():
            raise Invalid("stopped")
        if armed:
            if self.link.revocations:
                raise Invalid(REVOKED.get(self.link.revocations[-1].code.removeprefix("REVOKED_"), "control_ended"))
            now = self.link.transport.now()
            if now - self.renewed > RENEW_S:
                self.command("RENEW", self.nonce, LEASE_S)
                self.renewed = now
            self.person.live("yes" if self.watch and self.watch.read().connected else "no")

    def ask(self, armed=False, **screen):
        """Shows a screen and waits for a button. While the module is ours, not for ever."""
        self.show(**screen)
        t = self.link.transport.now() if armed else 0
        while True:
            a = self.person.answer()
            if a is not None:
                return a
            self.turn(armed)
            if armed and self.link.transport.now() - t > PERSON_S:
                raise Invalid("nobody")

    def choose(self, **screen):
        """A question between two steps. STOP here means: end and save. A pulled cable is dealt with when the next step begins."""
        self.show(**screen)
        while True:
            a = self.person.answer()
            if a is not None:
                return a
            self.idle()

    def idle(self):
        try:
            self.turn()
        except Invalid as e:
            if e.code == "stopped":
                raise Finish from None

    def show(self, name, title, text="", picture="", buttons=()):
        self.person.show({"name": name, "title": title, "text": text, "picture": picture, "buttons": list(buttons), "step": self.step and self.step["key"]})

    step = None
    watch = None

    def command(self, *a):
        try:
            r = self.link.command(*a)
        except (OSError, L.ProtocolError):
            self.drop()
            raise Invalid("cable") from None
        if self.link.revocations:
            raise Invalid(REVOKED.get(self.link.revocations[-1].code.removeprefix("REVOKED_"), "control_ended"))
        if r is None:
            raise Invalid("no_reply")
        if not r.ok:
            raise Invalid({"BIND_ACTIVE": "bind_pressed", "OPTION_NOT_PERMIT": "option_changed", "NOT_P51": "protocol_changed", "AUTOBIND": "autobind"}.get(r.code, "refused"))
        return r

    def ready(self):
        """A module that answers, on a radio that is set up right. Says what is wrong until it is."""
        said = None
        while True:
            try:
                if self.link is None:
                    self.link = self.connect()
                check(self.link)
                self.link.revocations.clear()
                self.state["firmware"] = self.link.fw
                return
            except Trouble as e:
                code = e.code
                if code in ("silent", "firmware"):
                    self.drop()
            except (OSError, L.ProtocolError):
                code = "silent"
                self.drop()
            if code != said:
                said = code
                self.show("trouble:" + code, "", buttons=[("finish", "End here and save")], picture="radio")
            for _ in range(20):                            # looked at again every second or so
                if self.person.answer() == "finish":
                    raise Finish
                self.idle()

    # ---- one step
    def begin(self, step, id_, rec):
        c = candidate(step, id_)
        want = C.derived(c)
        self.nonce, self.renewed, self.watch = secrets.token_hex(4), self.link.transport.now(), None
        self.link.revocations.clear()
        self.command("ARM", self.nonce, LEASE_S, "PMRF")
        self.link.armed = True
        for w in C.wire(c):
            self.command(*w.split(" "))
        h = self.command("VALIDATE").code.rsplit("_", 1)[1]
        if h != want["candidate_hash"]:
            raise Invalid("readback")
        n = len(self.link.p_lines)
        self.command("APPLY", h, *(["BIND", BIND_S] if step["bind"] else []))
        t = self.link.transport.now()
        while True:                                        # the change takes effect a moment later
            g = L.parse_cfg(self.command("CFG").code)
            if g and g["src"] == "CU" or self.link.transport.now() - t > 2:
                break
            self.link.pump(.02)
        rec["readback"] = g
        self.expect = (want["expected_digest"], int(step["bind"]))
        self.same_configuration(g)
        # count from the line in which the module says that it started this ID; if that line was lost, from here
        for i in range(n, len(self.link.p_lines)):
            if ",IDENT,%d," % int(id_, 16) in self.link.p_lines[i]:
                n = i
                break
        else:
            n = len(self.link.p_lines)
        self.watch = Watch(self.link, n)
        if not step["bind"]:
            self.watch.flight = self.link.transport.now()

    def same_configuration(self, g):
        if not g or g["src"] != "CU" or (g["digest"], g["bind_context"]) != self.expect:
            raise Invalid("readback")

    def observe(self, step):
        w, clock = self.watch, self.link.transport.now
        self.show("watch", "Wait a moment", "The computer is looking for the plane. This takes up to half a minute. Leave everything as it is.", "wait")
        t = clock()
        if not step["bind"]:
            w.flight = w.first or t                        # the time before it was plugged in doesn't count
        while True:
            self.turn(True)
            if w.sure():
                return
            if step["bind"]:
                if w.flight is None and clock() - t > BIND_S + 3:
                    w.flight = clock()                     # the line that says so was lost
                if w.flight is not None and clock() - w.flight > AFTER_BIND_S:
                    return
            elif clock() - t > WATCH_S:
                return

    def attempt(self, step, note):
        """One try of one step, recorded whatever happens."""
        self.step = step
        tried = sum(a["step"] == step["key"] for a in self.state["attempts"])
        id_ = step["ids"][tried % len(step["ids"])]
        c = C.derived(candidate(step, id_))
        rec = {"step": step["key"], "id": id_, "channels": c["hops"], "bind_calls": step["bind"], "confirmations_asked": step["a1"], "listened_while_pairing": step.get("full", False), "replugged": step["replug"],
               "readback": None, "bind_answered": None, "confirmations": 0, "good_answers": 0, "good_answers_per_s": 0.0, "damaged_answers": 0, "log_lines_lost": 0,
               "answers_to_radio_after": 0, "program": None, "person": {"controls": None, "light": None}, "result": None, "valid": False, "why": None,
               "started": utc(), "ended": None}
        extra = [("skip", "Skip the rest")] if step["part"] == "extra" else []
        first = True
        try:
            self.holds, before = None, self.holds
            if step["replug"]:
                if self.ask(name="unplug", title="Unplug the plane's battery", text=note + "Pull the battery plug out of the plane. Leave the radio on.", picture="unplug",
                            buttons=[("done", "It is unplugged")] + extra) == "skip":
                    raise Finish
                self.plugged = False
            self.ready()
            self.state["attempts"].append(rec)
            first = False
            self.save()
            plug = dict(name="plug", title="Plug the battery in", text="Put the plane down where you can hold it, then plug its battery in.", picture="plug", buttons=[("done", "It is plugged in")])
            if step["bind"] and step["replug"]:
                self.ask(**plug)
                self.plugged = True
            self.begin(step, id_, rec)
            if not step["bind"]:                           # sending goes on already, so that a plane that looks only for a moment finds it
                self.ask(armed=True, **plug)
                self.plugged = True
            self.observe(step)
            w = self.watch
            q = self.ask(armed=True, name="controls", title="Does the plane follow the stick?", text="Move the stick that turns the plane, not the throttle. Watch the tail.", picture="stick",
                         buttons=[("yes", "Yes, it moves"), ("no", "No, nothing moves"), ("unsure", "I can't tell")])
            rec["program"] = w.read().view()
            rec["person"]["controls"] = q
            rec["person"]["light"] = self.ask(armed=True, name="light", title="What does the light on the plane do?", picture="light",
                                              buttons=[("steady", "It stays on"), ("blinks", "It blinks"), ("off", "It is off"), ("unsure", "I can't see it")])
            self.same_configuration(L.parse_cfg(self.command("CFG").code))
            self.fill(rec)
            if rec["program"] == "unsure" or q != "unsure" and q != rec["program"]:
                raise Invalid("disagree")
            rec.update(valid=True, result=rec["program"])
            if step["key"] in ("1", "10a", "10b") and rec["result"] == "yes" or step["key"] == "2":
                self.holds = "worked"
            if step["key"] == "2" and rec["result"] == "no":
                self.holds = "waiting"
        except Invalid as e:
            rec["why"] = e.code
            self.fill(rec)
            if step["key"] == "2" and e.code == "disagree":
                self.holds = before
        except Finish:
            raise
        except BaseException:                              # the program is being closed, or has a bug
            rec["why"] = "closed"
            raise
        finally:
            self.person.live(None)
            self.let_go(rec)
            if not first:
                rec["ended"] = utc()
                self.save()
            self.watch = None
        return rec

    def fill(self, rec):
        w = self.watch
        if w:
            if self.link:
                w.read()
            rec.update(bind_answered=w.bind_answered if rec["bind_calls"] else None, confirmations=w.confirmations, good_answers=w.good, damaged_answers=w.damaged,
                       good_answers_per_s=w.per_second(), log_lines_lost=w.lost)

    def let_go(self, rec):
        """STOP, then listen for a moment: a plane that answers now has taken the radio's own ID."""
        if not self.link or not (self.link.armed or self.link.uncertain):
            return
        try:
            r = self.link.stop()
            if r is None:
                self.drop()
                return
            if rec["valid"]:
                n = len(self.link.p_lines)
                self.link.pump(1.2)
                new = self.link.p_lines[n:]
                at = max((i for i, x in enumerate(new) if ",IDENT," in x), default=0)
                rec["answers_to_radio_after"] = sum(bool(re.match(r"P,\d+,\d+,OP_REPLY,(?!255,)", x)) for x in new[at:])
        except (OSError, L.ProtocolError):
            self.drop()

    # ---- the list
    def again(self, rec):
        t = WHY[rec["why"]] + (" " + STOP_TEXT if rec["why"] in ("stopped", "nobody") else "")
        if rec["why"] == "disagree":
            if self.disagreed(rec["step"]) > 1:
                return
            b = [("again", "Do it once more")]
        else:
            b = [("again", "Do this step again"), ("finish", "End here and save")]
        if self.choose(name="again:" + rec["why"], title="This step doesn't count", text=t, picture="again", buttons=b) == "finish":
            raise Finish

    def disagreed(self, key):
        return sum(a["why"] == "disagree" and a["step"] == key for a in self.state["attempts"])

    def before(self, step):
        """What has to be done again first, because the plane isn't in the state that the step needs"""
        if step["after"] == "worked" and self.holds != "worked":
            return S.BY_KEY["1" if step["part"] == "main" else "10a"]
        if step["after"] == "waiting" and self.holds != "waiting":
            return S.BY_KEY["2"] if self.holds == "worked" else S.BY_KEY["1"]
        return step

    def go(self):
        """The whole list, or what is left of it. Returns when nothing is left or the person ends it."""
        try:
            self.state["ended"] = False
            self.ready()
            while True:
                key = S.next_step(self.state["attempts"], self.state["extra"])
                if key is None:
                    if self.state["extra"] or S.outcome(self.state["attempts"], "6") != "yes":
                        return
                    self.step = None
                    if self.choose(name="half", title="The main part is done. Thank you!", picture="done",
                                text="There are more steps that answer more questions. They take about 20 minutes, and you can stop at any time.",
                                buttons=[("more", "Go on"), ("finish", "Finish and save")]) == "finish":
                        return
                    self.state["extra"] = True
                    self.save()
                    continue
                step = self.before(S.BY_KEY[key])
                rec = self.attempt(step, "" if step["key"] == key else "One earlier step has to be done again first. ")
                if not rec["valid"] and not (step["key"] == "1" and self.disagreed("1") > 1):
                    self.again(rec)
                elif not rec["valid"]:
                    self.help("1")
                elif step["key"] in ("1", "10a") and rec["result"] == "no" and self.help(step["key"]):
                    continue
        except Finish:
            pass
        finally:
            self.step = None
            self.drop()
            self.state["ended"] = True
            self.save()

    def help(self, key):
        """The step that must work didn't. Nothing else is asked until it does."""
        if key != "1":
            return False
        if self.choose(name="help", title="The plane didn't connect", picture="help",
                    text="This step has to work before the others mean anything. Please check:\n• Is the plane's battery full and really plugged in?\n• Is the plane's own transmitter switched off?\n"
                         "• Is the plane within an arm's length of the radio?\n• Is the radio still on?",
                    buttons=[("again", "Try again"), ("finish", "End here and save")]) == "finish":
            raise Finish
        return True
