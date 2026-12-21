/* Concept D model layer: firmware facts, the planned parameter schema, identity derivation, and a protocol-1 MOCK.
 *
 * Every constant here is copied from a repository file at claude/unified-protocol-lab-takeover @ d1b3e9a and cites it.
 * Nothing in this file talks to hardware. The mock module (MockModule) imitates the documented protocol-1 behaviour
 * (hopdiag-usb-audit/CONTROL_PROTOCOL.md) closely enough to design the interface against; it is NOT p51ctl_model.py,
 * it is not authoritative, and every value it produces is labelled SIMULATED in the UI.
 * The production GUI must use hopdiag-ng/host/p51ctl_link.py (ModelTransport for simulation), never this file. */
"use strict";
(function (root) {
  const SRC = {
    rows: "hopdiag-usb-audit/fw/control4-src/Multiprotocol/SGF22_nrf24l01.ino:27 p51_configs[]",
    derive: "SGF22_nrf24l01.ino F35_initialize_identity / F35_set_hops / SGF22_set_hops; Multiprotocol.ino crc8_update",
    ident: "SGF22_nrf24l01.ino:965 p51_log(IDENT, id, crc, hops) at every protocol init",
    hash: "hopdiag-usb-audit/CONTROL_PROTOCOL.md §4 (FNV-1a-32; RX00 fb75353a, RX01 09b284ef, RX04 8ac7be0a)",
    contract: "hopdiag-usb-audit/CONTROL_PROTOCOL.md §1–§6, §3.2 (c4)",
    roadmap: "p51-v13/computer-control-bench/PARAMETER_ROADMAP.json (status: design only)",
    decide: "p51-v13/contributor-r2-run/p51_decide.py summarise() verdicts and CAVEATS",
    link: "hopdiag-ng/host/p51ctl_link.py control_state() (BR-3) and CONFIRMATIONS",
  };

  /* R2 preset rows, verbatim (high, low, a1_count, listen, stock_grid, reconnect, cold_a1) and their source comments. */
  const ROWS = [
    [0x08, 0x14, 14, 0, 0, 0, 0, "stock identity baseline (V13 A1 path)"],
    [0x09, 0x13, 14, 0, 0, 0, 0, "same hop row, new identity"],
    [0x09, 0x13, 28, 0, 0, 0, 0, "duration only"],
    [0x09, 0x13, 28, 1, 0, 0, 0, "confirmation listen"],
    [0x09, 0x13, 28, 1, 1, 0, 0, "stock grid (2 extra A0 + grid) and listen"],
    [0x41, 0x0F, 14, 0, 0, 0, 0, "generated identity"],
    [0x41, 0x0F, 28, 1, 1, 0, 0, "generated, stock grid"],
    [0x09, 0x13, 0, 0, 0, 1, 0, "reconnect only"],
    [0x08, 0x14, 0, 0, 0, 1, 0, "reconnect only"],
    [0x08, 0x14, 14, 0, 0, 0, 1, "RX00 with power-down after each A1 (conditional)"],
  ];
  const hex2 = n => n.toString(16).toUpperCase().padStart(2, "0");
  const rxName = n => "RX" + String(n).padStart(2, "0");

  /* Identity derivation, exactly as the firmware does it. id = [id0, id1, id2] = rx_tx_addr[1..3]. */
  const HOP = [[0x0C, 0x2A, 0x1B, 0x39], [0x0F, 0x2D, 0x1E, 0x3D], [0x12, 0x31, 0x21, 0x41], [0x15, 0x34, 0x24, 0x44], [0x18, 0x37, 0x27, 0x47]];
  const ORDER = [[0, 1, 2, 3], [0, 3, 1, 2], [0, 2, 1, 3], [0, 3, 2, 1]];
  const ORDER_NAME = ["table order", "descending", "ascending", "table reversed"];
  function crc8(bytes) { let c = 0; for (const b of bytes) { c ^= b; for (let j = 0; j < 8; j++) c = c & 0x80 ? ((c << 1) ^ 0x07) & 0xFF : (c << 1) & 0xFF; } return c; }
  function derive(id) {
    const [a, b, c] = id; const addr = [0x55, a, b, c]; const crc = crc8(addr);
    const sum = (a + b + c) & 0xFF; const row = sum % 5; const order = sum & 3;
    const hops = ORDER[order].map(i => HOP[row][i]);
    return { address: [...addr, crc].map(hex2).join(" "), crc, crcHex: hex2(crc), sum, row, order, orderName: ORDER_NAME[order], hops,
      identHex: id.map(hex2).join(""), identField: (a << 16) | (b << 8) | c,
      hopsField: ((hops[0] << 24) | (hops[1] << 16) | (hops[2] << 8) | hops[3]) >>> 0 };
  }
  /* Configuration hash of a preset row (the module's cfg field). */
  function fnv(bytes) { let h = 2166136261; for (const b of bytes) { h ^= b; h = Math.imul(h, 16777619) >>> 0; } return h >>> 0; }
  const cfgHash = i => fnv([1, i, ...ROWS[i].slice(0, 7)]).toString(16).padStart(8, "0");

  /* The 11 planned parameters, from PARAMETER_ROADMAP.json, with how each relates to the R2 preset rows. */
  const byRx = (arr) => arr;
  const PARAMS = [
    { key: "bind_identity", label: "Bind identity", group: "Identity", type: "hex6", fmt: "six uppercase hex digits (id0 id1 id2)",
      defaults: ["080014", "090013", "090013", "090013", "090013", "41000F", "41000F", "090013", "080014", "080014"],
      inRow: "high/low (id1 is always 00 in R2)", safetyReview: true,
      note: "Derives the flight address, CRC, hop row and hop order. R2 presets only offer 3 distinct identities." },
    { key: "a1_count", label: "A1 count", group: "Bind behaviour", type: "int", min: 1, max: 40,
      defaults: byRx([14, 14, 28, 28, 28, 14, 28, 0, 0, 14]), inRow: "a1_count", note: "0 in reconnect presets (no A1 phase)." },
    { key: "a1_listen_window_us", label: "A1 listen window", unit: "µs", group: "Bind behaviour", type: "int", min: 0, max: 1500,
      defaults: byRx([0, 0, 0, 700, 700, 0, 700, 0, 0, 0]), inRow: "listen (on = 700 µs)" },
    { key: "post_ack_extra_a0", label: "Extra A0 after ACK", group: "Bind behaviour", type: "int", min: 0, max: 4,
      defaults: byRx([0, 0, 0, 0, 2, 0, 2, 0, 0, 0]), inRow: "stock_grid (on = 2)" },
    { key: "a1_on_a0_grid", label: "A1 on A0 grid", group: "Bind behaviour", type: "bool", min: 0, max: 1,
      defaults: byRx([0, 0, 0, 0, 1, 0, 1, 0, 0, 0]), inRow: "stock_grid" },
    { key: "inter_a1_power_down", label: "Power-down between A1", group: "Bind behaviour", type: "bool", min: 0, max: 1,
      defaults: byRx([0, 0, 0, 0, 0, 0, 0, 0, 0, 1]), inRow: "cold_a1" },
    { key: "op_counter_start", label: "Operational counter start", group: "Operational timing", type: "int", min: 0, max: 119, fixed: 0 },
    { key: "op_first_hop_index", label: "First hop index", group: "Hopping", type: "int", min: 0, max: 3, fixed: 0,
      note: "Independent of op_counter_start; offset persists for the whole operation (roadmap hop_semantics)." },
    { key: "op_seq_flag_initial", label: "Initial sequence flag", group: "Operational timing", type: "bool", min: 0, max: 1, fixed: 1 },
    { key: "op_start_delay_us", label: "Operational start delay", unit: "µs", group: "Operational timing", type: "int", min: 0, max: 50000, fixed: 15910,
      note: "Last A1 TX start to first operational TX start. No reference in reconnect presets." },
    { key: "op_slot_us", label: "Operational slot", unit: "µs", group: "Operational timing", type: "int", min: 3960, max: 3990, fixed: 3970, safetyReview: true },
  ];
  const INCOMPATIBLE = [
    { id: "I-1", text: "RX07/RX08 reconnect presets have no A1 or post-ACK A0 phase; A1-related overrides are invalid unless the preset is changed to a bind preset.",
      test: c => isReconnect(c) && ["a1_count", "a1_listen_window_us", "post_ack_extra_a0", "a1_on_a0_grid", "inter_a1_power_down"].some(k => c.values[k] !== defaultsOf(c.base)[k]) },
    { id: "I-2", text: "inter_a1_power_down and a1_listen_window_us > 0 are not validated together and must be rejected in the first implementation.",
      test: c => +c.values.inter_a1_power_down === 1 && +c.values.a1_listen_window_us > 0 },
    { id: "I-3", text: "op_start_delay_us has no last-A1 reference in reconnect presets.",
      test: c => isReconnect(c) && +c.values.op_start_delay_us !== 15910 },
  ];
  const isReconnect = c => ROWS[c.base][5] === 1;
  function defaultsOf(rx) { const o = {}; for (const p of PARAMS) o[p.key] = p.defaults ? p.defaults[rx] : p.fixed; return o; }

  /* Firmware images: identity, review status, and what CAPS/VERBS report (contract §2). */
  const FIRMWARE = {
    R2: { id: "R2", fw: null, label: "P51 R2 reference (logger only)", sha: "e41004b8e0a93db663ab6face0e4a4c754fa98b18d29dbd6f3e4f7fd675652e4", bytes: 63060,
      review: "reference", control: false, caps: null, verbs: null,
      note: "No USB control. Presets RX00–RX09 are chosen with the EdgeTX receiver number; the IDENT log records the identity." },
    c1: { id: "c1", fw: "p51r2c1", label: "USBCTL1 (c1)", sha: "510b8ec18043cf885cc2b214fd402e7f6e239dc70f053851b131fee122d1d1cc", bytes: 67716,
      review: "superseded", control: false, refuse: "SUPERSEDED FOR HARDWARE (IV-F001…F003, IV-F012); hosts refuse it by name" },
    c2: { id: "c2", fw: "p51r2c2", label: "USBCTL2 (c2)", sha: "5a45c491a0625758fe6d90bb1d2376467b9f3ccd165b13ab07f3c938686066e2", bytes: 67916,
      review: "candidate, not independently accepted", control: true, stg: false,
      caps: "CAPS;p=1;pr=0-9;lm=120;lk=2000", verbs: "VERBS;HELLO.PING.CAPS.VERBS.STATUS.STOP.ARM.RENEW.DISARM.SET.VALIDATE.APPLY" },
    c4: { id: "c4", fw: "p51r2c4", label: "USBCTL3 (c4 r2)", sha: "1fa0363e06946a96c6a09a2798ee4c207bab3c8e5eb6c93fee81717f3007af8a", bytes: 68964,
      review: "under independent acceptance, not accepted", control: true, stg: true,
      caps: "CAPS;p=1;pr=0-9;lm=120;lk=2000", verbs: "VERBS;HELLO.PING.CAPS.VERBS.STATUS.STOP.ARM.RENEW.DISARM.SET.VALIDATE.APPLY",
      note: "STATUS adds stg=; NEED_HELLO before HELLO; ARM refused with AUTOBIND; bind and autobind revoke." },
    P2: { id: "P2", fw: "(none)", label: "PLANNED protocol with PARAM (design placeholder)", review: "does not exist", control: true, planned: true,
      caps: "(unknown: protocol not designed)", verbs: "(planned verbs LOG, PARAM, EXP, BIND per CONTROL_PROTOCOL.md §6)",
      note: "Shown only to design how the editor unlocks fields when CAPS reports them. No wire format is defined here." },
  };

  /* Capability of each parameter under a firmware image. */
  function paramSupport(fwId, p) {
    const fw = FIRMWARE[fwId];
    if (fw.planned) return { level: "planned", text: "PLANNED: PARAM " + p.key + (p.safetyReview ? " (needs safety review first)" : "") };
    if (p.fixed !== undefined) return { level: "fixed", text: "Fixed at the R2 value in every preset; not adjustable on " + (fw.label || fwId) };
    if (!fw.control) return { level: "preset-edgetx", text: "Only through one of the 10 preset rows, selected by the EdgeTX receiver number" };
    return { level: "preset", text: "Only through one of the 10 preset rows (SET preset RXnn). PARAM answers UNSUPPORTED in protocol 1" };
  }

  /* Which preset (if any) realises a candidate exactly. */
  function matchPreset(values) {
    for (let i = 0; i < ROWS.length; i++) { const d = defaultsOf(i); if (PARAMS.every(p => String(d[p.key]).toUpperCase() === String(values[p.key]).toUpperCase())) return i; }
    return -1;
  }
  function diffFromPreset(values, rx) { const d = defaultsOf(rx); return PARAMS.filter(p => String(d[p.key]).toUpperCase() !== String(values[p.key]).toUpperCase()).map(p => p.key); }

  /* Validation: range, format, incompatibility rules (roadmap) and capability. */
  function validate(c, fwId) {
    const errs = [], warns = [];
    for (const p of PARAMS) {
      const v = c.values[p.key];
      if (p.type === "hex6") { if (!/^[0-9A-F]{6}$/.test(String(v))) errs.push({ key: p.key, text: `${p.label}: ${p.fmt}` }); }
      else if (!(Number.isInteger(+v) && +v >= p.min && +v <= p.max)) errs.push({ key: p.key, text: `${p.label}: ${p.min}–${p.max}${p.unit ? " " + p.unit : ""}` });
    }
    for (const r of INCOMPATIBLE) if (r.test(c)) errs.push({ key: null, text: `${r.id}: ${r.text}` });
    const rx = matchPreset(c.values);
    const diff = diffFromPreset(c.values, c.base);
    const fw = FIRMWARE[fwId];
    let apply;
    if (fw.planned) apply = { ok: false, how: "planned", text: "Would need PARAM (" + diff.join(", ") + "). Not implemented in any firmware." };
    else if (rx >= 0 && fw.control) apply = { ok: true, how: "preset", rx, text: `Realised exactly by preset ${rxName(rx)}: SET preset ${rxName(rx)} → VALIDATE → APPLY ${cfgHash(rx)}` };
    else if (rx >= 0) apply = { ok: true, how: "edgetx", rx, text: `Realised exactly by preset ${rxName(rx)}: set the EdgeTX receiver number to ${String(rx).padStart(2, "0")} (no USB control on ${fw.label})` };
    else apply = { ok: false, how: "none", text: `No preset realises it. Differs from ${rxName(c.base)} in: ${diff.join(", ")}. Needs a firmware change (PARAM, or new preset rows).` };
    if (c.values.bind_identity && /^[0-9A-F]{2}([0-9A-F]{2})/.exec(c.values.bind_identity)[1] !== "00") warns.push({ key: "bind_identity", text: "id1 ≠ 00: R2 always sends id1 = 00. This identity changes the flight address byte that R2 never varies." });
    for (const p of PARAMS) if (p.safetyReview && diff.includes(p.key)) warns.push({ key: p.key, text: `${p.label} needs a separate safety review before it may be added (CURRENT_HANDOFF Milestone E).` });
    return { errs, warns, apply, rx, diff };
  }

  /* p51_decide.py verdict vocabulary and what each does NOT establish (copied). */
  const VERDICTS = {
    NO_ACTIVITY: [], NO_ACK: [], ACK_BIND_NOT_FINISHED: [],
    OPERATIONAL_REPLIES_AFTER_BIND: ["shows that THIS identity was accepted for operation; not that the earlier failure had one single cause",
      "for RX04: does not show which of its changes (extra A0, A1 grid, listening, 28 A1) is necessary",
      "replies are the receiver's short status frames; also record whether surfaces and motor respond"],
    NO_OPERATIONAL_REPLIES_AFTER_CONFIRMATION: ["acquisition and confirmation transmission happened; the failure may be identity commitment, hopping/operational-link setup, or control initialisation: none is excluded by this result",
      "does not eliminate hopping-related hypotheses (only the channel set is held equal to stock)"],
    RECONNECT_NO_REPLIES: ["the stock transmitter always performs A0/ACK/A1 at power-on (C1 P51 sessions); a receiver that requires this handshake would fail reconnect-only even with the identity stored: NOT evidence that it is not stored"],
    RECONNECT_REPLIES: [], NO_BIND_FLIGHT_NO_REPLIES: ["same limitation as RECONNECT_NO_REPLIES"], NO_BIND_FLIGHT_REPLIES: [],
    REPEAT_A1_TIMING_BROKEN: ["a lost scheduler compare moved an A1 off the grid: repeat before interpreting"],
  };
  const CODE_CAVEAT = "a 50/51 reply shows the receiver answered the A1; it does not by itself prove identity commitment";
  const NO_CODE_CAVEAT = "no 50/51 captured: replies can be missed (700 us window, single listen per A1); not proof of rejection";

  /* Physical confirmations (p51ctl_link.CONFIRMATIONS): server-verified; never prefilled. */
  const CONFIRMATIONS = { P: "propellers removed", M: "motors disconnected", R: "aircraft restrained or unpowered", F: "transmitter failsafe checked" };

  /* ------------------------------------------------------------------ protocol-1 MOCK (simulation only) */
  function xor(s) { let x = 0; for (const ch of s) x ^= ch.charCodeAt(0); return hex2(x); }
  class MockModule {
    constructor(fwId, opts = {}) {
      this.fw = FIRMWARE[fwId]; this.option = opts.option ?? 2; this.edgetx = opts.edgetx ?? 0; this.autobind = !!opts.autobind;
      this.session = 0; this.epoch = 1; this.armed = false; this.lease = 0; this.req = null; this.pend = null; this.stg = null;
      this.eff = null; this.act = this.edgetx; this.rst = 0; this.hello = false; this.out = []; this.t = 0; this.fault = opts.fault || null;
      this.lastLine = 0;
    }
    z(seq, ok, code) {
      const body = `Z,${seq},${ok ? "OK" : "ERR"},${code},fw=${this.fw.fw},exp=${rxName(this.act)},cfg=${cfgHash(this.act)},s=${this.session},e=${this.epoch}`;
      return { line: `${body}*${xor(body)}`, ok, code, seq };
    }
    status() {
      const f = v => v === null ? "--" : rxName(v);
      return `STATUS;tx=${rxName(this.edgetx)};req=${f(this.req)};pend=${f(this.pend)};act=${rxName(this.act)};eff=${f(this.eff ?? this.edgetx)};arm=${this.armed ? 1 : 0};lease=${this.armed ? this.lease : 0};opt=${this.option};rst=${this.rst}` + (this.fw.stg ? `;stg=${f(this.stg)}` : "");
    }
    revoke(why, out) {
      const ran = this.act !== this.edgetx;
      this.armed = false; this.req = this.pend = this.stg = this.eff = null;
      if (why) out.push(this.z(0, true, "REVOKED_" + why));
      if (ran) this.rst = 1;
    }
    cmd(seq, verb, args) {
      const out = []; this.lastLine = this.t;
      const always = ["PING", "CAPS", "VERBS", "STATUS", "STOP", "HELLO"];
      if (this.fw.stg && !this.hello && !always.includes(verb)) return [this.z(seq, false, "NEED_HELLO")];
      if (verb === "HELLO") { this.session++; this.hello = true; this.revoke(null, out); out.push(this.z(seq, true, "SESSION")); return out; }
      if (verb === "PING") return [this.z(seq, true, "PING")];
      if (verb === "CAPS") return [this.z(seq, true, this.fw.caps)];
      if (verb === "VERBS") return [this.z(seq, true, this.fw.verbs)];
      if (verb === "STATUS") return [this.z(seq, true, this.status())];
      if (verb === "STOP") { this.revoke(null, out); out.push(this.z(seq, true, "STOPPED")); return out; }
      if (["BIND", "LOG", "EXP", "PARAM"].includes(verb)) return [this.z(seq, false, "UNSUPPORTED")];
      if (this.option !== 2) return [this.z(seq, false, "OPTION_NOT_PERMIT")];
      if (verb === "ARM") {
        if (this.armed) return [this.z(seq, false, "ALREADY_ARMED")];
        if (this.fw.stg && this.autobind) return [this.z(seq, false, "AUTOBIND")];
        if (!/P/.test(args[2] || "") || !/M/.test(args[2]) || !/R/.test(args[2]) || !/F/.test(args[2])) return [this.z(seq, false, "PREREQ_MISSING")];
        this.armed = true; this.lease = +args[1]; this.armedTx = this.edgetx; return [this.z(seq, true, "ARMED_" + this.lease)];
      }
      if (verb === "DISARM") { this.revoke(null, out); out.push(this.z(seq, true, "DISARMED")); return out; }
      if (!this.armed) return [this.z(seq, false, "NOT_ARMED")];
      if (verb === "RENEW") { this.lease = +args[1]; return [this.z(seq, true, "RENEWED")]; }
      if (verb === "SET") { const n = +String(args[1]).replace(/^RX/, ""); if (!(n >= 0 && n <= 9)) return [this.z(seq, false, "PRESET_RANGE")]; this.req = n; this.pend = null; return [this.z(seq, true, "REQUESTED_" + rxName(n))]; }
      if (verb === "VALIDATE") { if (this.req === null) return [this.z(seq, false, "NOTHING_TO_VALIDATE")]; this.pend = this.req; return [this.z(seq, true, `PENDING_${rxName(this.pend)}_${cfgHash(this.pend)}`)]; }
      if (verb === "APPLY") {
        if (this.pend === null || args[0] !== cfgHash(this.pend)) return [this.z(seq, false, "APPLY_REFUSED")];
        if (this.fault === "apply_unanswered") { this.stg = this.pend; this.req = null; this.fault = "consumed"; return []; }
        this.stg = this.pend; this.req = null; return [this.z(seq, true, "APPLIED_" + rxName(this.stg))];
      }
      return [this.z(seq, false, "UNKNOWN_VERB")];
    }
    /* one idle pass: release a stage, run a pending restart, emit P lines. Returns {z:[], p:[]} */
    tick(dt) {
      this.t += dt; const z = [], p = [];
      if (this.armed) { this.lease -= dt; if (this.lease <= 0) this.revoke("LEASE", z); }
      if (this.stg !== null) { this.eff = this.stg; this.stg = null; if (this.eff !== this.act) this.rst = 1; }
      else if (this.rst) {
        const target = this.armed && this.eff !== null ? this.eff : this.edgetx;
        this.act = target; this.rst = 0; this.epoch++;
        const row = ROWS[this.act]; let id = [row[0], 0, row[1]];
        if (this.fault === "ident_mismatch") id = [0x08, 0, 0x14];
        const d = derive(id);
        p.push(`P,${this.epoch},EPOCH,${this.act}`); p.push(`P,${this.epoch},IDENT,${d.identField},${d.crc},${d.hopsField}`);
        if (row[5]) p.push(`P,${this.epoch},RECONNECT,${this.edgetx}`);
        p.push(`P,${this.epoch},FLIGHT_START`);
      }
      return { z, p };
    }
    injectTxChange(n) { const z = []; this.edgetx = n; if (this.armed) this.revoke("TX", z); return z; }
    injectBind() { const z = []; if (this.armed || this.stg !== null) this.revoke("BIND", z); return z; }
    injectUsbLoss() { this.hello = false; const z = []; this.revoke(null, z); return z; }
  }

  root.D = { SRC, ROWS, rxName, hex2, derive, cfgHash, PARAMS, INCOMPATIBLE, defaultsOf, FIRMWARE, paramSupport, matchPreset, diffFromPreset,
    validate, VERDICTS, CODE_CAVEAT, NO_CODE_CAVEAT, CONFIRMATIONS, MockModule, xor };
})(window);
