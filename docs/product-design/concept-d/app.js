/* Concept D · Protocol Lab Bench — interactive prototype. Plain JS, no framework, no network, no hardware.
 * Uses the existing guidance components unchanged (vendor/: transmitter.js, instructions.js, guidance.js).
 * Control behaviour comes from model.js (a SIMULATED stand-in for p51ctl_link + p51ctl_model). */
"use strict";
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const store = {get(k, d) {try {const v = localStorage.getItem("cd-" + k); return v === null ? d : JSON.parse(v)} catch (e) {return d}},
  set(k, v) {try {localStorage.setItem("cd-" + k, JSON.stringify(v))} catch (e) {}}};
const Q = new URLSearchParams(location.search);
const {rxName, derive, cfgHash, PARAMS, FIRMWARE, validate, defaultsOf, ROWS, VERDICTS, CONFIRMATIONS} = D;

/* ------------------------------------------------------------------ state */
const S = {
  theme: Q.get("theme") || store.get("theme", "dark"), preset: Q.get("preset") || store.get("preset", "workbench"),
  navC: store.get("navC", false), benchC: store.get("benchC", false), benchW: store.get("benchW", 320),
  fwId: Q.get("fw") || "c4", optional: Q.get("optional") === "1",
  mod: null, tx: {}, conn: "disconnected", seq: 0, log: [], plog: [], sel: Q.get("cand") || "C-03", stage: null, run: null,
  cmpIds: ["C-01", "C-02", "C-03", "C-05"], editing: null, faults: [],
};
const nowT = () => (performance.now() / 1000).toFixed(3);

/* candidates: preset-derived ones cite the row comment; operator-created ones are SIMULATED examples */
function presetCand(id, rx, hyp) { return {id, name: `${rxName(rx)} · ${ROWS[rx][7]}`, base: rx, values: defaultsOf(rx), prov: "verified",
  src: D.SRC.rows, hyp, rev: [{r: 1, t: "2026-12-21", who: "preset import", what: `values of ${rxName(rx)}`}]}; }
const CANDS = [
  presetCand("C-01", 0, ["Q-STOCK"]), presetCand("C-02", 1, ["Q-IDENT"]), presetCand("C-03", 4, ["Q-GRID"]),
  presetCand("C-04", 5, ["Q-IDENT"]), presetCand("C-07", 7, ["Q-RECON"]),
  {id: "C-05", name: "Custom identity 0A0012 (example)", base: 1, values: Object.assign(defaultsOf(1), {bind_identity: "0A0012"}), prov: "simulated",
    hyp: ["Q-IDENT"], rev: [{r: 1, t: "2026-12-21", who: "operator (example)", what: "duplicated C-02, bind_identity 090013 → 0A0012"}]},
  {id: "C-06", name: "RX04 with 1,000 µs listen (example)", base: 4, values: Object.assign(defaultsOf(4), {a1_listen_window_us: 1000}), prov: "simulated",
    hyp: ["Q-GRID"], rev: [{r: 1, t: "2026-12-21", who: "operator (example)", what: "duplicated C-03, a1_listen_window_us 700 → 1000"}]},
];
const QUESTIONS = {  // each R2 preset was built to separate one question (row comments); wording here is ours, marked as such
  "Q-STOCK": "Baseline: does the stock identity path behave as recorded? (RX00 row comment: stock identity baseline)",
  "Q-IDENT": "Is acceptance tied to the identity bytes? (RX01 same hop row, new identity; RX05 generated identity)",
  "Q-GRID": "Does A1 timing matter? (RX02 duration only; RX03 confirmation listen; RX04 stock grid and listen)",
  "Q-RECON": "Does the receiver accept flight without a bind handshake? (RX07/RX08 reconnect only)",
};
const QUEUE = store.get("queue", [{id: "C-01", st: "done", run: "R-0001"}, {id: "C-02", st: "done", run: "R-0002"}, {id: "C-03", st: "active"},
  {id: "C-07", st: "queued"}, {id: "C-05", st: "blocked"}]);
const RUNS = {
  "R-0001": {cand: "C-01", type: "flight", fw: "c4", verdict: "NO_BIND_FLIGHT_REPLIES", sim: true,
    obs: {applied: "yes", readback: "yes", acq: "na", conf: "na", op: "yes", bindop: "na", ctlop: "unk", telem: "na", aborted: "no", incomplete: "no", inconcl: "no"},
    counts: {op_replies: 412, dropped: 0}, note: "Operator: surfaces not checked (unk)."},
  "R-0002": {cand: "C-02", type: "flight", fw: "c4", verdict: "NO_BIND_FLIGHT_NO_REPLIES", sim: true,
    obs: {applied: "yes", readback: "yes", acq: "na", conf: "na", op: "no", bindop: "na", ctlop: "no", telem: "na", aborted: "no", incomplete: "no", inconcl: "yes"},
    counts: {op_replies: 0, dropped: 3}, note: "Operator: no surface response. 3 log records dropped (LOG_OVERFLOW)."},
};
const cand = id => CANDS.find(c => c.id === id);

/* ------------------------------------------------------------------ transaction state (INTERACTION_STATE_MODEL.md) */
const TSTATES = ["Disconnected", "Connected", "Firmware identified", "Capabilities discovered", "Configuration staged", "Configuration validated",
  "Application pending", "Configuration applied", "Readback verified", "Readback mismatch", "RF disarmed", "RF authorization pending",
  "Experiment active", "Experiment stopped", "Connection lost", "Recovery required", "State unknown"];
function tstate() {
  const t = S.tx || {};
  if (S.conn === "lost") return "Connection lost";
  if (t.recovery) return "Recovery required";
  if (t.unknown) return "State unknown";
  if (S.conn === "disconnected") return "Disconnected";
  if (!t.fw) return "Connected";
  if (!t.caps) return "Firmware identified";
  if (S.run && S.run.active) return "Experiment active";
  if (S.run && S.run.stopped) return "Experiment stopped";
  if (t.mismatch) return "Readback mismatch";
  if (t.verified) return "Readback verified";
  if (t.applied) return "Configuration applied";
  if (t.pending) return "Application pending";
  if (t.authPending) return "RF authorization pending";
  if (t.validated) return "Configuration validated";
  if (t.staged) return "Configuration staged";
  return "Capabilities discovered";
}
function boundary() {  // operating boundary shown in the strip; the prototype is always a simulation of it
  const st = tstate(), m = S.mod;
  if (S.conn === "lost") return {cls: "b-bad", k: "CONNECTION LOST", t: "Closing or losing USB does not mean the module stopped. Its radio is governed by EdgeTX; any computer preset is revoked (REVOKED_USB) and reverts through one restart."};
  if (S.conn === "disconnected") return {cls: "b-dis", k: "NO INSTRUMENT", t: "Nothing connected. Offline analysis, replay and Learn work without hardware."};
  if (!FIRMWARE[S.fwId].control) return {cls: "b-rx", k: "RECEIVE-ONLY RECORDING", t: "This firmware has no USB control. The app only reads the diagnostic log; presets are chosen with the EdgeTX receiver number."};
  if (m && m.armed) return {cls: "b-rf", k: "COMPUTER CONTROL ARMED", t: `Computer preset may run on the next restart. Lease ${Math.max(0, m.lease).toFixed(0)} s; watchdog 2 s without a line.`};
  return {cls: "b-dis", k: "CONNECTED · COMPUTER CONTROL DISARMED", t: "The module transmits whatever EdgeTX commands (External RF). The computer changes nothing until you arm."};
}

/* ------------------------------------------------------------------ protocol host (simulated transport) */
function host(verb, ...args) {
  const seq = ++S.seq, body = `${seq} ${[verb, ...args].join(" ")}`; S.log.push({k: "h", t: `→ ${body}*${D.xor(body)}`});
  const reps = S.conn === "lost" ? [] : S.mod.cmd(seq, verb, args);
  if (!reps.length) S.log.push({k: "n", t: `   (no reply to seq ${seq}: outcome unknown; read STATUS)`});
  for (const r of reps) S.log.push({k: r.ok ? "z" : "zr", t: "← " + r.line});
  return reps.find(r => r.seq === seq) || null;
}
function pump(n = 1) { for (let i = 0; i < n; i++) { const {z, p} = S.mod.tick(0.05); z.forEach(r => S.log.push({k: "zr", t: "← " + r.line + "  (unsolicited)"})); p.forEach(l => { S.log.push({k: "p", t: "← " + l}); S.plog.push(l); }); } }
function parseStatus(code) { const o = {}; code.split(";").slice(1).forEach(kv => { const [k, v] = kv.split("="); o[k] = v; }); return o; }
const lastIdent = () => { const l = [...S.plog].reverse().find(x => x.includes(",IDENT,")); if (!l) return null; const f = l.split(","); return {id: +f[3], crc: +f[4], hops: +f[5]}; };

