#!/usr/bin/env python3
"""Emit the engine's own operator prompts as JSON, so the structured-instruction parser is tested against the real
wording (hopdiag-ng/host/passive/engine.py), not a copy. Prints JSON to stdout."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "host", "passive"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "host"))
import engine as E  # noqa: E402


def with_state(phase, prompt):
    st = E.state_text(phase)
    return prompt.rstrip() + "  [State now: " + st + "]" if st and st not in prompt else prompt


out = []
for phase, text in [("tx_off", "Baseline: switch the TRANSMITTER OFF and the aircraft OFF."),
                    ("rx_only", "Transmitter OFF. Receiver (aircraft) ON, nothing else changed."),
                    ("link_rest", "All controls back to rest: sticks centred, throttle at minimum. Transmitter and aircraft stay ON.")]:
    out.append({"phase": phase, "text": with_state(phase, text)})
controls = [["aileron", "centred"], ["elevator", "centred"], ["rudder", "centred"], ["throttle", "oneway"],
            ["steering", "centred"], ["trimx", "trim"], ["sw", "switch3"], ["btn", "press"]]
for cname, kind in controls:
    for pos, txt in E.CONTROL_STEPS[kind]:
        phase = "link_%s_%s" % (cname, pos)
        out.append({"phase": phase, "text": with_state(phase, E.action_prompt(cname, kind, pos, txt)), "kind": kind})
        now = "NOW: " + E.action_prompt(cname, kind, pos, txt) + " (the capture is already running)"
        out.append({"phase": phase, "text": with_state(phase, now), "kind": kind, "now": True})
        rp = "ready_%s_%s" % (cname, pos)
        out.append({"phase": rp, "text": with_state(rp, "Next: %s Press Record: the recording starts first, then this page says NOW."
                                                    % E.action_prompt(cname, kind, pos, txt)), "kind": kind})
for pos in ("half_left", "half_right"):
    out.append({"phase": "link_aileron_%s" % pos, "text": with_state("link_aileron_" + pos, E.move_prompt("aileron", pos, pos)), "kind": "centred"})
    out.append({"phase": "link_elevator_%s" % pos, "text": with_state("link_elevator_" + pos, E.move_prompt("elevator", pos, pos)), "kind": "centred"})
out.append({"phase": "retry_aileron_right_1", "text": E.corrective({"verdict": "no_change"}), "kind": "centred"})
print(json.dumps({"controls": controls, "prompts": out}, indent=1))
