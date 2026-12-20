"""What the passive engine needs from capture_ng, in one place (HOPDIAG-NG M1 stage 2).

The engine works unchanged on instruments without a raw store (simulations, recorded sessions, the legacy Link). When
the live instrument runs on ReaderLink, the engine marks the moment the action prompt is shown and, after the action
capture, replaces the lines the old capture flow collected (which can include frames from before the prompt) by the
action segment cut on the module clock, with its evidence state attached to the acquisition record."""
from __future__ import annotations

from segments import Timeline  # noqa: E402

ARM_LEAD_S = 1.5      # the engine arms the capture, waits 1 s, then shows NOW: the capture is lengthened by this much so
                      # that it still covers the full action duration after the prompt


def link_of(inst):
    inner = getattr(inst, "inner", inst)
    return getattr(inner, "l", None)


def store_of(inst):
    return getattr(link_of(inst), "store", None)


def mark_prompt(inst, phase, prompt):
    """mark the action prompt as shown (host time on the reader's clock); None without a raw store"""
    l = link_of(inst)
    if getattr(l, "store", None) is None:
        return None
    rec = l.store.append("mark", l.reader.clock(), l.reader.epoch, "operator: [%s] shown %s" % (phase, prompt),
                         label="now_shown", phase=phase)
    return rec["host_t"]


def evidence(cap):
    """the JSON-safe evidence of a capture (no frame lists)"""
    if not cap.get("ok"):
        return {"ok": False, "why": cap.get("why")}
    out = {"ok": True, "epoch": cap["epoch"], "now_uncertainty_ms": round(cap["now_uncertainty_s"] * 1e3, 2),
           "pre_prompt_frames_in_action": cap["pre_prompt_frames_in_action"], "clock": cap["clock"], "segments": {}}
    for name, s in cap["segments"].items():
        out["segments"][name] = {k: v for k, v in s.items() if k != "frames"}
    return out


def action_segment(inst, now_host, action_s, ch, pre_s=2.0, **kw):
    """(action lines, pre-action lines, evidence) for the last guided step, or None without a raw store"""
    st = store_of(inst)
    if st is None or now_host is None:
        return None
    cap = Timeline(st, **kw).capture(now_host, action_s, pre_s=pre_s, ch=ch)
    if not cap.get("ok"):
        return [], [], evidence(cap)
    return ([f["text"] for f in cap["segments"]["action"]["frames"]],
            [f["text"] for f in cap["segments"]["pre_action"]["frames"]], evidence(cap))
