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
sys.path[:0] = [os.path.join(HERE, "..", "xn297probe"), os.path.join(HERE, "..", "blindrf"), os.path.join(HERE, "..", "hypotheses")]
import analysis as an  # noqa: E402
import xn297_py  # noqa: E402

XN297_PREAMBLE = "710f55"
BIND_ATTEMPTS = 4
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


# XN297Dump AUTO (MULTI XN297Dump_nrf24l01.ino): the nRF24 address is the XN297 preamble (55 0F 71 on air), CRC off,
# 32-byte payload; channels 0..84 one after the other (5 s each: XN297DUMP_PERIOD_FAST_SCAN = 50000 x 100 us), bit rate
# 1M -> 250K -> 2M after each full pass; every reception is checked in software (address length, scrambling, enhanced,
# CRC); the first valid frame ends the search, then the found address is searched on every channel (10 s or 50 packets
# each) and channels with >= 2/3 of the best count are kept. The same method here, with the module's own capture per
# channel: energy-ranked channels FIRST (priority, never elimination), then every channel 0..84; a short first pass
# (a beacon or a hopping link repeats within tens of ms) and a bounded second pass with a longer dwell.
SWEEP_CHANNELS = list(range(0, 85))
SWEEP_PASSES = [(0.5, (1_000_000, 250_000, 2_000_000)), (2.0, (1_000_000, 250_000))]
SWEEP_RESERVE = 40          # acquisitions kept for the steps after the scan


def best_channel(counts):
    """the channel with the most frames of an identity; equal counts on adjacent channels (a strong transmitter heard
    1-2 MHz off its channel) are resolved to the middle of that run"""
    counts = {int(c): n for c, n in counts.items()}
    top = max(counts.values())
    lo = hi = min(c for c, n in counts.items() if n == top)
    while counts.get(hi + 1) == top:
        hi += 1
    return (lo + hi) // 2 if hi > lo else lo


def _strong(o):
    """a frame received above the nRF24's level flag (rpd=1, about -64 dBm): a reception off the transmitter's channel
    is weaker, so it carries this flag less often"""
    return o.get("rpd") == 1


def channel_clusters(score):
    """channels that carry the identity, grouped into runs of adjacent channels (a strong transmitter is also received
    1-2 MHz off its channel); each run is represented by its best channel: highest score (strong frames, all frames),
    equal scores resolved to the middle of the run of equal scores. Returns the representatives, best first."""
    chans = sorted(c for c, v in score.items() if v[1])
    runs, cur = [], []
    for c in chans:
        if cur and c - cur[-1] > 1:
            runs.append(cur)
            cur = []
        cur.append(c)
    if cur:
        runs.append(cur)
    reps = [best_channel({c: score[c] for c in r}) for r in runs]
    return sorted(reps, key=lambda c: score[c], reverse=True)


def confirmed_channel_score(score, confirmed):
    """Keep receptions outside corroborated family channels as observations, never as hop candidates."""
    if not confirmed:
        return score, {}
    return ({ch: v for ch, v in score.items() if ch in confirmed},
            {ch: v for ch, v in score.items() if ch not in confirmed})


def sweep_order(priority):
    out = []
    for c in list(priority) + SWEEP_CHANNELS:
        if c not in out:
            out.append(c)
    return out


