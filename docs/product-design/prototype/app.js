/* Protocol Lab design prototype. Plain JS, no dependencies, works from file:// or any static server.
 * SAFETY: nothing here opens a port, calls a network service or a model. "Live capture" and the assistant are
 * scripted simulations and say so on screen. Authorization sentences and STOP behave as the product requires. */
"use strict";
const L = window.LAB, $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const ic = (n, cls = "") => `<svg class="i ${cls}" aria-hidden="true"><use href="#${n}"/></svg>`;
const byId = (arr, id) => arr.find(x => x.id === id);
const pv = p => `<span class="pv ${esc(p)}" title="${esc({verified: "From a repository file", operator: "Entered by an operator", inferred: "Derived by analysis; may be wrong", simulated: "Invented for this prototype"}[p] || p)}">${esc(String(p).toUpperCase())}</span>`;
const fsb = s => `<span class="fs ${esc(s)}">${esc(s)}</span>`;
const store = {get(k, d) {try {return JSON.parse(localStorage.getItem("pl." + k)) ?? d} catch (e) {return d}}, set(k, v) {try {localStorage.setItem("pl." + k, JSON.stringify(v))} catch (e) {}}};

/* ------------------------------------------------------------------ state (survives preset/concept switches) */
const S = {
  concept: new URLSearchParams(location.search).get("concept") || store.get("concept", "a"),
  theme: new URLSearchParams(location.search).get("theme") || store.get("theme", "dark"),
  preset: new URLSearchParams(location.search).get("preset") || store.get("preset", "research"),
  project: store.get("project", "P-ALIGN"),
  inv: {view: "list", kind: "all", q: ""},
  cap: {running: false, armed: false, t: 0, frames: [], timer: null, ch: 28, inst: "INS-0001"},
  exp: {step: 0, checks: {}},
  chat: [], sel: null
};
const NAV = [
  {g: "Lab"},
  {id: "overview", t: "Overview", i: "i-overview", k: "o"},
  {id: "projects", t: "Projects", i: "i-project", k: "p"},
  {g: "Bench"},
  {id: "workbench", t: "Workbench", i: "i-workbench", k: "w", cls: "p-work"},
  {id: "capture", t: "Live capture", i: "i-capture", k: "c"},
  {id: "experiments", t: "Experiments", i: "i-experiment", k: "e"},
  {g: "Data"},
  {id: "analysis", t: "Analysis", i: "i-analysis", k: "a"},
  {id: "evidence", t: "Evidence", i: "i-evidence", k: "v", cls: "p-research"},
  {g: "Library"},
  {id: "inventory", t: "Inventory", i: "i-inventory", k: "i"},
  {id: "protocols", t: "Protocols", i: "i-protocol", k: "l"},
  {id: "firmware", t: "Firmware", i: "i-firmware", k: "f", cls: "p-work"},
  {sep: 1},
  {id: "assistant", t: "Assistant", i: "i-assistant", k: "j"},
  {id: "settings", t: "Settings", i: "i-settings", k: ","}
];

