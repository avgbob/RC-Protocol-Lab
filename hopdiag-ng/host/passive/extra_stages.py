"""Stages that run after the blind engine, on the same instrument, for what the blind steps cannot reach.

  fast_family   when no bit rate was established (typically a 1 Mbit/s link, where the IRX4 has no short correlator):
                capture with the XN297 chip-family preamble 71 0F 55 as a 24-bit sync at 1 Mbit/s and 250 kbit/s on
                the channels where the transmitter's energy was found, and test every capture with the XN297 frame
                check (scrambled or not, 3 to 5 address bytes, plain or enhanced). This is a CHIP-FAMILY hypothesis:
                every XN297 transmitter sends that preamble, whatever its protocol. It is not a protocol lookup.
                A capture count alone proves nothing (noise matches 24 bits now and then); the family is asserted
                only when the 16-bit frame check validates on at least 3 distinct frames and on half of them.
  a7105_check   when the engine ends with a 32-bit sync at a rate the A7105 supports: one capture with the A7105,
                the sync as its 32-bit ID code, and the same check applied. A second, independent receiver chip
                with an exact 32-bit correlator and a 64-byte buffer.

Both add findings with their own labels and evidence, and never change a finding of the blind engine."""
from __future__ import annotations

import os
from collections import Counter
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "xn297probe"), os.path.join(HERE, "..", "blindrf")]
import analysis as an  # noqa: E402
import xn297_py  # noqa: E402