def _probe_into(hits, caps, rate, ch, aid):
    distinct = {bytes(c["data"]) for c in caps}
    for d in distinct:
        for r in xn297_py.probe(d, max_out=4):
            key = (rate, r["addr"], r["addr_len"], r["scramble"], r["enhanced"], len(r["payload"]) // 2)
            h = hits.setdefault(key, {"payloads": set(), "channels": {}, "captures": set(), "distinct": {}, "frames": 0})
            h["payloads"].add(r["payload"])
            h["frames"] += 1
            h["channels"][ch] = h["channels"].get(ch, 0) + 1
            h["captures"].add(aid)
    for h in hits.values():
        h["distinct"][aid] = len(distinct)


def _accepted(hits, exclude_addr=None):
    """the acceptance rule of the chip-family stage (see fast_family); returns (key, hit) or None"""
    cand = {k: h for k, h in hits.items() if k[1] != exclude_addr}
    best = max(cand.items(), key=lambda kv: (kv[1]["frames"], len(kv[1]["payloads"])), default=None)
    if not best:
        return None
    total = sum(best[1]["distinct"].get(a, 0) for a in best[1]["captures"])
    enough = best[1]["frames"] >= 5 or (best[1]["frames"] >= 3 and len(best[1]["payloads"]) >= 3)
    return best if enough and 2 * best[1]["frames"] >= total else None


def xn297_sweep(eng, q, rates, priority, why, stop=None, passes=None):
    """XN297Dump-AUTO style preamble scan (see SWEEP_PASSES). Returns hits, tried, raw receptions per (rate, channel),
    and how it ended (accepted / exhausted / budget)."""
    passes = passes or eng.k.get("sweep_passes") or SWEEP_PASSES
    hits, tried, raw = {}, [], {}
    for pi, (dwell, prates) in enumerate(passes):
        for rate in [r for r in rates if r in prates]:
            for ch in sweep_order(priority):
                if len(eng.acq) >= eng.budget_acq - SWEEP_RESERVE:
                    return hits, tried, raw, "budget"
                req = {"kind": "rxraw", "rate": rate, "ch": ch, "sync": XN297_PREAMBLE, "len": 32, "min_dbm": -85,
                       "seconds": dwell}
                aid, lines, res = _acq(eng, q, req, "%s: XN297 preamble scan pass %d (%.1f s per channel) at %d bit/s, ch %d"
                                       % (why, pi + 1, dwell, rate, ch))
                if res.get("outcome") == "budget":
                    return hits, tried, raw, "budget"
                if res.get("outcome") != "completed":
                    continue
                caps = [c for c in an.parse_raw(lines) if "data" in c]
                raw[(rate, ch)] = raw.get((rate, ch), 0) + len(caps)
                tried.append({"capture": aid, "rate": rate, "channel": ch, "captures": len(caps), "pass": pi + 1})
                _probe_into(hits, caps, rate, ch, aid)
                if stop and stop(hits):
                    # as XN297Dump AUTO's second phase, but local: the identity is also received off its channel (a
                    # neighbour within 2 MHz hears a strong transmitter); the neighbours are captured with the same
                    # dwell and the channel with the most frames is the one used afterwards
                    key = max(hits, key=lambda k: hits[k]["frames"])
                    for step in (-1, 1):            # walk outwards while the identity is still received (at most 4 MHz)
                        for d in range(1, 5):
                            nch = ch + step * d
                            if not 0 <= nch <= 84 or len(eng.acq) >= eng.budget_acq - SWEEP_RESERVE:
                                break
                            before = hits[key]["channels"].get(nch, 0)
                            req = dict(req, ch=nch)
                            aid, lines, res = _acq(eng, q, req, "%s: neighbour of ch %d where the identity was accepted" % (why, ch))
                            if res.get("outcome") != "completed":
                                break
                            caps = [c for c in an.parse_raw(lines) if "data" in c]
                            raw[(rate, nch)] = raw.get((rate, nch), 0) + len(caps)
                            tried.append({"capture": aid, "rate": rate, "channel": nch, "captures": len(caps), "pass": pi + 1})
                            _probe_into(hits, caps, rate, nch, aid)
                            if hits[key]["channels"].get(nch, 0) <= before:
                                break
                    eng.decide(q, "scan stopped at ch %d (pass %d, %d bit/s), neighbours checked" % (ch, pi + 1, rate),
                               "frames of one XN297 identity accepted (%d scan captures)" % len(tried))
                    return hits, tried, raw, "accepted"
    return hits, tried, raw, "exhausted"


def fast_family(eng):
    F = {f["id"]: f for f in eng.findings}
    if eng.k.get("xn297_sweep") and "fast_family" in F:
        return                               # already run (contributor workflow: no second identical search)
    known = F["rate"]["value"].get("rate") if "rate" in F and F["rate"]["label"] != "UNRESOLVED" else None
    if known and (eng.k.get("cell") or known not in (1_000_000, 250_000)):
        return                               # the blind engine validated a framing, or the rate is not an XN297 rate
    chans = _energy_channels(eng)
    if not chans and not eng.k.get("xn297_sweep"):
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
            _probe_into(hits, caps, rate, ch, aid)       # one independent reception (distinct raw capture) = one frame
    if eng.k.get("xn297_sweep") and not _accepted(hits):
        # the energy ranking prioritises, it does not eliminate: ambient traffic on the transmitter's own channel (busy
        # in the baseline too) can hide it from the on-minus-off ranking (physical session P050)
        eng.decide("X1 XN297 scan", "scan every channel 0..84 (energy-ranked first)",
                   "no XN297 frame on the energy-ranked channels %s" % chans)
        h2, t2, _raw, how = xn297_sweep(eng, "X1 chip-family scan", (known,) if known else (1_000_000, 250_000, 2_000_000),
                                        chans, "transmitter alone", stop=_accepted)
        for k, h in h2.items():
            if k in hits:
                x = hits[k]
                x["payloads"] |= h["payloads"]
                x["frames"] += h["frames"]
                x["captures"] |= h["captures"]
                x["distinct"].update(h["distinct"])
                for c, n in h["channels"].items():
                    x["channels"][c] = x["channels"].get(c, 0) + n
            else:
                hits[k] = h
        tried += t2
    ev = [t["capture"] for t in tried]
    # Acceptance (corrected after the first hardware session, 19 Dec: a transmitter alone repeats ONE bind payload, so
    # 42 receptions that all closed the XN297 check were rejected for having < 3 distinct payloads). Evidence is the
    # number of independent receptions (distinct raw captures) that close the 16-bit check with the same address and
    # settings: each one has chance <= 198 * 2^-16 under the probe's hypotheses, and sharing the address is a further
    # 2^-24..2^-40. Accepted: >= 5 such receptions (or >= 3 with >= 3 distinct payloads), making up at least half of the
    # distinct captures of the acquisitions they came from.
    best = max(hits.items(), key=lambda kv: (kv[1]["frames"], len(kv[1]["payloads"])), default=None)
    total = sum(best[1]["distinct"].get(a, 0) for a in best[1]["captures"]) if best else 0
    if _accepted(hits):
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
RXFIRST_PROMPT = ("Bind attempt with the AIRCRAFT FIRST: switch the TRANSMITTER OFF and the aircraft OFF. Then switch the "
                  "aircraft ON (plug in its battery) and leave the transmitter OFF for now.")
RXFIRST_BIND_PROMPT = ("BIND NOW: the aircraft stays ON. Switch the TRANSMITTER ON and bind the way the manual says (bind "
                       "button if it has one), then the aircraft's start-up step (for example one short throttle blip), "
                       "throttle back to minimum, and leave both ON.")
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
    ch0 = best_channel(chans)
    eng.decide("X2 XN297 collection", "continue the guided collection on ch %d with the XN297 frame check" % ch0,
               "the chip-family stage validated the framing (%s); the link stages decode with it" % fr["statement"][:80]
               if "statement" in fr else "the chip-family stage validated the framing")

    # ---- transmitter alone and start-up (bind), decoded with the transmitter-alone address
    eng.set_phase("tx_on", "Switch the TRANSMITTER ON (throttle at minimum). Leave the aircraft OFF.")
    live = eng._continuous() is not None
    # on a live module the transmitter-alone capture is left running and the first bind capture continues it: reception
    # is armed before the aircraft is switched on and runs through the bind without a gap
    aid_t, caps_t, _ = eng.raw("X2 transmitter alone", ch0, XN297_PREAMBLE, nb, "transmitter alone, XN297 frames",
                               extra={"keep_running": True, "segment": "transmitter alone"} if live else None)
    tx_pl = {o["plaintext"] for o in eng.transfer(caps_t, bind_cell)[0]}
    aid_s = caps_s = None
    # several bind attempts, alternating the order (transmitter first / aircraft first), each armed before the action;
    # the aircraft-first attempt also records the receiver alone (transmitter off)
    for attempt in range(BIND_ATTEMPTS):
        rx_first = attempt % 2 == 1
        if rx_first:
            eng.set_phase("rx_only", RXFIRST_PROMPT)
            ar, cr, _ = eng.raw("X2 receiver alone", ch0, XN297_PREAMBLE, nb, "receiver alone (aircraft on, transmitter off)")
            rec = next((r for r in eng.acq if r["id"] == ar), None)
            if rec is not None:
                rec["link_quality"] = {"step": "receiver alone", "verdict": "recorded" if cr else "empty", "raw": len(cr),
                                       "identity_frames": None}
            prompt = RXFIRST_BIND_PROMPT
        else:
            prompt = BIND_PROMPT if attempt == 0 else REBIND_PROMPT
        a, c, rs = eng.raw("X2 start-up", ch0, XN297_PREAMBLE, nb, "bind / start-up capture (attempt %d, %s first)" % (
            attempt + 1, "aircraft" if rx_first else "transmitter"), seconds=max(eng.secs, 30), during=("startup", prompt),
            extra={"continue_previous": True, "segment": "bind"} if live and attempt == 0 else None)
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
        if attempt + 1 < BIND_ATTEMPTS and attempt % 2 == 1:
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

    # ---- protocol-family models: predictions from the measured bind payloads (tested below, never taken as facts)
    bind_pts = sorted(set(eng.families.get("tx_on", {}).get("plaintexts", {})) | set(eng.families.get("startup", {}).get("plaintexts", {})))
    preds = family_predictions(eng, bind_pts, None)
    pred_chs = [c for p in preds for c in p["channels"]]

    # ---- the bound link: energy, then frames on the strongest candidates (a family model's channels first)
    cands_l = eng.q_energy("link_rest", "Both ON and bound, controls at rest.")
    order = [c["channel"] for c in cands_l[:4]] + ([ch0] if ch0 not in [c["channel"] for c in cands_l[:4]] else [])
    order = [c for c in dict.fromkeys(pred_chs) if c not in order][:4] + order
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
    if link_ch is None and eng.k.get("xn297_sweep"):
        # the bound link's channels may hide behind ambient traffic too: scan every channel, energy-ranked first
        eng.decide("X2 link scan", "scan every channel for the bound link", "no XN297 frame on the energy candidates %s" % order)
        hits, tried, _raw, how = xn297_sweep(eng, "X2 link scan", (rate,), order, "bound link",
                                             stop=lambda h: _accepted(h, exclude_addr=None) is not None)
        acc = _accepted(hits)
        if acc:
            (_r, addr, alen, scr, enh, plen), h = acc
            best_ch = best_channel(h["channels"])
            cell2 = dict(bind_cell, address=addr, address_bytes=alen, scrambled=scr, enhanced=enh, payload_bytes=plen)
            aid, caps, res = eng.raw("X2 link", best_ch, XN297_PREAMBLE, nb, "bound link, XN297 frames (channel from the scan)")
            out2, st2 = eng.transfer(caps, cell2)
            if out2:
                link_ch, out_l, aid_l, caps_l = best_ch, out2, aid, caps
                eng.k["cell"] = cell2
                if addr != bind_cell["address"]:
                    moved = (addr, st2)
                    eng.k["bind_stage"] = {"cell": bind_cell, "sync": XN297_PREAMBLE}
                order = order + [c for c in sorted(h["channels"], key=lambda c: -h["channels"][c]) if c not in order]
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
    _link_tail(eng, cell, link_ch, out_l, aid_l, cands_l, extra=[c for c in order if c not in [x["channel"] for x in cands_l]])


def family_predictions(eng, bind_payloads, address):
    """predictions of the protocol-family models (host/hypotheses/family_models.py) from measured bind payloads and /
    or a validated operational address; kept in eng.k for the verification on the bound link"""
    try:
        import family_models as FM  # noqa: PLC0415
    except ImportError:
        return []
    preds = FM.predict([bytes(p) for p in bind_payloads], address)
    known = eng.k.setdefault("family_preds", [])
    for p in preds:
        if p not in known:
            known.append(p)
    if preds:
        eng.find("family_prediction", "INFERRED", "family model(s) fit the measured %s: %s" % (
            "bind payloads" if bind_payloads else "address", "; ".join("%s -> address %s, channels %s" % (
                p["model"], p["operational_address"], p["channels"]) for p in preds)),
            {"predictions": preds, "rule": "a prediction is a hypothesis: its channels are captured first and it is accepted "
                                           "only when the measurements confirm it"}, [])
    return preds


def verify_family(eng, cell, nb):
    """test the family predictions against the bound link: a prediction whose address differs from the measured one is
    refuted; otherwise each predicted channel is captured (one dwell) and the operational-class frames of the link
    identity counted. Confirmed: at least half of the predicted channels carry >= 3 such frames. Returns the confirmed
    channels (best first) or [] (the general discovery continues)."""
    # the measured address, and every address / payload split the framing could not tell apart (a plain XN297 frame's
    # address length is not decidable while the first payload bytes are constant)
    F = {f["id"]: f for f in eng.findings}
    addrs = [cell["address"]] + [a["address"] for a in ((F.get("fast_framing") or {}).get("value") or {}).get("address_candidates", [])]
    for ad in dict.fromkeys(addrs):
        family_predictions(eng, [], ad)
    preds = list(eng.k.get("family_preds") or [])
    if not preds:
        return []
    measured = set(addrs)
    dwell = 2 * ((eng.k.get("sweep_passes") or SWEEP_PASSES)[0][0])
    results = []
    for p in preds:
        if p["operational_address"] and p["operational_address"] not in measured:
            results.append(dict(p, verdict="refuted", why="predicted address %s, measured %s" % (p["operational_address"], cell["address"])))
            continue
        per, ev = {}, []
        for ch in p["channels"]:
            aid, caps, res = eng.raw("X2 family check", ch, XN297_PREAMBLE, nb, "%s predicts this channel" % p["model"],
                                     seconds=dwell)
            out, st = eng.transfer(caps, cell)
            per[ch] = st.get("op_frames", st.get("valid", 0))
            ev.append(aid)
        ok = sum(1 for n in per.values() if n >= 3) * 2 >= len(per)
        results.append(dict(p, verdict="confirmed" if ok else "not confirmed", measured=per, evidence=ev))
        if ok:
            chans = sorted(per, key=lambda c: -per[c])
            eng.find("family_model", "MEASURED", "%s prediction CONFIRMED on the air: channels %s carry %s operational frames "
                     "(%.1f s each); predicted address %s %s" % (p["model"], p["channels"], per, dwell, p["operational_address"],
                                                                 "= measured" if p["operational_address"] else "(none)"),
                     {"results": results, "confirmed": p}, ev)
            return chans
    eng.find("family_model", "UNRESOLVED", "no family prediction confirmed: %s" % "; ".join(
        "%s %s (%s)" % (r["model"], r["verdict"], r.get("measured") or r.get("why")) for r in results),
        {"results": results}, [e for r in results for e in r.get("evidence", [])])
    return []


def hop_inventory(eng, cell, nb):
    """every channel 0..84 captured at the link rate (one dwell each), the link identity's frames counted by class;
    returns the channels whose operational-class frames reach 2/3 of the best channel (XN297Dump AUTO's rule), plus
    any with >= 3 such frames, best first (at most 10)"""
    dwell = 2 * ((eng.k.get("sweep_passes") or SWEEP_PASSES)[0][0])
    per, strong, classes, ev = Counter(), Counter(), {}, []
    for ch in SWEEP_CHANNELS:
        if len(eng.acq) >= eng.budget_acq - SWEEP_RESERVE:
            break
        aid, caps, res = eng.raw("X2 hop inventory", ch, XN297_PREAMBLE, nb, "hop inventory: the link identity on every "
                                 "channel (%.1f s each)" % dwell, seconds=dwell)
        if res.get("outcome") != "completed":
            continue
        out, st = eng.transfer(caps, cell)
        cl = Counter(len(o["plaintext"]) for o in out)
        if cl:
            classes[ch] = dict(cl)
            ev.append(aid)
        op = cell.get("op_len")
        per[ch] = sum(n for L, n in cl.items() if op is None or L == op)
        strong[ch] = sum(1 for o in out if (op is None or len(o["plaintext"]) == op) and _strong(o))
    if not per or not max(per.values()):
        eng.find("hop_inventory", "UNRESOLVED", "no operational-class frame of %s on any channel" % cell["address"],
                 {"classes": {str(c): v for c, v in classes.items()}}, ev)
        return []
    top = max(per.values())
    score = {c: (strong[c], per[c]) for c in per if per[c] >= min(3, top) or 3 * per[c] >= 2 * top}
    keep = channel_clusters(score)[:10]
    eng.find("hop_inventory", "MEASURED", "operational-class frames of %s per channel (%.1f s each): %s; kept (>= 2/3 of the "
             "best or >= 3 frames): %s; all classes seen: %s" % (cell["address"], dwell, {c: n for c, n in per.items() if n},
                                                                 keep, classes),
             {"per_channel_op": {str(c): n for c, n in per.items() if n}, "per_channel_op_strong": {str(c): n for c, n in strong.items() if n},
              "classes": {str(c): v for c, v in classes.items()}, "kept": keep, "dwell_s": dwell, "op_len": cell.get("op_len"),
              "rule": "adjacent channels grouped; each group represented by the channel with the most strong (rpd=1) "
                      "operational frames, then the most operational frames, ties to the middle"}, ev)
    return keep


def _link_tail(eng, cell, link_ch, out_l, aid_l, cands_l, extra=()):
    """the link stages once the operational identity and a channel carrying it are known: link channel, check coverage,
    inner check, rare start-up frames, membership (energy candidates plus channels the scan found), identity
    corroboration, short frames, the busiest channel for the guided steps, the guided steps, timing"""
    import engine as E  # noqa: PLC0415
    nb = eng.k["len_link"]
    for o in out_l:
        o["ch"] = link_ch
    # the operational frame class of the link identity (inferred, refined after membership); every count below that
    # ranks channels or judges captures uses that class only (physical session P051: on one channel 56 short frames of
    # the identity against 1 control frame, while another carried 12 control frames)
    cell["op_len"] = E.operational_class([o["plaintext"] for o in out_l])
    pts_l = [o["plaintext"] for o in out_l if cell["op_len"] is None or len(o["plaintext"]) == cell["op_len"]] or \
        [o["plaintext"] for o in out_l]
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
            and p not in eng.families["link"]["plaintexts"]} if "startup" in eng.families and "tx_on" in eng.families else {}
    if rare:
        eng.find("startup_rare_frames", "MEASURED", "start-up/bind frames not seen with the transmitter alone nor on the "
                 "link: %s" % {p.hex(): n for p, n in list(rare.items())[:6]}, {"frames": {p.hex(): n for p, n in rare.items()}},
                 [eng.families["startup"]["aid"]])
    confirmed = verify_family(eng, cell, nb)
    if confirmed:
        cands_l = [{"channel": c} for c in confirmed] + [c for c in cands_l if c["channel"] not in confirmed]
    elif eng.k.get("xn297_sweep"):
        # hop inventory over EVERY channel (XN297Dump AUTO's second phase): the energy candidates of a link hidden by
        # ambient traffic can miss its channels altogether (physical session P051: 12, 27 and 42 never captured)
        inv = hop_inventory(eng, cell, nb)
        if inv:
            cands_l = [{"channel": c} for c in inv] + [c for c in cands_l if c["channel"] not in inv]
    eng.q_membership(cands_l, nb, extra=list(extra)[:10])
    mem_out = eng.k.get("decoded", {}).get("membership", [])
    op2 = E.operational_class([o["plaintext"] for o in mem_out + out_l])
    if op2 is not None and op2 != cell.get("op_len"):
        eng.decide("X2 frame class", "operational class: %d-byte payloads" % op2,
                   "most distinct payloads of the identity over the membership captures: %s" % E.frame_classes(
                       [o["plaintext"] for o in mem_out + out_l]))
        cell["op_len"] = op2
    op_len = cell.get("op_len")
    classes = {}
    for o in mem_out:
        classes.setdefault(o.get("ch"), Counter())[len(o["plaintext"])] += 1
    eng.find("frame_classes", "MEASURED", "frame classes of identity %s: %s; operational class %s-byte payloads (most "
             "distinct payloads); per channel: %s" % (cell["address"], E.frame_classes([o["plaintext"] for o in mem_out + out_l]),
                                                       op_len, {c: dict(v) for c, v in classes.items()}),
             {"classes": {str(k): v for k, v in E.frame_classes([o["plaintext"] for o in mem_out + out_l]).items()},
              "op_len": op_len, "per_channel": {str(c): {str(k): n for k, n in v.items()} for c, v in classes.items()},
              "rule": "operational class = payload length with the most distinct payloads (ties: more frames); other classes kept apart"},
             [])
    op_out = [o for o in mem_out if op_len is None or len(o["plaintext"]) == op_len]
    # corroboration of the operational identity: its frames across the membership captures (other channels, later time)
    chs = Counter(o.get("ch") for o in op_out)
    tot = sum(chs.values())
    eng.find("link_identity", "MEASURED" if tot >= 10 and len(chs) >= 2 else "INFERRED",
             "link identity %s %s: %d frames on %d channel(s) %s in the membership captures (taken after the link "
             "capture)" % (cell["address"], "corroborated" if tot >= 10 and len(chs) >= 2 else "NOT corroborated", tot,
                           len(chs), dict(chs)), {"address": cell["address"], "frames_per_channel": dict(chs),
                                                  "corroborated": tot >= 10 and len(chs) >= 2},
             [aid_l])
    # short frames of the link identity (shorter than the link payload): kept as observations, not discarded (in the
    # first hardware session 0 / 1-byte frames appeared on a link channel: possibly the aircraft's replies, unconfirmed)
    full = op_len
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
    per = {int(c): n for c, n in chs.items() if c is not None}     # operational-class frames per channel
    strong = Counter(o.get("ch") for o in op_out if _strong(o))
    score = {c: (strong.get(c, 0), n) for c, n in per.items()}
    if confirmed:
        # The family prediction has already been checked on the air. Keep CRC-valid receptions on other channels as
        # raw observations, but do not promote adjacent/image receptions into the hop candidates or guided-step channel.
        score, extras_score = confirmed_channel_score(score, confirmed)
        extras = {c: per[c] for c in extras_score}
        eng.find("validated_hop_channels", "MEASURED", "confirmed family channels with operational frames: %s; "
                 "other-channel receptions retained as unvalidated observations: %s" % (score, extras),
                 {"confirmed": list(confirmed), "scored": list(score), "other_receptions": extras}, [])
    if per and (score or not confirmed):
        eng.k["link_rank"] = channel_clusters(score) or sorted(score, key=lambda c: -score[c])
        best = eng.k["link_rank"][0]
        if best != link_ch and (score[best] > score.get(link_ch, (0, 0)) or link_ch not in eng.k["link_rank"]):
            eng.decide("X2 link channel", "guided steps on ch %d" % best, "ch %d: %d strong / %d operational frames in the "
                       "membership captures, ch %d: %d / %d (adjacent channels grouped, the group's best channel used)" % (
                           best, score[best][0], per[best], link_ch, *score.get(link_ch, (0, 0))))
            link_ch = best
            got = [o["plaintext"] for o in op_out if o.get("ch") == best]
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