/* ------------------------------------------------------------------ chrome */
function applyBody() {
  document.body.dataset.concept = S.concept; document.body.dataset.theme = S.theme; document.body.dataset.preset = S.preset;
  ["concept", "theme", "preset", "project"].forEach(k => store.set(k, S[k]));
}
function route() {const h = location.hash.replace(/^#\/?/, "").split("/"); return {page: h[0] || "overview", id: h[1] ? decodeURIComponent(h[1]) : null}}
function navHtml(cur) {
  const p = byId(L.projects, S.project);
  return `<a class="railproj" href="#/projects" title="Switch project">${ic("i-project", "s")}<span>${esc(p ? p.name : "No project")}</span><span class="kbd">⌄</span></a><div class="nav">${NAV.map(n => n.g ? `<div class="grp">${n.g}</div>` : n.sep ? `<div class="sep"></div>` :
    `<a href="#/${n.id}" class="${n.cls || ""}" ${cur === n.id ? 'aria-current="page"' : ""} title="${n.t} (g ${n.k})">${ic(n.i)}<span class="lbl">${n.t}</span><span class="hint"><span class="kbd">g</span><span class="kbd">${n.k}</span></span></a>`).join("")}</div>`;
}
function chrome(r) {
  const p = byId(L.projects, S.project);
  const run = S.cap.running;
  $("#top").innerHTML = `<div class="brand"><span class="mark">PL</span><span>Protocol Lab</span></div>
   <div class="projsw" title="Current project (switch in Projects)">${ic("i-project", "s")}<span>${esc(p ? p.name : "No project")}</span></div>
   <span class="st ok hide-s" title="Capture sessions only configure receivers and read data">Sessions RECEIVE-ONLY</span>
   <div class="grow"></div>
   <div class="search" role="button" tabindex="0" id="opensearch">${ic("i-search", "s")}<span class="lbl">Search or run a command</span><span class="kbd">Ctrl K</span></div>
   <div class="preset" role="group" aria-label="Workspace preset">${["learn", "workbench", "research"].map(x => `<button data-preset="${x}" aria-pressed="${S.preset === x}">${x[0].toUpperCase() + x.slice(1)}</button>`).join("")}</div>
   <button class="btn themebtn" id="themebtn" aria-pressed="${S.theme === "light"}" title="Switch to ${S.theme === "dark" ? "light" : "dark"} theme (Shift+T)">${S.theme === "dark" ? "Light" : "Dark"}</button>
   <div class="run" aria-live="polite"><span class="state">${run ? `<span class="st rec">Recording ${esc(S.cap.inst)} · ch ${S.cap.ch}</span>` : `<span class="st idle">Idle</span>`}</span>
   <button class="stopbtn" id="stop" ${run ? "" : "disabled"} title="Stops every running capture or experiment">${ic("i-stop", "s")}STOP</button></div>`;
  $("#rail").innerHTML = navHtml(r.page);
  $("#sub").innerHTML = navHtml(r.page);
  $("#tabbar").innerHTML = [["overview", "Overview", "i-overview"], ["projects", "Projects", "i-project"], ["capture", "Capture", "i-capture"], ["inventory", "Inventory", "i-inventory"], ["more", "More", "i-more"]]
    .map(([id, t, i]) => `<a href="#/${id}" ${r.page === id ? 'aria-current="page"' : ""}>${ic(i)}<span>${t}</span></a>`).join("");
  $("#stat").innerHTML = `<span>${S.cap.running ? '<span class="st rec">capturing</span>' : "Instruments: INS-0001 connected, INS-0002 available"} <span class="pv simulated">SIMULATED</span></span>
   <span>Clocks: device µs ≠ host time (no shared clock)</span><span class="hide-s">Data: local folder · offline</span><span class="sp"></span><span>Prototype · no hardware connected</span>`;
  $("#tree").innerHTML = treeHtml(r);
  $("#insp").innerHTML = inspHtml(r);
  $("#proto").innerHTML = `<b>Prototype controls</b> (not part of the design):
   Concept <select id="pc">${[["a", "A · Bench"], ["b", "B · Drafting"], ["c", "C · Console"]].map(([v, t]) => `<option value="${v}" ${S.concept === v ? "selected" : ""}>${t}</option>`).join("")}</select>
   Theme <select id="pt">${["light", "dark"].map(v => `<option ${S.theme === v ? "selected" : ""}>${v}</option>`).join("")}</select>
   <span>All data SIMULATED or cited · no hardware · no network</span>`;
  $("#pc").onchange = e => {S.concept = e.target.value; render()};
  $("#pt").onchange = e => {S.theme = e.target.value; render()};
  $$(".preset button").forEach(b => b.onclick = () => {S.preset = b.dataset.preset; render()});
  $("#stop").onclick = stopAll;
  $("#opensearch").onclick = openPalette; $("#opensearch").onkeydown = e => {if (e.key === "Enter") openPalette()};
}
function treeHtml(r) {
  const p = byId(L.projects, S.project);
  const li = (href, t, k, cur) => `<a href="${href}" class="it" style="display:flex;gap:6px;align-items:center;padding:3px 10px 3px ${k}px;text-decoration:none;color:var(--ink);font-size:12.5px;${cur ? "background:var(--sel)" : ""}">${t}</a>`;
  return `<div style="padding:8px 10px;font:700 10.5px/1 var(--font);letter-spacing:.09em;text-transform:uppercase;color:var(--ink-2);border-bottom:1px solid var(--line)">Browser</div>
  ${L.projects.map(x => `${li("#/project/" + x.id, ic("i-project", "s") + esc(x.name), 10, r.id === x.id)}
    ${x.id === (p && p.id) ? x.devices.map(d => li("#/device/" + d, ic("k-" + byId(L.devices, d).kind, "s") + esc(d), 28, r.id === d)).join("") +
      x.captures.map(c => li("#/analysis/" + c, ic("i-capture", "s") + esc(c), 28, r.id === c)).join("") : ""}`).join("")}
  <div style="padding:8px 10px;margin-top:8px;font:700 10.5px/1 var(--font);letter-spacing:.09em;text-transform:uppercase;color:var(--ink-2);border-bottom:1px solid var(--line)">Library</div>
  ${li("#/inventory", ic("i-inventory", "s") + "Inventory (" + L.devices.length + ")", 10)}${li("#/firmware", ic("i-firmware", "s") + "Firmware (" + L.firmware.length + ")", 10)}${li("#/protocols", ic("i-protocol", "s") + "Protocols (" + L.protocols.length + ")", 10)}`;
}
function inspHtml(r) {
  const head = t => `<div style="padding:8px 12px;font:700 10.5px/1 var(--font);letter-spacing:.09em;text-transform:uppercase;color:var(--ink-2);border-bottom:1px solid var(--line)">${t}</div>`;
  if (r.page === "device" && r.id) {const d = byId(L.devices, r.id); if (d) return head("Properties") + `<div style="padding:10px 12px"><dl class="kv"><dt>ID</dt><dd class="mono">${esc(d.id)}</dd><dt>Kind</dt><dd>${esc(d.kind)}</dd><dt>Model</dt><dd>${esc(d.model)}</dd><dt>Instance</dt><dd>${esc(d.instance)}</dd><dt>Status</dt><dd>${esc(d.status)}</dd><dt>Location</dt><dd>${esc(d.location)}</dd><dt>Record</dt><dd>${pv(d.prov)}</dd></dl></div>`}
  if (r.page === "project" && r.id) {const p = byId(L.projects, r.id); if (p) return head("Properties") + `<div style="padding:10px 12px"><dl class="kv"><dt>ID</dt><dd class="mono">${esc(p.id)}</dd><dt>Status</dt><dd>${esc(p.status)}</dd><dt>Updated</dt><dd>${esc(p.updated)}</dd><dt>Devices</dt><dd>${p.devices.length}</dd><dt>Captures</dt><dd>${p.captures.length}</dd></dl></div>`}
  return head("Bench") + `<div style="padding:10px 12px;display:grid;gap:10px">
   <div><div class="xs mut">Run state</div>${S.cap.running ? `<span class="st rec">Recording · ${S.cap.frames.length} frames</span>` : '<span class="st idle">Nothing running</span>'}</div>
   <div><div class="xs mut">Instruments</div><div class="sm"><span class="st ok">INS-0001</span> receive-only · ch ${S.cap.ch}</div><div class="sm"><span class="st idle">INS-0002</span> available</div></div>
   <div><div class="xs mut">RF-capable devices on bench</div><div class="sm"><span class="st rf">RF-0001</span> MULTI R2 · in transmitter bay</div></div>
   <div><div class="xs mut">Clock domains</div><div class="sm">Each receiver has its own µs counter; no shared clock. Two-receiver alignment: <span class="fs conditional">conditional</span></div></div>
   <div class="xs mut"><span class="pv simulated">SIMULATED</span> bench state</div></div>`;
}

/* ------------------------------------------------------------------ views */
const V = {};
const page = (title, lead, act = "", crumbs = "") => `<div class="ph"><div>${crumbs ? `<div class="crumbs">${crumbs}</div>` : ""}<h1>${title}</h1>${lead ? `<p class="lead">${lead}</p>` : ""}</div><div class="act">${act}</div></div>`;
const learn = t => `<div class="callout learn p-learn" style="margin-bottom:12px"><b>Learn:</b> ${t}</div>`;

V.overview = () => {
  const counts = s => L.findings.filter(f => f.state === s).length;
  return `<div class="page">${page("Laboratory overview", "What is on the bench, what is being investigated and what needs attention.")}
  ${learn("This page is your starting point. Pick a guided activity below, or open the F-35 example project to see how captures become findings.")}
  <div class="cols c4" style="margin-bottom:12px">
   <div class="stat-tile"><div class="k">Active projects</div><div class="v">${L.projects.length}</div></div>
   <div class="stat-tile"><div class="k">Devices</div><div class="v">${L.devices.length}</div></div>
   <div class="stat-tile"><div class="k">Captures</div><div class="v">${L.captures.length}</div></div>
   <div class="stat-tile"><div class="k">Open questions</div><div class="v">${L.questions.length}</div></div></div>
  <div class="cols c21"><div>
   <div class="pane"><h2 class="sec">Projects</h2><div class="list">${L.projects.map(p => `<div class="it" data-go="#/project/${p.id}">${ic("i-project")}<div><div class="ttl">${esc(p.name)}</div><div class="xs mut">${esc(p.summary)}</div></div><span class="sp"></span>${p.status === "simulated example" ? '<span class="st sim">simulated example</span>' : `<span class="st ${p.status === "conditional" ? "warn" : "info"}">${esc(p.status)}</span>`}</div>`).join("")}</div></div>
   <div class="pane p-learn"><h2 class="sec">Guided activities</h2><div class="list">
     <div class="it" data-go="#/protocols">${ic("i-protocol")}<div><div class="ttl">What is a bind packet?</div><div class="xs mut">Read the SGF22 F-35 protocol card, 5 min</div></div></div>
     <div class="it" data-go="#/capture">${ic("i-capture")}<div><div class="ttl">Watch a simulated capture</div><div class="xs mut">See packets arrive on a channel; nothing is transmitted</div></div></div>
     <div class="it" data-go="#/evidence">${ic("i-evidence")}<div><div class="ttl">From capture to finding</div><div class="xs mut">Follow one finding back to its raw data</div></div></div></div></div>
   <div class="pane p-research"><h2 class="sec">Findings across projects</h2><div class="row">${["confirmed", "conditional", "refuted", "unverified"].map(s => `<span>${fsb(s)} <b class="mono">${counts(s)}</b></span>`).join("")}</div>
    <div class="list" style="margin-top:6px">${L.findings.slice(0, 4).map(f => `<div class="it" data-go="#/evidence/${f.id}">${fsb(f.state)}<div class="sm">${esc(f.text)}</div></div>`).join("")}</div></div>
  </div><div>
   <div class="pane"><h2 class="sec">Needs attention</h2><div class="list">
    <div class="it" data-go="#/project/P-ALIGN"><span class="st warn">blocked</span><div class="sm">Two-receiver alignment needs one hardware session (Q-1)</div></div>
    <div class="it" data-go="#/firmware"><span class="st warn">review</span><div class="sm">USBCTL3 c4 r2 awaits independent acceptance</div></div>
    <div class="it" data-go="#/analysis/A048"><span class="st bad">degraded</span><div class="sm">A048 capture: 1,170 USB bytes dropped</div></div></div></div>
   <div class="pane"><h2 class="sec">Safety posture</h2><dl class="kv"><dt>Capture sessions</dt><dd><span class="st ok">receive-only</span></dd><dt>RF-capable devices</dt><dd><span class="st rf">RF-0001</span> MULTI bay</dd><dt>Computer RF control</dt><dd><span class="st idle">disabled</span> superseded</dd></dl></div>
   <div class="pane"><h2 class="sec">Recent captures</h2><table class="t"><tbody>${L.captures.slice(0, 4).map(c => `<tr data-go="#/analysis/${c.id}"><td class="mono">${esc(c.id)}</td><td>${esc(c.integrity)}</td><td>${pv(c.prov)}</td></tr>`).join("")}</tbody></table></div>
  </div></div></div>`;
};

V.projects = () => `<div class="page">${page("Projects", "Each project collects the equipment, captures, firmware, findings and open questions of one investigation.", '<button class="btn pri">New project</button><button class="btn">Import</button>')}
  <div class="pane" style="padding:0"><table class="t"><thead><tr><th>Project</th><th>Status</th><th class="num">Devices</th><th class="num">Captures</th><th class="num hide-s">Findings</th><th class="hide-s">Updated</th></tr></thead><tbody>
  ${L.projects.map(p => `<tr data-go="#/project/${p.id}"><td><b>${esc(p.name)}</b><div class="xs mut">${esc(p.summary)}</div></td><td>${p.status === "simulated example" ? '<span class="st sim">simulated example</span>' : `<span class="st ${p.status === "conditional" ? "warn" : "info"}">${esc(p.status)}</span>`}</td><td class="num">${p.devices.length}</td><td class="num">${p.captures.length}</td><td class="num hide-s">${p.findings.length}</td><td class="hide-s mono">${esc(p.updated)}</td></tr>`).join("")}
  </tbody></table></div></div>`;

V.project = id => {
  const p = byId(L.projects, id) || L.projects[0]; S.project = p.id; store.set("project", p.id);
  const fs = p.findings.map(f => byId(L.findings, f));
  return `<div class="page">${page(esc(p.name), esc(p.summary), '<a class="btn" href="#/capture">Capture</a><a class="btn" href="#/experiments">Experiments</a><button class="btn">Export</button>', '<a href="#/projects">Projects</a> / ' + esc(p.id))}
  ${p.status === "simulated example" ? '<div class="callout sim sim-hatch" style="margin-bottom:12px"><b>SIMULATED example project.</b> Built from real F-35 profile facts (VERIFIED) and invented captures (SIMULATED) to show the layout.</div>' : ""}
  <div class="cols c4" style="margin-bottom:12px">${["confirmed", "conditional", "refuted", "unverified"].map(s => `<div class="stat-tile"><div class="k">${s}</div><div class="v">${fs.filter(f => f.state === s).length}</div></div>`).join("")}</div>
  <div class="cols c21"><div>
   <div class="pane"><h2 class="sec">Findings</h2><table class="t"><thead><tr><th>State</th><th>Finding</th><th class="p-research">Level</th><th></th></tr></thead><tbody>
    ${fs.map(f => `<tr data-go="#/evidence/${f.id}"><td>${fsb(f.state)}</td><td>${esc(f.text)}</td><td class="p-research"><span class="mono xs">${esc(f.level)}</span></td><td class="xs mut">trace →</td></tr>`).join("")}</tbody></table></div>
   <div class="pane"><h2 class="sec">Open questions</h2>${p.questions.length ? `<div class="list">${p.questions.map(q => byId(L.questions, q)).map(q => `<div class="it"><span class="mono xs">${q.id}</span><div class="sm">${esc(q.text)}</div></div>`).join("")}</div>` : '<p class="sm mut">No open questions recorded.</p>'}</div>
   <div class="pane"><h2 class="sec">Next step</h2><p class="sm" style="margin:0">${esc(p.next)}</p></div>
  </div><div>
   <div class="pane"><h2 class="sec">Equipment</h2><div class="list">${p.devices.map(d => byId(L.devices, d)).map(d => `<div class="it" data-go="#/device/${d.id}">${ic("k-" + d.kind)}<div><div class="ttl mono">${d.id}</div><div class="xs mut">${esc(d.model)} · ${esc(d.instance)}</div></div></div>`).join("")}</div></div>
   <div class="pane"><h2 class="sec">Captures</h2><table class="t"><tbody>${p.captures.map(c => byId(L.captures, c)).map(c => `<tr data-go="#/analysis/${c.id}"><td class="mono">${c.id}</td><td class="xs">${esc(c.integrity)}</td><td>${pv(c.prov)}</td></tr>`).join("")}</tbody></table></div>
   <div class="pane p-work"><h2 class="sec">Firmware in use</h2>${p.firmware.length ? `<div class="list">${p.firmware.map(f => byId(L.firmware, f)).map(f => `<div class="it" data-go="#/firmware">${ic("i-firmware")}<div><div class="ttl">${esc(f.name)}</div><div class="xs mono mut">${f.sha.slice(0, 12)}…</div></div><span class="sp"></span>${fwStatus(f.status)}</div>`).join("")}</div>` : '<p class="sm mut">None.</p>'}</div>
  </div></div></div>`;
};

const KINDS = ["all", "aircraft", "transmitter", "rf-module", "instrument", "accessory"];
function illus(kind) {return `<div class="illus">${ic("k-" + kind)}<span class="cap">ILLUSTRATION · no photo on file</span></div>`}
V.inventory = () => {
  const q = S.inv.q.toLowerCase();
  const items = L.devices.filter(d => (S.inv.kind === "all" || d.kind === S.inv.kind) && (!q || (d.id + d.model + d.instance + d.tags.join(" ")).toLowerCase().includes(q)));
  const body = S.inv.view === "grid" ? `<div class="grid-cards">${items.map(d => `<div class="dcard" data-go="#/device/${d.id}">${illus(d.kind)}<div class="b"><div class="id">${d.id}</div><div class="ttl" style="font-weight:600">${esc(d.model)}</div><div class="xs mut">${esc(d.instance)}</div><div style="margin-top:4px">${d.tags.map(t => `<span class="chip">${esc(t)}</span>`).join("")}</div></div></div>`).join("")}</div>`
    : S.inv.view === "rel" ? relMap(items) :
    `<div class="pane" style="padding:0"><table class="t"><thead><tr><th>ID</th><th>Kind</th><th>Model</th><th>Instance</th><th class="hide-s">Firmware</th><th>Status</th><th class="hide-s">Location</th><th class="hide-s">Record</th></tr></thead><tbody>
     ${items.map(d => `<tr data-go="#/device/${d.id}"><td class="mono">${d.id}</td><td>${esc(d.kind)}</td><td>${esc(d.model)}</td><td>${esc(d.instance)}</td><td class="hide-s mono xs">${esc(d.firmware || "")}</td><td>${esc(d.status)}</td><td class="hide-s">${esc(d.location)}</td><td class="hide-s">${pv(d.prov)}</td></tr>`).join("")}</tbody></table></div>`;
  return `<div class="page">${page("Inventory", "Every aircraft, transmitter, module, instrument and accessory, with its own asset ID. Two units of one model are two records.", '<button class="btn pri" id="addDev">Add device</button><label class="btn">Import JSON<input type="file" id="impDev" accept=".json" hidden></label><button class="btn" id="expDev">Export JSON</button>')}
  ${learn("Each device shows where each fact came from: VERIFIED (a repository file), OPERATOR (typed by a person), INFERRED (from analysis). Nothing is guessed.")}
  <div class="row" style="margin-bottom:10px"><input class="f" id="invq" placeholder="Search ID, model, tag" value="${esc(S.inv.q)}" aria-label="Search inventory" style="min-width:220px">
   <div class="seg" role="group" aria-label="Kind">${KINDS.map(k => `<button data-kind="${k}" aria-pressed="${S.inv.kind === k}">${k}</button>`).join("")}</div><span class="sp"></span>
   <div class="seg" role="group" aria-label="View">${[["list", "List"], ["grid", "Grid"], ["rel", "Relationships"]].map(([v, t]) => `<button data-view="${v}" aria-pressed="${S.inv.view === v}">${t}</button>`).join("")}</div></div>
  <div class="xs mut" style="margin-bottom:6px">${items.length} of ${L.devices.length} records</div>${body}</div>`;
};
function relMap(items) {
  const W = 760, cx = 380, cy = 140;
  const nodes = items.slice(0, 10).map((d, i, a) => {const ang = 2 * Math.PI * i / a.length; return {d, x: cx + 300 * Math.cos(ang), y: cy + 110 * Math.sin(ang)}});
  const links = []; L.projects.forEach(p => p.devices.forEach((a, i) => p.devices.slice(i + 1).forEach(b => links.push([a, b, p.id]))));
  const pos = Object.fromEntries(nodes.map(n => [n.d.id, n]));
  return `<div class="pane rel"><svg viewBox="0 0 ${W} 280" role="img" aria-label="Devices connected by shared projects">${links.filter(([a, b]) => pos[a] && pos[b]).map(([a, b]) => `<line x1="${pos[a].x}" y1="${pos[a].y}" x2="${pos[b].x}" y2="${pos[b].y}"/>`).join("")}
   ${nodes.map(n => `<g class="n" transform="translate(${n.x - 60},${n.y - 18})" data-go="#/device/${n.d.id}" style="cursor:pointer"><rect width="120" height="36" rx="3"/><text x="8" y="15" class="k">${n.d.id}</text><text x="8" y="29">${esc(n.d.model.slice(0, 18))}</text></g>`).join("")}</svg>
   <p class="xs mut" style="margin:4px 0 0">Lines join devices used together in a project.</p></div>`;
}
V.device = id => {
  const d = byId(L.devices, id); if (!d) return `<div class="page">${page("Not found", "")}</div>`;
  const twins = L.devices.filter(x => x.model === d.model && x.id !== d.id);
  const fw = d.firmware ? byId(L.firmware, d.firmware) : null;
  const caps = L.captures.filter(c => c.device === d.id), projs = L.projects.filter(p => p.devices.includes(d.id));
  return `<div class="page">${page(`<span class="mono">${d.id}</span> · ${esc(d.model)}`, `${esc(d.instance)} · ${esc(d.kind)} · ${esc(d.status)} · ${esc(d.location)}`, '<button class="btn">Edit</button><button class="btn">Add maintenance</button>', '<a href="#/inventory">Inventory</a> / ' + d.id)}
  <div class="cols c21"><div>
   <div class="pane"><h2 class="sec">Specifications</h2><table class="t"><thead><tr><th>Property</th><th>Value</th><th>Source</th></tr></thead><tbody>
   ${d.specs.length ? d.specs.map(s => `<tr><td>${esc(s.k)}</td><td><b>${esc(s.v)}</b></td><td>${pv(s.prov)} <span class="xs mut mono">${esc(s.src || "")}</span></td></tr>`).join("") : '<tr><td colspan="3" class="mut">No specifications recorded. Capabilities are never filled in by guess.</td></tr>'}</tbody></table></div>
   <div class="pane p-work"><h2 class="sec">Firmware history</h2>${fw ? `<table class="t"><tbody><tr><td>${esc(fw.name)}</td><td class="mono xs">${fw.sha.slice(0, 16)}…</td><td>${fwStatus(fw.status)}</td><td>${fw.rf ? '<span class="st rf">RF-capable</span>' : '<span class="st ok">receive-only</span>'}</td></tr></tbody></table>` : '<p class="sm mut">No firmware recorded for this device.</p>'}</div>
   <div class="pane"><h2 class="sec">Maintenance and calibration</h2>${d.maintenance.length ? `<table class="t"><tbody>${d.maintenance.map(m => `<tr><td class="mono">${m.d}</td><td>${esc(m.t)}</td><td>${pv(m.prov)}</td></tr>`).join("")}</tbody></table>` : '<p class="sm mut">Nothing recorded.</p>'}</div>
  </div><div>
   <div class="pane" style="padding:0">${illus(d.kind)}</div>
   <div class="pane"><h2 class="sec">Used in</h2>${projs.map(p => `<div class="sm"><a href="#/project/${p.id}">${esc(p.name)}</a></div>`).join("") || '<p class="sm mut">No project.</p>'}
     ${caps.length ? `<h2 class="sec" style="margin-top:10px">Captures</h2>${caps.map(c => `<div class="sm mono"><a href="#/analysis/${c.id}">${c.id}</a></div>`).join("")}` : ""}</div>
   <div class="pane"><h2 class="sec">Other instances of this model</h2>${twins.length ? twins.map(t => `<div class="sm"><a class="mono" href="#/device/${t.id}">${t.id}</a> ${esc(t.instance)} · ${esc(t.status)}</div>`).join("") : '<p class="sm mut">None.</p>'}</div>
   <div class="pane"><h2 class="sec">Notes</h2><p class="sm" style="margin:0">${esc(d.notes || "—")}</p><p class="xs mut" style="margin:6px 0 0">Record ${pv(d.prov)}</p></div>
  </div></div></div>`;
};
const fwStatus = s => `<span class="st ${({bench: "info", candidate: "warn", blocked: "bad", rejected: "bad", untested: "idle"})[s] || "idle"}">${esc(s)}</span>`;

V.workbench = () => `<div class="page">${page("Workbench", "Set up the bench for a session: which instrument listens where, what firmware each device carries, and the physical checks.", '<a class="btn pri" href="#/capture">Open live capture</a>')}
  <div class="cols c2"><div class="pane"><h2 class="sec">Instruments and connections</h2><table class="t"><thead><tr><th>Role</th><th>Device</th><th>Port</th><th>Firmware</th><th>Check</th></tr></thead><tbody>
   <tr><td>Receiver 1</td><td class="mono">INS-0001</td><td class="mono">COM4</td><td>hdng-rx 0.2.0</td><td><span class="st ok">receive-only verified</span></td></tr>
   <tr><td>Receiver 2</td><td class="mono">INS-0002</td><td class="mono">—</td><td>hdng-rx 0.2.0</td><td><span class="st idle">not connected</span></td></tr>
   <tr><td>Transmitter module</td><td class="mono">RF-0001</td><td class="mono">in TX bay</td><td>P51 R2</td><td><span class="st rf">RF-capable · not controlled</span></td></tr></tbody></table>
   <p class="xs mut" style="margin:6px 0 0"><span class="pv simulated">SIMULATED</span> connection state. The product reads this from the reader link; it never sends to an RF-capable device from here.</p></div>
  <div class="pane"><h2 class="sec">Physical checks (before any session)</h2>${["Propeller removed or motors disconnected", "Aircraft restrained or unpowered", "Transmitter failsafe checked", "Only the transmitter under study is on"].map((t, i) => `<label class="row sm" style="padding:4px 0"><input type="checkbox" data-chk="${i}" ${S.exp.checks["w" + i] ? "checked" : ""}> ${t}</label>`).join("")}
   <p class="xs mut">Never pre-checked. Required again for every session.</p></div></div>
  <div class="pane"><h2 class="sec">Compatibility</h2><table class="t"><thead><tr><th>Device</th><th>Can listen on</th><th>Basis</th></tr></thead><tbody>
   <tr><td class="mono">INS-0001</td><td>nRF24L01/XN297 channels (e.g. 21, 28, 36, 52, 68)</td><td>${pv("verified")} <span class="xs mono mut">irx4-plus-hdng-rx.json</span></td></tr>
   <tr><td class="mono">INS-0003</td><td>unknown</td><td>${pv("operator")} identified as a candidate only</td></tr></tbody></table></div></div>`;

V.capture = () => {
  const lanes = [28, 21, 52, 36, 68];
  const fr = S.cap.frames.slice(-14).reverse();
  return `<div class="page">${page("Live capture", "Receive-only. Packets are shown as they arrive, per channel, in the instrument's own clock.", "")}
  <div class="callout sim sim-hatch" style="margin-bottom:10px"><b>SIMULATED stream.</b> This prototype plays back invented frames on a timer. No port is opened.</div>
  <div class="pane"><div class="row"><label class="sm">Instrument <select class="f" id="capinst"><option>INS-0001</option><option>INS-0002</option></select></label>
   <label class="sm">Channel <select class="f" id="capch">${lanes.map(c => `<option ${S.cap.ch === c ? "selected" : ""}>${c}</option>`).join("")}</select></label>
   <span class="sp"></span>${S.cap.running ? `<span class="st rec">Recording ${(S.cap.t / 1000).toFixed(1)} s · ${S.cap.frames.length} frames</span>` : `<button class="btn pri" id="caprec">${ic("i-rec", "s")}Record…</button>`}
   <span class="xs mut">Stop is always in the top bar.</span></div></div>
  <div class="pane traces"><div class="ruler"><span></span><span>${S.cap.running ? "last 2 s, device clock" : "idle"}</span></div>
   ${lanes.map((c, k) => `<div class="lane"><div class="ln">ch ${c}${c === S.cap.ch ? ' <span class="st ok" style="padding:0 4px">rx</span>' : ""}</div>${c === S.cap.ch ? `<svg viewBox="0 0 1000 34" preserveAspectRatio="none">${S.cap.frames.filter(f => S.cap.t - f.t < 2000).map(f => `<rect class="${f.cls === "A1" ? "tick2" : "tick"}" x="${1000 - (S.cap.t - f.t) / 2}" y="8" width="3" height="18"/>`).join("")}</svg>` : `<div class="nm">not monitored · absence here is not evidence</div>`}</div>`).join("")}</div>
  <div class="pane"><h2 class="sec">Frames</h2><table class="t pk"><thead><tr><th class="num">t (µs, device)</th><th>ch</th><th>class</th><th>payload</th><th class="p-research">raw buffer</th></tr></thead><tbody>
   ${fr.length ? fr.map(f => `<tr><td class="num">${f.us.toLocaleString("en-US")}</td><td>${f.ch}</td><td>${f.cls}</td><td>${f.pl}</td><td class="p-research mut">${f.raw}</td></tr>`).join("") : '<tr><td colspan="5" class="mut">No frames yet. Press Record to start the simulated stream.</td></tr>'}</tbody></table></div></div>`;
};
function capTick() {
  if (!S.cap.running) return;
  S.cap.t += 250;
  for (let k = 0; k < 16; k++) {
    const t = S.cap.t - 250 + k * 15.919;
    if (Math.random() < .71) {const a1 = S.cap.t > 12000; S.cap.frames.push({t, us: 1331188999 + Math.round(t * 1000), ch: S.cap.ch, cls: a1 ? "A1" : "A0",
      pl: a1 ? "a1090b8100080014" : "a0090b8100080014", raw: "460a777f42ace40239…"})}
  }
  if (S.cap.frames.length > 4000) S.cap.frames.splice(0, 1000);
  if (route().page === "capture") $("#view").innerHTML = V.capture(), wire();
  chrome(route());
}

V.experiments = id => {
  const e = byId(L.experiments, id) || L.experiments[0];
  return `<div class="page">${page("Experiments", "Planned procedures with gates. A step that changes anything physical waits for your explicit authorization.")}
  ${learn("An experiment is a recipe: equipment, steps, and what must be true before it may continue. The lab never skips a gate.")}
  <div class="cols c21"><div class="pane"><div class="row"><h2 class="sec" style="margin:0">${esc(e.name)}</h2><span class="sp"></span><span class="mono xs mut">${e.id} · ${e.project}</span></div>
   <ol class="steps" style="margin-top:8px">${e.steps.map((s, i) => `<li class="${i < S.exp.step ? "done" : i === S.exp.step ? "cur" : ""}"><span>${esc(s)}</span><span>${i === S.exp.step ? `<button class="btn pri" id="expnext">${i === 2 ? "Authorize…" : "Done"}</button>` : ""}</span></li>`).join("")}</ol>
   <div class="callout" style="margin-top:10px"><b>Gate:</b> ${esc(e.gate)}</div></div>
  <div class="pane"><h2 class="sec">Plans</h2><div class="list">${L.experiments.map(x => `<div class="it" data-go="#/experiments/${x.id}">${ic("i-experiment")}<div><div class="ttl">${esc(x.name)}</div><div class="xs mut">${x.project}</div></div></div>`).join("")}</div></div></div></div>`;
};

V.analysis = id => {
  const c = byId(L.captures, id) || L.captures[0];
  const bars = [2, 5, 11, 24, 41, 55, 59, 52, 45, 30, 18, 9, 4, 2, 1];
  return `<div class="page">${page(`Analysis · <span class="mono">${c.id}</span>`, `${esc(c.integrity)} · ${c.frames ? c.frames.toLocaleString("en-US") + " frames" : "frames n/a"} · ${esc(c.span)}`, '<button class="btn">Compare…</button><button class="btn">Export</button>', '<a href="#/analysis">Analysis</a> / ' + c.id)}
  <div class="row" style="margin-bottom:10px">${L.captures.map(x => `<a class="chip" href="#/analysis/${x.id}" style="${x.id === c.id ? "border-color:var(--accent);color:var(--accent)" : ""}">${x.id}</a>`).join("")}</div>
  <div class="cols c3" style="margin-bottom:12px"><div class="stat-tile"><div class="k">Bind period (fit)</div><div class="v">15,919.04 µs</div><div class="xs">${pv("inferred")} A048</div></div>
   <div class="stat-tile"><div class="k">Grid residual range</div><div class="v">−98 … +76 µs</div><div class="xs">${pv("verified")} a048_grid_residuals.json</div></div>
   <div class="stat-tile"><div class="k">Slots unobserved</div><div class="v">29.3 %</div><div class="xs">${pv("inferred")} loss estimate</div></div></div>
  <div class="cols c2"><div class="pane"><h2 class="sec">Inter-arrival residual distribution</h2>
   <svg viewBox="0 0 300 120" style="width:100%;height:160px" role="img" aria-label="Histogram of timing residuals">${bars.map((b, i) => `<rect x="${10 + i * 19}" y="${110 - b * 1.6}" width="15" height="${b * 1.6}" fill="var(--accent)" opacity=".85"/>`).join("")}<line x1="0" y1="110" x2="300" y2="110" stroke="var(--line-2)"/><text x="10" y="120">−40 µs</text><text x="250" y="120">+40 µs</text></svg>
   <p class="xs mut" style="margin:0">Shape <span class="pv simulated">SIMULATED</span>; summary values above cite their source.</p></div>
  <div class="pane"><h2 class="sec">Derived findings</h2><div class="list">${L.findings.filter(f => f.chain.some(x => x.includes(c.id)) || f.src.includes(c.id)).map(f => `<div class="it" data-go="#/evidence/${f.id}">${fsb(f.state)}<div class="sm">${esc(f.text)}</div></div>`).join("") || '<p class="sm mut">No finding cites this capture yet.</p>'}</div></div></div>
  <div class="pane p-research"><h2 class="sec">Provenance</h2><dl class="kv"><dt>File</dt><dd class="mono xs">${esc(c.src || "—")}</dd><dt>SHA-256</dt><dd class="mono xs">${esc(c.sha || "not recorded")}</dd><dt>Record</dt><dd>${pv(c.prov)}</dd></dl></div></div>`;
};

V.evidence = id => {
  const f = id && byId(L.findings, id);
  if (f) return `<div class="page">${page(`Finding <span class="mono">${f.id}</span>`, esc(f.text), "", '<a href="#/evidence">Evidence</a> / ' + f.id)}
   <div class="row" style="margin-bottom:12px">${fsb(f.state)}<span class="mono xs">${esc(f.level)}</span></div>
   <div class="pane"><h2 class="sec">Trace to raw data</h2><div class="chain">${f.chain.map((n, i) => `${i ? '<span class="arr">→</span>' : ""}<div class="node">${esc(n)}</div>`).join("")}<span class="arr">→</span><div class="node"><b>Source</b><br><span class="mono xs">${esc(f.src)}</span></div></div></div>
   <div class="pane"><h2 class="sec">What would change this</h2><p class="sm" style="margin:0">${f.state === "conditional" ? "A measurement that validates the declared bounds would make it confirmed; a contradiction would refute it." : f.state === "unverified" ? "A two-receiver capture is the minimum measurement." : f.state === "refuted" ? "Kept as a permanent negative control; never deleted." : "New contradicting raw data."}</p></div></div>`;
  return `<div class="page">${page("Evidence and research history", "Every finding with its state and a path back to raw data. Refuted findings stay visible.")}
  <div class="cols c4">${["confirmed", "conditional", "refuted", "unverified"].map(s => `<div class="pane"><h2 class="sec">${fsb(s)} ${L.findings.filter(f => f.state === s).length}</h2><div class="list">${L.findings.filter(f => f.state === s).map(f => `<div class="it" data-go="#/evidence/${f.id}"><div><div class="mono xs mut">${f.id} · ${f.level}</div><div class="sm">${esc(f.text)}</div></div></div>`).join("")}</div></div>`).join("")}</div></div>`;
};

V.protocols = () => `<div class="page">${page("Protocol library", "What is documented about each protocol, and from where.")}
  ${learn("A protocol card lists only facts traced to source code or captures. Unknowns are listed as unknowns.")}
  <div class="pane" style="padding:0"><table class="t"><thead><tr><th>Protocol</th><th>Family</th><th>Channels</th><th>Status</th><th>Source</th></tr></thead><tbody>
  ${L.protocols.map(p => `<tr><td><b>${esc(p.name)}</b></td><td>${esc(p.family)}</td><td>${esc(p.chans)}</td><td>${esc(p.status)}</td><td>${pv(p.prov)} <span class="xs mono mut">${esc(p.src)}</span></td></tr>`).join("")}</tbody></table></div></div>`;

V.firmware = () => `<div class="page">${page("Firmware library", "Every image with its hash, size, review status and whether it can transmit.", '<button class="btn">Verify hashes</button>')}
  <div class="pane" style="padding:0"><table class="t"><thead><tr><th>Image</th><th>Target</th><th>SHA-256</th><th class="num hide-s">Bytes</th><th>Review</th><th>RF</th><th class="hide-s">Source</th></tr></thead><tbody>
  ${L.firmware.map(f => `<tr><td><b>${esc(f.name)}</b></td><td>${esc(f.target)}</td><td class="mono xs" title="${f.sha}">${f.sha.slice(0, 12)}…</td><td class="num hide-s">${f.bytes ? f.bytes.toLocaleString("en-US") : "—"}</td><td>${fwStatus(f.status)}</td><td>${f.rf ? '<span class="st rf">capable</span>' : '<span class="st ok">never</span>'}</td><td class="hide-s xs mono mut">${esc(f.src)}</td></tr>`).join("")}</tbody></table></div>
  <p class="xs mut">Flashing is never offered from this application. Images are evidence, not actions.</p></div>`;

V.assistant = () => `<div class="page">${page("Assistant", "Ask about your evidence. The assistant can only call the lab's read-only tools; it cannot open a port, flash firmware or transmit.")}
  <div class="callout sim sim-hatch" style="margin-bottom:10px"><b>SIMULATED.</b> No model is connected in this prototype; replies are scripted to show the interaction design.</div>
  <div class="cols c21"><div class="pane"><div class="chat" id="chat">${(S.chat.length ? S.chat : [{me: 0, t: "Ask me about a capture, a finding or a project. I show every tool call I make."}]).map(m => `<div class="msg ${m.me ? "me" : ""}">${m.tool ? `<div class="tool ${m.blocked ? "blocked" : ""}">${esc(m.tool)}</div>` : ""}${esc(m.t)}</div>`).join("")}</div>
   <div class="row" style="margin-top:10px"><input class="f" id="ask" style="flex:1" placeholder="e.g. Why is two-receiver alignment only conditional?" aria-label="Message"><button class="btn pri" id="send">Send</button></div>
   <div class="row xs" style="margin-top:6px">${["Why is alignment only conditional?", "Summarise capture A048", "Flash USBCTL3 to RF-0001"].map(q => `<button class="chip" data-q="${esc(q)}" style="cursor:pointer;background:none">${esc(q)}</button>`).join("")}</div></div>
  <div class="pane"><h2 class="sec">Tools it may use</h2><div class="sm">list_evidence · read_finding · summarize_capture · list_experiments · protocol_documentation</div>
   <h2 class="sec" style="margin-top:10px">Never available</h2><div class="sm">open_serial · write_serial · firmware_flash · rf_start · transmit · shell</div>
   <p class="xs mut">Analysis of new evidence still requires the typed consent sentence.</p></div></div></div>`;

V.settings = () => `<div class="page">${page("Settings and deployment", "")}
  <div class="cols c2"><div class="pane"><h2 class="sec">Deployment</h2>${[["Standalone offline", "Runs on this computer from a folder; no network.", true], ["Self-hosted lab server", "Shared lab on your own server; local accounts.", false], ["Cloud-assisted (optional)", "Off by default. Never required.", false]].map(([t, d, on]) => `<label class="row sm" style="padding:6px 0"><input type="radio" name="dep" ${on ? "checked" : ""}> <span><b>${t}</b><br><span class="xs mut">${d}</span></span></label>`).join("")}</div>
  <div class="pane"><h2 class="sec">Workspace</h2><dl class="kv"><dt>Preset</dt><dd>${S.preset}</dd><dt>Concept</dt><dd>${S.concept}</dd><dt>Theme</dt><dd><div class="seg" role="group" aria-label="Theme">${["dark", "light"].map(t => `<button data-settheme="${t}" aria-pressed="${S.theme === t}">${t === "dark" ? "Dark (default)" : "Light"}</button>`).join("")}</div></dd><dt>Data folder</dt><dd class="mono xs">~/ProtocolLab</dd></dl>
   <label class="row sm" style="margin-top:8px"><input type="checkbox"> Reduce motion</label><label class="row sm"><input type="checkbox"> Larger targets (bench mode)</label></div></div></div>`;

V.more = () => `<div class="page">${page("All pages", "")}<div class="pane">${navHtml("")}</div></div>`;

/* ------------------------------------------------------------------ interactions */
function authorize(title, sentence, onOk) {
  const d = $("#dlg");
  d.innerHTML = `<form method="dialog"><h3>${esc(title)}</h3><p class="sm">Type exactly:</p><p class="mono sm" style="background:var(--panel-2);padding:6px 8px">${esc(sentence)}</p>
   <input class="f typed" id="typed" autocomplete="off" aria-label="Authorization sentence"><p class="xs mut" id="tmsg">The button enables only when the sentence matches.</p>
   <div class="row"><span class="sp"></span><button class="btn" value="cancel">Cancel</button><button class="btn pri" id="tok" value="ok" disabled>Authorize</button></div></form>`;
  d.showModal(); $("#typed").focus();
  $("#typed").oninput = e => {$("#tok").disabled = e.target.value !== sentence};
  d.onclose = () => {if (d.returnValue === "ok") onOk()};
}
function stopAll() {
  if (S.cap.running) {S.cap.running = false; clearInterval(S.cap.timer)}
  render();
}
const REPLIES = [
  [/condition/i, "list_evidence(project='P-ALIGN') → 5 findings; read_finding('F-2')", "Because its inputs are assumptions: the timestamp error (100 µs) and drift bound (200 ppm) are declared, not measured, and the phase-order exclusion is a protocol reading. One two-receiver bind session on ch 28 would measure them (Q-1)."],
  [/A048|summar/i, "summarize_capture('A048')", "A048: 928 frames on ch 28 over 20.6 s, 917 of them A0 with one identical payload; integrity degraded (1,170 USB bytes dropped). Finding F-1 cites it."],
  [/flash|firmware|transmit|rf/i, "firmware_flash → REFUSED (forbidden tool)", "I can't do that. Flashing, serial writes and RF are outside the tools this lab gives an assistant. I can show the firmware's review status instead."]];
function ask(q) {
  if (!q.trim()) return;
  S.chat.push({me: 1, t: q});
  const r = REPLIES.find(([re]) => re.test(q)) || [null, "list_evidence()", "I found nothing that answers that directly. Try naming a capture, finding or project."];
  S.chat.push({me: 0, tool: r[1], blocked: /REFUSED/.test(r[1]), t: r[2]});
  render();
}
function openPalette() {
  const pal = $("#pal"); pal.classList.add("on"); const q = $("#palq"); q.value = ""; q.focus(); drawPal("");
}
function drawPal(q) {
  const items = [...NAV.filter(n => n.id).map(n => ({t: n.t, h: "#/" + n.id, k: "Page"})),
    ...L.projects.map(p => ({t: p.name, h: "#/project/" + p.id, k: "Project"})), ...L.devices.map(d => ({t: d.id + " " + d.model, h: "#/device/" + d.id, k: "Device"})),
    ...L.captures.map(c => ({t: "Capture " + c.id, h: "#/analysis/" + c.id, k: "Capture"})), ...L.findings.map(f => ({t: f.id + " " + f.text, h: "#/evidence/" + f.id, k: "Finding"})),
    {t: "Switch to Learn preset", a: () => {S.preset = "learn"; render()}, k: "Action"}, {t: "Switch to Research preset", a: () => {S.preset = "research"; render()}, k: "Action"},
    {t: "Stop everything", a: stopAll, k: "Action"}].filter(x => x.t.toLowerCase().includes(q.toLowerCase())).slice(0, 12);
  $("#palres").innerHTML = items.map((x, i) => `<div data-i="${i}" class="${i ? "" : "on"}"><span class="xs mut" style="width:60px">${x.k}</span>${esc(x.t)}</div>`).join("");
  $$("#palres div").forEach(el => el.onclick = () => pick(items[+el.dataset.i]));
  $("#palq").onkeydown = e => {if (e.key === "Enter" && items[0]) pick(items[0]); if (e.key === "Escape") $("#pal").classList.remove("on")};
}
function pick(x) {$("#pal").classList.remove("on"); if (x.h) location.hash = x.h; else x.a()}

function wire() {
  $$("[data-go]").forEach(el => {el.onclick = () => location.hash = el.dataset.go; if (!el.matches("a,button")) {el.tabIndex = 0; el.onkeydown = e => {if (e.key === "Enter") location.hash = el.dataset.go}}});
  const q = $("#invq"); if (q) q.oninput = e => {S.inv.q = e.target.value; render(); const n = $("#invq"); n.focus(); n.setSelectionRange(n.value.length, n.value.length)};
  $$("[data-kind]").forEach(b => b.onclick = () => {S.inv.kind = b.dataset.kind; render()});
  $$("[data-view]").forEach(b => b.onclick = () => {S.inv.view = b.dataset.view; render()});
  const ex = $("#expDev"); if (ex) ex.onclick = () => {const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([JSON.stringify(L.devices, null, 1)], {type: "application/json"})); a.download = "inventory-export.json"; a.click()};
  const tb = $("#themebtn"); if (tb) tb.onclick = () => {S.theme = S.theme === "dark" ? "light" : "dark"; render()};
  document.querySelectorAll("[data-settheme]").forEach(b => b.onclick = () => {S.theme = b.dataset.settheme; render()});
  const rec = $("#caprec"); if (rec) rec.onclick = () => authorize("Start receive-only capture", `I approve receive-only capture on ${S.cap.inst}`, () => {S.cap.running = true; S.cap.t = 0; S.cap.frames = []; S.cap.timer = setInterval(capTick, matchMedia("(prefers-reduced-motion: reduce)").matches ? 1000 : 250); render()});
  const ch = $("#capch"); if (ch) ch.onchange = e => {S.cap.ch = +e.target.value; render()};
  const nx = $("#expnext"); if (nx) nx.onclick = () => S.exp.step === 2 ? authorize("Authorize recording step", "I approve receive-only capture on INS-0001 and INS-0002", () => {S.exp.step++; render()}) : (S.exp.step++, render());
  $$("[data-chk]").forEach(c => c.onchange = () => {S.exp.checks["w" + c.dataset.chk] = c.checked});
  const send = $("#send"); if (send) {send.onclick = () => ask($("#ask").value); $("#ask").onkeydown = e => {if (e.key === "Enter") ask(e.target.value)}}
  $$("[data-q]").forEach(b => b.onclick = () => ask(b.dataset.q));
}
function render() {
  applyBody(); const r = route();
  const fn = V[r.page] || V.overview;
  $("#view").innerHTML = fn(r.id); chrome(r); wire();
}
let gKey = false;
document.addEventListener("keydown", e => {
  if (e.target.matches("input,textarea,select")) return;
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {e.preventDefault(); openPalette(); return}
  if (e.key === "T" && e.shiftKey) {S.theme = S.theme === "dark" ? "light" : "dark"; render(); return}
  if (e.key === "g") {gKey = true; setTimeout(() => gKey = false, 900); return}
  if (gKey) {const n = NAV.find(x => x.k === e.key); if (n) {location.hash = "#/" + n.id; gKey = false}}
});
$("#pal").onclick = e => {if (e.target.id === "pal") $("#pal").classList.remove("on")};
$("#palq").oninput = e => drawPal(e.target.value);
window.addEventListener("hashchange", () => {render(); $("#view").focus({preventScroll: true}); $("#view").scrollTop = 0});
render();
