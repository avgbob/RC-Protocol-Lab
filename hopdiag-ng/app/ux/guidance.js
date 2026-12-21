/* Unified Protocol Lab — operator guidance UI: transmitter settings, inline action card, focus mode, optional audio
 * cues and the UI cue log. Browser only. Depends on transmitter.js and instructions.js.
 *
 * Timing honesty: every time recorded here is the browser's performance.now() for THIS page — the moment the UI
 * asked for something to be shown or played. It is not the moment the display changed, not the moment a sound left
 * the speaker, not an operator movement, and it is not synchronised with capture, module or firmware clocks. */
(function (root) {
  "use strict";
  const TX = root.UPL.tx, I = root.UPL.instr;
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const store = {
    get(k, d) { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* storage unavailable: keep in memory */ } },
  };

  /* ------------------------------------------------------------------ transmitter settings (per collection)
   * Kept in this browser and, on the Collections page, recorded with the Collection (BR-1: `persist` hook below),
   * so each session's session.json snapshots it as operator-declared evidence. */
  const DEFAULT_CFG = { profile: "generic-2stick", mode: null, channelOrder: null, module: "", custom: {} };
  function txConfig(cid) { return Object.assign({}, DEFAULT_CFG, store.get("upl-tx-" + (cid || "default"), {})); }
  function adoptTxConfig(cid, cfg) { store.set("upl-tx-" + (cid || "default"), cfg); }       // server copy -> browser
  function setTxConfig(cid, cfg) {
    adoptTxConfig(cid, cfg);
    const p = root.UPL && root.UPL.guide && root.UPL.guide.persist;      // set by the page when a server is present
    if (p) Promise.resolve(p(cid, cfg)).catch(e => { if (root.UPL.guide.onPersistError) root.UPL.guide.onPersistError(e); });
  }

  function settingsForm(cid, controls, onSave) {
    const c = txConfig(cid);
    const unmapped = (controls || []).filter(x => (x[1] === "centred" || x[1] === "oneway") && !TX.FUNCTION_ALIASES[String(x[0]).toLowerCase()]);
    const box = document.createElement("form");
    box.className = "txset";
    box.innerHTML = `<fieldset><legend>Transmitter being operated</legend>
      <label for="txp-${cid}">Hardware profile</label>
      <select id="txp-${cid}" name="profile">${Object.values(TX.PROFILES).map(p => `<option value="${p.id}" ${p.id === c.profile ? "selected" : ""}>${esc(p.name)}</option>`).join("")}</select>
      <p class="small mut">${esc((TX.PROFILES[c.profile] || {}).note || "Q X7 controls from the FrSky manual; placement of buttons is schematic.")}</p>
      <div role="radiogroup" aria-label="Stick mode"><b>Stick mode</b> <span class="small mut">(which stick moves what; not the channel order)</span><div class="row">
      ${[["", "Not set"], [1, "Mode 1"], [2, "Mode 2"], [3, "Mode 3"], [4, "Mode 4"]].map(([v, t]) => `<label class="in"><input type="radio" name="mode" value="${v}" ${String(c.mode ?? "") === String(v) ? "checked" : ""}> ${t}</label>`).join("")}</div>
      <p class="small mut">Mode 2: left stick throttle + rudder, right stick elevator + aileron. Mode 1: left elevator + rudder, right throttle + aileron.</p></div>
      <label for="txo-${cid}">Channel order (recorded for context only; it never changes which stick is shown)</label>
      <select id="txo-${cid}" name="order"><option value="">not stated</option>${TX.CHANNEL_ORDERS.map(o => `<option ${o === c.channelOrder ? "selected" : ""}>${o}</option>`).join("")}</select>
      <label for="txm-${cid}">External module (optional label)</label><input type="text" id="txm-${cid}" name="module" value="${esc(c.module)}" placeholder="iRangeX IRX4 Plus (MULTI)" size="34">
      ${unmapped.length ? `<p><b>Controls without a standard stick function</b> <span class="small mut">(directional graphics stay off until mapped)</span></p>
        ${unmapped.map(([n]) => { const m = c.custom[n] || {}; return `<div class="row"><span style="min-width:7rem">${esc(n)}</span>
          <select data-map="${esc(n)}" aria-label="Stick for ${esc(n)}"><option value="">not mapped</option>${["left:h", "left:v", "right:h", "right:v"].map(k => `<option value="${k}" ${m.stick + ":" + m.axis === k ? "selected" : ""}>${k.replace(":h", " stick, horizontal").replace(":v", " stick, vertical")}</option>`).join("")}</select></div>`; }).join("")}` : ""}
      <p><button>Save transmitter settings</button> <span class="small mut" aria-live="polite" data-saved></span></p></fieldset>`;
    box.onsubmit = e => {
      e.preventDefault();
      const f = new FormData(box);
      const custom = {};
      box.querySelectorAll("[data-map]").forEach(s => { if (s.value) { const [stick, axis] = s.value.split(":"); custom[s.dataset.map] = { stick, axis }; } });
      const cfg = { profile: f.get("profile"), mode: f.get("mode") ? Number(f.get("mode")) : null, channelOrder: f.get("order") || null,
        module: String(f.get("module") || "").trim(), custom };
      const bad = TX.validateConfig(cfg);
      if (bad.length) { box.querySelector("[data-saved]").textContent = bad.join("; "); return; }
      setTxConfig(cid, cfg);
      box.querySelector("[data-saved]").textContent = "Saved in this browser.";
      log("tx_settings_saved", { collection: cid, cfg });
      if (onSave) onSave(cfg);
    };
    return box;
  }

  /* ------------------------------------------------------------------ cue log */
  const CLOCK_NOTE = "browser performance.now() of this page (monotonic); records when the UI requested a display or sound. " +
    "Not display, speaker or operator time; not synchronised with capture, module or firmware clocks.";
  const LOG = [];
  function log(event, extra) {
    const rec = Object.assign({ event, t_ui_ms: Math.round(performance.now() * 10) / 10, utc_wall: new Date().toISOString() }, extra || {});
    LOG.push(rec);
    if (LOG.length > 5000) LOG.shift();
    return rec;
  }
  function downloadLog(name) {
    const blob = new Blob([JSON.stringify({ format: "upl-ui-cue-log/1", clock: CLOCK_NOTE, page: location.pathname,
      user_agent: navigator.userAgent, records: LOG }, null, 1)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = name || "ui-cue-log.json"; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }

  /* ------------------------------------------------------------------ audio (optional, off by default) */
  const AUDIO_DEFAULT = { enabled: false, volume: 0.5, voice: false };
  let audioCfg = Object.assign({}, AUDIO_DEFAULT, store.get("upl-audio", {}));
  let ctx = null;
  const CUES = {   // [frequency Hz, duration ms] pairs; distinct rhythms, not only pitch
    prepare: [[523, 140]], countdown: [[660, 70]], now: [[880, 120], [0, 50], [1175, 220]], hold_complete: [[784, 160], [0, 40], [784, 160]],
    return: [[659, 140], [0, 40], [523, 200]], complete: [[523, 120], [659, 120], [784, 260]], error: [[220, 160], [0, 80], [220, 160], [0, 80], [220, 160]],
    abort: [[440, 180], [330, 180], [220, 360]],
  };
  function play(cue, words, meta) {
    const rec = log("cue_" + cue, Object.assign({ audio: audioCfg.enabled ? "requested" : "muted" }, meta || {}));
    if (!audioCfg.enabled) return rec;
    try {
      ctx = ctx || new (root.AudioContext || root.webkitAudioContext)();
      if (ctx.state === "suspended") ctx.resume();
      rec.audio_base_latency_s = ctx.baseLatency ?? null; rec.audio_output_latency_s = ctx.outputLatency ?? null;
      let t = ctx.currentTime + 0.01;
      for (const [f, ms] of CUES[cue] || []) {
        if (f) {
          const o = ctx.createOscillator(), g = ctx.createGain();
          o.frequency.value = f; o.type = cue === "error" || cue === "abort" ? "square" : "sine";
          g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(audioCfg.volume * 0.35, t + 0.01);
          g.gain.setValueAtTime(audioCfg.volume * 0.35, t + ms / 1000 - 0.02); g.gain.linearRampToValueAtTime(0, t + ms / 1000);
          o.connect(g).connect(ctx.destination); o.start(t); o.stop(t + ms / 1000);
        }
        t += ms / 1000;
      }
      if (audioCfg.voice && words && root.speechSynthesis) {
        const u = new SpeechSynthesisUtterance(words); u.volume = audioCfg.volume; u.rate = 1.05;
        root.speechSynthesis.cancel(); root.speechSynthesis.speak(u);
        rec.voice = words;
      }
    } catch (e) { rec.audio = "failed: " + e.message; }
    return rec;
  }
  function audioPanel() {
    const d = document.createElement("div");
    d.className = "audio-panel";
    d.innerHTML = `<fieldset><legend>Audible cues (optional)</legend>
      <label class="in"><input type="checkbox" data-a="enabled" ${audioCfg.enabled ? "checked" : ""}> Play cues (off = visual only)</label>
      <label class="in"><input type="checkbox" data-a="voice" ${audioCfg.voice ? "checked" : ""}> Spoken instruction words</label>
      <label for="upl-vol">Volume</label><input id="upl-vol" type="range" min="0" max="1" step="0.05" value="${audioCfg.volume}" data-a="volume">
      <div class="row">${Object.keys(CUES).map(k => `<button type="button" class="sec" data-preview="${k}">${k.replace("_", " ")}</button>`).join("")}</div>
      <p class="small mut">Sound never replaces the on-screen instruction. Error and abort use a different rhythm and tone.</p></fieldset>`;
    d.addEventListener("change", e => {
      const k = e.target.dataset.a; if (!k) return;
      audioCfg[k] = e.target.type === "checkbox" ? e.target.checked : Number(e.target.value);
      store.set("upl-audio", audioCfg);
    });
    d.addEventListener("click", e => {
      const k = e.target.dataset.preview; if (!k) return;
      const was = audioCfg.enabled; audioCfg.enabled = true; play(k, k === "now" ? "move now" : null, { preview: true }); audioCfg.enabled = was;
    });
    return d;
  }

  /* ------------------------------------------------------------------ inline action card */
  const STAGE = { plan: "OPERATOR STEPS", prepare: "PREPARE", move_now: "MOVE NOW", act: "DO THIS NOW", retry: "REPEAT", baseline: "RETURN TO BASELINE" };
  function powerChips(pw) {
    if (!pw) return "";
    const chip = (n, v) => v ? `<span class="pw ${v === "ON" ? "on" : "off"}" aria-label="${n} ${v}">${n} <b>${v === "ON" ? "● ON" : "○ OFF"}</b></span>` : "";
    return `<div class="act-power">${chip("Transmitter", pw.tx)}${chip("Aircraft", pw.aircraft)}${pw.binding ? '<span class="pw">binding</span>' : ""}</div>`;
  }
  function timingHtml(t) {
    if (!t) return "";
    if (t.type === "capture_window" && t.seconds) {
      const pct = Math.min(100, 100 * (t.elapsed || 0) / t.seconds);
      return `<div class="timing" role="status"><span class="st st-rec">recording</span><span>${(t.elapsed || 0).toFixed(1)} s of ${t.seconds} s capture</span><span class="bar" aria-hidden="true"><i style="width:${pct}%"></i></span><span class="small">hold until the next instruction</span></div>`;
    }
    if (t.type === "capture_window") return `<div class="timing"><span class="st st-rec">recording</span> hold until the next instruction</div>`;
    if (t.type === "until_next") return `<div class="timing"><span class="st st-idle">no timer</span> hold until the next instruction</div>`;
    return "";
  }
  function card(el, ins, cfg, opts) {
    opts = opts || {};
    if (el._anim) el._anim.stop();
    const hasTx = ins.action && (ins.kind === "stick" || ins.kind === "rest" || ins.kind === "switch" || ins.kind === "trim");
    const stage = ins.optional ? "OPTIONAL" : STAGE[ins.stage] || (ins.kind === "power" ? "SETUP" : "DO THIS NOW");
    el.className = "act" + (hasTx ? "" : " compact");
    el.innerHTML = `<div><span class="act-stage ${ins.stage === "move_now" ? "now" : ""}">${stage}</span>
      ${opts.provenance ? ` <span class="st st-sim">${esc(opts.provenance)}</span>` : ""}
      ${ins.headline && !opts.hideHeadline ? `<div class="act-head">${esc(ins.headline)}</div>` : ""}
      ${ins.action && ins.action.line ? `<p class="act-line">${esc(ins.action.line)}</p>` : ""}
      ${powerChips(ins.power)}
      ${ins.needs ? `<div class="act-needs" role="note"><b>Direction not shown.</b> ${esc(ins.needs)} ${opts.onSettings ? '<button type="button" class="sec" data-settings>Transmitter settings</button>' : ""}</div>` : ""}
      ${ins.steps ? `<ol class="act-steps">${ins.steps.map(s => `<li class="${s.safety ? "safety" : ""}">${esc(s.text)}${s.timing && s.timing.type === "operator_timed" ? ` <span class="st st-info">operator-timed ${s.timing.seconds} s</span>` : ""}</li>`).join("")}</ol>` : ""}
      ${ins.settings ? `<table class="small"><tbody>${ins.settings.map(s => `<tr><th scope="row">${esc(s.label)}</th><td><b>${esc(s.value)}</b></td><td class="mut">${esc(s.where)}</td></tr>`).join("")}</tbody></table>` : ""}
      ${timingHtml(ins.timing)}
      ${ins.returnTo ? `<p class="small">Then return to <b>${esc(ins.returnTo)}</b> when the next instruction says so.</p>` : ""}
      ${ins.kind === "sequence" ? "" : `<p class="act-exact"><span class="mut">Exact instruction:</span> ${esc(ins.text)}</p>`}
      ${opts.actions || ""}</div>${hasTx ? `<div class="act-tx" aria-hidden="false"></div>` : ""}`;
    if (hasTx) el._anim = TX.mount(el.querySelector(".act-tx"), cfg.profile, ins.action, { module: cfg.module, throttleStick: TX.throttleStick(cfg),
      returnToBaseline: false, reducedMotion: opts.reducedMotion });
    const sb = el.querySelector("[data-settings]");
    if (sb && opts.onSettings) sb.onclick = opts.onSettings;
    return el;
  }

  /* ------------------------------------------------------------------ focus mode
   * A full-window view for the bench. Shows one instruction large, the phase, timing that the application reports,
   * recording state and capture health, safety line, and big answer buttons. It never advances an experiment on its
   * own: the buttons call the same callbacks as the normal page. */
  const PHASES = [["setup", "Setup"], ["prepare", "Prepare"], ["move", "Move now · Hold"], ["return", "Return to baseline"], ["complete", "Complete"]];
  function phaseOf(ins, state) {
    if (state && state.done) return "complete";
    if (!ins) return "setup";
    if (ins.stage === "prepare" || ins.stage === "retry") return "prepare";
    if (ins.kind === "rest" || ins.stage === "baseline") return "return";
    if (["stick", "trim", "switch", "press"].includes(ins.kind) || ins.stage === "move_now") return "move";
    return "setup";
  }
  function Focus() {
    const el = document.createElement("div");
    el.className = "focus"; el.hidden = true; el.setAttribute("role", "dialog"); el.setAttribute("aria-modal", "true"); el.setAttribute("aria-label", "Focused experiment guidance");
    document.body.append(el);
    let cur = null, lastKey = "", armAt = 0, anim = null, prevFocus = null;
    const f = {
      el, open: false,
      show(prevFocusEl) { prevFocus = prevFocusEl || document.activeElement; el.hidden = false; f.open = true; log("focus_open"); f.render(cur || {}); const b = el.querySelector("[data-done],[data-close]"); if (b) b.focus(); },
      hide() { el.hidden = true; f.open = false; if (anim) anim.stop(); log("focus_close"); if (prevFocus && prevFocus.focus) prevFocus.focus(); },
      /* s = {ins, cfg, provenance, recording, health, safety, progress, done, paused, error, onDone, onSkip, onPause, onStop, stopLabel} */
      update(s) {
        cur = s;
        const key = s.ins ? [s.ins.source.phase, s.ins.stage, s.ins.headline, s.ins.text].join("|") : (s.done ? "done" : s.error ? "error" : "");
        if (key !== lastKey) {
          armAt = performance.now() + 600;                // guards a double press answering two prompts
          const ph = phaseOf(s.ins, s);
          if (lastKey) {
            if (s.done) play("complete", "Trial complete.", { phase: ph });
            else if (s.error) play("error", null, { phase: ph });
            else if (ph === "move") play("now", I.spoken(s.ins), { phase: ph, instruction: s.ins.source });
            else if (ph === "return") play("return", "Return to rest.", { phase: ph });
            else play("prepare", I.spoken(s.ins), { phase: ph });
          }
          if (s.ins || s.done) log(s.done ? "trial_complete_shown" : "instruction_shown", { phase: ph, source: s.ins ? s.ins.source : null, headline: s.ins ? s.ins.headline : null, focus_open: f.open });
          lastKey = key;
          if (f.open) f.render(s);
        } else if (f.open) f.renderLive(s);
      },
      render(s) {
        if (anim) anim.stop();
        const hadFocus = el.contains(document.activeElement) ? (document.activeElement.dataset && Object.keys(document.activeElement.dataset)[0]) : null;
        const ins = s.ins, cfg = s.cfg || DEFAULT_CFG, ph = phaseOf(ins, s);
        const pi = PHASES.findIndex(p => p[0] === ph);
        el.innerHTML = `${s.provenance ? `<div class="practice-banner">${esc(s.provenance)} — NOT EXPERIMENTAL EVIDENCE</div>` : ""}
          <div class="focus-top"><b>${esc(s.title || "Guided capture")}</b>${s.progress ? `<span>${esc(s.progress)}</span>` : ""}<span data-live-rec></span><span data-live-health></span>
            <span class="sp"></span><span class="small mut">${esc(s.safety || "")}</span><button type="button" class="sec" data-close>Exit focus mode (Esc)</button></div>
          <ol class="phases" aria-label="Phase">${PHASES.map((p, i) => `<li class="${i === pi ? "cur" : i < pi ? "done" : ""}" ${i === pi ? 'aria-current="step"' : ""}>${p[1]}</li>`).join("")}
            ${s.paused ? '<li class="cur">Paused</li>' : ""}</ol>
          <div class="focus-main"><div>
            ${ins ? `<p class="act-stage ${ins.stage === "move_now" ? "now" : ""}">${esc(ins.optional ? "OPTIONAL" : STAGE[ins.stage] || (ins.kind === "power" ? "SETUP" : "DO THIS NOW"))}</p>
              <h2 class="focus-head" aria-live="assertive">${esc(ins.headline || "Follow the instruction")}</h2>
              ${ins.action && ins.action.line ? `<p class="focus-line">${esc(ins.action.line)}</p>` : ins.detail ? `<p class="focus-line">${esc(ins.detail)}</p>` : ""}
              ${powerChips(ins.power)}${ins.needs ? `<div class="act-needs"><b>Direction not shown.</b> ${esc(ins.needs)}</div>` : ""}
              <div class="focus-time" data-live-time></div>
              <p class="act-exact">${esc(ins.text)}</p>`
            : `<h2 class="focus-head">${s.done ? "TRIAL COMPLETE" : s.error ? "STOPPED" : "WAITING"}</h2><p class="focus-line">${esc(s.message || "")}</p>`}
            </div><div data-tx></div></div>
          <div class="focus-bot">${s.onDone && ins ? `<button type="button" class="btn-bench" data-done>Done ✓</button>` : ""}
            ${s.onSkip && ins ? `<button type="button" class="sec btn-bench" data-skip>Skip step</button>` : ""}
            ${s.onPause ? `<button type="button" class="sec" data-pause style="min-height:var(--upl-hit-bench)">${s.paused ? "Continue" : "Pause"}</button>` : ""}
            <span class="sp"></span>${s.onStop ? `<button type="button" class="btn-stop" data-stop>${esc(s.stopLabel || "STOP")}</button>` : ""}</div>`;
        const tx = el.querySelector("[data-tx]");
        if (ins && ins.action) anim = TX.mount(tx, cfg.profile, ins.action, { module: cfg.module, throttleStick: TX.throttleStick(cfg), returnToBaseline: !!s.practiceReturn });
        const bind = (sel, fn, name) => { const b = el.querySelector(sel); if (b && fn) b.onclick = () => {
          if (name !== "stop" && performance.now() < armAt) { log("press_ignored_rearm", { button: name }); return; }
          log("operator_press_" + name, { phase: ph }); if (name === "stop") play("abort"); fn(); }; };
        bind("[data-done]", s.onDone, "done"); bind("[data-skip]", s.onSkip, "skip"); bind("[data-pause]", s.onPause, "pause"); bind("[data-stop]", s.onStop, "stop");
        el.querySelector("[data-close]").onclick = () => f.hide();
        if (f.open) { const tgt = (hadFocus && el.querySelector(`[data-${hadFocus}]`)) || el.querySelector("[data-done]") || el.querySelector("[data-close]"); if (tgt && (hadFocus || !el.contains(document.activeElement))) tgt.focus(); }
        f.renderLive(s);
      },
      renderLive(s) {
        const r = el.querySelector("[data-live-rec]"), h = el.querySelector("[data-live-health]"), t = el.querySelector("[data-live-time]");
        if (r) r.innerHTML = s.recording == null ? "" : s.recording ? '<span class="st st-rec">recording</span>' : '<span class="st st-idle">not recording</span>';
        if (h) h.innerHTML = s.health ? `<span class="st ${s.health.ok ? "st-ok" : "st-warn"}">${esc(s.health.text)}</span>` : "";
        if (t && s.ins) {
          const tm = s.ins.timing || {};
          t.innerHTML = tm.type === "capture_window" && tm.seconds ? `${Math.max(0, tm.seconds - (tm.elapsed || 0)).toFixed(1)} s<small>left in this capture (reported by the application)</small>`
            : s.countdown != null ? `${s.countdown.toFixed(1)} s<small>${esc(s.countdownLabel || "")}</small>`
            : s.shownFor != null ? `${Math.floor(s.shownFor)} s<small>since this instruction appeared (browser clock) — no target duration</small>` : "";
        }
      },
    };
    document.addEventListener("keydown", e => { if (f.open && e.key === "Escape") { e.preventDefault(); f.hide(); } });
    // keep keyboard focus inside the dialog while it is open
    el.addEventListener("keydown", e => {
      if (e.key !== "Tab") return;
      const t = [...el.querySelectorAll("button:not([disabled])")];
      if (!t.length) return;
      if (e.shiftKey && document.activeElement === t[0]) { e.preventDefault(); t[t.length - 1].focus(); }
      else if (!e.shiftKey && document.activeElement === t[t.length - 1]) { e.preventDefault(); t[0].focus(); }
    });
    return f;
  }

  root.UPL.guide = { txConfig, setTxConfig, adoptTxConfig, settingsForm, card, Focus, play, audioPanel, log, LOG, downloadLog, CLOCK_NOTE, phaseOf };
})(window);