LINK_BIND_PROMPTS = [
    ("startup", "Bind the aircraft: the TRANSMITTER ON first (throttle at minimum), then switch the aircraft ON and bind it "
                "the way its manual says, then its start-up step (for example one short throttle blip), throttle back to "
                "minimum, leave both ON. Press Done when it is bound."),
    ("rx_only", RXFIRST_PROMPT),
]


def _establish_link(eng, acc, hits, why):
    """an XN297 identity accepted on the bound link (scan): framing, cell, the channel with most of its frames, then the
    link stages (membership, guided steps, timing)"""
    (rate, addr, alen, scr, enh, plen), h = acc
    cell = {"kind": "xn297", "address": addr, "address_bytes": alen, "scrambled": scr, "enhanced": enh, "payload_bytes": plen,
            "crc_bits": 16, "crc": "XN297 CRC-16"}
    eng.k.update(rate=rate, sync=XN297_PREAMBLE, sync_alt=None, cell=cell)
    nb = eng.block_capture_bytes(cell)
    eng.k["len_tx"] = eng.k["len_link"] = nb
    pl = sorted(h["payloads"])
    eng.find("fast_family", "MEASURED", "frames that follow the XN297 preamble 71 0F 55 at %d bit/s pass the XN297 16-bit frame "
             "check on the BOUND link (%s): %d receptions, %d distinct payloads, channels %s" % (
                 rate, why, h["frames"], len(pl), dict(h["channels"])),
             {"rate": rate, "channels": h["channels"], "valid_receptions": h["frames"], "valid_distinct": len(pl),
              "phase": "link"}, sorted(h["captures"]))
    eng.find("fast_framing", "DERIVED", "XN297 framing (bound link): %s, %s, %d-byte address %s, %d payload bytes" % (
        "scrambled" if scr else "not scrambled", "enhanced (with packet control field)" if enh else "plain", alen, addr, plen),
        {"address": addr, "address_bytes": alen, "scrambled": scr, "enhanced": enh, "payload_bytes": plen,
         "block_bytes": alen + plen, "example_payloads": pl[:6], "found_on": "bound link"}, sorted(h["captures"]))
    eng.find("rate", "MEASURED", "bit rate %d bit/s (frames validated after the XN297 preamble on the bound link)" % rate,
             {"rate": rate, "method": "chip-family preamble scan"}, sorted(h["captures"]))
    eng.find("bind_transition", "UNRESOLVED", "the bind itself was not observed (the transmitter alone was not decoded); the "
             "bound link uses XN297 address %s" % addr, {"link_address": addr}, sorted(h["captures"]))
    first = best_channel(h["channels"])
    ranked = [first] + [c for c in sorted(h["channels"], key=lambda c: -h["channels"][c]) if c != first]
    for ch in ranked[:3]:
        aid, caps, res = eng.raw("X4 link", ch, XN297_PREAMBLE, nb, "bound link, XN297 frames (channel from the scan)")
        out, st = eng.transfer(caps, cell)
        if out:
            cands = [{"channel": c} for c in ranked]
            _link_tail(eng, cell, ch, out, aid, cands)
            return True
    return False