const ACT = {
  connect() { S.mod = new D.MockModule(S.fwId, {option: 2, edgetx: 0}); S.conn = "connected"; S.tx = {}; S.log = []; S.plog = []; S.seq = 0;
    S.log.push({k: "n", t: `${nowT()} port opened (SIMULATED transport). Blank line, then HELLO, after every open (contract §1).`});
    if (!FIRMWARE[S.fwId].control) { S.tx = {fw: FIRMWARE[S.fwId], caps: "none"}; S.log.push({k: "n", t: "no Z replies: logger-only firmware; control unavailable"}); return; }
    const h = host("HELLO"); if (h && h.code === "SESSION") { S.tx.fw = FIRMWARE[S.fwId]; }
    const c = host("CAPS"), v = host("VERBS"); host("PARAM", "probe", "0"); host("STATUS");
    S.tx.caps = c && c.code; S.tx.verbs = v && v.code; },
  disconnect() { if (S.mod) S.mod.injectUsbLoss(); S.conn = "disconnected"; S.tx = {}; S.run = null; S.log.push({k: "n", t: "port closed by the host. Not proof the module stopped transmitting."}); },
  stage() { S.tx.staged = true; S.tx.validated = S.tx.authPending = S.tx.pending = S.tx.applied = S.tx.verified = S.tx.mismatch = false; },
  validate() { const v = validate(cand(S.sel), S.fwId); S.tx.validated = v.errs.length === 0 && v.apply.ok; S.tx.validation = v; },
  arm(letters, lease) { S.tx.authPending = false; const r = host("ARM", "n" + (S.seq + 1), String(lease), letters); S.tx.armed = r && r.ok; },
  apply() { const v = S.tx.validation; if (!v || v.apply.how !== "preset") return; S.tx.pending = true;
    const s = host("SET", "preset", rxName(v.rx)); if (!s || !s.ok) { S.tx.pending = false; S.tx.refused = s ? s.code : "no reply"; return; }
    const val = host("VALIDATE"); if (!val || !val.ok) { S.tx.pending = false; S.tx.refused = val ? val.code : "no reply"; return; }
    const a = host("APPLY", val.code.split("_").pop()); S.tx.applyReply = a ? a.code : null;
    if (!a) { S.tx.unknown = true; S.tx.pending = false; return; }
    if (a.ok) { S.tx.applied = true; S.tx.pending = false; pump(3); } else { S.tx.pending = false; S.tx.refused = a.code; } },
  readback() { const st = host("STATUS"); if (!st) { S.tx.unknown = true; return; } const s = parseStatus(st.code); S.tx.status = s;
    const want = rxName(S.tx.validation.rx), id = lastIdent(), d = derive([ROWS[S.tx.validation.rx][0], 0, ROWS[S.tx.validation.rx][1]]);
    const stOk = s.act === want && s.eff === want && s.rst === "0"; const idOk = id && id.id === d.identField && id.crc === d.crc && id.hops === d.hopsField;
    S.tx.idCheck = {id, d, stOk, idOk}; S.tx.unknown = false;
    if (stOk && idOk) { S.tx.verified = true; S.tx.mismatch = false; } else { S.tx.mismatch = true; S.tx.verified = false; } },
  start() { S.run = {active: true, t0: performance.now(), events: [], cand: S.sel}; },
  stop() { const r = host("STOP"); pump(3); const st = host("STATUS"); if (S.run) { S.run.active = false; S.run.stopped = true; S.run.revert = st && parseStatus(st.code); }
    S.tx.applied = S.tx.verified = S.tx.validated = S.tx.staged = false; },
  recover() { S.tx = {fw: S.tx.fw, caps: S.tx.caps, verbs: S.tx.verbs}; S.conn = "connected"; host("HELLO"); host("STATUS"); S.log.push({k: "n", t: "recovery: new session; STATUS read; nothing assumed from before"}); },
};
const FAULTS = {
  tx: ["Radio changes the EdgeTX receiver number", () => { S.mod.injectTxChange(2).forEach(r => S.log.push({k: "zr", t: "← " + r.line + "  (unsolicited)"})); pump(3); S.tx.verified = false; S.tx.unknown = true; }],
  bind: ["Radio starts a bind", () => { S.mod.injectBind().forEach(r => S.log.push({k: "zr", t: "← " + r.line + "  (unsolicited)"})); pump(3); S.tx.verified = false; S.tx.unknown = true; }],
  usb: ["USB connection lost", () => { S.mod.injectUsbLoss(); S.conn = "lost"; if (S.run) S.run.active = false; S.tx.recovery = true; }],
  ident: ["Firmware runs a different identity (IDENT mismatch)", () => { S.mod.fault = "ident_mismatch"; }],
  noreply: ["APPLY goes unanswered", () => { S.mod.fault = "apply_unanswered"; }],
  lease: ["Lease expires", () => { S.mod.lease = 0; pump(2); S.tx.verified = false; S.tx.unknown = true; }],
};

/* ------------------------------------------------------------------ chrome */
const ICON = {overview: "i-overview", workbench: "i-workbench", candidates: "i-experiment", compare: "i-analysis", capture: "i-capture", runs: "i-evidence",
  projects: "i-project", hardware: "i-inventory", firmware: "i-firmware", alignment: "i-protocol", states: "i-settings", learn: "i-assistant"};
const NAV = [["Lab", [["overview", "Overview", "o"], ["projects", "Projects", "p"]]],
  ["Experiment", [["workbench", "Workbench", "w"], ["candidates", "Candidates", "c"], ["compare", "Compare", "m"], ["capture", "Live capture", "l"], ["runs", "Results", "r"]]],
  ["Bench", [["hardware", "Instruments", "i"], ["firmware", "Firmware", "f"]]],
  ["Research", [["alignment", "Multi-instrument (optional)", "a", "p-research"], ["states", "State model", "s", "p-research"]]],
  ["Learn", [["learn", "Learn", "e"]]]];
