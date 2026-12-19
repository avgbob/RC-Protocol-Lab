/* HOPDIAG-NG capture check: JavaScript implementation of the behavioural specification hdng-capture-check/2
 * (host/hdcoll/capture_check_spec.json, docs/contributors/CAPTURE_CHECK_SPEC.md). The Python reference implementation is
 * host/hdcoll/capture_check.py; both must reproduce host/tests/vectors/capture_check_golden.json.gz exactly.
 * Scope: XN297Dump output (AUTO "RX on channel" lines and the fixed-channel "Enhanced" lines). GPL-3.0-or-later.
 *
 * Usage: const cc = CaptureCheck.create(spec); const r = cc.check(text, step, control, context);
 * context: earlier results of the same session (only valid and instrument-limited ones are used). */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.CaptureCheck = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  // ------------------------------------------------------------ Python semantics the specification relies on
  const LINE_BREAK = /\r\n|[\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029]/;
  function splitlines(t) {                       // str.splitlines()
    if (t === "") return [];
    const p = t.split(LINE_BREAK);
    if (p.length && p[p.length - 1] === "" && /(?:\r\n|[\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029])$/.test(t)) p.pop();
    return p;
  }
  function words(s) { const t = s.trim(); return t ? t.split(/\s+/) : []; }   // str.split()
  function median(a) {                            // statistics.median
    const s = a.slice().sort((x, y) => x - y), n = s.length, m = n >> 1;
    return n % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
  }
  function counts(items) { const m = new Map(); for (const x of items) m.set(x, (m.get(x) || 0) + 1); return m; }
  function top(m) {                               // largest count, first seen on a tie
    let best, bv = -1;
    for (const [k, v] of m) if (v > bv) { best = k; bv = v; }
    return best;
  }
  function sum(it) { let s = 0; for (const v of it) s += v; return s; }

  // ------------------------------------------------------------ stage 1: parse (host/imports/formats.py)
  const HEXB = "(?:[0-9A-Fa-f]{2})";
  const X_RX = new RegExp("RX on channel:\\s*(\\d+),\\s*Time:\\s*(\\d+)us\\s*P:((?:\\s+" + HEXB + ")+)\\s*$");
  const X_SEG = /XN297 dump, address length=(\d+), bitrate=(\S+)/;
  const X_DET = new RegExp("(?:(250K|1M|2M)\\s+)?C=(\\d+)\\s+S=([YN])\\s+A=((?:\\s*" + HEXB + ")+)\\s+P\\((\\d+)\\)=((?:\\s*" + HEXB + ")+)");
  const X_ORD = /^\s*(\d+):\s+(\d+)us\s*$/;
  const E_RX = /^RX:\s*(\d+)us\s+C=(\d+)\s+(.*)$/;
  const E_PKT = new RegExp("^(?:Enhanced pid=(\\d+)\\s+)?S=([YN])\\s+A=\\s*((?:" + HEXB + "\\s*)+)P\\((\\d+)\\)=\\s*((?:" + HEXB + "\\s*)*)$");
  const E_SNIFF = /^RX:\s*\d+us C=\d+ Enhanced pid=/m;

  function hexjoin(s) { return words(s).join("").toLowerCase(); }

  function parseText(text) {                      // XN297DumpText.parse: records, segments, malformed
    const recs = [], segs = [];
    let mal = 0, seg = -1;
    splitlines(text).forEach((l, i) => {
      const ln = i + 1, s = l.trim();
      if (!s) return;
      let m = X_RX.exec(s);
      if (m) {
        if (seg < 0) { seg = 0; segs.push({ seg: 0, line: ln, reported: {} }); }
        recs.push({ line: ln, seg, ch: parseInt(m[1], 10), dt_us: parseInt(m[2], 10), printed_us: null, data: hexjoin(m[3]) });
        return;
      }
      if (s.includes("RX on channel")) { mal++; return; }
      m = X_SEG.exec(s);
      if (m) { seg = segs.length; segs.push({ seg, line: ln, reported: {} }); return; }
      m = X_DET.exec(s);
      if (m) {
        seg = segs.length;
        segs.push({ seg, line: ln, reported: { address: hexjoin(m[4]) } });
        recs.push({ line: ln, seg, ch: parseInt(m[2], 10), dt_us: null, printed_us: null, data: hexjoin(m[6]) });
        return;
      }
    });
    return { format: "xn297dump-text", records: recs, segments: segs, malformed: mal };
  }

  function parseEnhanced(text) {                  // XN297EnhancedText.parse
    const records = [], segments = [];
    let malformed = 0, prev = null;
    const lines = splitlines(text);
    lines.forEach((raw, i) => {
      const line = i + 1, m = E_RX.exec(raw.trim());
      if (!m) { prev = null; return; }
      const printed = parseInt(m[1], 10), ch = parseInt(m[2], 10), body = m[3];
      if (body === "Bad CRC") { prev = null; return; }
      const p = E_PKT.exec(body);
      if (!p || words(p[5]).length !== parseInt(p[4], 10)) { malformed++; prev = null; return; }
      const rep = { address: hexjoin(p[3]), scrambled: p[2] === "Y" };
      const last = segments.length ? segments[segments.length - 1].reported : null;
      const continuous = prev === ch && last && last.address === rep.address && last.scrambled === rep.scrambled;
      if (!continuous) segments.push({ seg: segments.length, line, reported: rep });
      records.push({ line, seg: segments.length - 1, ch, dt_us: continuous ? printed : null, printed_us: printed, data: hexjoin(p[5]) });
      prev = ch;
    });
    const legacy = parseText(lines.map((l) => (E_RX.test(l.trim()) ? "" : l)).join("\n"));
    const off = segments.length;
    for (const s of legacy.segments) { s.seg += off; segments.push(s); }
    for (const r of legacy.records) { r.seg += off; records.push(r); }
    records.sort((a, b) => a.line - b.line);
    return { format: "xn297dump-enhanced-text", records, segments, malformed: malformed + legacy.malformed };
  }

  function detect(text) {
    const head = text.slice(0, 400000);
    if (E_SNIFF.test(head)) return parseEnhanced;
    const n = (head.match(/RX on channel:/g) || []).length;
    const k = (head.match(/XN297 dump, address length=|Packet detected|C=\d+ S=[YN] A=/g) || []).length;
    return n >= 3 || n || k ? parseText : null;
  }

  function summarise(text) {
    const parse = detect(text);
    if (!parse) return { format: null, text, frames: [], packets: 0, malformed: 0, record_lines: 0 };
    const d = parse(text);
    const addr = new Map(d.segments.map((s) => [s.seg, s.reported.address || null]));
    const frames = d.records.map((r) => ({ ch: r.ch, data: r.data, addr: addr.get(r.seg) || null,
                                           dt: r.dt_us !== null ? r.dt_us : r.printed_us }));
    return { format: d.format, text, frames, packets: frames.length, malformed: d.malformed,
             record_lines: d.records.length + d.malformed };
  }

  // ------------------------------------------------------------ factory
  function create(SPEC) {
    const T = SPEC.thresholds;

    // stage 2: identities
    const identity = (f) => (f.addr ? "addr:" + f.addr : "len:" + (f.data.length >> 1));
    const kindOf = (id) => id.slice(0, id.indexOf(":"));
    function substantial(frames) {
      const c = counts(frames.map(identity)), out = new Map();
      for (const [k, v] of c) if (v >= T.min_regime_frames) out.set(k, v);
      return out;
    }
    function dominant(frames) {
      const s = substantial(frames);
      if (!s.size) return null;
      const k = top(s);
      return s.get(k) >= T.dominance * sum(s.values()) ? k : null;
    }

    // stage 3: byte measures
    function modal(frames) {
      if (!frames.length) return [];
      const n = top(counts(frames.map((f) => f.data.length)));
      return frames.filter((f) => f.data.length === n && n);
    }
    function autoBytes(frames0) {
      const frames = modal(frames0), out = new Set();
      if (frames.length < 3) return out;
      const nb = frames[0].data.length >> 1;
      for (let i = 0; i < nb; i++) {
        const v = frames.map((f) => parseInt(f.data.substr(2 * i, 2), 16));
        let changes = 0;
        for (let j = 1; j < v.length; j++) if (v[j] !== v[j - 1]) changes++;
        if (changes > T.counter_change_share * (frames.length - 1)) { out.add(i); continue; }
        const runs = v.filter((x, j) => j === 0 || x !== v[j - 1]);
        const steps = counts(runs.slice(1).map((b, j) => (((b - runs[j]) % 256) + 256) % 256));
        if (runs.length >= T.counter_min_runs && new Set(runs).size >= T.counter_min_values && steps.size &&
            steps.get(top(steps)) >= T.counter_step_share * (runs.length - 1)) { out.add(i); continue; }
        const byCh = new Map();
        frames.forEach((f, j) => {
          if (f.ch === null || f.ch === undefined) return;
          if (!byCh.has(f.ch)) byCh.set(f.ch, new Map());
          const m = byCh.get(f.ch); m.set(v[j], (m.get(v[j]) || 0) + 1);
        });
        if (byCh.size >= T.channel_byte_min_channels) {
          const tops = [...byCh.values()].map(top);
          if (new Set(tops).size === byCh.size &&
              [...byCh.values()].every((c) => c.get(top(c)) >= T.channel_byte_share * sum(c.values()))) out.add(i);
        }
      }
      return out;
    }
    function movingBytes(frames) {
      const m = modal(frames);
      if (!m.length) return [];
      const skip = autoBytes(m), out = [];
      for (let i = 0; i < m[0].data.length >> 1; i++) {
        if (skip.has(i)) continue;
        const c = counts(m.map((f) => f.data.substr(2 * i, 2)));
        if ([...c.values()].filter((v) => v >= T.sustain).length >= 2) out.push(i);
      }
      return out;
    }
    function timing(frames) {
      const dts = frames.map((f) => f.dt).filter((d) => typeof d === "number" && d > 0);
      if (dts.length < T.min_intervals) return { ok: false, intervals: dts.length };
      const med = median(dts);
      const near = dts.filter((x) => Math.abs(x - med) <= T.near_median_tolerance * med).length / dts.length;
      return { ok: near >= T.near_median_share, intervals: dts.length, median_us: med };
    }

    function instr(code, fmt, control, other) {
      const r = SPEC.reasons[code];
      const xn = fmt && fmt.startsWith("xn297dump") && "instruction_xn297dump" in r;
      let t = xn ? r.instruction_xn297dump : r.instruction;
      const lab = SPEC.control_labels || {};
      const L = (c) => (Object.prototype.hasOwnProperty.call(lab, c) ? lab[c] : c);
      if (t) t = t.split("{control}").join(control ? L(control) : SPEC.control_default_name).split("{other}").join(other ? L(other) : "");
      return t === undefined ? null : t;
    }

    function check(text, step, control, context) {
      if (!SPEC.steps.includes(step)) throw new Error("unknown step " + step);
      control = control || null;
      const s = summarise(text);
      const ctx = (context || []).filter((c) => c.verdict === "valid" || c.verdict === "instrument-limited");
      const res = { format: SPEC.result_format, spec_version: SPEC.version, step, control, verdict: "valid", reasons: [],
                    repeat: false, instruction: null, target: null, moved_bytes: null,
                    summary: { format: s.format, packets: s.packets }, detail: {}, _s: s };
      const fail = (code, other) => {
        const r = SPEC.reasons[code];
        res.verdict = r.verdict; res.repeat = r.repeat; res.instruction = instr(code, s.format, control, other);
        res.reasons.push(code);
        return res;
      };

      // stage 4: integrity
      if (!s.format) return fail("not_capture");
      if (s.malformed / Math.max(1, s.record_lines) > T.max_malformed_share) return fail("garbled");
      if (s.packets < T.min_packets && step !== "rx_alone") return fail("too_few_packets");
      const frames = s.frames;

      // stage 5: the same recording again
      for (const c of ctx) {
        const cf = c._s.frames;
        if (c._s.text === text) return fail("same_recording");
        if (frames.length && cf.length === frames.length) {
          let same = 0;
          for (let j = 0; j < frames.length; j++) if (cf[j].data === frames[j].data) same++;
          if (same >= T.same_frames_share * frames.length) return fail("same_recording");
        }
      }

      // stage 6: the session's identities
      const linkIds = [], txIds = [];
      for (const c of ctx) {
        if (!c.target) continue;
        const lst = c.step === "tx_alone" ? txIds : ["bind", "link_rest", "control", "switches"].includes(c.step) ? linkIds : null;
        if (lst && !lst.includes(c.target)) lst.push(c.target);
      }
      const sub = substantial(frames);
      const kinds = new Set([...sub.keys()].map(kindOf));
      const linkKnown = linkIds.filter((i) => kinds.has(kindOf(i)));

      // stage 7: per step
      if (step === "rx_alone") {
        let n = 0;
        for (const [k, v] of counts(frames.map(identity))) if (linkIds.includes(k)) n += v;
        return n >= T.min_packets ? fail("rx_alone_tx_on") : res;
      }
      if (step === "tx_alone") {
        const tgt = dominant(frames);
        if ([...sub.keys()].some((k) => linkIds.includes(k)) && (tgt === null || linkIds.includes(tgt))) return fail("tx_alone_link_present");
        if (tgt === null) return fail("attribution_uncertain");
        res.target = tgt;
        return res;
      }
      if (step === "bind") {
        const ids = [...sub.keys()];
        if (ids.length < 2) {
          if (ids.length && txIds.includes(ids[0])) return fail("bind_not_bound");
          if (ids.length && txIds.some((k) => kindOf(k) === kindOf(ids[0]))) return fail("bind_started_late");
          return fail("bind_no_change");
        }
        const idx = new Map(ids.map((k) => [k, []]));
        frames.forEach((f, n) => { const k = identity(f); if (idx.has(k)) idx.get(k).push(n); });
        const order = ids.slice().sort((x, y) => (median(idx.get(x)) - median(idx.get(y))) || (ids.indexOf(x) - ids.indexOf(y)));
        const a = order[0], b = order[order.length - 1];
        const startB = idx.get(b)[0];
        const overlap = idx.get(a).filter((n) => n > startB).length / idx.get(a).length;
        res.detail.bind_overlap = overlap;
        if (overlap > T.bind_overlap_max) return fail("attribution_uncertain");
        if (txIds.includes(b) && !txIds.includes(a)) return fail("bind_reversed");
        res.target = b;
        return res;
      }

      // link steps
      let tgt;
      if (linkKnown.length) {
        const present = [...sub.keys()].filter((k) => linkKnown.includes(k));
        if (!present.length) return fail("other_emitter");
        tgt = present[0];
        for (const k of present) if (sub.get(k) > sub.get(tgt)) tgt = k;
      } else {
        tgt = dominant(frames);
        if (tgt === null) return fail("attribution_uncertain");
      }
      res.target = tgt;
      const own = frames.filter((f) => identity(f) === tgt);
      if (own.length < T.min_packets) return fail("too_few_packets");
      const moving = movingBytes(own);

      if (step === "link_rest") {
        const chans = [...new Set(own.filter((f) => f.ch !== null && f.ch !== undefined).map((f) => f.ch))].sort((x, y) => x - y);
        const tm = timing(own);
        Object.assign(res.detail, { channels: chans, timing: tm, moving_bytes: moving });
        if (moving.length > T.rest_moving_bytes_max) return fail("rest_moved");
        if (chans.length < T.min_channels_hop)
          return fail(s.format === "xn297dump-enhanced-text" ? "rest_single_channel_tool" : "rest_few_channels");
        if (!tm.ok && tm.intervals < T.min_intervals) return fail("rest_few_intervals");
        if (!tm.ok) return fail("rest_irregular_scanning");
        return res;
      }
      if (!moving.length) return fail(step === "control" ? "control_not_moved" : "switches_not_changed");
      res.moved_bytes = moving;
      if (step === "control" && control) {
        for (const c of ctx) {
          if (c.step === "control" && c.control && c.control !== control && c.moved_bytes &&
              c.moved_bytes.length === moving.length && c.moved_bytes.every((v, j) => v === moving[j]))
            return fail("control_same_as_other", c.control);
        }
      }
      return res;
    }

    function golden(r) {
      return { verdict: r.verdict, reasons: r.reasons.slice(), repeat: r.repeat, instruction: r.instruction,
               target: r.target, moved_bytes: r.moved_bytes };
    }
    return { check, golden, summarise, spec: SPEC };
  }

  return { create, splitlines, median };
});
