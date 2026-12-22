/* Concept D Experiment Workbench views for ui.html: #/workbench, #/candidates[/<id>], #/compare, #/campaign[/<collection>[/<run>]].
 *
 * Talks only to the documented interfaces:
 *   /api/workbench/*  milestone-e/GUI_BACKEND_INTERFACE.md (rc-lab-candidate/1, rc-lab-capabilities/1, transaction object)
 *   /api/campaign/*   radio-selected preset campaigns (hopdiag-ng/app/workbench_gui.py)
 * Rules kept here:
 *   - every response's `mode` is shown; nothing simulated is presented as hardware;
 *   - "effective" only when the backend's transaction says so (CFG digest equals the independent derivation);
 *     APPLIED alone is never shown as effective; refused / cancelled / unknown / mismatch are shown as such;
 *   - authorizations are per run: confirmations unticked, lease empty, sentence typed, nothing remembered or prefilled;
 *   - operator observations are the operator's statements, stored apart from firmware evidence;
 *   - STOP CONTROL (header) is not RF off. */
"use strict";
(function (root) {
  const doc = root.document;
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const $ = s => doc.querySelector(s), $$ = s => [...doc.querySelectorAll(s)];
  const MODE_LABEL = { emulated: "Simulation: emulated firmware, no hardware", fixture: "Fixture data, no firmware",
    "serial-virtual": "Serial link to the emulated module (virtual port), no hardware" };
  const CONFIRM = { P: "propellers removed", M: "motors disconnected", R: "aircraft restrained or unpowered", F: "transmitter failsafe checked" };   // p51ctl_link.CONFIRMATIONS
  const OBS = { binding_confirmed: "Binding confirmed (aircraft indicates bound)", control_response: "Control response (name the surface or motor)",
    no_response: "No response", aircraft_led: "Aircraft LED (describe)", note: "Note" };
  const FIELD_KEY = { "identity.id": "id", "identity.a0": "a0", "overrides.crc": "crc", "overrides.row": "row", "overrides.order": "ord", "overrides.hops": "hop",
    "bind.a1_count": "a1", "bind.grid": "grid", "bind.listen": "lis", "bind.cold_a1": "cold", "bind.reconnect": "rc" };
  let ctx = null, W = { caps: null, state: null, cands: null, sel: null, stage: null, tx: null, validation: null, run: null, campaign: null,
    // CF-37: what the operator entered in the Apply panel is kept here, for the candidate that panel names, so that a redraw
    // that lands after the entry shows the same entry and Apply sends it; `drawGen` lets only the newest redraw draw
    bindEntry: null, drawGen: 0, applying: false };

  async function wb(path, method = "GET", body) {
    const r = await fetch("/api/workbench/" + path, { method, credentials: "same-origin", headers: ctx.authHeaders(), body: body ? JSON.stringify(body) : undefined });
    let j; try { j = await r.json(); } catch (e) { j = { ok: false, error: { code: "BAD_ANSWER", message: "the backend did not answer with JSON" } }; }
    if (j.error && typeof j.error === "string") j.error = { code: "ERROR", message: j.error };
    if (r.status === 404 && !j.mode) j = { ok: false, error: { code: "BACKEND_UNAVAILABLE", message: "the Workbench backend is not available in this build" } };
    return j;
  }
  // PG-3: an answer is labelled hardware only when it says hardware: true AND names a hardware mode. Any other combination
  // is contradictory; an answer without a mode is unlabelled. Neither is ever shown as hardware or as verified.
  const HW_MODES = ["serial"];
  const labelOf = j => !j ? null : !j.mode ? "unlabelled" : (j.hardware === true) !== HW_MODES.includes(j.mode) ? "contradictory" : j.hardware === true ? "hardware" : "simulation";
  const modeBadge = j => { const l = labelOf(j); if (!l) return "";
    if (l === "unlabelled") return `<span class="st st-bad" data-wb-mode="unlabelled">UNLABELLED ANSWER: no mode, so nothing in it is trusted</span>`;
    if (l === "contradictory") return `<span class="st st-bad" data-wb-mode="contradictory">CONTRADICTORY LABELS: mode ${esc(j.mode)}, hardware ${esc(String(j.hardware))}; nothing in it is trusted</span>`;
    return l === "hardware" ? `<span class="st st-ok" data-wb-mode="hardware">HARDWARE-REPORTED</span>`
      : `<span class="st st-sim" data-wb-mode="${esc(j.mode)}">${esc(MODE_LABEL[j.mode] || j.mode)}</span>`; };
  const KIND = { firmware_ceiling: "firmware ceiling", stage_policy: "stage policy", session_authorization: "session authorization", record: "authorization record", syntax: "request" };
  const errBox = e => e ? `<div class="err" role="alert" data-refusal-kind="${esc(e.kind || "")}"><b>${esc(e.code)}</b>: ${esc(e.message)}${e.field ? ` (field <code>${esc(e.field)}</code>)` : ""}${e.kind ? ` <span class="small">[${esc(KIND[e.kind] || e.kind)}${e.rule ? ", rule " + esc(e.rule) : ""}]</span>` : ""}${e.code === "BIND_ACTIVE" ? bindWait() : ""}</div>` : "";
  // D5: a computer bind lasts its window while no aircraft answers; the backend refuses a new APPLY until it ends
  const bindWait = () => { const s = W.state || {}; if (s.bind_until_host_ms == null || s.host_ms == null) return "";
    const left = Math.max(0, Math.ceil((s.bind_until_host_ms - s.host_ms) / 1000));
    return `<p class="small" data-bind-wait>${left ? `The bind window ends in about ${left} s; apply again after that.` : "The bind window has ended; apply again."} Nothing was changed by this refusal.</p>`; };
  const learn = t => `<p class="note m-learn-only"><b>Learn:</b> ${t}</p>`;
  // Capability and stage are two separate results (STAGE_POLICY_FORMAT.md). Both come from the host (/api/stage/check):
  // capability from candidates.py, the stage result from the policy file loaded at start. They inform; they never
  // block emulation, hide a candidate or authorize anything.
  const STAGE = new Map();
  // the key includes the loaded policy's SHA-256: a replaced policy file never answers from the old one
  const stageKey = (c, bind_s) => JSON.stringify([W.policySha || null, c.identity, c.overrides, c.bind, bind_s == null ? null : bind_s]);
  async function stageCheck(c, bind_s) {
    if (!c) return null;
    const key = stageKey(c, bind_s);
    if (!STAGE.has(key)) { let r = null; try { r = await ctx.api("stage/check", "POST", { candidate: c, bind_s: bind_s == null ? undefined : bind_s }); } catch (e) { r = null; } STAGE.set(key, r); }
    return STAGE.get(key);
  }
  const stageCached = (c, bind_s) => c ? STAGE.get(stageKey(c, bind_s)) : null;
  const ruleLi = r => `<li data-stage-rule="${esc(r.rule)}"><b>${esc(r.rule)}</b> ${esc(r.text)}${r.lifted_by ? ` <span class="small mut">(lifted by: ${esc(r.lifted_by)})</span>` : ""}</li>`;
  function stageHtml(o) {
    if (!o) return "";
    const cap = o.capability || {}, st = o.stage || {};
    const capH = cap.valid ? `<span class="st st-ok" data-capability="valid">capability: valid</span>` : `<span class="st st-bad" data-capability="invalid">capability: not valid</span>`;
    const name = st.stage ? `${esc(st.stage)} v${esc(st.version)}${st.example ? " (example policy)" : ""}` : "";
    let stH;
    if (!st.checked) stH = `<span class="st st-idle" data-stage-result="not_checked">stage: not checked</span> <span class="small mut">${esc(st.status || "")}</span>`;
    else if (st.result === "outside") stH = `<span class="st st-warn" data-stage-result="outside">Outside ${name}</span><ul>${st.outside.map(ruleLi).join("")}</ul>`;
    else stH = `<span class="st st-ok" data-stage-result="inside">Inside ${name}</span>`;
    const notes = st.notes && st.notes.length ? `<ul class="small">${st.notes.map(n => ruleLi(n).replace("<li ", "<li data-stage-note ")).join("")}</ul>` : "";
    return `<div class="note" data-stage-check><p>${capH} ${stH}</p>${notes}<p class="small mut">Emulation accepts every valid candidate. A stage result authorizes nothing.</p></div>`;
  }
  const allCands = () => W.cands ? [...W.cands.references, ...W.cands.candidates] : [];
  const cand = id => allCands().find(c => c.candidate_id === id);
  const presetOf = c => c && c.immutable && c.origin && c.origin.kind === "reference" && Number.isInteger(c.origin.preset) ? "RX" + String(c.origin.preset).padStart(2, "0") : null;
  function applicability(c) {
    const caps = W.caps;
    if (!caps || !caps.instrument) return { ok: null, text: "open a control session to see what the firmware supports" };
    if (caps.candidates && caps.candidates.supported) return { ok: true, text: "runtime candidate (firmware reports cv=1 and CFG)" };
    if (presetOf(c)) return { ok: true, text: `reference preset ${presetOf(c)} only (no runtime candidates on ${caps.instrument.fw})` };
    return { ok: false, text: `needs runtime candidates; ${caps.instrument.fw} offers reference presets only` };
  }
  async function loadBasics() {
    const [caps, st, cands, pol, au] = await Promise.all([wb("capabilities"), wb("state"), wb("candidates"), ctx.api("stage/policy").catch(() => null), wb("authorization")]);
    W.auth = au && au.ok ? au : { loaded: false, note: "this backend reports no authorization record" };
    const sha = pol && pol.loaded ? pol.sha256 : null;
    if (sha !== (W.policySha === undefined ? sha : W.policySha)) STAGE.clear();
    W.policySha = sha;
    W.caps = caps.ok ? caps : null; W.state = st.ok ? st : null; W.cands = cands.ok ? cands : { references: [], candidates: [] };
    W.capsResp = caps; W.unavailable = !caps.ok && caps.error && caps.error.code === "BACKEND_UNAVAILABLE";
    const sid = W.state && W.state.session_id;
    if (W.sessionSeen && sid && W.sessionSeen !== sid) {                       // a new connection: nothing earlier is believed
      const before = W.fwSeen, now = W.caps && W.caps.instrument && W.caps.instrument.fw;
      W.notice = { kind: "reconnect", text: `New connection (session ${sid}). Earlier requests and readbacks are not carried over.` +
        (before && now && before !== now ? ` Capabilities changed: ${before} → ${now}. Candidates are re-evaluated for ${now}.` : "") };
      W.tx = null; W.validation = null; if (W.run && !W.run.sealed) W.run = null;
    }
    W.sessionSeen = sid || W.sessionSeen; W.fwSeen = (W.caps && W.caps.instrument && W.caps.instrument.fw) || W.fwSeen;
    const btx = W.state && W.state.transaction;                    // the backend's transaction of THIS session is the truth
    if (btx && btx.session_id && sid && btx.session_id !== sid) { /* never adopt a transaction of another session */ }
    else if (btx && (!W.tx || W.tx.transaction_id !== btx.transaction_id || W.tx.final !== btx.final || !!W.tx.revoked !== !!btx.revoked)) W.tx = btx;
    if (W.state && !sid) W.tx = null;
    if (W.run && !W.run.stopped && W.state && W.state.run !== W.run.run_id) {   // the backend ended the run (revocation, boundary)
      const ev = await wb("evidence/" + W.run.run_id);
      if (ev.ok) Object.assign(W.run, { stopped: true, sealed: true, sha256: ev.sha256, record: ev.run, aborted: ev.run.aborted, reason: ev.run.stop_reason });
    }
    if (!W.sel) W.sel = (btx && btx.candidate_id) || "ref-RX00";
    return caps;
  }

  /* ---------------------------------------------------------------- Workbench */
  const STAGES = [["open", "Open session"], ["caps", "Capabilities"], ["candidate", "Candidate"], ["validate", "Validate"], ["arm", "Authorize"],
    ["apply", "Apply"], ["readback", "Readback"], ["run", "Run"], ["record", "Evidence"], ["compare", "Compare"]];
  const sameSession = tx => !!tx && (!tx.session_id || !W.state || tx.session_id === W.state.session_id);
  // Contract draft 2 / CF-13: "effective" needs a readback with bind context 0 or 1. bd=2 (radio bind) is never effective,
  // whatever the transaction's final says.
  const radioBound = tx => !!tx && !!tx.readback && tx.readback.bind_context === 2;
  // CF-18: a readback is effective only while the computer control that produced it is still in force. STOP CONTROL,
  // lease expiry, a radio-side revocation or a lost connection ends it, even when the transaction itself was effective.
  const controlEnded = tx => !!tx && sameSession(tx) && !!W.state && (W.state.connection === "lost" || W.state.ownership !== "computer" || !!W.state.revoked);
  // PG-2: "effective" is believed only when the answer's own readback equals its expected values (source, digest, bind
  // context; address and hops when given). PG-1: and the module still reports that configuration now (state.effective,
  // same epoch). PG-3: and every answer it rests on is labelled consistently.
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  const readbackDiff = tx => { const rb = tx && tx.readback, ex = tx && tx.expected; if (!rb || !ex) return null;
    return ["src", "digest", "bind_context", "address", "hops"].filter(k => (k in ex || ["src", "digest", "bind_context"].includes(k)) && !same(rb[k], ex[k])); };
  const nowDiff = tx => { const e = W.state && W.state.effective, ex = tx && tx.expected, rb = tx && tx.readback; if (!e || !ex) return ["no current CFG readback"];
    const d = ["src", "digest", "bind_context"].filter(k => !same(e[k], ex[k]));
    if (rb && e.fw_epoch != null && rb.fw_epoch != null && e.fw_epoch !== rb.fw_epoch) d.push("fw_epoch"); return d; };
  const labelsOk = tx => [W.state, tx && "ok" in tx ? tx : null].filter(Boolean).every(j => ["simulation", "hardware"].includes(labelOf(j)));
  const isEffective = tx => !!tx && tx.final === "effective" && !tx.revoked && !radioBound(tx) && sameSession(tx) && !controlEnded(tx)
    && labelsOk(tx) && same(readbackDiff(tx), []) && nowDiff(tx).length === 0;
  function stageDone() {
    const st = W.state || {}, tx = W.tx;
    return { open: !!st.session_id && st.connection !== "lost", caps: !!(W.caps && W.caps.instrument), candidate: !!W.sel, validate: !!(W.validation && W.validation.valid),
      arm: st.ownership === "computer" || !!(tx && tx.final), apply: !!(tx && tx.states && tx.states.some(s => s.state === "staged")),
      readback: isEffective(tx), run: !!W.run && !!W.run.stopped, record: !!W.run && !!W.run.sealed, compare: false };
  }
  function banners() {
    const st = W.state || {}, out = [];
    if (W.stale) out.push(`<div class="err" role="alert" data-banner="stale"><b>Stale response discarded.</b> It belongs to session <code>${esc(W.stale.session_id)}</code> (generation ${esc(W.stale.generation)}); the current session is <code>${esc(st.session_id)}</code>. Its "${esc(W.stale.final)}" is not believed. Read back in this session.</div>`);
    if (st.connection === "lost") out.push(`<div class="err" role="alert" data-banner="lost"><b>Connection lost.</b> The firmware revokes computer control (USB) and reverts to the EdgeTX preset. Losing USB does not mean the module stopped transmitting. Open a new session (HELLO) and read back.</div>`);
    if (st.revoked && st.revoked.reason && st.revoked.reason !== "STOPPED" && (W.tx || W.run)) {
      const d2 = st.revoked.reason === "REVOKED_BIND";
      out.push(`<div class="warn" role="alert" data-banner="revoked"><b>Computer control revoked: ${esc(st.revoked.reason)}.</b> ${d2 ? `The radio's bind runs the EdgeTX identity (CFG <code>src=${esc(st.effective ? st.effective.src : "?")};bd=2</code>). The requested candidate is <b>not effective</b> (D2: no silent identity substitution).` : "Ownership returned to the radio; the module reverts to the EdgeTX preset."}${W.run && W.run.aborted ? " The run was ended and sealed as aborted." : ""}</div>`);
    }
    if (st.ownership === "unconfirmed") out.push(`<div class="err" role="alert" data-banner="stop-unconfirmed"><b>STOP was not confirmed by the module.</b> It may still be under computer control until its own 2 s watchdog or its lease ends it; nothing here is shown as effective. Turn External RF off at the radio, and press STOP CONTROL again.</div>`);
    if (st.ownership !== "unconfirmed" && st.stop_unconfirmed_ended) out.push(`<div class="warn" role="status" data-banner="stop-unconfirmed-ended"><b>STOP CONTROL was not confirmed by the module.</b> Computer control ended afterwards by the module's own ${esc(st.stop_unconfirmed_ended.ended_by)}.</div>`);
    if (W.notice) out.push(`<div class="note" role="status" data-banner="${esc(W.notice.kind)}">${esc(W.notice.text)}</div>`);
    const lc = st.last_close;                          // G-10: how the last session on a real port ended
    if (!st.session_id && lc && lc.hardware) out.push(`<div class="${lc.stop_confirmed === false || lc.port_freed !== true ? "warn" : "note"}" role="status" data-banner="port-closed" data-stop-confirmed="${esc(String(lc.stop_confirmed))}" data-port-freed="${esc(String(lc.port_freed))}">The session on ${esc(lc.port)} ended (${esc(lc.reason)}); ${lc.port_freed === true ? "the port is free." : "<b>the port could not be closed:</b> another program may get PORT_BUSY until this application ends."}${lc.stop_confirmed === false ? " <b>STOP was not confirmed:</b> the module may stay under computer control until its own 2 s watchdog or its lease ends it." : ""}</div>`);
    return out.join("");
  }
  async function workbenchView() {
    // CF-37: while a redraw is on its way the panel on the screen is about to be replaced; it can't be used meanwhile
    // (inert), so nothing can be entered into it or pressed in it and then lost. STOP CONTROL is in the header, outside.
    const gen = ++W.drawGen; ctx.main.setAttribute("data-redraw-pending", ""); ctx.main.inert = true;
    let caps;
    try { caps = await loadBasics(); }
    finally { if (gen === W.drawGen) { ctx.main.inert = false; ctx.main.removeAttribute("data-redraw-pending"); } }
    if (gen !== W.drawGen) return;                                             // a newer redraw is on its way and draws instead
    const done = stageDone(), tx = W.tx;
    const blocked = { readback: tx && (["mismatch", "refused", "cancelled", "unknown"].includes(tx.final) || tx.revoked), apply: tx && tx.final === "refused", open: W.state && W.state.connection === "lost" };
    const cur = W.stage || (STAGES.find(([k]) => !done[k]) || ["compare"])[0];
    const c = cand(W.sel);
    W.sig = sig();
    ctx.main.innerHTML = `<div class="row"><h2 style="margin:0">Experiment Workbench</h2>${modeBadge(caps)}<span class="sp"></span>
      <a class="btn sec" href="#/candidates">Candidates</a><a class="btn sec" href="#/compare">Compare</a><a class="btn sec" href="#/campaign">Preset campaigns</a></div>
      ${W.unavailable ? `<div class="warn" role="note">The Milestone E Workbench backend is not available in this build. Radio-selected <a href="#/campaign">preset campaigns</a> work without it.</div>` : ""}
      ${banners()}
      ${learn("Work left to right. A stage turns green only when the backend's answer proves it. The firmware's own readback decides whether a configuration is effective, never the request.")}
      <ol class="wbpipe" aria-label="Experiment stages">${STAGES.map(([k, l], i) => `<li class="${done[k] ? "done" : ""} ${cur === k ? "cur" : ""} ${blocked[k] ? "blocked" : ""}"><button type="button" data-stage="${k}" aria-current="${cur === k ? "step" : "false"}"><span>${i + 1}</span>${l}<small>${done[k] ? "done" : blocked[k] ? "blocked" : ""}</small></button></li>`).join("")}</ol>
      <div class="wbgrid"><div class="card wbq"><h3>Candidates</h3><p class="small"><a href="#/candidates/new">New arbitrary candidate…</a></p>${candList()}<p class="small mut">References RX00–RX09 are immutable; duplicate one to change it.</p></div>
      <div>${stagePanel(cur, c)}<div class="card"><h3>Requested (host) vs reported (firmware)</h3>${reqRep(c)}</div>
      <div class="card m-research-only"><h3>Transaction</h3>${txTimeline()}</div></div></div>`;
    bindWorkbench();
  }
  // the page draws again when any of these changes; `effective` is what the firmware runs now (H-9, 0026 point 1), so a
  // change made at the radio (receiver number, a bind started or ended) is shown without a click
  const sig = () => { const s = W.state || {}, e = s.effective || {}; return [s.session_id, s.ownership, s.connection, s.revoked && s.revoked.reason, s.run, s.transaction && s.transaction.transaction_id, s.transaction && s.transaction.final, s.transaction && !!s.transaction.revoked,
    e.src, e.address, e.digest, e.bind_context, e.fw_epoch].join("|"); };
  function candList() {
    return `<div role="listbox" aria-label="Candidates">${allCands().map(x => { const a = applicability(x);
      return `<button type="button" role="option" class="wbc ${x.candidate_id === W.sel ? "sel" : ""}" aria-selected="${x.candidate_id === W.sel}" data-pick="${esc(x.candidate_id)}">
       <b>${esc(x.candidate_id)}</b><span class="small">${esc(x.label || "")}</span><span class="small mut">${esc(x.identity.id)} · ${esc(x.derived ? x.derived.hops.join(",") : "")}</span>
       <span class="st ${a.ok === true ? "st-ok" : a.ok === false ? "st-warn" : "st-idle"}">${a.ok === true ? "applicable" : a.ok === false ? "needs firmware" : "unknown"}</span>${(() => { const o = stageCached(x); return o && o.stage && o.stage.result === "outside" ? ` <span class="st st-warn" data-stage-badge="${esc(x.candidate_id)}" title="${esc(o.stage.outside.map(v => v.rule + " " + v.text).join("; "))}">outside ${esc(o.stage.stage)}</span>` : ""; })()}</button>`; }).join("")}</div>`;
  }
  function stagePanel(k, c) {
    const st = W.state || {}, caps = W.caps;
    const P = (h, body) => `<div class="card" data-stage-panel="${k}"><h3>${h}</h3>${body}</div>`;
    if (k === "open") return P("1 · Open a control session", `<p>Opening reads HELLO, CAPS, VERBS and CFG. It changes nothing on the module: the radio keeps ownership until you authorize a run. A new session believes nothing from an earlier one.</p>
      <div class="row"><label class="in"><input type="radio" name="wbmode" value="fixture" checked> Fixture data, no firmware</label>
      <label class="in"><input type="radio" name="wbmode" value="emulated"> Simulation: emulated firmware, no hardware</label>
      <label class="in"><input type="radio" name="wbmode" value="serial-virtual"> Serial link, virtual port (emulated module)</label>
      <label class="in"><input type="radio" name="wbmode" value="serial-real"> Serial link, the module's real port</label></div>
      <fieldset id="wbports"><legend>The module's port (G-10)</legend>
       <p class="small">Listing opens no port. Choose the port by name; nothing is chosen for you and nothing connects by itself. <button type="button" class="sec" id="wbportlist">List the ports</button></p>
       <div id="wbportrows" data-port-list>${portRows()}</div>
       <p class="small" data-authorization-loaded>${authLine()}</p></fieldset>
      <p class="small mut">The backend decides whether a serial link opens: it needs Joseph's authorization record for this image, this firmware identity and this session. A record marked test opens the virtual port only. The page only shows the answer.</p>
      <details class="m-research-only"><summary class="small">Fixture options (interface testing only; no firmware behaviour is implied)</summary><div class="row"><label>Firmware profile <select id="fxprof"><option value="e1">p51r2e1 (runtime candidates)</option><option value="c4">p51r2c4 (presets only)</option></select></label>
      <label>Scenario <select id="fxscen">${["normal", "mismatch", "refused", "cancelled", "unknown", "delayed", "disconnect", "stale", "bd2_effective", "lie_no_readback", "lie_digest", "lie_src", "lie_no_bind", "label_contradictory", "label_missing"].map(x => `<option>${x}</option>`).join("")}</select></label></div></details>
      <p><button type="button" id="wbopen">Open session</button></p><div id="wbmsg"></div>`);
    if (k === "caps") return P("2 · What the firmware says it can do", caps && caps.instrument ? `<dl class="kv"><dt>Firmware</dt><dd>${esc(caps.instrument.fw)} · ${esc(caps.instrument.classification)}</dd>
      <dt>Image hash</dt><dd>${caps.instrument.firmware_sha256 ? esc(caps.instrument.firmware_sha256) : "not known: the host cannot read it over USB; recorded only when you confirm which image was flashed"}</dd>
      <dt>Control</dt><dd>protocol ${esc(caps.control.protocol)} · presets ${esc(caps.control.presets)} · lease ≤ ${esc(caps.control.lease_max_s)} s · commit at ${esc(caps.control.commit_point)}${caps.control.bind_window_max_s ? ` · computer-initiated bind ≤ ${esc(caps.control.bind_window_max_s)} s` : " · no computer-initiated bind"}</dd>
      <dt>Runtime candidates</dt><dd>${caps.candidates.supported ? `yes · fields ${esc(caps.candidates.fields.join(", "))} · readback ${esc(caps.candidates.readback)}` : "no: reference presets only"}</dd>
      <dt>Observation</dt><dd>own TX log ${caps.observation.own_tx_log ? "yes (internal instrumentation)" : "no"} · independent receiver ${caps.observation.independent_rx ? "yes" : "no (none is required)"}</dd>
      ${caps.ceilings ? `<dt>Firmware ceilings</dt><dd data-ceilings>${["bind_s", "lease_s", "watchdog_ms"].map(k => `${esc(k)} ${esc(caps.ceilings[k].value)} (${esc(caps.ceilings[k].source)})`).join(" · ")}</dd>` : ""}
      ${caps.session_authorization ? `<dt>Session authorization</dt><dd data-session-authorization>record ${esc(caps.session_authorization.file)}${caps.session_authorization.test ? " (test record)" : ""} · fw ${esc(caps.session_authorization.fw)} · session ${esc(caps.session_authorization.session)} until ${esc(caps.session_authorization.not_after_utc)} · configurations ${esc(caps.session_authorization.configurations.join(", "))} · bind ${caps.session_authorization.bind_s == null ? "none" : esc(caps.session_authorization.bind_s) + " s"}</dd>` : ""}
      <dt>Supplementary</dt><dd>${caps.supplementary && caps.supplementary.length ? esc(caps.supplementary.map(x => x.fw || x.role).join(", ")) : "none connected (normal, complete)"}</dd>
      <dt>Firmware runs now (CFG)</dt><dd data-effective-now>${st.effective ? `${esc(st.effective.src)} · <code>${esc(st.effective.address)}</code> · dg <code>${esc(st.effective.digest)}</code> · bd=${esc(st.effective.bind_context)} · epoch ${esc(st.effective.fw_epoch)} (${esc(st.effective.basis || "")})` : "unknown: no CFG readback on this firmware"}</dd></dl>
      <p><button type="button" data-goto="candidate">Continue</button></p>` : `<p class="mut">Open a session first.</p>`);
    if (k === "candidate") return P("3 · Candidate", c ? `<p><b>${esc(c.candidate_id)}</b> ${esc(c.label || "")} <a href="#/candidates/${esc(c.candidate_id)}">open in editor</a></p>${derivedKv(c.derived)}
      <p class="small">${esc(applicability(c).text)}</p><p><button type="button" data-goto="validate">Use this candidate</button></p>` : "<p>Pick a candidate.</p>");
    if (k === "validate") return P("4 · Validate (host side; nothing is sent)", `${W.validation ? (W.validation.valid ? `<p class="st st-ok">valid</p>${derivedKv(W.validation.derived)}` : W.validation.errors.map(e => errBox(e)).join("")) : ""}
      <p class="small">${esc(applicability(c).text)}</p><p><button type="button" id="wbval">Validate</button></p>`);
    if (k === "arm") return P("5 · Authorize computer control for this run", `<p>The radio owns the module until you arm. Arming needs Option 2 and autobind off at the radio, and the four physical confirmations below. They are verified by the backend and are not remembered.</p>
      <p><button type="button" id="wbarm" ${st.session_id && st.connection !== "lost" ? "" : "disabled"}>Review and authorize…</button> ${st.ownership === "computer" ? `<span class="st st-rf">armed for this run · lease ${esc(st.lease_s ?? "?")} s left</span>` : ""}</p><div id="wbmsg"></div>`);
    if (k === "apply") { const a = applicability(c), bmax = caps && caps.control && caps.control.bind_window_max_s, cand_ok = caps && caps.candidates && caps.candidates.supported;
      const be = c && W.bindEntry && W.bindEntry.cand === c.candidate_id ? W.bindEntry : null;
      return P("6 · Apply", `<p>Apply stages the configuration. It takes effect only at the next protocol restart (the commit point). STOP CONTROL before that point withdraws it (0 restarts). The answer below is what the backend proved, not what was asked for.</p>
      ${bmax && cand_ok ? `<fieldset><legend>Bind (D3)</legend><label class="in"><input type="checkbox" id="wbbind" ${be && be.checked ? "checked" : ""}> Computer-initiated bind of this candidate</label>
       <label for="wbbinds">Bind window, seconds (1–${esc(bmax)}, no longer than the lease remaining)</label><input type="number" id="wbbinds" min="1" max="${esc(bmax)}" value="${esc(be && be.checked ? be.value : "")}" ${be && be.checked ? "" : "disabled"}>
       <p class="small mut">Without it, the candidate starts in flight (no bind). A bind started at the radio always uses the EdgeTX identity and revokes control.</p></fieldset>` : `<p class="small mut">This firmware has no computer-initiated bind: a USB-applied configuration starts in flight. Bind tests use the radio (EdgeTX receiver number).</p>`}
      <p><button type="button" id="wbapply" data-candidate="${esc(c ? c.candidate_id : "")}" ${st.ownership === "computer" && a.ok && st.connection !== "lost" && !W.applying ? "" : "disabled"}>${W.applying ? "Applying… waiting for the commit point" : "Apply " + esc(c ? c.candidate_id : "")}</button> ${a.ok === false ? `<span class="st st-warn">${esc(a.text)}</span>` : ""}</p><div id="wbstage" aria-live="polite">${stageHtml(stageCached(c))}</div><div id="wbmsg" aria-live="polite"></div>${W.tx ? finalBox(W.tx) : ""}`); }
    if (k === "readback") return P("7 · Readback", W.tx ? finalBox(W.tx) + recoveryButtons(W.tx) : "<p class='mut'>Nothing applied yet.</p>");
    if (k === "run") return P(`8 · Run (aircraft ${esc(airState())})`, runPanel(c));
    if (k === "record") return P("9 · Evidence", recordPanel());
    return P("10 · Compare and choose the next candidate", `<p class="row"><a class="btn" href="#/compare">Open the comparison</a><button type="button" class="sec" id="wbnext">Select another candidate</button></p>`);
  }
  // G-10 point 1: the port list, as the backend gives it (it opens none); "do not open" entries can't be chosen
  function portRows() {
    if (!W.ports) return `<span class="mut">Press "List the ports".</span>`;
    if (W.ports.error) return `<span class="err">${esc(W.ports.error)}</span>`;
    if (!W.ports.ports.length) return `<span class="mut">No serial port on this computer.</span>`;
    return W.ports.ports.map(p => `<label class="in" data-port="${esc(p.port)}"${p.do_not_open ? " data-do-not-open" : ""}><input type="radio" name="wbport" value="${esc(p.port)}" ${p.choosable && !p.in_use ? "" : "disabled"}>
      <b>${esc(p.port)}</b> ${esc(p.vid_pid || "")} · ${esc(p.what)}${p.caution ? ` <span class="st st-warn">${esc(p.caution)}</span>` : ""}${p.in_use ? ` <span class="st st-warn">${esc(p.in_use)}</span>` : ""}</label>`).join("<br>");
  }
  function authLine() {
    const a = W.auth;
    if (!a) return "Authorization record: not read yet.";
    if (!a.loaded) return `Authorization record: <b>none usable</b>${a.file ? ` (${esc(a.file)}: ${esc(a.refused ? a.refused.message : "")})` : `. ${esc(a.note || "")}`}`;
    return `Authorization record: <b>${esc(a.file)}</b> · sha256 <code>${esc(a.sha256.slice(0, 16))}…</code> · fw ${esc(a.fw)} · session ${esc(a.session)} until ${esc(a.not_after_utc)} · configurations ${esc(a.configurations.join(", "))} · bind ${a.bind_s == null ? "none" : esc(a.bind_s) + " s"} · opens ${esc(a.opens)}`;
  }
  // the run's aircraft state and definition come from the authorization (record or plan) on a real port; emulation: aircraft off
  const airState = () => ((W.caps && W.caps.authorization) || {}).aircraft_state || "off";
  const runDefinition = () => ((W.caps && W.caps.authorization) || {}).definition_id || "aircraft-off-observation";
  function recordPanel() {
    if (!(W.run && W.run.sealed)) return "<p class='mut'>Finish a run first.</p>";
    const r = W.run.record || {}, dg = r.diagnostic || {};
    return `<p><span class="st st-ok">sealed</span> ${r.aborted ? `<span class="st st-warn" data-run-aborted>aborted: ${esc(r.stop_reason)}</span>` : ""} ${r.evidence_complete ? "" : '<span class="st st-warn" data-evidence-incomplete>evidence incomplete</span>'} ${modeBadge(r)}</p>
      <dl class="kv"><dt>Run</dt><dd><code>${esc(W.run.run_id)}</code></dd><dt>sha256</dt><dd><code>${esc(W.run.sha256)}</code></dd>
      <dt>Candidate</dt><dd>${esc(r.candidate ? r.candidate.candidate_id : "")} · hash <code>${esc(r.transaction ? r.transaction.candidate_hash : "")}</code></dd>
      <dt>Readback</dt><dd>${r.transaction && r.transaction.readback ? `src ${esc(r.transaction.readback.src)} · dg <code>${esc(r.transaction.readback.digest)}</code> · bd ${esc(r.transaction.readback.bind_context)}` : "none"}</dd>
      <dt>Authorization</dt><dd>${r.authorization && r.authorization.placeholder ? '<span class="st st-sim">fixture placeholder, not operational</span>' : esc(r.authorization ? r.authorization.text : "")}</dd>
      <dt>Diagnostic log</dt><dd data-diagnostic>${diagText(dg)}</dd>
      ${r.usb_capture ? `<dt>Raw USB bytes</dt><dd data-usb-capture>${esc(r.usb_capture.file || "")} · ${esc(r.usb_capture.entries)} entries · sha256 <code>${esc(r.usb_capture.sha256 || "")}</code></dd>` : ""}
      ${r.hardware ? `<dt>Port</dt><dd>${esc(r.port)} · ${esc((r.instrument || {}).classification || "")}</dd>` : ""}
      <dt>Observations</dt><dd>${esc((r.observations || []).length)} (operator)</dd></dl>
      <p class="row"><button type="button" id="wbnext">Select another candidate</button><a class="btn sec" href="#/compare">Compare</a></p>`;
  }
  // 0026 point 2: say what the run record's diagnostic holds, never a field it doesn't have
  function diagText(dg) {
    if (!dg || !dg.present) return esc((dg && dg.reason) || "no diagnostic log was recorded");
    const parts = [];
    if (dg.ident_records != null) parts.push(`${esc(dg.ident_records)} IDENT record(s)`);
    if (dg.source) parts.push(esc(dg.source));
    if (dg.readback_digest) parts.push(`readback dg <code>${esc(dg.readback_digest)}</code>`);
    if (dg.fw_epoch != null) parts.push(`epoch ${esc(dg.fw_epoch)}`);
    return parts.length ? parts.join(" · ") : "recorded, with no details in the run record";
  }
  function derivedKv(d) {
    if (!d) return "";
    return `<dl class="kv"><dt>Flight address</dt><dd><code>${esc(d.address)}</code></dd><dt>Hop row · order</dt><dd>${esc(d.row)} · ${esc(d.order_name)}${d.overrides_in_effect.length ? ` <span class="st st-warn">override: ${esc(d.overrides_in_effect.join(", "))}</span>` : ""}</dd>
      <dt>Channels</dt><dd><code>${esc(d.hops.join(", "))}</code></dd><dt>Expected digest</dt><dd><code>${esc(d.expected_digest)}</code></dd>
      <dt class="m-research-only">Wire</dt><dd class="m-research-only"><code>${esc(d.wire.join(" · "))}</code></dd></dl>`;
  }
  const FINAL = { effective: ["st-ok", "EFFECTIVE: readback equals the independent derivation"], mismatch: ["st-bad", "READBACK MISMATCH"], refused: ["st-bad", "REFUSED by the firmware"],
    cancelled: ["st-warn", "CANCELLED before the commit point"], unknown: ["st-warn", "UNKNOWN: no readback proves the configuration"] };
  function finalBox(tx) {
    if (tx.revoked) return `<p data-final="revoked"><span class="st st-bad">NOT EFFECTIVE: revoked (${esc(tx.revoked.reason)})</span></p><p class="small">It was effective until the revocation; the readback no longer applies.</p>`;
    if (tx.final === "effective" && !radioBound(tx) && controlEnded(tx)) {
      const why = W.state.connection === "lost" ? "connection lost" : W.state.revoked ? W.state.revoked.reason : "computer control ended";
      return `<p data-final="ended"><span class="st st-bad">NOT EFFECTIVE NOW: ${esc(why)}</span></p><p class="small">This readback was effective while the computer held control. ${W.state.connection === "lost" ? "Without a connection nothing proves what the module runs now." : "Control has returned to the radio; the module runs the EdgeTX configuration."} Arm a new run and apply again to use this candidate.</p>`;
    }
    if (tx.final === "effective" && !radioBound(tx) && !controlEnded(tx)) {
      if (!labelsOk(tx)) return `<p data-final="unlabelled"><span class="st st-bad">NOT VERIFIED: the answers are unlabelled or their labels contradict each other</span></p><p class="small">Without a consistent mode and hardware label nothing in the answer is trusted, so no run is offered.</p>`;
      const rd = readbackDiff(tx);
      if (rd === null) return `<p data-final="no-readback"><span class="st st-warn">UNKNOWN: the answer says effective, but carries no CFG readback</span></p><p class="small">Only a readback proves what runs; no run is offered.</p>`;
      if (rd.length) return `<p data-final="contradicted"><span class="st st-bad">NOT VERIFIED: the answer says effective, but its own readback differs in ${esc(rd.join(", "))}</span></p><p class="small">The table below shows each field. No run is offered.</p>`;
      const nd = nowDiff(tx);
      if (nd.length) return `<p data-final="ended"><span class="st st-bad">NOT EFFECTIVE NOW: the module no longer reports this configuration (${esc(nd.join(", "))})</span></p><p class="small">The configuration in force is in the bench panel. Apply and verify again before a run.</p>`;
    }
    if (radioBound(tx)) return `<p data-final="not-effective-bd2"><span class="st st-bad">NOT EFFECTIVE: radio bind (bd=2)</span></p><p class="small">The readback reports the radio's bind, which runs the EdgeTX identity (D2). A response that calls this effective contradicts the contract; it is not shown as effective.</p>`;
    const f = FINAL[tx.final] || ["st-idle", tx.final || "in progress"];
    return `<p data-final="${esc(tx.final || "")}"><span class="st ${f[0]}">${esc(f[1])}</span>${tx.bind && tx.bind.requested_s ? ` <span class="st st-info">bind window ${esc(tx.bind.requested_s)} s</span>` : ""}</p>${tx.error ? errBox(tx.error) : ""}${tx.mismatch ? `<p>Fields that differ: <b>${esc(tx.mismatch.join(", "))}</b>. The run is blocked.</p>` : ""}`;
  }
  function recoveryButtons(tx) {
    if (isEffective(tx)) return `<p><button type="button" data-goto="run">Continue to the run</button></p>`;
    return `<p class="row"><button type="button" class="sec" id="wbrestore" ${W.state && W.state.connection === "lost" ? "disabled" : ""}>Restore baseline (EdgeTX preset)</button><span class="small mut">${W.state && W.state.ownership === "computer" ? "or STOP CONTROL in the header. " : ""}Read back again before believing any configuration.</span></p>`;
  }
  function reqRep(c) {
    const d = c && c.derived, tx = W.tx && sameSession(W.tx) ? W.tx : null, ex = tx && tx.expected;
    const eff = W.state && W.state.effective;
    const rb = tx && (tx.revoked || (tx.final === "effective" && (controlEnded(tx) || (same(readbackDiff(tx), []) && nowDiff(tx).length)))) ? eff : (tx && tx.readback);   // once control has ended, the firmware's current readback is what counts
    const reqSrc = c ? (presetOf(c) && !(W.caps && W.caps.candidates && W.caps.candidates.supported) ? presetOf(c) : "CU") : "—";
    const rows = [["Configuration (RXnn preset, CU runtime candidate)", ex ? ex.src : reqSrc, rb ? rb.src : null],
      ["Flight address", ex ? ex.address : d && d.address, rb && rb.address], ["Hops (traversal order)", (ex ? ex.hops : d && d.hops || []).join(","), rb && rb.hops && rb.hops.join(",")],
      ["Row · order", d ? `${d.row} · ${d.order}` : "", rb ? `${rb.row} · ${rb.order}` : null], ["A1 count", c ? c.bind.a1_count : "", rb && rb.a1_count],
      ["Bind context (bd)", ex ? ex.bind_context : 0, rb ? rb.bind_context : null],
      ["Effective digest", ex ? ex.digest : d && d.expected_digest, rb && rb.digest]];
    const cell = (a, b) => b === null || b === undefined ? `<td class="un">not reported</td>` : `<td class="${String(a) === String(b) ? "eq" : "ne"}">${esc(b)} ${String(a) === String(b) ? "✔" : "✖ differs"}</td>`;
    const BD = { 0: "no bind (flight start)", 1: "computer-initiated bind", 2: "radio bind: EdgeTX identity" };
    return `<table class="reqrep"><thead><tr><th scope="col">Field</th><th scope="col">Requested (host derivation)</th><th scope="col">Reported (firmware readback)</th></tr></thead><tbody>
      ${rows.map(([k, a, b]) => `<tr><th scope="row">${k}</th><td><code>${esc(a)}</code></td>${cell(a, b)}</tr>`).join("")}</tbody></table>
      <p class="small mut">Reported column: ${rb ? `CFG readback (epoch ${esc(rb.fw_epoch)}; bind context ${esc(BD[rb.bind_context] || rb.bind_context)}) ${modeBadge(W.state)}` : "nothing read back in this session"}. An APPLIED reply alone is never shown as effective; bd=2 is never effective.</p>`;
  }
  function txTimeline() {
    if (!W.tx) return "<p class='mut'>No transaction yet.</p>";
    return `<ol class="small">${W.tx.states.map(s => `<li><b>${esc(s.state)}</b> · ${esc(s.basis)} <span class="mut">(${esc(s.host_ms)} ms)</span></li>`).join("")}</ol><p class="small">Final: <b>${esc(W.tx.final)}</b> · session <code>${esc(W.tx.session_id || "?")}</code></p>`;
  }
  function runPanel(c) {
    if (!isEffective(W.tx)) return `<p class="mut">A run starts only from a read-back effective configuration of this session.</p>`;
    if (!W.run || W.run.stopped) {
      // D4/C-3: the backend says whether its run sentence is a placeholder; without an explicit "operational" it is one
      const au = (W.caps && W.caps.authorization) || {}, placeholder = au.operational !== true;
      const sentence = (au.run_sentence || "I authorize this aircraft-off run of {cid}").replace("{cid}", c.candidate_id);
      return `<p>Type the authorization for <b>this run</b>. It is never filled in for you and never reused.</p>
       ${placeholder ? `<p class="note" data-placeholder-auth><span class="st st-sim">placeholder sentence</span> The ${esc(W.state && W.state.mode || "")} backend says this sentence is a placeholder. It is <b>not</b> an operational authorization; the real wording belongs to the hardware gate (COORDINATION.md C-3).</p>` : ""}
       <p class="small">Required sentence: <q id="wbsentence">${esc(sentence)}</q></p>
       <label for="wbauth">Authorization</label><input type="text" id="wbauth" autocomplete="off" spellcheck="false" style="width:100%">
       <p><button type="button" id="wbstart">Start the run</button></p><div id="wbmsg"></div>`;
    }
    return `<p><span class="st st-rec">run ${esc(W.run.run_id)} active</span></p><div id="wbguide"></div>
      <fieldset><legend>Your observations (your statements, stored apart from firmware evidence)</legend>
      ${Object.entries(OBS).map(([k, l]) => `<label class="in"><input type="radio" name="wbobs" value="${k}"> ${esc(l)}</label>`).join("")}
      <label for="wbobsval">Value or note</label><input type="text" id="wbobsval" style="width:100%"><p><button type="button" class="sec" id="wbobsadd">Record observation</button> <span id="wbobsn" class="small mut">${W.run.n || 0} recorded</span></p></fieldset>
      <p><button type="button" id="wbstop">Finish run and seal evidence</button></p><div id="wbmsg"></div>`;
  }
  function armDialog() {
    const d = ctx.dlg || $("#dlg");
    d.innerHTML = `<h2 id="dlgt">Authorize computer control for this run</h2><p class="small">Nothing is ticked for you, the lease is not filled in, and nothing is remembered for the next run. Closing this dialog authorizes nothing.</p>
      ${Object.entries(CONFIRM).map(([k, t]) => `<label class="in"><input type="checkbox" data-conf="${k}"> <b>${k}</b> ${esc(t)}</label>`).join("")}
      <label for="wblease">Lease, seconds (1–120)</label><input type="number" id="wblease" min="1" max="120" value="">
      <p class="small mut">STOP CONTROL in the header ends computer control at any time. It does not switch RF off: EdgeTX External RF off or radio power does.</p>
      <p class="row"><button type="button" class="sec" id="wbarmno">Cancel</button><span class="sp"></span><button type="button" id="wbarmyes" disabled>Arm for this run</button></p><div id="wbarmmsg"></div>`;
    const upd = () => { const ok = $$("[data-conf]").every(x => x.checked) && /^\d+$/.test($("#wblease").value) && +$("#wblease").value >= 1 && +$("#wblease").value <= 120; $("#wbarmyes").disabled = !ok; };
    $$("[data-conf]").forEach(x => x.onchange = upd); $("#wblease").oninput = upd;
    $("#wbarmno").onclick = () => d.close();
    $("#wbarmyes").onclick = async () => { const conf = {}; $$("[data-conf]").forEach(x => conf[x.dataset.conf] = x.checked);
      const r = await wb("session/arm", "POST", { confirmations: conf, lease_s: +$("#wblease").value });
      if (!r.ok) { $("#wbarmmsg").innerHTML = errBox(r.error); return; }
      d.close(); W.stage = "apply"; await refreshAll(); };
    d.showModal();
  }
  async function refreshAll() { if (root.UPL.shell) root.UPL.shell.refresh(); await workbenchView(); }
  function bindWorkbench() {
    $$("[data-stage]").forEach(b => b.onclick = () => { W.stage = b.dataset.stage; workbenchView(); });
    $$("[data-goto]").forEach(b => b.onclick = () => { W.stage = b.dataset.goto; workbenchView(); });
    $$("[data-pick]").forEach(b => b.onclick = () => { const be = W.bindEntry;
      if (be && be.cand !== b.dataset.pick) {                                   // dropped, and said so: it belongs to the other candidate
        W.bindEntry = null;
        if (be.checked) W.notice = { kind: "bind-dropped", text: `The computer bind entered for ${be.cand}${be.value ? ` (${be.value} s)` : ""} is not carried over to ${b.dataset.pick}. Enter it again in the Apply panel if you want it.` };
      }
      W.sel = b.dataset.pick; W.validation = null; W.stage = "candidate"; workbenchView(); });
    const on = (id, fn) => { const e = $(id); if (e) e.onclick = fn; };
    on("#wbopen", async () => { const pick = ($("input[name=wbmode]:checked") || {}).value || "fixture";
      const chosen = ($("input[name=wbport]:checked") || {}).value;
      if (pick === "serial-real" && !chosen) { $("#wbmsg").innerHTML = `<div class="err" role="alert" data-refusal-kind="syntax"><b>PORT_NOT_FOUND</b>: choose the module's port from the list first. Listing opens no port.</div>`; return; }
      const mode = pick.startsWith("serial") ? "serial" : pick, port = pick === "serial-real" ? chosen : pick === "serial-virtual" ? "virtual" : undefined;
      const r = await wb("session/open", "POST", { mode, port, fixture_profile: $("#fxprof") ? $("#fxprof").value : "e1", fixture_scenario: $("#fxscen") ? $("#fxscen").value : "normal" });
      if (!r.ok) { $("#wbmsg").innerHTML = errBox(r.error); return; } W.tx = null; W.stale = null; W.validation = null; W.bindEntry = null; if (W.run && !W.run.sealed) W.run = null; W.stage = "caps"; await refreshAll(); });
    on("#wbportlist", async () => { W.ports = await wb("ports"); const d = $("#wbportrows"); if (d) d.innerHTML = portRows(); });
    on("#wbval", async () => { const c = cand(W.sel); W.validation = await wb("validate", "POST", { candidate: c }); W.stage = W.validation.valid ? "arm" : "validate"; await workbenchView(); });
    on("#wbarm", armDialog);
    const panelCand = () => { const b = $("#wbapply"); return b ? b.dataset.candidate : null; };
    const keepBind = (b, v) => { W.bindEntry = { cand: panelCand(), checked: !!(b && b.checked), value: v ? v.value : "" }; };
    const bc = $("#wbbind"); if (bc) bc.onchange = () => { const v = bc.closest("fieldset").querySelector("#wbbinds");
      v.disabled = !bc.checked; if (!bc.checked) { v.value = ""; } keepBind(bc, v); };
    // ONE stage result beside Apply: the candidate together with the bind window that Apply would send
    const bindNow = () => { const b = $("#wbbind"), v = $("#wbbinds"); return b && b.checked && v && /^\d+$/.test(v.value.trim()) ? +v.value.trim() : null; };
    const showStage = async () => { const c = cand(W.sel); if (!c) return; const b = bindNow(), o = await stageCheck(c, b);
      if (b !== bindNow()) return;                                              // a newer entry is on its way
      const w = $("#wbstage"); if (w) w.innerHTML = stageHtml(o) + (b != null ? `<p class="small mut" data-stage-bind="${b}">For ${esc(c.candidate_id)} with a ${b} s computer bind. The field keeps the firmware's range; emulation runs it.</p>` : ""); };
    const bs = $("#wbbinds"); if (bs) bs.oninput = () => { keepBind(bc, bs); showStage(); };
    if (bc) bc.addEventListener("change", showStage);
    if (bc && bc.checked) showStage();                                          // an entry kept across a redraw
    // fill the stage marks for every listed candidate as the answers arrive, in place: a re-render here would reset what
    // the operator is entering (the bind window, for one)
    { const miss = allCands().filter(x => stageCached(x) === undefined);
      for (const x of miss) stageCheck(x).then(o => { const b = doc.querySelector(`[data-pick="${CSS.escape(x.candidate_id)}"]`);
        if (!b || b.querySelector("[data-stage-badge]") || !o || !o.stage || o.stage.result !== "outside") return;
        b.insertAdjacentHTML("beforeend", ` <span class="st st-warn" data-stage-badge="${esc(x.candidate_id)}" title="${esc(o.stage.outside.map(v => v.rule + " " + v.text).join("; "))}">outside ${esc(o.stage.stage)}</span>`);
        if (x.candidate_id === W.sel) { const w = $("#wbstage"); if (w) w.innerHTML = stageHtml(o); } }); }
    // CF-37: Apply sends the candidate named on the button that was pressed and the bind shown for it, or nothing, saying why
    const applyBtn = $("#wbapply"); if (applyBtn) applyBtn.onclick = async () => {
      const b = applyBtn, named = b.dataset.candidate, msg = b.closest("[data-stage-panel]").querySelector("#wbmsg");
      if (W.applying) return;
      if (!named || named !== W.sel) {
        W.notice = { kind: "apply-refused", text: `Nothing was sent. The Apply button named ${named || "no candidate"}, but ${W.sel} was picked since. Check the candidate and the bind, then press Apply again.` };
        if (msg) msg.innerHTML = `<div class="err" role="alert" data-apply-refused>${esc(W.notice.text)}</div>`;
        return;
      }
      const be = W.bindEntry && W.bindEntry.cand === named ? W.bindEntry : null;
      const body = { candidate_id: named }; if (be && be.checked) body.bind_s = /^\d+$/.test(be.value.trim()) ? +be.value.trim() : be.value;
      W.applying = true; b.disabled = true; b.textContent = "Applying… waiting for the commit point";
      $("#wbmsg").innerHTML = `<p class="small" data-pending>Pending: staged configurations take effect only at the next protocol restart. STOP CONTROL withdraws it.</p>`;
      let r; try { r = await wb("apply", "POST", body); } finally { W.applying = false; }
      if (!r.ok && !r.final) { const m = $("#wbmsg"); if (m) m.innerHTML = errBox(r.error); const nb = $("#wbapply"); if (nb) { nb.disabled = false; nb.textContent = "Apply " + named; } return; }
      if (W.notice && ["apply-refused", "bind-dropped"].includes(W.notice.kind)) W.notice = null;
      W.bindEntry = null;
      const st = await wb("state");
      if (r.session_id && st.session_id && r.session_id !== st.session_id) { W.stale = r; W.tx = null; }
      else { W.tx = r; W.stale = null; }
      W.stage = "readback"; await refreshAll(); };
    on("#wbrestore", async () => { const r = await wb("restore-baseline", "POST", {}); if (!r.ok) alertBox(r.error); W.tx = null; W.stage = "apply"; await refreshAll(); });
    on("#wbstart", async () => { const r = await wb("experiment/start", "POST", { candidate_id: W.sel, definition_id: runDefinition(), authorization_text: $("#wbauth").value });
      if (!r.ok) { $("#wbmsg").innerHTML = errBox(r.error); return; } W.run = { run_id: r.run_id, steps: r.steps, n: 0 }; await workbenchView(); });
    on("#wbobsadd", async () => { const k = ($("input[name=wbobs]:checked") || {}).value; if (!k) { $("#wbobsn").textContent = "choose what you observed"; return; }
      const r = await wb("experiment/observation", "POST", { run_id: W.run.run_id, step: "observe", kind: k, value: $("#wbobsval").value, note: $("#wbobsval").value });
      if (!r.ok) { $("#wbobsn").textContent = r.error.message; return; } W.run.n = r.observations; $("#wbobsn").textContent = r.observations + " recorded"; $("#wbobsval").value = ""; });
    on("#wbstop", async () => { const r = await wb("experiment/stop", "POST", { run_id: W.run.run_id }); if (!r.ok) { $("#wbmsg").innerHTML = errBox(r.error); return; }
      const ev = await wb("evidence/" + W.run.run_id); Object.assign(W.run, { stopped: true, sealed: ev.ok, sha256: ev.sha256, record: ev.run }); W.stage = "record"; await refreshAll(); });
    on("#wbnext", async () => { W.run = null; W.validation = null; W.tx = null; W.notice = null; W.stage = "candidate"; await workbenchView(); });
    const g = $("#wbguide"); if (g && root.UPL.guide) root.UPL.guide.card(g, observeInstr(), root.UPL.guide.txConfig("workbench"), {});
  }
  /* watch the backend while on the Workbench: revocations, lease expiry and connection loss appear without a click */
  // 0032: one watch at a time. A poll waits for the previous one (state, and the redraw it started) before it asks again;
  // one that never comes back is given up after POLL_LOST_MS. After STOP CONTROL the page redraws from the next answer
  // asked after the STOP, whatever its signature, so an older view (a green EFFECTIVE) can't stay standing.
  const POLL_LOST_MS = 10000;
  let polling = null, pollingSince = 0, redrawNext = false;
  async function watchOnce(force) {
    if (!ctx || !/^#\/workbench/.test(location.hash) || doc.hidden || doc.querySelector("dialog[open]")) return;
    if (!force) {
      const a = doc.activeElement; if (a && a.matches && a.matches("input,textarea,select")) return;
      if (doc.querySelector("[data-pending]")) return;
    }
    const must = redrawNext;                                   // only a poll asked after STOP CONTROL answers for it
    const st = await wb("state"); if (!st.ok) return;
    const before = W.sig; W.state = st;
    if (must || sig() !== before) { redrawNext = false; await workbenchView(); }
  }
  function watch(force) {
    if (polling && Date.now() - pollingSince < POLL_LOST_MS) return polling;
    const mine = polling = watchOnce(force).catch(() => null); pollingSince = Date.now();
    mine.finally(() => { if (polling === mine) polling = null; });
    return mine;
  }
  setInterval(() => { watch(false); }, 1500);
  root.addEventListener("upl-stop", () => {                    // STOP CONTROL was pressed in the header
    redrawNext = true;
    const earlier = polling && Date.now() - pollingSince < POLL_LOST_MS ? polling : null;
    (earlier ? Promise.race([earlier, new Promise(r => setTimeout(r, POLL_LOST_MS))]) : Promise.resolve())
      .then(() => { if (polling === earlier) polling = null; return watch(true); });
  });
  function alertBox(e) { const d = doc.createElement("div"); d.innerHTML = errBox(e); ctx.main.prepend(d.firstChild); }
  function observeInstr() {
    return { schema: root.UPL.instr.SCHEMA, source: { kind: "candidate-run", candidate: W.sel, run: W.run && W.run.run_id }, text: "Watch the aircraft. Record what you see.", kind: "sequence", stage: "act",
      timing: { type: "none" }, headline: "Observe and record", settings: null, power: null, optional: false,
      steps: ["Keep propellers off and the aircraft restrained.", "Watch the control surfaces and the motor indicator.", "Record each observation below; RF replies are never counted as binding."].map((t, i) => ({ n: i + 1, text: t, timing: { type: "none" }, safety: i === 0 })) };
  }

  /* ---------------------------------------------------------------- Candidates and editor */
  async function candidatesView(id) {
    const caps = await loadBasics();
    if (id) return editorView(id);
    ctx.main.innerHTML = `<div class="row"><h2 style="margin:0">Identity candidates</h2>${modeBadge(caps)}<span class="sp"></span><a class="btn" href="#/candidates/new">New arbitrary candidate</a><a class="btn sec" href="#/compare">Compare</a></div>
      ${learn("A candidate is a complete configuration: an identity and the bind behaviour. Derived values (address CRC, hop row, order, channels) follow the published rule unless you override them explicitly.")}
      <div class="card"><table><thead><tr><th scope="col">Candidate</th><th scope="col">Label</th><th scope="col">Identity</th><th scope="col">Address</th><th scope="col">Hops</th><th scope="col">Overrides</th><th scope="col">On this firmware</th></tr></thead><tbody>
      ${allCands().map(c => { const a = applicability(c); return `<tr><td><a href="#/candidates/${esc(c.candidate_id)}">${esc(c.candidate_id)}</a>${c.immutable ? ' <span class="st st-idle">reference</span>' : ""}</td><td>${esc(c.label || "")}</td>
       <td><code>${esc(c.identity.id)}</code></td><td><code>${esc(c.derived ? c.derived.address : "")}</code></td><td><code>${esc(c.derived ? c.derived.hops.join(",") : "")}</code></td>
       <td>${c.derived && c.derived.overrides_in_effect.length ? esc(c.derived.overrides_in_effect.join(", ")) : "—"}</td><td><span class="st ${a.ok === true ? "st-ok" : a.ok === false ? "st-warn" : "st-idle"}">${esc(a.ok === true ? "applicable" : a.ok === false ? "needs firmware" : "open a session")}</span></td></tr>`; }).join("")}
      </tbody></table></div>`;
  }
  function fieldSupport(path, c) {
    const caps = W.caps;
    if (!caps || !caps.instrument) return ["st-idle", "capability unknown (no session)"];
    if (caps.candidates && caps.candidates.supported) return (caps.candidates.fields || []).includes(FIELD_KEY[path]) ? ["st-ok", "runtime"] : ["st-warn", "not in CAPS"];
    return ["st-warn", presetOf(c) ? "preset only" : "needs cv=1"];
  }
  async function editorView(id) {
    const c = id === "new" ? { format: "rc-lab-candidate/1", label: "", protocol: "sgf22-f35", aircraft_family: "unknown", origin: { kind: "new" }, immutable: false,
      identity: { id: "", a0: "55" }, overrides: { crc: null, row: null, order: null, hops: null }, bind: { a1_count: 14, grid: false, listen: false, cold_a1: false, reconnect: false }, notes: "" } : cand(id);
    if (!c) { ctx.main.innerHTML = `<div class="err">No candidate ${esc(id)}.</div>`; return; }
    const ro = !!c.immutable, ov = c.overrides || {}, b = c.bind, dv = c.derived || {};
    const F = (path, label, input, help) => { const [cls, t] = fieldSupport(path, c); return `<div class="wbf" data-field="${path}"><label for="f-${path}">${label}<br><code class="small mut">${path} → SET ${FIELD_KEY[path] || ""}</code></label>
      <div>${input}</div><div class="small"><span class="st ${cls}">${esc(t)}</span> ${help || ""}<div class="ferr" id="e-${path}"></div></div></div>`; };
    const txt = (path, v, ph, w = 9) => `<input type="text" id="f-${path}" data-path="${path}" value="${esc(v ?? "")}" placeholder="${esc(ph || "")}" size="${w}" ${ro ? "readonly" : ""} autocomplete="off" spellcheck="false">`;
    const chk = (path, v) => `<input type="checkbox" id="f-${path}" data-path="${path}" ${v ? "checked" : ""} ${ro ? "disabled" : ""}>`;
    ctx.main.innerHTML = `<p class="small"><a href="#/candidates">Candidates</a> / ${esc(c.candidate_id || "new candidate")}</p>
      <div class="row"><h2 style="margin:0">${esc(c.label || c.candidate_id || "New arbitrary candidate")}</h2>${ro ? '<span class="st st-idle">reference · immutable</span>' : `<span class="st st-info">origin: ${esc((c.origin || {}).kind || "")} ${esc((c.origin || {}).of || "")}</span>`}${modeBadge(W.capsResp)}
      <span class="sp"></span>${c.candidate_id ? '<button type="button" class="sec" id="cdup">Duplicate</button>' : ""}${ro ? "" : `<button type="button" id="csave">${c.candidate_id ? "Save as new revision" : "Save candidate"}</button>`}<a class="btn sec" href="#/workbench" id="cuse">Use in Workbench</a></div>
      <div class="wbedit"><div class="card"><h3>Identity</h3>
       ${F("identity.id", "Identity (3 bytes)", txt("identity.id", c.identity.id, "e.g. 090013", 8), "six hex digits")}
       ${F("identity.a0", "Address byte 0", txt("identity.a0", c.identity.a0 || "55", "55", 4), "default 55")}
       <h3>Derived values and explicit overrides</h3><p class="small mut">Leave an override empty to use the derived value. An override is reported as an override everywhere.</p>
       ${F("overrides.crc", "Address CRC", txt("overrides.crc", ov.crc, "derived " + ((dv.rule_defaults || {}).crc || ""), 4), "CRC-8/0x07 over a0 + id")}
       ${F("overrides.row", "Hop row", txt("overrides.row", ov.row, "derived " + ((dv.rule_defaults || {}).row ?? ""), 4), "0–4; derived = selector mod 5")}
       ${F("overrides.order", "Traversal order", txt("overrides.order", ov.order, "derived " + ((dv.rule_defaults || {}).order ?? ""), 4), "0–3; derived = selector & 3")}
       ${F("overrides.hops", "Explicit hop channels", txt("overrides.hops", ov.hops ? ov.hops.join(",") : "", "derived " + ((dv.rule_defaults || {}).hops || []).join(","), 16), "four distinct channels 0–83, in traversal order; replaces row and order")}
       <h3>Bind behaviour</h3>
       ${F("bind.a1_count", "A1 count", txt("bind.a1_count", b.a1_count, "", 4), "0–40; 0 only with reconnect")}
       ${F("bind.grid", "Stock grid", chk("bind.grid", b.grid), "2 extra A0 after the ACK and A1 on the A0 grid")}
       ${F("bind.listen", "Confirmation listen", chk("bind.listen", b.listen), "700 µs; not with cold A1")}
       ${F("bind.cold_a1", "Cold A1", chk("bind.cold_a1", b.cold_a1), "power-down after each A1")}
       ${F("bind.reconnect", "Reconnect only", chk("bind.reconnect", b.reconnect), "flight without bind; excludes grid, listen, cold")}
       <h3>Record</h3><label for="f-label">Label</label><input type="text" id="f-label" value="${esc(c.label || "")}" ${ro ? "readonly" : ""} style="width:100%">
       <label for="f-family">Aircraft family (recorded, never changes a rule)</label><select id="f-family" ${ro ? "disabled" : ""}>${["P-51", "F-35", "unknown"].map(x => `<option ${c.aircraft_family === x ? "selected" : ""}>${x}</option>`).join("")}</select>
       <label for="f-notes">Notes (never sent to firmware)</label><textarea id="f-notes" rows="2" style="width:100%" ${ro ? "readonly" : ""}>${esc(c.notes || "")}</textarea></div>
      <div><div class="card"><h3>Derived view</h3><div id="cderived">${derivedKv(c.derived)}</div><div id="cerrs"></div><div id="cstage" aria-live="polite"></div>
       <p class="small mut">Derivation: ${esc(dv.rule || "milestone-e/reference")} (independent of the firmware code). The firmware's CFG readback is the authority on what actually ran.</p></div>
       <div class="card"><h3>Expected IDENT log record</h3><p class="small"><code id="cident">${dv.ident_record ? `${dv.ident_record.id},${dv.ident_record.crc},${dv.ident_record.hops}` : "—"}</code></p><p class="small mut">What the firmware's diagnostic logger must write at the restart that uses this candidate.</p></div>
       <div class="card"><h3>Revision</h3><p class="small">${!c.candidate_id ? "not saved yet" : c.revision ? `created ${esc(c.revision.created_utc)}${c.revision.supersedes ? ` · supersedes ${esc(c.revision.supersedes)}` : ""}` : "reference: RUNTIME_PARAMETER_INVENTORY.md §5"}</p></div></div></div><div id="cmsg"></div>`;
    const read = () => { const g = p => doc.getElementById("f-" + p); const num = v => v.trim() === "" ? null : (/^\d+$/.test(v.trim()) ? +v.trim() : v.trim());
      return { format: "rc-lab-candidate/1", candidate_id: ro ? c.candidate_id : c.candidate_id, label: g("label").value, protocol: c.protocol || "sgf22-f35", aircraft_family: g("family").value,
        origin: c.origin, immutable: false, identity: { id: g("identity.id").value.trim().toUpperCase(), a0: (g("identity.a0").value.trim() || "55").toUpperCase() },
        overrides: { crc: g("overrides.crc").value.trim() ? g("overrides.crc").value.trim().toUpperCase() : null, row: num(g("overrides.row").value), order: num(g("overrides.order").value),
          hops: g("overrides.hops").value.trim() ? g("overrides.hops").value.split(/[,\s]+/).filter(Boolean).map(x => /^\d+$/.test(x) ? +x : x) : null },
        bind: { a1_count: num(g("bind.a1_count").value), grid: g("bind.grid").checked, listen: g("bind.listen").checked, cold_a1: g("bind.cold_a1").checked, reconnect: g("bind.reconnect").checked },
        notes: g("notes").value }; };
    let t = null;
    const check = async () => { const r = await wb("validate", "POST", { candidate: read() }); $$(".ferr").forEach(x => x.textContent = ""); $$(".wbf").forEach(x => x.classList.remove("bad"));
      if (!r.ok && r.error) { $("#cerrs").innerHTML = errBox(r.error); return r; }
      $("#cerrs").innerHTML = r.valid ? '<p class="st st-ok">valid</p>' : r.errors.map(e => errBox(e)).join("");
      for (const e of r.errors || []) { const el = doc.getElementById("e-" + e.field); if (el) { el.textContent = e.code + ": " + e.message; el.closest(".wbf").classList.add("bad"); } }
      if (r.derived) { const dd = r.derived; $("#cderived").innerHTML = derivedKv(dd); const ir = dd.ident_record; if (ir) $("#cident").textContent = `${ir.id},${ir.crc},${ir.hops}`;
        const rd = dd.rule_defaults || {}; const ph = { "overrides.crc": rd.crc, "overrides.row": rd.row, "overrides.order": rd.order, "overrides.hops": (rd.hops || []).join(",") };
        for (const [k, v] of Object.entries(ph)) { const el = doc.getElementById("f-" + k); if (el) el.placeholder = "derived " + v; } }
      $("#cstage").innerHTML = r.valid ? stageHtml(await stageCheck(read())) : "";
      return r; };
    if (c.identity && c.identity.id) stageCheck(c).then(o => { const el = $("#cstage"); if (el && !el.innerHTML) el.innerHTML = stageHtml(o); });
    if (!ro) $$("[data-path], #f-label, #f-family, #f-notes").forEach(x => x.addEventListener("input", () => { clearTimeout(t); t = setTimeout(check, 250); }));
    if (!ro) $$("input[type=checkbox][data-path]").forEach(x => x.addEventListener("change", check));
    if ($("#cdup")) $("#cdup").onclick = async () => { const r = await wb("candidates", "POST", { duplicate_of: c.candidate_id, label: (c.label || c.candidate_id) + " (copy)" });
      if (!r.ok) { $("#cmsg").innerHTML = errBox(r.error); return; } W.cands = null; ctx.go("#/candidates/" + r.candidate_id); };
    const sv = $("#csave"); if (sv) sv.onclick = async () => { const v = await check(); if (!v.valid) return;
      const body = read(); if (!c.candidate_id) delete body.candidate_id;
      const r = await wb("candidates", "POST", { candidate: body }); if (!r.ok) { $("#cmsg").innerHTML = errBox(r.error); return; } ctx.go("#/candidates/" + r.candidate_id); };
    $("#cuse").onclick = () => { if (!c.candidate_id) return; W.sel = c.candidate_id; W.validation = null; W.stage = "candidate"; };
  }

  /* ---------------------------------------------------------------- Compare */
  async function compareView() {
    await loadBasics();
    const q = new URLSearchParams((location.hash.split("?")[1]) || "");
    let ids = (q.get("ids") || "").split(",").filter(cand);
    if (!ids.length) ids = ["ref-RX00", "ref-RX01", "ref-RX04", ...W.cands.candidates.slice(-1).map(c => c.candidate_id)].filter(cand).slice(0, 4);
    const cs = ids.map(cand), runs = await wb("runs");
    const rows = [["Identity", c => c.identity.id], ["a0", c => c.identity.a0 || "55"], ["Address", c => c.derived && c.derived.address], ["Hop row · order", c => c.derived && `${c.derived.row} · ${c.derived.order_name}`],
      ["Channels", c => c.derived && c.derived.hops.join(",")], ["Overrides", c => c.derived && (c.derived.overrides_in_effect.join(", ") || "none")], ["A1 count", c => c.bind.a1_count],
      ["Grid", c => c.bind.grid ? "yes" : "no"], ["Listen", c => c.bind.listen ? "yes" : "no"], ["Cold A1", c => c.bind.cold_a1 ? "yes" : "no"], ["Reconnect only", c => c.bind.reconnect ? "yes" : "no"],
      ["Expected digest", c => c.derived && c.derived.expected_digest], ["On this firmware", c => applicability(c).ok === true ? "applicable" : applicability(c).ok === false ? "needs firmware" : "unknown"]];
    const rr = (runs.runs || []);
    ctx.main.innerHTML = `<div class="row"><h2 style="margin:0">Compare candidates</h2>${modeBadge(runs)}</div>
      <p class="small">Differences are highlighted. Outcomes keep every observation; there is no pass/fail column.</p>
      <div class="card"><label for="cmpadd">Add a candidate</label><div class="row"><select id="cmpadd">${allCands().map(c => `<option value="${esc(c.candidate_id)}">${esc(c.candidate_id)} · ${esc(c.label || "")}</option>`).join("")}</select>
      <button type="button" class="sec" id="cmpgo">Add</button><button type="button" class="sec" id="cmpclr">Clear</button></div></div>
      <div class="card" style="overflow-x:auto"><table class="cmp"><thead><tr><th scope="col">Field</th>${cs.map(c => `<th scope="col"><a href="#/candidates/${esc(c.candidate_id)}">${esc(c.candidate_id)}</a><br><span class="small mut">${esc(c.label || "")}</span></th>`).join("")}</tr></thead><tbody>
      ${rows.map(([k, f]) => { const v = cs.map(c => String(f(c) ?? "")); const diff = new Set(v).size > 1; return `<tr><th scope="row">${k}</th>${v.map(x => `<td class="${diff ? "diff" : ""}"><code>${esc(x)}</code></td>`).join("")}</tr>`; }).join("")}
      <tr><th scope="row">Runs (Workbench)</th>${cs.map(c => `<td>${rr.filter(r => r.candidate_id === c.candidate_id).map(r => `<span class="st ${r.final === "effective" ? "st-ok" : "st-warn"}">${esc(r.run_id.slice(-10))}: ${esc(r.final)} · ${r.observations} obs</span>`).join(" ") || '<span class="small mut">not run</span>'}</td>`).join("")}</tr>
      </tbody></table></div><p class="small mut">Radio-selected preset runs are compared on the <a href="#/campaign">Preset campaigns</a> page of each collection.</p>`;
    $("#cmpgo").onclick = () => { const n = [...new Set([...ids, $("#cmpadd").value])].slice(-6); ctx.go("#/compare?ids=" + n.join(",")); };
    $("#cmpclr").onclick = () => ctx.go("#/compare?ids=" + ($("#cmpadd").value));
  }

  /* ---------------------------------------------------------------- Radio-selected preset campaigns */
  async function campaignView(cid, runId) {
    if (!cid) {
      const { collections } = await ctx.api("collections");
      ctx.main.innerHTML = `<h2>Preset campaigns</h2><p>A radio-selected campaign tests the ten reference presets with <b>one module</b> and the R2 diagnostic image: you select each preset at the radio (EdgeTX receiver number), record read-only, and the application checks the firmware's IDENT record against the reference derivation.</p>
        <p class="note">An intermediate capability. Runtime identity candidates (Milestone E) replace it: they need no receiver-number changes and allow any identity.</p>
        <div class="card"><h3>Choose the collection</h3>${collections.length ? `<ul>${collections.map(c => `<li><a href="#/campaign/${esc(c.id)}">${esc(c.name)}</a> <span class="small mut">${c.sessions} session(s)</span></li>`).join("")}</ul>` : '<p>No collection yet. <a href="#/">Create one</a> first.</p>'}</div>`;
      return;
    }
    if (runId) return campaignRunView(cid, runId);
    const [cp, col] = await Promise.all([ctx.api(`campaign/${encodeURIComponent(cid)}`), ctx.api("collections/" + encodeURIComponent(cid))]);
    W.campaign = cp;
    const refs = cp.references, items = cp.queue.items, active = items.findIndex(x => x.status === "active") >= 0 ? items.findIndex(x => x.status === "active") : items.findIndex(x => x.status === "queued");
    const act = active >= 0 ? refs.find(r => r.candidate_id === items[active].candidate_id) : null;
    const withRaw = (col.sessions || []).filter(s => /replay|p51|record/i.test(String(s.mode)) || true);
    ctx.main.innerHTML = `<p class="small"><a href="#/campaign">Preset campaigns</a> / ${esc(col.name)}</p>
      <div class="row"><h2 style="margin:0">${esc(col.name)}: preset campaign</h2><span class="st st-ok">read-only recording · one module</span></div>
      <div class="wbgrid"><div class="card wbq"><h3>Queue</h3>${items.length ? `<ol class="cq">${items.map((it, i) => { const r = refs.find(x => x.candidate_id === it.candidate_id);
        return `<li class="${i === active ? "sel" : ""}"><b>${esc(it.candidate_id)}</b> <span class="small">${esc(r ? r.label : "")}</span><br><span class="st ${({ recorded: "st-ok", active: "st-info", queued: "st-idle", paused: "st-warn", skipped: "st-idle" })[it.status] || "st-idle"}">${esc(it.status)}</span>
        ${(it.runs || []).map(x => `<a class="small" href="#/campaign/${esc(cid)}/${esc(x)}">${esc(x)}</a>`).join(" ")}
        <span class="row small"><button type="button" class="sec" data-q="status" data-i="${i}" data-s="${it.status === "paused" ? "queued" : "paused"}">${it.status === "paused" ? "Resume" : "Pause"}</button><button type="button" class="sec" data-q="status" data-i="${i}" data-s="skipped">Skip</button><button type="button" class="sec" data-q="status" data-i="${i}" data-s="queued">Retry</button><button type="button" class="sec" data-q="move" data-i="${i}" data-to="${i - 1}" aria-label="Move up">↑</button><button type="button" class="sec" data-q="remove" data-i="${i}">Remove</button></span></li>`; }).join("")}</ol>` : "<p class='mut'>Empty. Add presets below.</p>"}
        <label for="cqadd">Add a reference preset</label><div class="row"><select id="cqadd">${refs.map(r => `<option value="${esc(r.candidate_id)}">${esc(r.label)}</option>`).join("")}</select><button type="button" id="cqaddb">Add</button></div>
        <p class="small mut">History is kept; nothing is deleted from recorded runs.</p></div>
      <div>${act ? `<div class="card"><h3>Next: ${esc(act.candidate_id)}</h3><div id="cqguide"></div>
        <p class="small">Record with the <a href="/p51">P51 R2 workflow</a> read-only recorder (receiver number ${esc(presetOf(act).slice(2))}, the exact confirmation is asked there), or import a preserved capture there for an offline check.</p></div>` : ""}
       <div class="card"><h3>Associate a recorded session</h3><p class="small">The application reads the session's diagnostic log, compares every IDENT record with the reference derivation, and seals a run record. It opens no port.</p>
        <div class="row"><label>Preset <select id="cqref">${refs.map(r => `<option value="${esc(r.candidate_id)}" ${act && r.candidate_id === act.candidate_id ? "selected" : ""}>${esc(r.candidate_id)}</option>`).join("")}</select></label>
        <label>Session <select id="cqsess">${withRaw.map(s => `<option value="${esc(s.id)}">${esc(s.id)} · ${esc(s.mode)}</option>`).join("")}</select></label><button type="button" id="cqlink" ${withRaw.length ? "" : "disabled"}>Verify and record</button></div><div id="cqmsg"></div></div>
       <div class="card"><h3>Runs</h3>${cp.runs.length ? `<table><thead><tr><th scope="col">Run</th><th scope="col">Preset</th><th scope="col">Identity check</th><th scope="col">Evidence</th><th scope="col">p51_decide verdicts</th><th scope="col">Session</th></tr></thead><tbody>
        ${cp.runs.map(r => `<tr><td><a href="#/campaign/${esc(cid)}/${esc(r.run_id)}">${esc(r.run_id)}</a></td><td>${esc(r.candidate_id)}</td><td><span class="st ${r.identity === "verified" ? "st-ok" : r.identity === "mismatch" ? "st-bad" : "st-warn"}">${esc(r.identity.replace("_", " "))}</span></td><td>${r.complete ? '<span class="st st-ok">complete</span>' : '<span class="st st-warn">incomplete</span>'}</td>
        <td class="small">${esc(r.verdicts.join(", ") || "—")}</td><td class="small">${esc(r.session)}</td></tr>`).join("")}</tbody></table>` : "<p class='mut'>No runs yet.</p>"}</div></div></div>`;
    $$("[data-q]").forEach(b => b.onclick = async () => { const body = { action: b.dataset.q, index: +b.dataset.i }; if (b.dataset.s) body.status = b.dataset.s; if (b.dataset.to) body.to = +b.dataset.to;
      await ctx.api(`campaign/${encodeURIComponent(cid)}/queue`, "POST", body); campaignView(cid); });
    $("#cqaddb").onclick = async () => { await ctx.api(`campaign/${encodeURIComponent(cid)}/queue`, "POST", { action: "add", candidate_id: $("#cqadd").value }); campaignView(cid); };
    const lk = $("#cqlink"); if (lk) lk.onclick = async () => { try { const r = await ctx.api(`campaign/${encodeURIComponent(cid)}/runs`, "POST", { candidate_id: $("#cqref").value, session_id: $("#cqsess").value }); ctx.go(`#/campaign/${cid}/${r.run.run_id}`); }
      catch (e) { $("#cqmsg").innerHTML = `<div class="err" role="alert">${esc(e.message)}</div>`; } };
    const g = $("#cqguide"); if (g && act && root.UPL.guide) root.UPL.guide.card(g, radioInstr(act), root.UPL.guide.txConfig(cid), {});
  }
  function radioInstr(ref) {
    const n = presetOf(ref).slice(2), where = "EdgeTX · Model setup · External RF (MULTI)";
    return { schema: root.UPL.instr.SCHEMA, source: { kind: "candidate-run", candidate: ref.candidate_id, stage: "radio-select" }, text: `Select receiver number ${n} at the radio, record read-only, bind if this is a bind test.`,
      kind: "sequence", stage: "plan", timing: { type: "none" }, headline: `${presetOf(ref)} · select at the radio`, power: null, optional: false,
      settings: [{ label: "Receiver number (RX)", value: n, where }, { label: "Option", value: "0 (logging on)", where }, { label: "Autobind", value: "off", where }],
      steps: ["Remove the propellers and disconnect the motors.", `Set the receiver number to ${n}.`, "Start the read-only recording on the P51 page.", ref.bind.reconnect ? "Do not press Bind: this preset tests flight without a bind." : "Press Bind on the radio, then power the aircraft.", "Stop the recording, then associate the session here."]
        .map((t, i) => ({ n: i + 1, text: t, timing: { type: "none" }, safety: i === 0 })) };
  }
  async function campaignRunView(cid, runId) {
    const r = await ctx.api(`campaign/${encodeURIComponent(cid)}/runs/${encodeURIComponent(runId)}`), run = r.run, ic = run.identity_check;
    const exps = run.analysis.experiments || [];
    ctx.main.innerHTML = `<p class="small"><a href="#/campaign">Preset campaigns</a> / <a href="#/campaign/${esc(cid)}">${esc(cid)}</a> / ${esc(runId)}</p>
      <div class="row"><h2 style="margin:0">Run ${esc(runId)} · ${esc(run.candidate.candidate_id)}</h2><span class="st ${r.intact ? "st-ok" : "st-bad"}">${r.intact ? "record intact" : "RECORD ALTERED"}</span><span class="st st-ok">radio-selected · one module</span></div>
      <div class="wbgrid2"><div class="card"><h3>Identity check (firmware diagnostic log)</h3><p><span class="st ${ic.verdict === "verified" ? "st-ok" : ic.verdict === "mismatch" ? "st-bad" : "st-warn"}" data-identity="${esc(ic.verdict)}">${esc(ic.verdict.replace("_", " "))}</span> ${esc(ic.basis)}</p>
        <table class="reqrep"><thead><tr><th scope="col">IDENT record</th><th scope="col">EPOCH (receiver number)</th><th scope="col">Identity</th><th scope="col">CRC</th><th scope="col">Hops</th></tr></thead><tbody>
        <tr><th scope="row">expected</th><td>RX${esc(String(ic.expected.rx).padStart(2, "0"))}</td><td><code>${esc(ic.expected.id)}</code></td><td><code>${esc(ic.expected.crc)}</code></td><td><code>${esc(ic.expected.hops.join(","))}</code></td></tr>
        ${ic.idents.map(i => `<tr><th scope="row">seq ${esc(i.seq)}</th><td>${i.epoch ? "RX" + String(i.epoch.rx).padStart(2, "0") + " (e " + esc(i.epoch.epoch) + ")" : "—"}</td><td class="${i.match ? "eq" : "ne"}"><code>${esc(i.observed.id)}</code></td><td class="${i.match ? "eq" : "ne"}"><code>${esc(i.observed.crc)}</code></td><td class="${i.match ? "eq" : "ne"}"><code>${esc(i.observed.hops.join(","))}</code></td></tr>`).join("")}</tbody></table>
        ${(() => { const k = ic.completeness || {}; return `<p class="small" data-completeness="${k.complete ? "complete" : "incomplete"}"><b>Recording:</b> ${esc(k.records)} records · ${esc(k.rejected_lines)} rejected line(s) · ${esc(k.trailing_bytes)} unterminated byte(s) · ${esc(k.log_overflow_records)} overflow record(s) ${k.complete ? '<span class="st st-ok">complete</span>' : '<span class="st st-warn">incomplete: interpret with care</span>'}</p>`; })()}
        <p class="small mut">${esc(ic.source)}. Rule: ${esc(ic.rule)}.</p></div>
      <div class="card"><h3>Analysis (p51_decide)</h3>${exps.length ? exps.map(e => `<p><b>RX${esc(String(e.rx).padStart(2, "0"))}</b> <code>${esc(e.verdict)}</code></p>${(e.cannot_conclude || []).length ? `<p class="small"><b>Does not establish:</b></p><ul class="small">${e.cannot_conclude.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}`).join("") : `<p class="mut">${esc(run.analysis.error || "no experiment epochs in this recording")}</p>`}
        <p class="small">RF activity, TX_DS, an ACK or a receiver reply alone never count as binding.</p></div></div>
      <div class="wbgrid2"><div class="card"><h3>Your observations</h3>${r.observations.length ? `<ul>${r.observations.map(o => `<li><b>${esc(OBS[o.kind] || o.kind)}</b> ${esc(o.value)} <span class="small mut">${esc(o.utc)}</span></li>`).join("")}</ul>` : "<p class='mut'>None recorded.</p>"}
        <fieldset><legend>Add an observation (your statement)</legend>${Object.entries(OBS).map(([k, l]) => `<label class="in"><input type="radio" name="cobs" value="${k}"> ${esc(l)}</label>`).join("")}
        <input type="text" id="cobsv" style="width:100%" aria-label="Value or note"><p><button type="button" class="sec" id="cobsb">Record observation</button></p></fieldset></div>
      <div class="card"><h3>Evidence</h3><dl class="kv"><dt>Run record</dt><dd><code>${esc(r.sha256.slice(0, 16))}…</code> (sealed ${esc(r.sealed_sha256.slice(0, 16))}…)</dd><dt>Raw capture</dt><dd>${esc(run.raw.path)} · <code>${esc(run.raw.sha256.slice(0, 16))}…</code> · ${esc(run.raw.bytes)} B</dd>
        <dt>Candidate</dt><dd>${esc(run.candidate.candidate_id)} · <code>${esc(run.candidate_sha256.slice(0, 16))}…</code></dd><dt>Analysis version</dt><dd>${esc(run.analysis_version.module)} · <code>${esc(run.analysis_version.sha256.slice(0, 12))}…</code></dd>
        <dt>Transmitter (BR-1)</dt><dd>${run.transmitter && run.transmitter.config ? esc(Object.entries(run.transmitter.config).filter(([, v]) => v && typeof v !== "object").map(([k, v]) => k + " " + v).join(" · ")) : "not recorded for this collection"}</dd>
        <dt>Session</dt><dd><a href="#/c/${esc(cid)}/s/${esc(run.session)}">${esc(run.session)}</a> (${esc(run.session_mode)})</dd></dl>
        <p class="small"><b>Limitations:</b></p><ul class="small">${run.limitations.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div></div>`;
    $("#cobsb").onclick = async () => { const k = ($("input[name=cobs]:checked") || {}).value; if (!k) return;
      await ctx.api(`campaign/${encodeURIComponent(cid)}/runs/${encodeURIComponent(runId)}/observation`, "POST", { kind: k, value: $("#cobsv").value }); campaignRunView(cid, runId); };
  }

  async function view(h, c) {
    ctx = c;
    if (h[0] !== "workbench") { W.drawGen++; ctx.main.inert = false; ctx.main.removeAttribute("data-redraw-pending"); }   // a Workbench redraw still on its way does not draw over another page
    if (h[0] === "workbench") return workbenchView();
    if (h[0] === "candidates") return candidatesView(h[1]);
    if (h[0] === "compare") return compareView();
    if (h[0] === "campaign") return campaignView(h[1], h[2]);
  }
  root.UPL = root.UPL || {};
  root.UPL.wb = { view, ROUTES: ["workbench", "candidates", "compare", "campaign"], _state: W };
})(window);