def xn297_link_discovery(eng):
    """The transmitter alone was not decoded: bind (several attempts, transmitter first / aircraft first), then find the
    bound link with the XN297Dump-AUTO style scan (energy-ranked channels first, every channel 0..84, bounded longer
    second pass). A validated identity continues into the normal link stages."""
    F = {f["id"]: f for f in eng.findings}
    if F.get("fast_framing") and F["fast_framing"]["label"] != "UNRESOLVED":
        return True
    for attempt in range(len(LINK_BIND_PROMPTS)):
        phase, prompt = LINK_BIND_PROMPTS[attempt]
        eng.set_phase(phase, prompt)
        if phase == "rx_only":
            eng.set_phase("startup", RXFIRST_BIND_PROMPT.replace("BIND NOW: ", "") + " Press Done when it is bound.")
        eng.set_phase("link_rest", "Both ON and bound: sticks centred, throttle at minimum. Don't touch anything while the "
                      "module looks for the link.")
        cands = eng.q_energy("link_rest", "Both ON and bound, controls at rest.") or []
        passes = (eng.k.get("sweep_passes") or SWEEP_PASSES)[: (None if attempt == 0 else 1)]
        hits, tried, raw, how = xn297_sweep(eng, "X4 link discovery", (1_000_000, 250_000, 2_000_000),
                                            [c["channel"] for c in cands], "bound link (bind attempt %d)" % (attempt + 1),
                                            stop=_accepted, passes=passes)
        eng.k["sweep_raw"] = raw
        acc = _accepted(hits)
        eng.decide("X4 link discovery", "bind attempt %d: %s" % (attempt + 1, "identity %s accepted" % acc[0][1] if acc else how),
                   "%d scan captures" % len(tried))
        if acc and _establish_link(eng, acc, hits, "after bind attempt %d" % (attempt + 1)):
            return True
        if how == "budget":
            break
    return False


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
    raw = {c: n for (r, c), n in (eng.k.get("sweep_raw") or {}).items() if r == 1_000_000}
    # the channel with the most preamble receptions in the link scan (if one ran), else the strongest energy
    ch = max(raw, key=raw.get) if raw and max(raw.values()) else cands[0]["channel"] if cands else chans[0]
    seen = {}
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
            # re-analysed as it arrives: frames of one identity closing the XN297 check promote the session back into
            # the decoded workflow (physical session P050: 9 such frames were in the evidence recordings)
            _probe_into(seen, [c for c in caps if "data" in c], 1_000_000, ch, aid)
            sig = max(seen.items(), key=lambda kv: kv[1]["frames"], default=None)
            if sig and sig[1]["frames"] >= 3:
                eng.decide("X3 promotion", "identity %s seen in the evidence recordings (%d frames)" % (sig[0][1], sig[1]["frames"]),
                           "a validated identity: look for the link again and return to the decoded steps")
                hits, tried, raw2, how = xn297_sweep(eng, "X3 promotion scan", (sig[0][0],), [ch] + list(raw), "promotion",
                                                     stop=_accepted)
                acc = _accepted(hits)
                if acc and _establish_link(eng, acc, hits, "identity first seen in the evidence recordings"):
                    eng.find("evidence_promoted", "MEASURED", "evidence-only recording promoted to the decoded workflow after "
                             "%d steps: identity %s" % (n, acc[0][1]), {"after_steps": n, "address": acc[0][1]}, [aid])
                    return
                seen = {}
    eng.find("evidence_only", "MEASURED", "no link decoded: %d guided steps recorded on ch %d with the XN297 chip preamble "
             "for offline analysis" % (n, ch), {"ch": ch, "steps": n}, [])


def final_baseline(eng):
    """the closing baseline: both devices off, the same energy survey as the first baseline"""
    ms, dbm, _ = eng.SURVEYS[0]
    eng.set_phase("final_off", "Final baseline: switch the aircraft OFF (unplug its battery), then the transmitter OFF.")
    eng.survey("Q1 energy", "final baseline: transmitter and aircraft off (%d ms, %d dBm)" % (ms, dbm), ms, dbm)