XN297_PREAMBLE = "710f55"
A7105_RATES = {500_000 // n for n in range(1, 257) if 500_000 % n == 0}


def _energy_channels(eng, limit=4):
    out = []
    for f in eng.findings:
        if f["id"].startswith("energy_") and f["label"] != "UNRESOLVED":
            for c in (f.get("value") or {}).get("candidates", []):
                if c["channel"] not in out:
                    out.append(c["channel"])
    return out[:limit]


def _acq(eng, q, req, reason):
    try:
        return eng.acquire(q, req, reason)
    except Exception as e:  # budget exhausted or stopped
        if type(e).__name__ == "BudgetExhausted":
            return None, [], {"outcome": "budget"}
        raise


def fast_family(eng):
    F = {f["id"]: f for f in eng.findings}
    known = F["rate"]["value"].get("rate") if "rate" in F and F["rate"]["label"] != "UNRESOLVED" else None
    if known and (eng.k.get("cell") or known not in (1_000_000, 250_000)):
        return                               # the blind engine validated a framing, or the rate is not an XN297 rate
    chans = _energy_channels(eng)
    if not chans:
        return
    if eng.phase in (None, "tx_off", "rx_only"):
        eng.set_phase("tx_on", "Switch the TRANSMITTER ON (receiver off)")
    tried, refused, hits = [], [], {}
    for rate in ((known,) if known else (1_000_000, 250_000)):
        for ch in chans:
            req = {"kind": "rxraw", "rate": rate, "ch": ch, "sync": XN297_PREAMBLE, "len": 32, "min_dbm": -85, "seconds": eng.secs}
            aid, lines, res = _acq(eng, "X1 chip-family preamble", req, "XN297 preamble as sync at %d bit/s on ch %d: the blind steps found energy "
                                   "here but no bit rate; this module has no short correlator above 500 kbit/s" % (rate, ch))
            if res.get("outcome") == "budget":
                break
            if res.get("outcome") != "completed":
                refused.append({"capture": aid, "rate": rate, "channel": ch, "note": res.get("note")})
                continue
            caps = [c for c in an.parse_raw(lines) if "data" in c]
            tried.append({"capture": aid, "rate": rate, "channel": ch, "captures": len(caps)})
            distinct = {bytes(c["data"]) for c in caps}
            for d in distinct:
                for r in xn297_py.probe(d, max_out=4):
                    key = (rate, r["addr"], r["addr_len"], r["scramble"], r["enhanced"], len(r["payload"]) // 2)
                    h = hits.setdefault(key, {"payloads": set(), "channels": {}, "captures": set(), "distinct": {},
                                              "frames": 0})
                    h["payloads"].add(r["payload"])
                    h["frames"] += 1           # one independent reception (distinct raw capture) closing the check
                    h["channels"][ch] = h["channels"].get(ch, 0) + 1
                    h["captures"].add(aid)
            for h in hits.values():
                h["distinct"][aid] = len(distinct)
    ev = [t["capture"] for t in tried]
    # Acceptance (corrected after the first hardware session, 19 Dec: a transmitter alone repeats ONE bind payload, so
    # 42 receptions that all closed the XN297 check were rejected for having < 3 distinct payloads). Evidence is the
    # number of independent receptions (distinct raw captures) that close the 16-bit check with the same address and
    # settings: each one has chance <= 198 * 2^-16 under the probe's hypotheses, and sharing the address is a further
    # 2^-24..2^-40. Accepted: >= 5 such receptions (or >= 3 with >= 3 distinct payloads), making up at least half of the
    # distinct captures of the acquisitions they came from.
    best = max(hits.items(), key=lambda kv: (kv[1]["frames"], len(kv[1]["payloads"])), default=None)
    total = sum(best[1]["distinct"].get(a, 0) for a in best[1]["captures"]) if best else 0
    enough = best and (best[1]["frames"] >= 5 or (best[1]["frames"] >= 3 and len(best[1]["payloads"]) >= 3))
    if enough and 2 * best[1]["frames"] >= total:
        (rate, addr, alen, scr, enh, plen), h = best
        # the check covers address + payload as one block: where the address ends cannot be told while the first payload
        # bytes are constant. Every split that validated is listed.
        splits = sorted({(k[2], k[1]) for k, x in hits.items() if k[0] == rate and k[3] == scr and k[4] == enh
                         and k[2] + k[5] == alen + plen and len(x["payloads"]) == len(h["payloads"])})
        pl = sorted(h["payloads"])
        const = [i for i in range(plen) if len({p[2 * i:2 * i + 2] for p in pl}) == 1]
        eng.find("fast_family", "MEASURED", "frames that follow the XN297 preamble 71 0F 55 at %d bit/s pass the XN297 16-bit frame check: "
                 "%d receptions of %d distinct captures (%d distinct payloads) on channel(s) %s" % (
                     rate, h["frames"], total, len(pl), sorted(h["channels"])),
                 {"rate": rate, "channels": h["channels"], "valid_receptions": h["frames"], "valid_distinct": len(pl),
                  "distinct_captures": total, "tried": tried}, sorted(h["captures"]))
        eng.find("fast_framing", "DERIVED", "XN297 framing: %s, %s, address plus payload %d bytes. Address/payload split not decidable from "
                 "these captures: %s. With the longest address: %d-byte address %s, %d payload bytes; constant payload bytes: %s"
                 % ("scrambled" if scr else "not scrambled", "enhanced (with packet control field)" if enh else "plain", alen + plen,
                    ", ".join("%d-byte address %s" % x for x in splits), alen, addr, plen, const),
                 {"address": addr, "address_bytes": alen, "scrambled": scr, "enhanced": enh, "payload_bytes": plen,
                  "block_bytes": alen + plen, "address_candidates": [{"bytes": a_, "address": ad} for a_, ad in splits],
                                            "constant_payload_bytes": const, "example_payloads": pl[:6],
                                            "rule": "accepted: >= 5 independent receptions (or >= 3 with >= 3 distinct payloads) closing the frame check with one address, at least half of the distinct captures"},
                 sorted(h["captures"]))
        if not known:
            eng.find("rate", "MEASURED", "bit rate %d bit/s (frames validated after the XN297 preamble; not found by the blind rate search, "
                 "which this module cannot run above 500 kbit/s)" % rate, {"rate": rate, "method": "chip-family preamble"}, sorted(h["captures"]))
    else:
        n_caps = sum(t["captures"] for t in tried)
        eng.find("fast_family", "UNRESOLVED", "no XN297 link established: %d captures after the preamble 71 0F 55 on channel(s) %s, %s. "
                 "Not excluded: nRF24-native framing (8-bit preamble, needs the address), 2 Mbit/s, or a modulation these chips do not "
                 "demodulate" % (n_caps, chans, "none passed the frame check" if not best else
                                 "%d receptions passed the frame check, below the acceptance rule" % best[1]["frames"]),
                 {"tried": tried, "refused": refused}, ev)


BIND_PROMPT = ("BIND NOW: the transmitter stays ON. Switch the aircraft ON (plug in its battery) and bind it the way you "
               "normally do. When it is bound, do your aircraft's start-up step if it has one (for example one short "
               "throttle blip), then put the throttle back to minimum and leave both ON.")
REBIND_PROMPT = ("BIND AGAIN (the bind was not seen in the last capture): the transmitter stays ON. Switch the aircraft ON "
                 "and bind it the way you normally do, then do its start-up step (for example one short throttle blip), "
                 "throttle back to minimum, and leave both ON.")


def xn297_capture_quality(lines, address=None):
    """one XN297 preamble capture, judged on what matters for the link (not on raw line counts):
    raw receptions, frames closing the XN297 check, frames of the link identity (address), level flags (nRF24 RPD:
    above / below about -64 dBm), payload diversity and lengths. verdict:
      useful       >= 10 identity frames
      weak         identity frames present but few (< 10)
      off_channel  raw receptions but (almost) none close the check for the identity, mostly below the RPD level:
                   noise, another emitter, or this link received off its channel
      empty        no reception"""
    from collections import Counter as _C
    raw, valid, ident, rpd1, pays, lens = 0, 0, 0, 0, set(), _C()
    for l in lines:
        w = l.split()
        if not w or w[0] != "@raw" or len(w) < 4:
            continue
        raw += 1
        rpd1 += "rpd=1" in l
        try:
            d = bytes.fromhex(w[3])
        except ValueError:
            continue
        r = next(iter(xn297_py.probe(d, max_out=4)), None)
        if r:
            valid += 1
            if address is None or r["addr"] == address:
                ident += 1
                pays.add(r["payload"])
                lens[len(r["payload"]) // 2] += 1
    verdict = ("empty" if not raw else "useful" if ident >= 10 else "weak" if ident else "off_channel")
    return {"raw": raw, "crc_valid": valid, "identity_frames": ident, "rpd_above": rpd1, "distinct_payloads": len(pays),
            "payload_lengths": dict(lens), "verdict": verdict}


def xn297_first(eng):
    """called by the engine right after the transmitter-alone energy survey: the XN297 chip-family test first; when it
    establishes the framing, the guided collection continues with it and the blind search is skipped"""
    fast_family(eng)
    F = {f["id"]: f for f in eng.findings}
    if F.get("fast_framing") and F["fast_framing"]["label"] != "UNRESOLVED":
        xn297_collection(eng)
        return True
    return False


def xn297_collection(eng):
    """Continue the guided collection of a link whose framing was established by the chip-family stage (fast_framing):
    the engine's own link stages (start-up / bind frames, link channel, change of address after binding, hop-channel
    membership, guided control steps, timing) run with an XN297 decoding cell. Every value comes from the frames
    captured in this session: the preamble 71 0F 55, the scrambler and the CRC are XN297 CHIP facts; the address,
    payload length, channels and timing are measured. Nothing about any protocol is supplied."""
    F = {f["id"]: f for f in eng.findings}
    fr = F.get("fast_framing")
    if not fr or fr["label"] == "UNRESOLVED" or eng.k.get("cell"):
        return
    v = fr["value"]
    rate = F["rate"]["value"]["rate"]
    bind_cell = {"kind": "xn297", "address": v["address"], "address_bytes": v["address_bytes"], "scrambled": v["scrambled"],
                 "enhanced": v["enhanced"], "payload_bytes": v["payload_bytes"], "crc_bits": 16, "crc": "XN297 CRC-16"}
    eng.k.update(rate=rate, sync=XN297_PREAMBLE, sync_alt=None, cell=bind_cell)
    nb = eng.block_capture_bytes(bind_cell)
    eng.k["len_tx"] = eng.k["len_link"] = nb
    chans = F["fast_family"]["value"]["channels"]
    ch0 = int(max(chans, key=lambda c: chans[c]))
    eng.decide("X2 XN297 collection", "continue the guided collection on ch %d with the XN297 frame check" % ch0,
               "the chip-family stage validated the framing (%s); the link stages decode with it" % fr["statement"][:80]
               if "statement" in fr else "the chip-family stage validated the framing")

    # ---- transmitter alone and start-up (bind), decoded with the transmitter-alone address
    eng.set_phase("tx_on", "Switch the TRANSMITTER ON (throttle at minimum). Leave the aircraft OFF.")
    aid_t, caps_t, _ = eng.raw("X2 transmitter alone", ch0, XN297_PREAMBLE, nb, "transmitter alone, XN297 frames")
    tx_pl = {o["plaintext"] for o in eng.transfer(caps_t, bind_cell)[0]}
    aid_s = caps_s = None
    for attempt in range(3):
        prompt = BIND_PROMPT if attempt == 0 else REBIND_PROMPT
        a, c, rs = eng.raw("X2 start-up", ch0, XN297_PREAMBLE, nb, "bind / start-up capture (attempt %d)" % (attempt + 1),
                           seconds=max(eng.secs, 30), during=("startup", prompt))
        if aid_s is None or c:
            aid_s, caps_s = a, c
        out_b, stb = eng.transfer(c, bind_cell)
        new_pl = {o["plaintext"] for o in out_b} - tx_pl
        seen = bool(new_pl) or sum((stb.get("other_addresses") or {}).values()) >= 3
        rec = next((r for r in eng.acq if r["id"] == a), None)
        if rec is not None:
            rec["link_quality"] = {"step": "bind", "attempt": attempt + 1, "verdict": "bind_seen" if seen else "bind_not_seen",
                                   "identity_frames": stb["valid"], "new_payloads": len(new_pl), "raw": len(c),
                                   "other_addresses": sum((stb.get("other_addresses") or {}).values())}
        eng.decide("X2 bind", "bind capture %d: %s" % (attempt + 1, "bind seen" if seen else "bind NOT seen"),
                   "%d frames of the transmitter-alone address, %d new payloads, other addresses %s" % (
                       stb["valid"], len(new_pl), stb.get("other_addresses")))
        if seen:
            aid_s, caps_s = a, c
            break
        eng.set_phase("tx_on", "Switch the aircraft OFF (unplug its battery). Transmitter stays ON.")
    eng.k["caps_tx"] = (ch0, aid_t, caps_t)
    eng.k["caps_startup"] = (ch0, aid_s, caps_s)
    for name, ch, aid, cps in (("tx_on", ch0, aid_t, caps_t), ("startup", ch0, aid_s, caps_s)):
        out, stx = eng.transfer(cps, bind_cell)
        for o in out:
            o["ch"] = ch
        eng.k.setdefault("decoded", {})[name] = out
        pts = Counter(o["plaintext"] for o in out)
        eng.families[name] = {"ch": ch, "plaintexts": pts, "aid": aid}
        label = "DERIVED" if stx["p_chance_upper"] < 1e-3 else "INFERRED" if stx["valid"] else "UNRESOLVED"
        eng.find("frames_" + name, label, "%s on ch %d: %d valid XN297 frames of address %s, %d distinct payloads%s" % (
            name, ch, stx["valid"], bind_cell["address"], stx["distinct_plaintexts"],
            "; other addresses closing the check: %s" % stx["other_addresses"] if stx["other_addresses"] else ""),
            {"plaintexts": {k.hex(): n for k, n in pts.most_common(6)}, **stx}, [aid])

    # ---- the bound link: energy, then frames on the strongest candidates
    cands_l = eng.q_energy("link_rest", "Both ON and bound, controls at rest.")
    order = [c["channel"] for c in cands_l[:4]] + ([ch0] if ch0 not in [c["channel"] for c in cands_l[:4]] else [])
    link_ch, out_l, aid_l, caps_l, moved = None, [], None, [], None
    for ch in order:
        aid, caps, res = eng.raw("X2 link", ch, XN297_PREAMBLE, nb, "bound link, XN297 frames")
        if res.get("outcome") != "completed":
            continue
        out, stx = eng.transfer(caps, bind_cell)
        if out:
            link_ch, out_l, aid_l, caps_l = ch, out, aid, caps
            break
        others = stx["other_addresses"]
        ranked = sorted(others.items(), key=lambda kv: -kv[1]) if others else []
        # the check closes on another address after binding: this transmitter's link address, provided it dominates
        # (at least 3 frames and at least twice any other new address): not just the first plausible address
        if ranked and ranked[0][1] >= 3 and (len(ranked) == 1 or ranked[0][1] >= 2 * ranked[1][1]):
            addr = ranked[0][0]
            cell2 = dict(bind_cell, address=addr)
            out2, st2 = eng.transfer(caps, cell2)
            if st2["distinct_plaintexts"] >= 2 or st2["valid"] >= 3:
                moved = (addr, st2)
                link_ch, out_l, aid_l, caps_l = ch, out2, aid, caps
                eng.k["cell"] = cell2
                eng.k["bind_stage"] = {"cell": bind_cell, "sync": XN297_PREAMBLE}
                break
    if link_ch is None:
        eng.find("link_channel", "UNRESOLVED", "no XN297 frame of this transmitter on the bound link's energy candidates %s"
                 % order, {"tried": order}, [])
        return
    cell = eng.k["cell"]
    if moved:
        eng.find("bind_transition", "MEASURED", "after binding the link uses XN297 address %s (transmitter alone: %s); same "
                 "framing (%s, %s, %d payload bytes); %d valid frames on ch %d" % (
                     cell["address"], bind_cell["address"], "scrambled" if cell["scrambled"] else "not scrambled",
                     "enhanced" if cell["enhanced"] else "plain", cell["payload_bytes"], moved[1]["valid"], link_ch),
                 {"changed": ["address"], "bind_address": bind_cell["address"], "link_address": cell["address"]},
                 [aid_t, aid_l])
    else:
        eng.find("bind_transition", "MEASURED", "after binding the link keeps XN297 address %s and the framing of the "
                 "transmitter alone (%d valid frames on ch %d)" % (cell["address"], len(out_l), link_ch),
                 {"changed": [], "link_address": cell["address"]}, [aid_t, aid_l])
    for o in out_l:
        o["ch"] = link_ch
    pts_l = [o["plaintext"] for o in out_l]
    eng.families["link"] = {"ch": link_ch, "plaintexts": Counter(pts_l), "aid": aid_l}
    eng.k["link_id"] = cell["address"].encode()
    eng.k.setdefault("decoded", {})["link"] = out_l
    eng.find("link_channel", "MEASURED", "bound link frames decode on ch %d (%d valid, address %s)" % (
        link_ch, len(out_l), cell["address"]), {"ch": link_ch}, [aid_l])
    eng.find("check_coverage", "DERIVED", "the XN297 CRC-16 covers address and payload (%s, %s): it closed on every "
             "accepted frame of this session" % ("scrambled" if cell["scrambled"] else "not scrambled",
                                                  "enhanced" if cell["enhanced"] else "plain"),
             {"cover": "address+payload", "check": "XN297 CRC-16", "frames": len(out_l), "covered_hex": cell["address"],
              "covered_prefix_bytes": cell["address_bytes"], "header_bits_seen": 24 + 8 * cell["address_bytes"],
              "address_order": "as written to the chip's address register (de-scrambled)"}, [aid_l])
    inner = eng.inner_check(pts_l)
    if inner:
        sf = inner.get("standard_form") or {"cover": inner["cover"], "init": inner["effective_init"] + " (effective)"}
        eng.find("inner_check", "DERIVED", "embedded check: %s over payload bytes %d..%d, init %s, stored at bytes %d (hi) "
                 "and %d (lo); consistent on %d distinct frames" % (inner["crc"], sf["cover"][0], sf["cover"][1] - 1,
                                                                    sf["init"], inner["hi"], inner["lo"], inner["frames"]),
                 inner, [aid_l])
    rare = {p: n for p, n in eng.families["startup"]["plaintexts"].items() if p not in eng.families["tx_on"]["plaintexts"]
            and p not in eng.families["link"]["plaintexts"]}
    if rare:
        eng.find("startup_rare_frames", "MEASURED", "start-up/bind frames not seen with the transmitter alone nor on the "
                 "link: %s" % {p.hex(): n for p, n in list(rare.items())[:6]}, {"frames": {p.hex(): n for p, n in rare.items()}},
                 [aid_s])
    eng.q_membership(cands_l, nb)
    # corroboration of the operational identity: its frames across the membership captures (other channels, later time)
    mem_out = eng.k.get("decoded", {}).get("membership", [])
    chs = Counter(o.get("ch") for o in mem_out)
    tot = sum(chs.values())
    eng.find("link_identity", "MEASURED" if tot >= 10 and len(chs) >= 2 else "INFERRED",
             "link identity %s %s: %d frames on %d channel(s) %s in the membership captures (taken after the link "
             "capture)" % (cell["address"], "corroborated" if tot >= 10 and len(chs) >= 2 else "NOT corroborated", tot,
                           len(chs), dict(chs)), {"address": cell["address"], "frames_per_channel": dict(chs),
                                                  "corroborated": tot >= 10 and len(chs) >= 2},
             [aid_l])
    # short frames of the link identity (shorter than the link payload): kept as observations, not discarded (in the
    # first hardware session 0 / 1-byte frames appeared on a link channel: possibly the aircraft's replies, unconfirmed)
    full = Counter(len(o["plaintext"]) for o in mem_out).most_common(1)[0][0] if mem_out else None
    short = [o for o in mem_out if full is not None and len(o["plaintext"]) < full]
    if short:
        eng.find("short_frames", "MEASURED", "%d frames of the link identity shorter than the link payload (%d bytes): lengths %s "
                 "on channels %s; kept as observations (origin not established: the aircraft's replies are one possibility)"
                 % (len(short), full, dict(Counter(len(o["plaintext"]) for o in short)), dict(Counter(o.get("ch") for o in short))),
                 {"frames": [{"ch": o.get("ch"), "t": o.get("t"), "payload": o["plaintext"].hex()} for o in short[:200]],
                  "link_payload_bytes": full}, [])
    # guided steps and timing run on the channel that carried the MOST link frames in the membership captures, not on
    # the first channel that showed any (first hardware session: ch 73 had 1 frame, ch 12 had 111, ch 27 had 76)
    mem = next((f for f in reversed(eng.findings) if f["id"] == "membership_link_rest"), None)
    per = {int(k): v for k, v in ((mem or {}).get("value") or {}).get("per_channel", {}).items()}
    if per:
        eng.k["link_rank"] = sorted(per, key=lambda c: -per[c])
        best = max(per, key=per.get)
        if per[best] > per.get(link_ch, 0):
            eng.decide("X2 link channel", "guided steps on ch %d" % best, "ch %d carried %d link frames in the membership "
                       "captures, ch %d only %d" % (best, per[best], link_ch, per.get(link_ch, 0)))
            link_ch = best
            got = [o["plaintext"] for o in eng.k.get("decoded", {}).get("membership", []) if o.get("ch") == best]
            pts_l = got or pts_l
            eng.families["link"] = {"ch": link_ch, "plaintexts": Counter(pts_l), "aid": eng.families["link"]["aid"]}
            eng.find("link_channel", "MEASURED", "bound link frames decode best on ch %d (%d frames in a 2 s membership "
                     "capture, address %s)" % (best, per[best], cell["address"]), {"ch": best}, (mem or {}).get("evidence", []))
    eng.q_fields(link_ch, pts_l)
    eng.set_phase("link_rest", "All controls back to rest: sticks centred, throttle at minimum. Transmitter and aircraft stay ON.")
    eng.q_timing(link_ch)


def a7105_check(eng):
    k = eng.k
    cell, sync, rate = k.get("cell"), k.get("sync"), k.get("rate")
    F = {f["id"]: f for f in eng.findings}
    link = ((F.get("link_channel") or {}).get("value") or {}).get("ch")
    if link is None:
        return
    if not (eng.phase or "").startswith("link"):
        if not eng.set_phase("link_rest", "Switch the TRANSMITTER and the aircraft (its RECEIVER) ON again and let them bind: sticks centred, throttle at minimum."):
            return
    if not cell or not sync or len(sync) != 8 or rate not in A7105_RATES or link is None:
        return
    n = min(61, max(16, eng.block_capture_bytes(cell) + 1))
    base = {"kind": "rxraw", "rate": rate, "ch": link, "sync": sync, "len": n, "min_dbm": -85, "seconds": eng.secs}
    # control on the CC2500 (which correlates the last 16 bits), then the A7105 (all 32 bits as its ID code), same state
    c_aid, c_lines, c_res = _acq(eng, "X2 second receiver chip", dict(base), "control capture for the A7105 comparison")
    aid, lines, res = _acq(eng, "X2 second receiver chip", dict(base, chip="a7105"), "the same sync as the A7105's 32-bit ID code: "
                           "exact 32-bit correlation on an independent chip")
    if "budget" in (c_res.get("outcome"), res.get("outcome")):
        return
    ev = [x for x in (c_aid, aid) if x]
    if res.get("outcome") != "completed" or c_res.get("outcome") != "completed":
        eng.find("a7105_check", "UNRESOLVED", "A7105 comparison not made: %s" % (res.get("note") or c_res.get("note")),
                 {"outcome": res.get("outcome"), "control_outcome": c_res.get("outcome")}, ev)
        return

    def heads(ls):
        d = [c["data"][:4].hex() for c in an.parse_raw(ls) if "data" in c and len(c["data"]) >= 4]
        top = max(set(d), key=d.count) if d else None
        return len(d), top, d.count(top) if top else 0

    cn, ctop, cc = heads(c_lines)
    an_, atop, ac = heads(lines)
    val = {"channel": link, "control": {"captures": cn, "common_header": ctop, "with_it": cc},
           "a7105": {"captures": an_, "common_header": atop, "with_it": ac}}
    if cn >= 6 and 2 * cc >= cn and an_ >= 6 and atop == ctop and 2 * ac >= an_:
        eng.find("a7105_check", "MEASURED", "second chip: the A7105 with the sync %s as its 32-bit ID code received %d captures on channel "
                 "%d and %d begin with the same four bytes (%s) as the CC2500 control (%d of %d): the sync matches over all 32 bits on a second chip"
                 % (sync, an_, link, ac, atop, cc, cn), val, ev)
    else:
        eng.find("a7105_check", "UNRESOLVED", "second chip: A7105 %d captures (%d with header %s), CC2500 control %d (%d with header %s): not "
                 "established. This is neutral: the A7105 modem settings (FLYSKY set) may not suit this transmitter"
                 % (an_, ac, atop, cn, cc, ctop), val, ev)


def run(eng):
    """called by the session runner after Engine.run(); returns the updated result dict"""
    for stage in (fast_family, xn297_collection, a7105_check):
        try:
            stage(eng)
        except Exception as e:  # noqa: BLE001  a failing extra stage must not lose the blind result
            if type(e).__name__ == "BudgetExhausted":
                break
            eng.find("stage_error_%s" % stage.__name__, "UNRESOLVED", "extra stage %s failed: %r" % (stage.__name__, e), {}, [])
    return eng


def evidence_only(eng):
    """No link could be established (no protocol identified): every guided step is still recorded, with the capture
    armed before the action, using the XN297 chip preamble at 1 Mbit/s on the strongest channel of the transmitter's
    energy, so the recordings can be analysed offline. Nothing is concluded from them here."""
    import engine as E  # noqa: PLC0415
    chans = _energy_channels(eng, 2)
    if not chans or not eng.controls:
        return
    eng.set_phase("link_rest", "Switch the TRANSMITTER and the aircraft ON and bind them as you normally do (with its start-up "
                  "step, for example a short throttle blip), then all controls back to rest.")
    # the bound link's own energy (it may use other channels than the transmitter alone)
    cands = eng.q_energy("link_rest", "Both ON and bound, controls at rest.") or []
    ch = cands[0]["channel"] if cands else chans[0]
    eng.decide("X3 evidence only", "record the guided steps on ch %d without a decoded link" % ch,
               "no link was established; the steps are recorded for offline analysis (strongest energy of the bound link)")
    n = 0
    for cname, kind in eng.controls:
        steps = E.CONTROL_STEPS.get(kind, [])
        if steps and cname in eng.optional:
            nm = E.control_name(cname)
            if not eng.set_phase("offer_%s" % cname, "Optional: %s%s. Record it, or press Skip if your transmitter has no such "
                                 "control." % (nm[0].upper(), nm[1:])):
                continue
        for pos, txt in steps:
            instr = E.action_prompt(cname, kind, pos, txt)
            eng.set_phase("ready_%s_%s" % (cname, pos), "Next: %s Press Record: the recording starts first, then this page "
                          "says NOW." % instr, {cname: pos})
            aid, caps, res = eng.raw("X3 evidence", ch, XN297_PREAMBLE, 32, "evidence step %s=%s" % (cname, pos),
                                     rate=1_000_000, seconds=max(eng.secs, eng.step_seconds.get(kind, 6)),
                                     during=("link_%s_%s" % (cname, pos), "NOW: " + instr))
            rec = next((r for r in eng.acq if r["id"] == aid), None)
            if rec is not None:
                rec["link_quality"] = {"step": "%s=%s" % (cname, pos), "verdict": "recorded" if caps else "empty",
                                       "raw": len(caps), "identity_frames": None, "ch": ch}
            n += 1
    eng.find("evidence_only", "MEASURED", "no link decoded: %d guided steps recorded on ch %d with the XN297 chip preamble "
             "for offline analysis" % (n, ch), {"ch": ch, "steps": n}, [])


def final_baseline(eng):
    """the closing baseline: both devices off, the same energy survey as the first baseline"""
    ms, dbm, _ = eng.SURVEYS[0]
    eng.set_phase("final_off", "Final baseline: switch the aircraft OFF (unplug its battery), then the transmitter OFF.")
    eng.survey("Q1 energy", "final baseline: transmitter and aircraft off (%d ms, %d dBm)" % (ms, dbm), ms, dbm)