function ic(id, cls = "") { return `<svg class="i ${cls}" aria-hidden="true"><use href="#${id}"/></svg>`; }
function route() { const h = location.hash.replace(/^#\/?/, "").split("/"); return {page: h[0] || "workbench", id: h[1] ? decodeURIComponent(h[1]) : null}; }
function chrome(r) {
  const b = boundary(), m = S.mod, armed = m && m.armed;
  document.body.dataset.theme = S.theme; document.documentElement.dataset.theme = S.theme; document.body.dataset.preset = S.preset;
  document.body.classList.toggle("nav-c", S.navC); document.body.classList.toggle("bench-c", S.benchC);
  document.body.style.setProperty("--bench-w", S.benchW + "px");
  $("#top").innerHTML = `<div class="brand"><span class="mark">PL</span><span class="hide-s">Protocol Lab</span></div>
   <span class="projsw hide-s">${ic("i-project", "s")} P51 identity and bind</span>
   <span class="grow"></span>
   <div class="preset" role="group" aria-label="Workspace mode">${["learn", "workbench", "research"].map(x => `<button data-preset="${x}" aria-pressed="${S.preset === x}">${x[0].toUpperCase() + x.slice(1)}</button>`).join("")}</div>
   <button class="btn themebtn" id="themebtn" title="Switch theme (Shift+T)">${S.theme === "dark" ? "Light" : "Dark"}</button>
   <div class="run" aria-live="polite"><span class="st ${armed ? "rf" : S.run && S.run.active ? "rec" : "idle"}">${armed ? "Control armed" : S.run && S.run.active ? "Experiment active" : "Control disarmed"}</span>
   <button class="stopbtn" id="stop" ${armed || (S.run && S.run.active) ? "" : "disabled"} title="Sends STOP: ends computer control and reverts the module to the EdgeTX preset. It does not turn RF off.">${ic("i-stop", "s")}STOP CONTROL</button></div>`;
  $("#strip").className = "strip " + b.cls;
  $("#strip").innerHTML = `<span class="st sim">SIMULATED</span><b>${esc(b.k)}</b><span class="hide-s">${esc(b.t)}</span><span class="sp"></span>
   <span class="hide-s"><b>RF off:</b> EdgeTX External RF off, or radio power off</span>`;
  $("#nav").innerHTML = `<button class="btn collapse" id="navc" aria-expanded="${!S.navC}" title="Collapse navigation">${S.navC ? "»" : "«"}</button><div class="nav">` +
    NAV.map(([g, items]) => `<div class="grp ${items.every(x => x[3]) ? items[0][3] : ""}">${g}</div>` + items.map(([id, t, k, cls]) => `<a href="#/${id}" class="${cls || ""}" ${r.page === id ? 'aria-current="page"' : ""} title="${t} (g ${k})">${ic(ICON[id])}<span class="lbl">${t}</span><span class="hint"><span class="kbd">g</span><span class="kbd">${k}</span></span></a>`).join("")).join("") + `</div>`;
  $("#tabbar").innerHTML = [["overview", "Lab"], ["workbench", "Bench"], ["candidates", "Cands"], ["runs", "Results"], ["learn", "Learn"]]
    .map(([id, t]) => `<a href="#/${id}" ${r.page === id ? 'aria-current="page"' : ""}>${ic(ICON[id])}<span>${t}</span></a>`).join("");
  $("#stat").innerHTML = `<span>Primary: IRX4 Plus (MULTI) ${S.conn === "connected" ? "connected" : S.conn}</span><span>Optional instruments: ${S.optional ? "1 connected" : "none (not required)"}</span>
   <span>Clocks: module µs ≠ host time</span><span class="sp"></span><span>Prototype · simulated · no hardware</span>`;
  $("#bench").innerHTML = benchHtml();
}

/* ------------------------------------------------------------------ persistent bench panel */
function benchHtml() {
  const m = S.mod, fw = FIRMWARE[S.fwId], t = S.tx || {}, st = t.status, conn = S.conn === "connected";
  const src = (k) => `<span class="src ${k}">${{rep: "REPORTED", inf: "INFERRED", stale: "STALE", sim: "SIM", host: "HOST", op: "OPERATOR"}[k]}</span>`;
  const d = m ? derive([ROWS[m.act][0], 0, ROWS[m.act][1]]) : null;
  return `<section><h2>Safety <span class="sp"></span><button class="btn" id="benchc" style="min-height:22px;padding:0 6px" title="Collapse the bench panel. Control state and STOP stay in the top bar.">⇥</button></h2><dl class="kv">
   <dt>Computer control</dt><dd>${m && m.armed ? `<span class="st rf">ARMED</span> lease ${m.lease.toFixed(0)} s` : '<span class="st idle">disarmed</span>'}${conn && fw.control ? src("rep") : ""}</dd>
   <dt>Radio RF</dt><dd>governed by EdgeTX ${S.plog.length ? "· flight log active" + src("inf") : "· unknown" + src("inf")}</dd>
   <dt>Watchdogs</dt><dd>${fw.control ? "link 2 s, lease ≤120 s (firmware)" : "n/a (no control)"}</dd>
   <dt>Recovery</dt><dd>${S.conn === "lost" ? '<span class="st bad">reconnect, HELLO, read STATUS</span>' : t.unknown ? '<span class="st warn">read STATUS before acting</span>' : "none needed"}</dd></dl></section>
  <section><h2>Primary instrument</h2><dl class="kv">
   <dt>Role</dt><dd>stimulus + diagnostic log</dd><dt>Hardware</dt><dd>iRangeX IRX4 Plus (STM32F103CB)${src("op")}</dd>
   <dt>Serial</dt><dd>${conn ? "COM4 (SIMULATED)" : S.conn}</dd>
   <dt>Firmware</dt><dd>${esc(fw.label)} <span class="mono xs">${esc((fw.sha || "").slice(0, 8))}</span>${conn && t.fw ? src("rep") : src("host")}</dd>
   <dt>Review</dt><dd>${esc(fw.review)}</dd><dt>HW validated</dt><dd>no</dd>
   <dt>Capabilities</dt><dd>${t.caps ? (t.caps === "none" ? "logging only" : "presets RX00–RX09; PARAM unsupported") + src("rep") : "not discovered"}</dd></dl></section>
  <section><h2>Configuration</h2><dl class="kv">
   <dt>Protocol</dt><dd>SGF22 / F35 subtype ${st ? (st.opt === "2" ? "· option 2" : "") + src("rep") : src("inf")}</dd>
   <dt>Active preset</dt><dd>${m ? rxName(m.act) + ` <span class="mono xs">cfg ${cfgHash(m.act)}</span>` + (st ? src("rep") : src("stale")) : "—"}</dd>
   <dt>Identity</dt><dd>${d ? `<span class="mono">${d.identHex}</span> crc ${d.crcHex}` + (lastIdent() ? src("rep") : src("inf")) : "—"}</dd>
   <dt>Hops</dt><dd>${d ? d.hops.join(", ") + (lastIdent() ? src("rep") : src("inf")) : "—"}</dd>
   <dt>EdgeTX RX</dt><dd>${m ? rxName(m.edgetx) + (st ? src("rep") : src("inf")) : "—"}</dd></dl></section>
  <section><h2>Recording</h2><dl class="kv">
   <dt>Diagnostic log</dt><dd>${S.run && S.run.active ? '<span class="st rec">recording</span>' : conn ? "connected, not recording" : "—"}</dd>
   <dt>Experiment</dt><dd>${S.run ? esc(S.run.cand) + (S.run.active ? " · active" : " · stopped") : "none"}</dd>
   <dt>Integrity</dt><dd>${S.run ? "0 dropped · SESSION markers complete" + src("sim") : "—"}</dd>
   <dt>Clock domains</dt><dd>module micros() · host monotonic · not synchronised</dd></dl></section>
  <section><h2>Optional instruments</h2>${S.optional ? `<dl class="kv"><dt>INS (Sonoff)</dt><dd>receive-only · own clock${src("sim")}</dd><dt>Adds</dt><dd>independent on-air observation</dd></dl>` :
   `<p class="optional">None connected. Not required for any core workflow. Connecting one adds independent RF observation lanes.</p>`}</section>`;
}

/* ------------------------------------------------------------------ views */
const V = {};
const page = (title, lead, act = "", crumbs = "") => `${crumbs ? `<div class="crumbs">${crumbs}</div>` : ""}<div class="ph"><div><h1>${title}</h1>${lead ? `<p class="lead">${lead}</p>` : ""}</div><div class="pact">${act}</div></div>`;
const learn = t => `<div class="callout learn p-learn" style="margin-bottom:10px"><b>Learn:</b> ${t}</div>`;
const capBadge = s => `<span class="cap ${s.level}" title="${esc(s.text)}">${{preset: "VIA PRESET", "preset-edgetx": "VIA EDGETX RX", fixed: "FIXED (R2)", planned: "PLANNED"}[s.level]}</span>`;
const ov = v => `<span class="ov ${{yes: "yes", no: "no", na: "na", unk: "unk"}[v] || "unk"}">${{yes: "OBSERVED", no: "NOT OBSERVED", na: "NOT APPLICABLE", unk: "NOT RECORDED"}[v] || v}</span>`;

V.overview = () => {
  const done = QUEUE.filter(q => q.st === "done").length;
  return page("Laboratory overview", "One module is the standard bench. Everything below works with it alone.") +
  `<div class="cols c4" style="margin-bottom:10px">${[["Primary instrument", S.conn === "connected" ? "connected" : "not connected"], ["Candidates", CANDS.length], ["Queue", `${done}/${QUEUE.length} run`], ["Optional instruments", S.optional ? "1" : "none"]]
    .map(([k, v]) => `<div class="stat-tile"><div class="k">${k}</div><div class="v">${v}</div></div>`).join("")}</div>
  <div class="cols c21"><div><div class="pane"><h2 class="sec">Next action</h2>
   <p class="sm">Continue <b>${esc(cand(S.sel).name)}</b> in the Workbench. <a href="#/workbench">Open Workbench →</a></p>
   <p class="xs mut">Shortest path to the first GUI-configured candidate bench test: preset candidates RX00–RX09 over protocol 1, once USBCTL3 is accepted and the bench steps are authorised. Custom identities need PARAM (firmware).</p></div>
   <div class="pane"><h2 class="sec">Recent results</h2><table class="t"><thead><tr><th>Run</th><th>Candidate</th><th>Verdict (p51_decide)</th><th></th></tr></thead><tbody>
   ${Object.entries(RUNS).map(([id, r]) => `<tr data-go="#/runs/${id}"><td class="mono">${id}</td><td>${esc(cand(r.cand).name)}</td><td class="mono xs">${r.verdict}</td><td><span class="st sim">SIMULATED</span></td></tr>`).join("")}</tbody></table></div></div>
   <div><div class="pane"><h2 class="sec">Safety posture</h2><dl class="kv"><dt>Computer control</dt><dd>${S.mod && S.mod.armed ? "armed" : "disarmed"}</dd><dt>STOP CONTROL</dt><dd>ends control, reverts to EdgeTX</dd><dt>RF off</dt><dd>EdgeTX or radio power</dd>
   <dt>Firmware</dt><dd>${esc(FIRMWARE[S.fwId].label)} · ${esc(FIRMWARE[S.fwId].review)}</dd></dl></div>
   <div class="pane"><h2 class="sec">Not on the critical path</h2><p class="sm">Two-receiver alignment is optional research. Its last candidate failed independent acceptance; no result from it is evidence and it triggers no action. <a href="#/alignment" class="p-research">Details</a></p></div></div></div>`;
};

/* Workbench: the active experiment pipeline */
const STAGES = [["connect", "Connect"], ["firmware", "Firmware"], ["caps", "Capabilities"], ["candidate", "Candidate"], ["validate", "Validate"], ["arm", "Authorize"],
  ["apply", "Apply"], ["readback", "Readback"], ["run", "Run"], ["record", "Record"], ["compare", "Compare"], ["next", "Next"]];
function stageState() {
  const t = S.tx || {}, c = S.conn === "connected", fw = FIRMWARE[S.fwId];
  const done = {connect: c || S.conn === "lost", firmware: !!t.fw, caps: !!t.caps, candidate: !!t.staged, validate: !!t.validated, arm: !!(S.mod && S.mod.armed) || !!t.verified,
    apply: !!t.applied, readback: !!t.verified, run: !!(S.run && S.run.stopped), record: !!(S.run && S.run.recorded), compare: false, next: false};
  let cur = STAGES.find(([k]) => !done[k]); cur = cur ? cur[0] : "next";
  const blocked = {apply: t.validation && !t.validation.apply.ok, readback: t.mismatch};
  return {done, cur: S.stage || cur, blocked};
}
V.workbench = () => {
  const ss = stageState(), c = cand(S.sel), v = validate(c, S.fwId), t = S.tx || {}, fw = FIRMWARE[S.fwId];
  const pipe = `<div class="pipe" role="list" aria-label="Experiment pipeline">${STAGES.map(([k, l], i) => `<div role="listitem" class="s ${ss.done[k] ? "done" : ""} ${ss.cur === k ? "cur" : ""} ${ss.blocked[k] ? "blocked" : ""}" data-stage="${k}" tabindex="0"><span class="mono">${i + 1}</span><b>${l}</b>${ss.done[k] ? "done" : ss.blocked[k] ? "blocked" : ""}</div>`).join("")}</div>`;
  const queue = `<div class="pane queue"><h2 class="sec">Candidate queue</h2>${QUEUE.map((q, i) => { const cc = cand(q.id), vv = validate(cc, S.fwId);
    return `<div class="q ${q.id === S.sel ? "sel" : ""}" data-sel="${q.id}"><span class="n">${i + 1}</span><span><b>${esc(cc.id)}</b> ${esc(cc.name)}<br><span class="xs mut">${vv.apply.ok ? (vv.apply.how === "preset" ? "USB preset " : "EdgeTX ") + rxName(vv.apply.rx) : "needs firmware change"}</span></span>
    <span class="st ${{done: "ok", active: "info", queued: "idle", blocked: "warn", skipped: "idle", failed: "bad"}[q.st]}">${q.st}</span></div>`; }).join("")}
    <div class="row" style="margin-top:8px"><button class="btn" data-q="pause">Pause</button><button class="btn" data-q="skip">Skip</button><button class="btn" data-q="retry">Retry</button><a class="btn" href="#/candidates">Edit…</a></div>
    <p class="xs mut">Failed and inconclusive candidates stay in the queue history; nothing is deleted.</p></div>`;
  return page("Experiment Workbench", `Candidate <b>${esc(c.id)}</b> · ${esc(c.name)}`, `<a class="btn" href="#/capture">Live capture</a><a class="btn" href="#/runs">Results</a>`) +
    learn("Work left to right. Each stage shows what the computer asked for and what the module reported. A stage only turns green when the module's own reply proves it.") +
    pipe + `<div class="wb">${queue}<div>${stagePanel(ss.cur, c, v)}
    <div class="pane"><h2 class="sec">Requested by host vs reported by module</h2>${reqDev(c, v)}</div>
    <div class="pane p-research"><h2 class="sec">Transaction log (protocol 1, verbatim)</h2><div class="txlog" id="txlog">${S.log.map(l => `<div class="${l.k}">${esc(l.t)}</div>`).join("") || '<span class="mut">No traffic yet.</span>'}</div></div>
    <div class="pane p-research"><h2 class="sec">Simulate a fault (prototype only)</h2><div class="row">${Object.entries(FAULTS).map(([k, [l]]) => `<button class="btn" data-fault="${k}" ${S.mod ? "" : "disabled"}>${l}</button>`).join("")}</div></div>
    </div></div>`;
};
function reqDev(c, v) {
  const t = S.tx || {}, st = t.status || {}, ic2 = t.idCheck, rx = v.rx >= 0 ? rxName(v.rx) : "—";
  const cell = (a, b) => b === undefined || b === null || b === "" ? `<td class="un">not yet reported</td>` : `<td class="${String(a) === String(b) ? "eq" : "ne"}">${esc(b)}${String(a) === String(b) ? " ✔" : " ✖ differs"}</td>`;
  const d = v.rx >= 0 ? derive([ROWS[v.rx][0], 0, ROWS[v.rx][1]]) : null;
  const id = ic2 && ic2.id;
  return `<table class="reqdev"><thead><tr><th>Field</th><th>Requested (host)</th><th>Reported (module)</th><th>Source</th></tr></thead><tbody>
   <tr><td>Preset</td><td>${rx}</td>${cell(rx, st.act)}<td class="xs mut">STATUS act</td></tr>
   <tr><td>Effective</td><td>${rx}</td>${cell(rx, st.eff)}<td class="xs mut">STATUS eff</td></tr>
   <tr><td>Restart pending</td><td>0</td>${cell("0", st.rst)}<td class="xs mut">STATUS rst</td></tr>
   ${FIRMWARE[S.fwId].stg ? `<tr><td>Staged</td><td>--</td>${cell("--", st.stg)}<td class="xs mut">STATUS stg (c4)</td></tr>` : ""}
   <tr><td>Config hash</td><td class="mono">${v.rx >= 0 ? cfgHash(v.rx) : "—"}</td>${cell(v.rx >= 0 ? cfgHash(v.rx) : "", t.applied && S.mod ? cfgHash(S.mod.act) : null)}<td class="xs mut">Z reply cfg=</td></tr>
   <tr><td>Identity</td><td class="mono">${d ? d.identHex : "—"}</td>${cell(d ? d.identHex : "", id ? id.id.toString(16).toUpperCase().padStart(6, "0") : null)}<td class="xs mut">IDENT log record</td></tr>
   <tr><td>CRC</td><td class="mono">${d ? d.crcHex : "—"}</td>${cell(d ? d.crcHex : "", id ? D.hex2(id.crc) : null)}<td class="xs mut">IDENT log record</td></tr>
   <tr><td>Hops</td><td class="mono">${d ? d.hops.join(",") : "—"}</td>${cell(d ? d.hops.join(",") : "", id ? [24, 16, 8, 0].map(s => (id.hops >>> s) & 255).join(",") : null)}<td class="xs mut">IDENT log record</td></tr>
   </tbody></table><p class="xs mut">Apply state (BR-3, p51ctl_link.control_state): <b>${t.unknown ? "unknown" : ic2 && ic2.stOk ? "confirmed" : t.applied ? "acknowledged" : t.refused ? "refused" : t.pending ? "requested" : "not attempted"}</b>${ic2 ? ` · identity check (IDENT vs candidate): <b>${ic2.idOk ? "match" : "MISMATCH"}</b>` : ""}. An APPLIED reply alone is "acknowledged", never "confirmed"; "confirmed" needs STATUS act = eff = requested with no restart pending, and the run additionally needs the IDENT match.</p>`;
}
function stagePanel(k, c, v) {
  const t = S.tx || {}, fw = FIRMWARE[S.fwId], m = S.mod;
  const P = (h, body) => `<div class="pane"><h2 class="sec">${h}</h2>${body}</div>`;
  if (k === "connect") return P("1 · Connect the primary instrument", `<p class="sm">Choose the firmware image the simulated module runs, then open the port. Discovery reads HELLO, CAPS, VERBS and STATUS. It sends nothing that changes the module.</p>
    <div class="row"><label class="sm">Simulated firmware <select class="f" id="fwsel">${Object.values(FIRMWARE).filter(f => f.id !== "P2").map(f => `<option value="${f.id}" ${f.id === S.fwId ? "selected" : ""}>${esc(f.label)} · ${esc(f.review)}</option>`).join("")}</select></label>
    <button class="btn pri" id="connect" ${S.conn === "connected" ? "disabled" : ""}>Open port and discover</button>${S.conn !== "disconnected" ? '<button class="btn" id="disconnect">Close port</button>' : ""}</div>
    ${fw.refuse ? `<p class="callout rf">${esc(fw.label)}: ${esc(fw.refuse)}. The host refuses to arm it.</p>` : ""}`);
  if (k === "firmware" || k === "caps") return P("2–3 · Firmware and capabilities", `<dl class="kv"><dt>Firmware id</dt><dd>${t.fw ? esc(t.fw.fw || "(logger only)") : "—"}</dd><dt>Image</dt><dd class="mono xs">${esc(fw.sha || "")}</dd>
    <dt>Review status</dt><dd>${esc(fw.review)}</dd><dt>CAPS</dt><dd class="mono xs">${esc(t.caps || "—")}</dd><dt>VERBS</dt><dd class="mono xs">${esc(t.verbs || "—")}</dd>
    <dt>PARAM probe</dt><dd>${fw.control ? "UNSUPPORTED (reserved in protocol 1)" : "n/a"}</dd></dl>
    <p class="sm">What this means for candidates: <b>${fw.control ? "any candidate equal to one of the 10 preset rows can be applied over USB; anything else is shown but cannot be applied." : "presets are selected with the EdgeTX receiver number; the app records and analyses."}</b></p>
    <button class="btn pri" data-stage-go="candidate">Continue</button>`);
  if (k === "candidate") return P("4 · Stage the candidate", `<p class="sm"><b>${esc(c.id)}</b> ${esc(c.name)} <a href="#/candidates/${c.id}">edit</a></p>${candSummary(c, v)}
    <button class="btn pri" id="stagec">Stage this candidate</button>`);
  if (k === "validate") return P("5 · Validate", `${valHtml(v)}<button class="btn pri" id="validatec">Validate against ${esc(fw.label)}</button>`);
  if (k === "arm") {
    if (!fw.control) return P("6 · Radio-selected run", radioGuide(v));
    return P("6 · Authorize computer control (per run)", `<p class="sm">ARM needs Option 2 at the radio, autobind off${fw.stg ? " (enforced by c4)" : " (bench precondition)"}, and the four physical confirmations. The server verifies the same keys. Nothing is pre-ticked and nothing is remembered between runs.</p>
     <div class="row"><button class="btn pri" id="armdlg" ${t.validated ? "" : "disabled"}>Review and authorize…</button>${t.validated ? "" : '<span class="xs mut">Validate first.</span>'}</div>
     <div class="vend" style="margin-top:8px" id="armguide"></div>`);
  }
  if (k === "apply") return P("7 · Apply", v.apply.how === "preset" ? `<p class="sm">Sends SET preset ${rxName(v.rx)} → VALIDATE → APPLY ${cfgHash(v.rx)}. The change takes effect only at the next protocol restart (commit point). A revocation before that point means 0 restarts.</p>
     <button class="btn pri" id="applyc" ${m && m.armed ? "" : "disabled"}>Apply</button> ${t.refused ? `<span class="st bad">refused: ${esc(t.refused)}</span>` : ""}` : `<p class="callout rf">${esc(v.apply.text)}</p>`);
  if (k === "readback") return P("8 · Verify readback", `<p class="sm">Reads STATUS (act, eff, rst${fw.stg ? ", stg" : ""}) and compares the IDENT record the firmware logged at the restart with the identity, CRC and hops derived from the candidate.</p>
     <button class="btn pri" id="readc" ${t.applied ? "" : "disabled"}>Read back</button>
     ${t.mismatch ? `<p class="callout rf"><b>Readback mismatch.</b> ${t.idCheck && !t.idCheck.stOk ? "STATUS does not show the preset in effect." : "The identity the firmware logged differs from the candidate."} The run is blocked. Stop control and recover.</p>` : ""}
     ${t.verified ? '<p class="st ok">Readback verified: STATUS and IDENT both match.</p>' : ""}`);
  if (k === "run") return P("9 · Run the controlled experiment", `${S.run && S.run.active ? `<p><span class="st rec">Experiment active</span> candidate ${esc(S.run.cand)} · <a href="#/capture">open live capture</a></p>` : ""}
     <p class="sm">This run type is <b>flight start without bind</b>: protocol 1 never binds, so the applied identity goes straight to flight packets. Bind tests are radio-initiated (EdgeTX receiver number).</p>
     <div class="vend" id="obsguide"></div>
     <div class="row" style="margin-top:8px"><button class="btn pri" id="runc" ${t.verified && !(S.run && S.run.active) ? "" : "disabled"}>Start recording</button><button class="btn" id="stopc" ${S.run && S.run.active ? "" : "disabled"}>Stop control and finish</button></div>
     <div class="p-work p-research" style="margin-top:8px"><h2 class="sec">Operator observations</h2>${["Physical binding confirmed", "Control response (surfaces/motor)"].map((q, i) => `<div class="row sm">${q}: ${["yes", "no", "not checked"].map(a => `<label><input type="radio" name="o${i}"> ${a}</label>`).join(" ")}</div>`).join("")}</div>`);
  if (k === "record") return P("10 · Record evidence", evidenceHtml(c) + `<button class="btn pri" id="recc" ${S.run && S.run.stopped ? "" : "disabled"}>Seal evidence package</button>`);
  return P("11–12 · Compare and choose the next candidate", `<p class="sm">Compare outcomes, then continue with the next queued candidate. <a href="#/compare">Open comparison</a></p><button class="btn pri" id="nextc">Next candidate</button>`);
}
function candSummary(c, v) {
  const rx = v.rx, d = derive(String(c.values.bind_identity).match(/../g).map(h => parseInt(h, 16)));
  return `<dl class="kv"><dt>Bind identity</dt><dd class="mono">${esc(c.values.bind_identity)} → address ${d.address}</dd><dt>Hop row / order</dt><dd>${d.row} · ${d.orderName} · channels ${d.hops.join(", ")}</dd>
   <dt>Realised by</dt><dd>${v.apply.ok ? (v.apply.how === "preset" ? "USB preset " : "EdgeTX receiver number ") + rxName(rx) : '<span class="st warn">no preset; needs firmware change</span>'}</dd>
   <dt>Questions</dt><dd>${c.hyp.map(h => `<span class="chip">${h}</span>`).join("")}</dd></dl>`;
}
function valHtml(v) {
  return `${v.errs.length ? `<ul class="sm">${v.errs.map(e => `<li class="st bad" style="margin:2px 0">${esc(e.text)}</li>`).join("")}</ul>` : '<p class="st ok">No range or compatibility errors.</p>'}
   ${v.warns.map(w => `<p class="st warn" style="margin:2px 0">${esc(w.text)}</p>`).join("")}<p class="sm"><b>Applicability:</b> ${esc(v.apply.text)}</p>`;
}
function radioGuide(v) {
  return `<p class="sm">Logger-only firmware: select the preset at the radio. The app records the diagnostic log read-only and checks the IDENT record.</p><div class="vend" id="radioguide"></div>`;
}
function evidenceHtml(c) {
  const fw = FIRMWARE[S.fwId];
  return `<table class="t"><tbody>${[["Firmware image", `${fw.label} sha256 ${(fw.sha || "").slice(0, 16)}…`, "file hash"], ["Firmware source", "hopdiag-usb-audit/fw/control4-src @ takeover d1b3e9a", "repository"],
    ["Instrument", "IRX4 Plus, primary, COM4", "operator + USB"], ["Candidate", `${c.id} rev ${c.rev.length} (JSON, canonical)`, "host"], ["Readback", "STATUS + IDENT lines (verbatim)", "module"],
    ["Transmitter config (BR-1)", "Q X7 · mode 2 · AETR · module label", "operator, per collection"], ["Raw capture", "usb.raw sha256 (immutable)", "module bytes"],
    ["Analysis", "p51_decide summarise() at commit; versioned separately", "derived"], ["Operator observations", "answers + free text", "operator"],
    ["Known limitations", "single instrument: no independent on-air observation", "design"]].map(r => `<tr><td>${r[0]}</td><td class="sm">${r[1]}</td><td class="xs mut">${r[2]}</td></tr>`).join("")}</tbody></table>`;
}

/* Candidate list and editor */
V.candidates = id => {
  if (id) return candEditor(cand(id));
  return page("Identity candidates", "Arbitrary candidates are allowed. The editor shows which ones the connected firmware can actually apply.", `<button class="btn pri" id="newcand">New from preset…</button><button class="btn">Import JSON</button><button class="btn">Export JSON</button>`) +
    learn("A candidate is a full set of parameters. Most start as a copy of one of the 10 presets. Changing a field the firmware cannot set is allowed, but such a candidate cannot run until the firmware supports it.") +
    `<div class="pane"><table class="t"><thead><tr><th>ID</th><th>Name</th><th>Identity</th><th>Hop row</th><th>Base</th><th>Applicable on ${esc(FIRMWARE[S.fwId].label)}</th><th>Provenance</th></tr></thead><tbody>
    ${CANDS.map(c => { const v = validate(c, S.fwId), d = derive(c.values.bind_identity.match(/../g).map(h => parseInt(h, 16)));
      return `<tr data-go="#/candidates/${c.id}"><td class="mono">${c.id}</td><td>${esc(c.name)}</td><td class="mono">${c.values.bind_identity}</td><td>${d.row}</td><td>${rxName(c.base)}</td>
      <td>${v.apply.ok ? `<span class="st ok">${v.apply.how === "preset" ? "USB" : "EdgeTX"} ${rxName(v.rx)}</span>` : '<span class="st warn">needs firmware</span>'}</td><td><span class="pv ${c.prov}">${c.prov.toUpperCase()}</span></td></tr>`; }).join("")}</tbody></table></div>`;
};
function candEditor(c) {
  const v = validate(c, S.fwId), base = defaultsOf(c.base), groups = [...new Set(PARAMS.map(p => p.group))];
  const d = derive(/^[0-9A-F]{6}$/.test(c.values.bind_identity) ? c.values.bind_identity.match(/../g).map(h => parseInt(h, 16)) : [0, 0, 0]);
  return page(`${c.id} · ${esc(c.name)}`, `Base preset ${rxName(c.base)} · capability shown for <b>${esc(FIRMWARE[S.fwId].label)}</b>`,
    `<button class="btn" id="dup">Duplicate</button><button class="btn" id="reset">Reset to ${rxName(c.base)}</button><button class="btn">Export</button><a class="btn pri" href="#/workbench" data-sel="${c.id}">Use in Workbench</a>`, '<a href="#/candidates">Candidates</a>') +
  `<div class="cols c21"><div class="pane"><div class="row" style="margin-bottom:6px"><label class="sm">Capability view <select class="f" id="capfw">${Object.values(FIRMWARE).filter(f => f.id !== "c1").map(f => `<option value="${f.id}" ${f.id === S.fwId ? "selected" : ""}>${esc(f.label)}</option>`).join("")}</select></label>
    <span class="xs mut">Fields come from PARAMETER_ROADMAP.json; a field is only editable-to-apply when CAPS reports it.</span></div>
   ${groups.map(g => `<h2 class="sec" style="margin-top:10px">${g}</h2>` + PARAMS.filter(p => p.group === g).map(p => { const s = D.paramSupport(S.fwId, p), chg = String(base[p.key]) !== String(c.values[p.key]), err = v.errs.find(e => e.key === p.key);
     return `<div class="field ${chg ? "chg" : ""} ${err ? "err" : ""}"><label for="f-${p.key}">${p.label}${p.unit ? ` (${p.unit})` : ""}<br><span class="mono xs mut">${p.key}</span></label>
      <input class="f mono" id="f-${p.key}" data-pkey="${p.key}" value="${esc(c.values[p.key])}" aria-describedby="h-${p.key}">
      <div class="help" id="h-${p.key}">${capBadge(s)} ${p.type === "hex6" ? p.fmt : `range ${p.min}–${p.max}`} · ${rxName(c.base)} value <b class="mono">${base[p.key]}</b>${chg ? " · <b>manual override</b>" : ""}${p.note ? `<br>${esc(p.note)}` : ""}${err ? `<br><span class="st bad">${esc(err.text)}</span>` : ""}</div></div>`; }).join("")).join("")}</div>
   <div><div class="pane"><h2 class="sec">Derived (firmware algorithm)</h2><dl class="kv"><dt>Flight address</dt><dd class="mono">${d.address}</dd><dt>CRC8 (poly 07)</dt><dd class="mono">${d.crcHex}</dd>
    <dt>Hop row</dt><dd>${d.row} = (${c.values.bind_identity.match(/../g).join("+")}) mod 5</dd><dt>Hop order</dt><dd>${d.order} · ${d.orderName}</dd><dt>Channels</dt><dd class="mono">${d.hops.join(", ")}</dd>
    <dt>IDENT expected</dt><dd class="mono xs">${d.identField},${d.crc},${d.hopsField}</dd></dl><p class="xs mut">Computed from SGF22_nrf24l01.ino; checked against fixture IDENT for RX01. The module's IDENT record is the authority.</p></div>
   <div class="pane"><h2 class="sec">Validation</h2>${valHtml(v)}</div>
   <div class="pane"><h2 class="sec">Questions</h2>${c.hyp.map(h => `<p class="sm"><span class="chip">${h}</span>${esc(QUESTIONS[h])}</p>`).join("")}</div>
   <div class="pane"><h2 class="sec">Revision history</h2>${c.rev.map(r => `<p class="xs"><b>r${r.r}</b> ${r.t} · ${esc(r.who)} · ${esc(r.what)}</p>`).join("")}<p class="xs mut">Provenance: <span class="pv ${c.prov}">${c.prov.toUpperCase()}</span> ${c.src ? esc(c.src) : ""}</p></div></div></div>`;
}

V.compare = () => {
  const cs = S.cmpIds.map(cand);
  return page("Compare candidates", "Only the parameters that differ are highlighted. Outcomes keep their full observation sets; there is no pass/fail column.") +
  `<div class="pane"><table class="t cmp"><thead><tr><th>Parameter</th>${cs.map(c => `<th>${c.id}<br><span class="xs mut" style="text-transform:none">${esc(c.name)}</span></th>`).join("")}</tr></thead><tbody>
   ${PARAMS.map(p => { const vals = cs.map(c => String(c.values[p.key])); const diff = new Set(vals).size > 1; return `<tr><td>${p.label}</td>${vals.map(x => `<td class="mono ${diff ? "diff" : ""}">${esc(x)}</td>`).join("")}</tr>`; }).join("")}
   <tr><td>Hop row · channels</td>${cs.map(c => { const d = derive(c.values.bind_identity.match(/../g).map(h => parseInt(h, 16))); return `<td class="mono">${d.row} · ${d.hops.join(",")}</td>`; }).join("")}</tr>
   <tr><td><b>Applicable (${esc(FIRMWARE[S.fwId].label)})</b></td>${cs.map(c => { const v = validate(c, S.fwId); return `<td>${v.apply.ok ? `<span class="st ok">${rxName(v.rx)}</span>` : '<span class="st warn">needs firmware</span>'}</td>`; }).join("")}</tr>
   </tbody></table></div>
   <div class="pane"><h2 class="sec">Outcomes</h2><table class="t"><thead><tr><th>Observation</th>${cs.map(c => `<th>${c.id}</th>`).join("")}</tr></thead><tbody>
   ${OBS.map(([k, l]) => `<tr><td>${l}</td>${cs.map(c => { const r = Object.values(RUNS).find(x => x.cand === c.id); return `<td>${r ? ov(r.obs[k]) : '<span class="xs mut">not run</span>'}</td>`; }).join("")}</tr>`).join("")}
   </tbody></table><p class="xs mut">Run results here are SIMULATED.</p></div>`;
};
const OBS = [["applied", "Configuration applied (APPLIED reply)"], ["readback", "Readback verified (STATUS + IDENT)"], ["acq", "Acquisition activity (A0/ACK)"], ["conf", "Confirmation activity (A1/replies)"],
  ["op", "Operational RF replies (OP_REPLY)"], ["bindop", "Physical binding confirmed by operator"], ["ctlop", "Control response confirmed by operator"], ["telem", "Telemetry observed"],
  ["aborted", "Experiment aborted"], ["incomplete", "Evidence incomplete"], ["inconcl", "Result inconclusive"]];

V.runs = id => {
  if (!id) return page("Results", "Every run keeps its complete observation set, verdict and what the verdict cannot establish.") + `<div class="pane"><table class="t"><thead><tr><th>Run</th><th>Candidate</th><th>Type</th><th>Verdict</th><th></th></tr></thead><tbody>
    ${Object.entries(RUNS).map(([k, r]) => `<tr data-go="#/runs/${k}"><td class="mono">${k}</td><td>${esc(cand(r.cand).name)}</td><td>flight start (no bind)</td><td class="mono xs">${r.verdict}</td><td><span class="st sim">SIMULATED</span></td></tr>`).join("")}</tbody></table></div>`;
  const r = RUNS[id], c = cand(r.cand), cav = VERDICTS[r.verdict] || [];
  return page(`Run ${id}`, `${esc(c.name)} · ${esc(FIRMWARE[r.fw].label)}`, `<button class="btn">Export evidence package</button>`, '<a href="#/runs">Results</a>') +
  `<div class="callout sim" style="margin-bottom:10px">SIMULATED run. Counts and observations are invented to show the layout; verdict names and caveats are the real p51_decide vocabulary.</div>
  <div class="cols c21"><div><div class="pane"><h2 class="sec">Observations</h2><table class="obs"><tbody>${OBS.map(([k, l]) => `<tr><td>${l}</td><td>${ov(r.obs[k])}</td><td class="xs mut">${{applied: "Z reply", readback: "STATUS + IDENT", acq: "firmware log", conf: "firmware log", op: "firmware log", bindop: "operator", ctlop: "operator", telem: "no decoder on this path", aborted: "host", incomplete: "recorder", inconcl: "analysis"}[k]}</td></tr>`).join("")}</tbody></table></div>
   <div class="pane"><h2 class="sec">Verdict (p51_decide)</h2><p class="mono">${r.verdict}</p><h2 class="sec">This verdict does not establish</h2>${cav.length ? `<ul class="sm">${cav.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : '<p class="sm mut">No listed caveats. That does not make it conclusive: see the observations.</p>'}
   <p class="xs mut">RF activity, TX_DS, an ACK or a receiver reply alone never count as successful binding.</p></div></div>
   <div><div class="pane"><h2 class="sec">Evidence</h2>${evidenceHtml(c)}</div><div class="pane"><h2 class="sec">Operator note</h2><p class="sm">${esc(r.note)}</p></div></div></div>`;
};

V.capture = () => {
  const active = S.run && S.run.active, t = active ? (performance.now() - S.run.t0) / 1000 : 0;
  const lane = (name, cls, every, phase, mark) => { let rects = ""; if (active) for (let x = 0; x < 1000; x += every) if ((x / every + phase) % 3 !== 2) rects += `<rect class="${cls}" x="${(x + t * 60) % 1000}" y="8" width="3" height="18"/>`;
    return `<div class="lane"><div class="ln">${name}</div><svg viewBox="0 0 1000 34" preserveAspectRatio="none">${rects}${mark && active ? `<line class="mk" x1="${mark}" x2="${mark}" y1="0" y2="34"/>` : ""}</svg></div>`; };
  return page("Live capture", "One instrument is enough: the module's diagnostic log is the primary evidence stream. Optional instruments add independent lanes.") +
  `${!active ? '<div class="callout" style="margin-bottom:10px">No experiment is running. Start one from the Workbench (stage 9) to see the live view.</div>' : ""}
  <div class="pane plot"><div class="ruler"><span></span><span>last 2 s · module clock (micros), not host time</span></div><div class="lanes traces">
   ${lane("Control (Z) · host", "ev2", 180, 0, 520)}${lane("FLIGHT packets (log)", "ev", 16, 0)}${lane("OP_REPLY (log)", "ev3", 48, 1)}<div class="lane"><div class="ln">LOG_OVERFLOW</div><div class="nm">none in this window</div></div>
   ${S.optional ? lane("INS Sonoff · own clock", "ev2", 32, 0) : `<div class="lane"><div class="ln">Optional instrument</div><div class="nm">not connected · not required · would add independent on-air observation</div></div>`}</div></div>
  <div class="cols c3" style="margin-top:10px"><div class="pane"><h2 class="sec">Recorder health</h2><dl class="kv"><dt>Bytes</dt><dd>${active ? (t * 3100).toFixed(0) : 0}</dd><dt>Dropped records</dt><dd>0</dd><dt>SESSION markers</dt><dd>complete</dd><dt>Checksum errors</dt><dd>0</dd></dl></div>
   <div class="pane"><h2 class="sec">Markers</h2><p class="sm">◇ config snapshot ${S.tx && S.tx.status ? rxName(S.mod.act) + " " + cfgHash(S.mod.act) : "—"}<br>◇ experiment start<br><input class="f" placeholder="Add an operator annotation…" style="width:100%"></p></div>
   <div class="pane p-research"><h2 class="sec">Decoded / raw</h2><div class="txlog">${S.plog.slice(-8).map(l => `<div class="p">${esc(l)}</div>`).join("") || "—"}</div></div></div>
  <div class="pane" style="margin-top:10px"><h2 class="sec">Channel occupancy (from the module's own hop list)</h2><p class="sm mono">${S.mod ? derive([ROWS[S.mod.act][0], 0, ROWS[S.mod.act][1]]).hops.map(h => `ch ${h}`).join(" · ") : "—"}</p><p class="xs mut">The module logs what it intended to transmit. Without an optional independent receiver, on-air transmission is not independently verified. This is stated on every result.</p></div>`;
};

V.alignment = () => page("Multi-instrument research (optional)", "Not required for any core workflow. Shown only when two receive-only instruments are connected.") +
  `<div class="callout rf" style="margin-bottom:10px"><b>Alignment candidate REJECTED by independent acceptance.</b> No alignment result is evidence, none appears as a synchronised timeline, and none authorises an automatic action. The research is preserved on its branches.</div>
  <div class="pane"><h2 class="sec">Presentation design (specimen values, SIMULATED)</h2><div class="tiles">
   ${[["Status", "CONDITIONAL", "lim"], ["Clock offset", "±? µs · uncertainty from declared inputs", "lim"], ["Drift", "interval only, no point estimate", ""], ["Valid where", "anchored intervals only; gaps not covered", "lim"],
     ["Uncovered gaps", "listed, never interpolated", "lim"], ["Competing alignments", "2 clusters", "lim"], ["Transmission identity", "NOT established (same bytes ≠ same transmission)", "no"], ["Alias exclusion", "partial", "lim"],
     ["Unvalidated assumptions", "timestamp error, drift bound", "lim"], ["Hardware calibration", "NOT performed", "no"], ["Automatic retune", "NEVER authorised", "no"], ["Acceptance", "REJECTED", "no"]]
     .map(([k, v, c]) => `<div class="tile ${c}"><div class="k">${k}</div><div class="v">${v}</div></div>`).join("")}</div>
   <p class="xs mut">Every limitation tile is always visible; nothing is folded into technical notes. Two receivers are drawn on separate lanes with separate clocks unless alignment is accepted.</p></div>
  <div class="pane"><h2 class="sec">What genuinely needs a second instrument</h2><ul class="sm"><li>Independent on-air confirmation of what the module transmitted (not just what it logged).</li><li>Observing a stock transmitter and its aircraft at the same time as the module transmits.</li><li>Cross-receiver timing studies.</li></ul><p class="sm">Everything else (candidates, apply, readback, bind tests, recording, comparison, analysis) runs on one module.</p></div>`;

V.hardware = () => page("Instruments", "Discovered instruments and their actual capabilities. Missing optional equipment is not an error.") +
  `<div class="pane"><table class="t"><thead><tr><th>Instrument</th><th>Role</th><th>Firmware</th><th>Capabilities (discovered)</th><th>Status</th></tr></thead><tbody>
   <tr><td>IRX4 Plus (MULTI)</td><td>primary: stimulus + diagnostic log</td><td>${esc(FIRMWARE[S.fwId].label)}</td><td class="sm">${S.tx && S.tx.caps ? esc(S.tx.caps) : "discover by connecting"}</td><td>${S.conn === "connected" ? '<span class="st ok">connected</span>' : '<span class="st idle">not connected</span>'}</td></tr>
   ${S.optional ? '<tr><td>Sonoff dongle</td><td>optional: independent receive</td><td>receive-only</td><td class="sm">listen on one channel; own clock</td><td><span class="st sim">SIMULATED</span></td></tr>' : `<tr><td colspan="5" class="sm mut">No optional instruments. <span class="notreq">Optional: a receive-only instrument adds independent RF lanes.</span></td></tr>`}
  </tbody></table></div>`;
V.firmware = () => page("Firmware", "Images by hash with review status. This application never flashes.") +
  `<div class="pane"><table class="t"><thead><tr><th>Image</th><th>fw id</th><th>SHA-256</th><th>Review</th><th>USB control</th></tr></thead><tbody>
  ${Object.values(FIRMWARE).map(f => `<tr><td>${esc(f.label)}</td><td class="mono">${esc(f.fw || "—")}</td><td class="mono xs">${esc((f.sha || "—").slice(0, 16))}${f.sha ? "…" : ""}</td><td>${f.planned ? '<span class="st sim">planned</span>' : `<span class="st ${/accept|candidate/.test(f.review) ? "warn" : f.review === "superseded" ? "bad" : "ok"}">${esc(f.review)}</span>`}</td><td>${f.control ? "protocol 1" : "none"}</td></tr>`).join("")}</tbody></table></div>`;

V.projects = () => page("Projects", "Research projects share protocol knowledge, never raw evidence.") +
  `<div class="cols c2"><div class="pane tree2"><h2 class="sec">Hierarchy</h2><ul style="border:0;padding:0">
   <li><span class="ty">PROTOCOL</span>SGF22 · F35 subtype<ul><li><span class="ty">PROJECT</span><b>P51 identity and bind</b><ul>
    <li><span class="ty">SUBJECT</span>SAYZON P-51 (unit 1)</li><li><span class="ty">INSTRUMENT</span>IRX4 Plus (primary)</li><li><span class="ty">FIRMWARE</span>${esc(FIRMWARE[S.fwId].label)}</li>
    <li><span class="ty">QUESTIONS</span>${Object.keys(QUESTIONS).join(", ")}</li><li><span class="ty">CANDIDATES</span>${CANDS.length}<ul>${CANDS.slice(0, 4).map(c => `<li>${c.id} ${esc(c.name)}</li>`).join("")}</ul></li>
    <li><span class="ty">RUNS</span>${Object.keys(RUNS).join(", ")} → evidence packages</li><li><span class="ty">FINDINGS</span>none confirmed yet</li></ul></li>
    <li><span class="ty">PROJECT</span>F-35 SGF22 hop and timing</li><li class="p-research"><span class="ty">PROJECT</span>Two-receiver alignment (optional, research)</li></ul></li></ul></div>
   <div class="pane"><h2 class="sec">Shared knowledge vs project evidence</h2><p class="sm">Protocol cards (identity derivation, hop table, presets) are shared across projects. Captures, runs and findings belong to one project and are linked, not copied.</p></div></div>`;

V.states = () => page("Interaction state model", "Every state the Workbench can show, and the safety interactions.") +
  `<div class="pane"><h2 class="sec">Configuration transaction</h2><div class="tstate">${TSTATES.map(s => `<span class="${s === tstate() ? "on" : ""} ${/mismatch|lost|unknown|Recovery/.test(s) ? "bad" : ""}">${s}</span>`).join("")}</div><p class="xs mut">Current: <b>${tstate()}</b></p></div>
  <div class="pane"><h2 class="sec">Safety interactions</h2><table class="t"><tbody>${[["Arm", "Per-run dialog: P/M/R/F unticked, lease ≤120 s, Option 2, autobind off. Server verifies the same keys."], ["Disarm", "DISARM: revokes, reverts through one restart if a computer preset runs."],
   ["Abort", "Stops the queue item; sends STOP; keeps all evidence."], ["STOP CONTROL", "Top bar, every page. STOP ends control and reverts to EdgeTX. It is not an RF off switch."], ["RF off", "Always stated: EdgeTX External RF off, or radio power off."],
   ["Connection loss", "Strip turns red; control revoked by firmware (USB); app requires reconnect + HELLO + STATUS."], ["Watchdog / lease expiry", "Unsolicited REVOKED_LINK / REVOKED_LEASE shown in the log and strip; run marked aborted."],
   ["Configuration mismatch", "Readback mismatch blocks the run; STOP; recover."], ["Recovery", "New session (HELLO), STATUS read, nothing assumed from before."], ["Return to radio control", "Any revocation returns to the EdgeTX preset; shown as a STATUS-confirmed revert."]]
   .map(r => `<tr><td><b>${r[0]}</b></td><td class="sm">${r[1]}</td></tr>`).join("")}</tbody></table></div>`;

V.learn = () => page("Learn", "Guided setup for one module. Practice runs offline and sends nothing.") +
  `<div class="cols c2"><div><div class="pane"><h2 class="sec">1 · Radio settings for this bench</h2><div class="vend" id="learnguide"></div></div></div>
   <div><div class="pane"><h2 class="sec">What you need</h2><p class="sm">One compatible MULTI module (IRX4 Plus) in a radio's external bay, flashed once, and USB to this computer. Nothing else.</p><p class="sm">Optional: a receive-only instrument for independent observation.</p></div>
   <div class="pane"><h2 class="sec">Which firmware?</h2><p class="sm">R2 records and lets you pick presets at the radio. A control build (USBCTL2/3) lets the app apply presets, once it is accepted. Check the review status on the Firmware page.</p></div>
   <div class="pane"><h2 class="sec">Practice</h2><p class="sm">The existing Practice page (/guide) is the start of Learn: stick, throttle and switch sequences with your stick mode, offline.</p></div></div></div>
  <div class="pane" style="margin-top:10px"><h2 class="sec">2 · Rest position (Q X7 profile, mode 2, AETR · existing transmitter guidance, unchanged)</h2><div class="vend" id="learntx"></div></div>`;

/* ------------------------------------------------------------------ guidance (existing upl-instr/1 components, unchanged) */
function instrSettings(title, settings, steps, stage) {
  return {schema: UPL.instr.SCHEMA, source: {kind: "candidate-run", step: title}, text: steps.join(" "), kind: "sequence", stage: stage || "plan", timing: {type: "none"},
    headline: title, settings, steps: steps.map((s, i) => ({n: i + 1, text: s, timing: {type: "none"}, safety: /motor|propeller|off|restrain/i.test(s)})), power: null, optional: false};
}
function mountGuides() {
  const cfg = Object.assign(UPL.guide.txConfig("concept-d"), {profile: "frsky-qx7", mode: 2, channelOrder: "AETR", module: "iRangeX IRX4 Plus (MULTI)"});
  const w = "EdgeTX · Model setup · External RF (MULTI)";
  const g1 = $("#armguide"), g2 = $("#obsguide"), g3 = $("#learnguide"), g4 = $("#learntx"), g5 = $("#radioguide");
  if (g1) UPL.guide.card(g1, instrSettings("Before you authorize", [{label: "Option", value: "2", where: w}, {label: "Autobind", value: "off", where: w}, {label: "Receiver number (RX)", value: "the fallback preset (radio always wins)", where: w}],
    ["Remove the propellers.", "Disconnect the motors.", "Restrain the aircraft or leave it unpowered.", "Check the transmitter failsafe.", "Set Option 2 and autobind off at the radio."]), cfg, {hideHeadline: false});
  if (g2) UPL.guide.card(g2, instrSettings("Observe and answer", null, ["Watch the control surfaces and motor indicator.", "Do not touch the sticks unless the step asks.", "Answer the two questions below; leave 'not checked' if you did not look."], "act"), cfg, {});
  if (g3) UPL.guide.card(g3, instrSettings("Bench radio settings", [{label: "Protocol", value: "SGF22 · F35", where: w}, {label: "Option", value: "2 (computer control permitted) or 0 (logging)", where: w}, {label: "Autobind", value: "off", where: w}],
    ["Put the module in the external bay.", "Connect USB to this computer.", "Keep the aircraft unpowered until a step asks for it."]), cfg, {});
  if (g4) UPL.guide.card(g4, Object.assign({schema: UPL.instr.SCHEMA, source: {kind: "practice", phase: "rest"}, text: "All controls at rest.", kind: "rest", stage: "baseline", timing: {type: "practice"}, power: null, optional: false},
    (() => { const a = UPL.tx.restAction(cfg); return {action: a, headline: a.title}; })()), cfg, {});
  if (g5) { const v = validate(cand(S.sel), S.fwId); UPL.guide.card(g5, instrSettings("Select the preset at the radio", [{label: "Receiver number (RX)", value: v.rx >= 0 ? String(v.rx).padStart(2, "0") : "no preset matches", where: w}, {label: "Option", value: "0 (logging on)", where: w}],
    ["Set the receiver number.", "Start the read-only recording.", "Press Bind on the radio if this is a bind test.", "Stop the recording when the step ends."]), cfg, {}); }
}

/* ------------------------------------------------------------------ arm dialog: exact confirmations, unticked, per run */
function armDialog() {
  const dlg = $("#dlg");
  dlg.innerHTML = `<h3>Authorize computer control for this run</h3><p class="sm">Candidate ${esc(S.sel)} · ${esc(FIRMWARE[S.fwId].label)} · lease bounded by the module (≤120 s).</p>
   <div class="conf">${Object.entries(CONFIRMATIONS).map(([k, t]) => `<label><input type="checkbox" data-conf="${k}"> <b>${k}</b> ${esc(t)}</label>`).join("")}</div>
   <label class="sm">Lease (s) <input class="f" id="lease" type="number" min="1" max="120" value=""></label>
   <p class="xs mut">These are the same confirmations the server verifies (p51ctl_link.CONFIRMATIONS). Nothing is pre-ticked, there is no "remember", and closing this dialog authorizes nothing.</p>
   <div class="row"><button class="btn" id="armno">Cancel</button><span class="sp"></span><button class="btn rf" id="armyes" disabled>Arm</button></div>`;
  const upd = () => { const ok = $$("[data-conf]").every(x => x.checked) && +$("#lease").value >= 1 && +$("#lease").value <= 120; $("#armyes").disabled = !ok; };
  $$("[data-conf]").forEach(x => x.onchange = upd); $("#lease").oninput = upd;
  $("#armno").onclick = () => dlg.close();
  $("#armyes").onclick = () => { ACT.arm($$("[data-conf]").filter(x => x.checked).map(x => x.dataset.conf).join(""), $("#lease").value); dlg.close(); S.stage = null; render(); };
  dlg.showModal();
}

/* ------------------------------------------------------------------ render and wiring */
function render() {
  const r = route(); chrome(r);
  const f = V[r.page] || V.workbench; $("#view").innerHTML = `<div class="page">${f(r.id)}</div>`;
  ["theme", "preset", "navC", "benchC", "benchW"].forEach(k => store.set(k, S[k]));
  bind(); try { mountGuides(); } catch (e) { console.error(e); }
  const tl = $("#txlog"); if (tl) tl.scrollTop = tl.scrollHeight;
}
function bind() {
  $$("[data-preset]").forEach(b => b.onclick = () => { S.preset = b.dataset.preset; render(); });
  $("#themebtn").onclick = () => { S.theme = S.theme === "dark" ? "light" : "dark"; render(); };
  $("#navc").onclick = () => { S.navC = !S.navC; render(); };
  const bc = $("#benchc"); if (bc) bc.onclick = () => { S.benchC = true; render(); };
  $("#benchopen") && ($("#benchopen").onclick = () => { S.benchC = false; render(); });
  $("#stop").onclick = () => { if (S.mod) { ACT.stop(); render(); } };
  $$("[data-go]").forEach(el => { el.onclick = () => location.hash = el.dataset.go; if (!el.matches("a,button")) { el.tabIndex = 0; el.onkeydown = e => { if (e.key === "Enter") location.hash = el.dataset.go; }; } });
  $$("[data-sel]").forEach(el => el.addEventListener("click", () => { S.sel = el.dataset.sel; S.stage = null; if (S.tx) ACT.stage(); S.tx && (S.tx.staged = false); render(); }));
  $$("[data-stage]").forEach(el => { const go = () => { S.stage = el.dataset.stage; render(); }; el.onclick = go; el.onkeydown = e => { if (e.key === "Enter") go(); }; });
  $$("[data-stage-go]").forEach(el => el.onclick = () => { S.stage = el.dataset.stageGo; render(); });
  $$("[data-fault]").forEach(b => b.onclick = () => { FAULTS[b.dataset.fault][1](); S.stage = null; render(); });
  const on = (id, fn) => { const e = $(id); if (e) e.onclick = () => { fn(); S.stage = null; render(); }; };
  on("#connect", ACT.connect); on("#disconnect", ACT.disconnect); on("#stagec", ACT.stage); on("#validatec", ACT.validate);
  on("#applyc", ACT.apply); on("#readc", ACT.readback); on("#runc", ACT.start); on("#stopc", ACT.stop);
  on("#recc", () => { S.run.recorded = true; }); on("#nextc", () => { const i = QUEUE.findIndex(q => q.id === S.sel); QUEUE[i].st = "done"; const n = QUEUE.find(q => q.st === "queued"); if (n) { n.st = "active"; S.sel = n.id; } S.tx = {fw: S.tx.fw, caps: S.tx.caps, verbs: S.tx.verbs}; S.run = null; });
  const fs = $("#fwsel"); if (fs) fs.onchange = () => { S.fwId = fs.value; render(); };
  const cf = $("#capfw"); if (cf) cf.onchange = () => { S.fwId = cf.value; render(); };
  const ad = $("#armdlg"); if (ad) ad.onclick = armDialog;
  $$("[data-pkey]").forEach(inp => inp.onchange = () => { const c = cand(route().id); const p = PARAMS.find(x => x.key === inp.dataset.pkey);
    c.values[p.key] = p.type === "hex6" ? inp.value.trim().toUpperCase() : (inp.value.trim() === "" ? "" : Number(inp.value)); c.rev.push({r: c.rev.length + 1, t: "now", who: "operator", what: `${p.key} → ${inp.value}`}); render(); });
  on("#reset", () => { const c = cand(route().id); c.values = defaultsOf(c.base); c.rev.push({r: c.rev.length + 1, t: "now", who: "operator", what: "reset to " + rxName(c.base)}); });
  on("#dup", () => { const c = cand(route().id), n = {...c, id: "C-" + String(CANDS.length + 1).padStart(2, "0"), name: c.name + " (copy)", prov: "operator", values: {...c.values}, rev: [{r: 1, t: "now", who: "operator", what: "duplicated " + c.id}]}; CANDS.push(n); location.hash = "#/candidates/" + n.id; });
  const g = $(".grip"); if (g) { g.onmousedown = e => { const move = ev => { S.benchW = Math.max(240, Math.min(560, window.innerWidth - ev.clientX)); document.body.style.setProperty("--bench-w", S.benchW + "px"); };
    const up = () => { window.removeEventListener("mousemove", move); window.removeEventListener("mouseup", up); store.set("benchW", S.benchW); }; window.addEventListener("mousemove", move); window.addEventListener("mouseup", up); e.preventDefault(); };
    g.onkeydown = e => { if (e.key === "ArrowLeft") S.benchW = Math.min(560, S.benchW + 16); if (e.key === "ArrowRight") S.benchW = Math.max(240, S.benchW - 16); document.body.style.setProperty("--bench-w", S.benchW + "px"); }; }
}
let gKey = false;
document.addEventListener("keydown", e => {
  if (e.target.matches("input,textarea,select")) return;
  if (e.key === "T" && e.shiftKey) { S.theme = S.theme === "dark" ? "light" : "dark"; render(); return; }
  if (e.key === "[") { S.navC = !S.navC; render(); return; }
  if (e.key === "]") { S.benchC = !S.benchC; render(); return; }
  if (e.key === "g") { gKey = true; setTimeout(() => gKey = false, 900); return; }
  if (gKey) { for (const [, items] of NAV) for (const [id, , k] of items) if (k === e.key) { location.hash = "#/" + id; gKey = false; return; } }
});
setInterval(() => { if (S.mod && S.mod.armed) { const z = S.mod.tick(0.25).z; z.forEach(r => S.log.push({k: "zr", t: "← " + r.line + "  (unsolicited)"})); if (z.length) { S.tx.unknown = true; render(); } else chrome(route()); }
  if (S.run && S.run.active && route().page === "capture") render(); }, matchMedia("(prefers-reduced-motion: reduce)").matches ? 1000 : 250);
window.addEventListener("hashchange", () => { S.stage = null; render(); });
/* deterministic scripted states for screenshots: ?script=readback|verified|mismatch|lost|edgetx|live */
(function script() {
  const sc = Q.get("script"); if (!sc) return;
  S.preset = Q.get("preset") || "research"; ACT.connect(); if (sc === "connected") return;
  ACT.stage(); ACT.validate(); if (sc === "validated") return;
  if (!FIRMWARE[S.fwId].control) return;
  ACT.arm("PMRF", "90"); if (sc === "mismatch") S.mod.fault = "ident_mismatch"; if (sc === "noreply") S.mod.fault = "apply_unanswered";
  ACT.apply(); if (sc === "applied" || sc === "noreply") return;
  ACT.readback(); if (sc === "verified" || sc === "mismatch") return;
  ACT.start(); if (sc === "live") return;
  if (sc === "lost") { FAULTS.usb[1](); return; }
  if (sc === "txchange") { FAULTS.tx[1](); return; }
})();
render();
