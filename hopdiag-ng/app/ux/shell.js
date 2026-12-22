/* Concept D (Protocol Lab Bench) application shell for ui.html, p51.html and guide.html.
 *
 * It rearranges the page's existing elements; it does not replace them. The header keeps its scope claims
 * ("Sessions RECEIVE-ONLY", "RF control disabled"), the existing <nav aria-label="Main"> keeps every link and moves into
 * a labelled, collapsible sidebar, and <main id="main"> keeps its id. Added:
 *   - mode switch Learn / Workbench / Research (same pages, different exposure),
 *   - theme switch (dark default, per-browser choice, Shift+T),
 *   - STOP CONTROL: sends the Workbench STOP (ends computer control, reverts to EdgeTX). It is not RF off; the boundary
 *     strip always says how RF is switched off. Enabled only while the backend reports computer ownership,
 *   - a persistent, resizable, collapsible bench panel fed by /api/state and /api/workbench/state.
 * Offline pages (Practice) call init({offline: true}) and make no requests. */
"use strict";
(function (root) {
  const doc = root.document;
  const store = { get(k, d) { try { const v = root.localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
    set(k, v) { try { root.localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* private mode */ } } };
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const S = { api: null, ready: () => true, offline: false, wb: null, caps: null, state: null, page: "app" };

  /* theme first, before paint */
  function theme() { return store.get("upl-theme", "dark"); }
  function applyTheme(t) { doc.documentElement.dataset.theme = t; const b = doc.getElementById("dtheme"); if (b) { b.textContent = t === "dark" ? "Light" : "Dark"; b.title = `Switch to the ${t === "dark" ? "light" : "dark"} theme (Shift+T)`; } }
  applyTheme(theme());

  const NAV_EXTRA = [  // [group, href, label, key, mode-class]
    ["Bench", "/#/acquire", "Acquire", "q", ""],            // claude/gui-refinement: same navigation on every page
    ["Data", "/#/analyze", "Log analysis", "a", ""],
    ["Experiment", "/#/workbench", "Workbench", "w", "m-work"],
    ["Experiment", "/#/candidates", "Candidates", "c", "m-work"],
    ["Experiment", "/#/compare", "Compare", "m", "m-work"],
    ["Experiment", "/#/campaign", "Preset campaigns", "r", ""],
  ];
  const GROUP_OF = { "Collections": "Lab", "Acquire": "Bench", "Log analysis": "Data", "P51 R2 workflow": "Experiment", "Capabilities": "Bench",
    "Hardware check": "Bench", "Practice": "Learn" };
  const KEY_OF = { "Collections": "o", "Acquire": "q", "Log analysis": "a", "P51 R2 workflow": "p", "Capabilities": "k", "Hardware check": "h", "Practice": "l" };
  const ORDER = ["Lab", "Experiment", "Bench", "Data", "Learn"];

  function build(opts) {
    const header = doc.querySelector("header.appbar"), main = doc.querySelector("main"), nav = header && header.querySelector("nav[aria-label='Main']");
    if (!header || !main || doc.querySelector(".dshell")) return;
    doc.body.classList.add("dshell-on");
    const shell = doc.createElement("div"); shell.className = "dshell";
    const strip = doc.createElement("div"); strip.className = "dstrip"; strip.id = "dstrip"; strip.setAttribute("role", "status");
    const side = doc.createElement("div"); side.className = "dnav"; side.id = "dnav";
    const grip = doc.createElement("div"); grip.className = "dgrip"; grip.tabIndex = 0; grip.setAttribute("role", "separator");
    grip.setAttribute("aria-orientation", "vertical"); grip.setAttribute("aria-label", "Resize the bench panel (arrow keys)");
    const bench = doc.createElement("aside"); bench.className = "dbench"; bench.id = "dbench"; bench.setAttribute("aria-label", "Bench panel");
    const alerts = doc.createElement("div"); alerts.className = "dalert";   // persistent stop bars stay in view, never in a scroll area
    doc.querySelectorAll("body > .stopbar").forEach(x => alerts.append(x));
    header.before(shell); shell.append(header, strip, alerts, side, main, grip, bench);
    /* navigation: keep the existing links (and their data-nav keys), add the Workbench entries, group them */
    if (nav) {
      const links = [...nav.querySelectorAll("a")];
      const have = new Set(links.map(a => a.getAttribute("href")));
      for (const [g, href, label, k, cls] of NAV_EXTRA) {
        if (have.has(href) || have.has(href.replace(/^\//, ""))) continue;
        const a = doc.createElement("a"); a.href = href; a.textContent = label; a.dataset.group = g; a.dataset.key = k; if (cls) a.className = cls;
        if (opts.page === "app") { a.href = href.replace(/^\//, ""); a.dataset.nav = href.split("#/")[1]; }
        links.push(a);
      }
      nav.innerHTML = "";
      for (const g of ORDER) {
        const items = links.filter(a => (a.dataset.group || GROUP_OF[a.textContent.trim()] || "Lab") === g);
        if (!items.length) continue;
        const h = doc.createElement("div"); h.className = "grp"; h.textContent = g; nav.append(h);
        for (const a of items) { const k = a.dataset.key || KEY_OF[a.textContent.trim()]; if (k && !a.querySelector(".k")) { const s = doc.createElement("span"); s.className = "k"; s.textContent = "g " + k; s.setAttribute("aria-hidden", "true"); a.append(s); } nav.append(a); }
      }
      side.append(nav);
    }
    /* header controls */
    const ctl = doc.createElement("span"); ctl.style.cssText = "display:inline-flex;gap:8px;align-items:center";
    ctl.innerHTML = `<button type="button" class="dnavbtn" id="dnavbtn" aria-controls="dnav" aria-expanded="true" title="Show or hide navigation ([)">☰</button>`;
    header.prepend(ctl);
    const right = doc.createElement("span"); right.style.cssText = "display:inline-flex;gap:8px;align-items:center;margin-left:8px";
    right.innerHTML = `<span class="dmode dhide-s" role="group" aria-label="Workspace mode">${["learn", "workbench", "research"].map(m => `<button type="button" data-dmode="${m}">${m[0].toUpperCase() + m.slice(1)}</button>`).join("")}</span>
      <button type="button" class="dsmall" id="dtheme"></button>
      <button type="button" class="dstop" id="dstop" disabled title="STOP CONTROL ends computer control and returns the module to the EdgeTX preset. It does not switch RF off: use EdgeTX External RF off, or radio power.">STOP CONTROL</button>
      <button type="button" class="dsmall dhide-s" id="dbenchbtn" aria-controls="dbench" title="Show or hide the bench panel (])">Bench</button>`;
    header.append(right);
    applyTheme(theme()); mode(store.get("upl-mode", "workbench"));
    doc.getElementById("dtheme").onclick = () => { const t = theme() === "dark" ? "light" : "dark"; store.set("upl-theme", t); applyTheme(t); };
    right.querySelectorAll("[data-dmode]").forEach(b => b.onclick = () => mode(b.dataset.dmode));
    doc.getElementById("dbenchbtn").onclick = () => toggleBench();
    doc.getElementById("dnavbtn").onclick = () => toggleNav();
    doc.getElementById("dstop").onclick = stopControl;
    if (store.get("upl-bench-off", false)) doc.body.classList.add("bench-off");
    if (store.get("upl-nav-off", false)) doc.body.classList.add("nav-off");
    doc.documentElement.style.setProperty("--bench-w", store.get("upl-bench-w", 300) + "px");
    /* resizable bench */
    grip.onmousedown = e => { e.preventDefault(); const mv = ev => setBenchW(root.innerWidth - ev.clientX); const up = () => { root.removeEventListener("mousemove", mv); root.removeEventListener("mouseup", up); };
      root.addEventListener("mousemove", mv); root.addEventListener("mouseup", up); };
    grip.onkeydown = e => { const w = store.get("upl-bench-w", 300); if (e.key === "ArrowLeft") setBenchW(w + 16); if (e.key === "ArrowRight") setBenchW(w - 16); };
    doc.addEventListener("keydown", keys);
  }
  function setBenchW(w) { w = Math.max(240, Math.min(560, Math.round(w))); store.set("upl-bench-w", w); doc.documentElement.style.setProperty("--bench-w", w + "px"); }
  function toggleBench() {
    const wide = root.matchMedia("(min-width: 1400px)").matches;
    if (wide) { const off = !doc.body.classList.contains("bench-off"); doc.body.classList.toggle("bench-off", off); store.set("upl-bench-off", off); }
    else { doc.body.classList.toggle("bench-pinned"); doc.body.classList.remove("bench-off"); }
  }
  function toggleNav() {
    if (root.matchMedia("(max-width: 1100px)").matches) { doc.body.classList.toggle("nav-open"); return; }
    const off = !doc.body.classList.contains("nav-off"); doc.body.classList.toggle("nav-off", off); store.set("upl-nav-off", off);
    const b = doc.getElementById("dnavbtn"); if (b) b.setAttribute("aria-expanded", String(!off));
  }
  function mode(m) { doc.body.dataset.mode = m; store.set("upl-mode", m); doc.querySelectorAll("[data-dmode]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.dmode === m)));
    root.dispatchEvent(new root.CustomEvent("upl-mode", { detail: m })); }
  let gKey = false;
  function keys(e) {
    if (e.target.matches && e.target.matches("input,textarea,select,[contenteditable]")) return;
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (doc.querySelector(".focus:not([hidden])") || doc.querySelector("dialog[open]")) return;   // focus mode and dialogs own the keyboard
    if (e.key === "T" && e.shiftKey) { doc.getElementById("dtheme").click(); return; }
    if (e.key === "[") { toggleNav(); return; }
    if (e.key === "]") { toggleBench(); return; }
    if (e.key === "g") { gKey = true; setTimeout(() => gKey = false, 900); return; }
    if (gKey) { gKey = false; const a = [...doc.querySelectorAll(".dnav a")].find(x => { const k = x.querySelector(".k"); return k && k.textContent === "g " + e.key; }); if (a) a.click(); }
  }

  /* ---------------------------------------------------------------- state: strip, STOP CONTROL, bench panel */
  // 0032: one header refresh at a time. While one is on its way the next waits (a silent module makes each answer slow,
  // and requests that pile up would keep an old view standing). One that never comes back is given up after LOST_MS.
  const LOST_MS = 10000;
  let inflight = null, inflightSince = 0;
  function refresh() {
    if (inflight && Date.now() - inflightSince < LOST_MS) return inflight;
    const mine = inflight = doRefresh(); inflightSince = Date.now();
    mine.finally(() => { if (inflight === mine) inflight = null; });
    return mine;
  }
  // a refresh that starts now, after whatever is already on its way (used after STOP CONTROL: the view must come from an
  // answer given after the STOP, never from one asked before it); it waits at most LOST_MS for the earlier one
  function refreshAfter() {
    const earlier = inflight && Date.now() - inflightSince < LOST_MS ? inflight : null;
    const wait = earlier ? Promise.race([earlier.catch(() => null), new Promise(r => setTimeout(r, LOST_MS - (Date.now() - inflightSince)))]) : Promise.resolve();
    return wait.then(() => { if (inflight === earlier) inflight = null; return refresh(); });
  }
  async function doRefresh() {
    if (S.offline || !S.api || !S.ready()) return render();
    try { S.state = await S.api("state"); } catch (e) { S.state = null; }
    try { S.wb = await S.api("workbench/state"); } catch (e) { S.wb = { unavailable: String(e.message || e) }; }
    try { if (!S.caps || S.wb && S.wb.session_id !== S.capsSession) { S.caps = await S.api("workbench/capabilities"); S.capsSession = S.wb && S.wb.session_id; } } catch (e) { S.caps = null; }
    render();
  }
  // STOP CONTROL stays available while STOP is not confirmed (0030 point 2): the operator may press it again
  const computerOwns = () => !!(S.wb && (S.wb.ownership === "computer" || S.wb.ownership === "unconfirmed"));
  function boundary() {
    if (S.offline) return { cls: "b-sim", k: "PRACTICE", t: "Offline. This page sends nothing and is not connected to the transmitter you hold." };
    const wb = S.wb || {}, modeLbl = { emulated: "Simulation: emulated firmware, no hardware", fixture: "Fixture data, no firmware" }[wb.mode];
    if (wb.ownership === "computer") return { cls: "b-armed", k: "COMPUTER CONTROL ARMED", t: `${modeLbl ? modeLbl + " · " : ""}a computer configuration may run at the next restart. Lease ${esc(wb.lease_s ?? "?")} s; link watchdog 2 s.` };
    if (wb.ownership === "unconfirmed") return { cls: "b-bad", k: "STOP NOT CONFIRMED", t: "The module did not confirm STOP: it may still be under computer control until its own 2 s watchdog or its lease ends it. Turn External RF off at the radio, and press STOP CONTROL again." };
    if (wb.connection === "lost") return { cls: "b-bad", k: "CONNECTION LOST", t: "Losing USB does not mean the module stopped. The firmware revokes computer control; reconnect, HELLO and read back before believing any configuration." };
    if (S.state && S.state.running) return { cls: "", k: "RECEIVE-ONLY SESSION RUNNING", t: "A capture session is listening. It sends no transmit, bind or model command." };
    if (wb.session_id) return { cls: modeLbl ? "b-sim" : "", k: modeLbl ? modeLbl.toUpperCase() : "CONNECTED · COMPUTER CONTROL DISARMED", t: "The radio owns the module. The computer changes nothing until you arm a run." };
    return { cls: "", k: "NO COMPUTER CONTROL", t: "Sessions are receive-only. The P51 recorder is read-only. Nothing here commands the module." };
  }
  function render() {
    const strip = doc.getElementById("dstrip"), stop = doc.getElementById("dstop"), bench = doc.getElementById("dbench");
    if (!strip) return;
    const b = boundary();
    strip.className = "dstrip " + b.cls;
    strip.innerHTML = `<b>${esc(b.k)}</b><span>${esc(b.t)}</span><span class="rfoff"><b>RF off:</b> EdgeTX External RF off, or radio power off.</span>`;
    if (stop) stop.disabled = !computerOwns();
    if (bench) bench.innerHTML = benchHtml();
    const hb = bench && bench.querySelector(".hide"); if (hb) hb.onclick = toggleBench;
  }
  const tag = k => `<span class="src ${k}">${{ rep: "REPORTED", inf: "INFERRED", stale: "STALE", sim: "SIM", host: "HOST", op: "OPERATOR", fix: "FIXTURE" }[k]}</span>`;
  function benchHtml() {
    if (S.offline) return `<section><h2>Bench <button type="button" class="hide" title="Hide the bench panel (])">⇥</button></h2><p class="opt">Practice is offline. Nothing is connected.</p></section>`;
    const st = S.state || {}, wb = S.wb || {}, caps = (S.caps && S.caps.format && S.caps.instrument) ? S.caps : null, fwSrc = wb.mode === "fixture" ? "fix" : wb.mode === "emulated" ? "sim" : "rep";
    const inst = (st.instruments || []), run = st.running;
    const eff = wb.effective || (wb.transaction && wb.transaction.readback) || null;
    const unavailable = wb.unavailable || (wb.error && wb.error.code === "BACKEND_UNAVAILABLE");
    return `<section><h2>Safety <button type="button" class="hide" title="Hide the bench panel (]). STOP CONTROL stays in the header.">⇥</button></h2><dl>
      <dt>Computer control</dt><dd>${wb.ownership === "computer" ? '<span class="st st-rf">ARMED</span>' : wb.ownership === "unconfirmed" ? '<span class="st st-bad" data-stop-unconfirmed>STOP not confirmed: may still be armed</span>' : '<span class="st st-idle">radio owns the module</span>'}${wb.mode ? tag(fwSrc) : ""}</dd>
      <dt>STOP CONTROL</dt><dd>ends computer control; not RF off</dd><dt>RF off</dt><dd>EdgeTX External RF off, or radio power</dd>
      <dt>Recovery</dt><dd>${wb.transaction && wb.transaction.final === "unknown" ? '<span class="st st-warn">reconnect, HELLO, read back</span>' : "none needed"}</dd></dl></section>
    <section><h2>Primary instrument</h2><dl>
      ${caps ? `<dt>Firmware</dt><dd>${esc(caps.instrument.fw || "—")}${tag(fwSrc)}</dd><dt>Classification</dt><dd>${esc(caps.instrument.classification || "—")}</dd>
       <dt>Image hash</dt><dd>${caps.instrument.firmware_sha256 ? esc(String(caps.instrument.firmware_sha256).slice(0, 12)) + "…" + tag("op") : "not known (operator confirms which image)"}</dd>
       <dt>Candidates</dt><dd>${caps.candidates && caps.candidates.supported ? "runtime candidates" : "reference presets only"}${tag(fwSrc)}</dd>
       <dt>Own-TX log</dt><dd>${caps.observation && caps.observation.own_tx_log ? "yes (internal instrumentation)" : "no"}</dd>`
       : `<dt>Control session</dt><dd>${unavailable ? "Workbench backend not available in this build" : "not opened"}</dd>`}
      <dt>Ports seen</dt><dd>${inst.length ? inst.map(i => esc(i.port || i.name || "port")).join(", ") + tag("host") : "none listed"}</dd></dl></section>
    <section><h2>Configuration</h2><dl>
      <dt>Effective</dt><dd>${eff ? `${esc(eff.src || "?")} · <span style="font-family:var(--upl-mono)">${esc(eff.address || "")}</span>${tag(fwSrc)}` : "not read back"}</dd>
      ${eff && eff.hops ? `<dt>Hops</dt><dd>${esc(eff.hops.join(", "))}</dd><dt>Digest</dt><dd style="font-family:var(--upl-mono)">${esc(eff.digest || "")}</dd>` : ""}
      <dt>Transaction</dt><dd>${wb.transaction ? esc(wb.transaction.final || wb.transaction.states.at(-1).state) + (wb.transaction.final === "effective" && (wb.revoked || wb.ownership !== "computer" || wb.connection === "lost") ? " (control since ended: " + esc(wb.connection === "lost" ? "connection lost" : wb.revoked ? wb.revoked.reason : "radio owns the module") + ")" : "") : "none"}</dd></dl></section>
    <section><h2>Recording</h2><dl>
      <dt>Capture session</dt><dd>${run ? '<span class="st st-rec">running</span> ' + esc(run.mode || "") : "idle"}</dd>
      <dt>Clock domains</dt><dd>module micros() · host monotonic · not synchronised</dd></dl></section>
    <section><h2>Supplementary instruments</h2>${caps && caps.supplementary && caps.supplementary.length ? `<dl>${caps.supplementary.map(x => `<dt>${esc(x.role || "instrument")}</dt><dd>${esc(x.fw || x.name || "")}</dd>`).join("")}</dl>` : '<p class="opt">None connected. None is required; one would add independent observation.</p>'}</section>`;
  }
  async function stopControl() {
    const b = doc.getElementById("dstop"); if (!S.api || !b || b.disabled) return;
    b.disabled = true;
    try { await S.api("workbench/stop", "POST", {}); } catch (e) { /* the page shows errors where it acts */ }
    root.dispatchEvent(new root.CustomEvent("upl-stop"));      // the Workbench page redraws from its next answer
    await refreshAfter();
  }

  // D7 / CF-22: closing or leaving the page while the computer owns the module hands control back. A reload does the
  // same; that is the safe side. keepalive lets the request outlive the page. A page kept in the back/forward cache
  // (persisted) is not closed, so nothing is sent then.
  function stopOnClose(e) {
    if (e && e.persisted) return;
    if (!computerOwns() || typeof root.fetch !== "function") return;
    const h = typeof root.authHeaders === "function" ? root.authHeaders() : { "Content-Type": "application/json" };
    try { root.fetch("/api/workbench/stop", { method: "POST", headers: h, body: "{}", keepalive: true }); } catch (err) { /* nothing more can be done */ }
  }
  root.addEventListener("pagehide", stopOnClose);

  function init(opts = {}) {
    S.api = opts.api || null; if (opts.ready) S.ready = opts.ready; S.offline = !!opts.offline; S.page = opts.page || "app";
    build(opts); render();
    if (!S.offline && S.api) { refresh(); setInterval(() => { if (!doc.hidden) refresh(); }, 3000); }   // refresh() sends nothing while one is on its way
  }
  root.UPL = root.UPL || {};
  root.UPL.shell = { init, refresh, render, store, theme, state: S };
})(window);
