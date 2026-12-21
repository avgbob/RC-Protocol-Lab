/* Unified Protocol Lab — transmitter profiles, stick-mode mapping and the SVG transmitter guidance component.
 *
 * The graphic shows the REQUESTED action. Nothing here observes a physical stick: the application has no input
 * telemetry from the operator's transmitter. Every rendering carries the caption "REQUESTED POSITION — not measured".
 *
 * Plain script (no build step). In a browser it defines window.UPL.tx; in Node it exports the same object (tests).
 */
(function (root) {
  "use strict";

  /* ------------------------------------------------------------------ stick modes
   * Physical stick mode decides which stick and axis carries each flight function. It is NOT the channel order
   * (AETR / TAER / RETA): channel order is how the radio numbers its outputs and never changes which stick moves. */
  const STICK_MODES = {
    1: { left: { v: "elevator", h: "rudder" }, right: { v: "throttle", h: "aileron" } },
    2: { left: { v: "throttle", h: "rudder" }, right: { v: "elevator", h: "aileron" } },
    3: { left: { v: "elevator", h: "aileron" }, right: { v: "throttle", h: "rudder" } },
    4: { left: { v: "throttle", h: "aileron" }, right: { v: "elevator", h: "rudder" } },
  };
  const CHANNEL_ORDERS = ["AETR", "TAER", "RETA"];  // recorded for context only; never used to choose a stick

  // engine control names (hopdiag-ng/host/passive/engine.py _NAMES/_STICKS) -> flight function
  const FUNCTION_ALIASES = {
    ail: "aileron", aileron: "aileron", roll: "aileron",
    ele: "elevator", elev: "elevator", elevator: "elevator", pitch: "elevator",
    rud: "rudder", rudder: "rudder", yaw: "rudder",
    thr: "throttle", throttle: "throttle",
  };

  /* ------------------------------------------------------------------ hardware profiles
   * layout coordinates are in the SVG viewBox 0 0 600 380 (front view, antenna/top edge up).
   * `verified` lists only what a published reference states; `schematic` lists what is drawn without a reference
   * for its exact placement, so the guidance identifies those controls by NAME, never by position alone. */
  const PROFILES = {
    "frsky-qx7": {
      id: "frsky-qx7",
      name: "FrSky Taranis Q X7",
      sources: [
        "FrSky 2.4GHz ACCST Taranis Q X7 Manual (switch default settings, layout page)",
        "FrSky 2.4GHz Taranis Q X7/X7S ACCESS Manual v1.0 (switch list, layout page)",
      ],
      verified: [
        "SA: 3 positions, short lever", "SB: 3 positions, long lever", "SC: 3 positions, long lever",
        "SD: 3 positions, short lever", "SF: 2 positions (short lever on ACCST, long lever on ACCESS)",
        "SH: 2 positions, momentary, long lever", "S1 and S2 pots", "SA and SB on the upper left, SC and SD on the upper right",
        "digital trims", "MENU, PAGE, EXIT buttons and ENT (scroll encoder)", "external module bay on the back",
      ],
      schematic: ["left/right order of the two switches within each pair", "button cluster placement",
        "power button placement", "trim placement"],
      sticks: {
        left: { cx: 150, cy: 228 }, right: { cx: 450, cy: 228 },
      },
      trims: {
        // the trim beside the vertical axis and below the horizontal axis of each stick (schematic placement)
        left_v: { x: 64, y: 172, w: 12, h: 112, axis: "v", stick: "left" },
        left_h: { x: 94, y: 312, w: 112, h: 12, axis: "h", stick: "left" },
        right_v: { x: 524, y: 172, w: 12, h: 112, axis: "v", stick: "right" },
        right_h: { x: 394, y: 312, w: 112, h: 12, axis: "h", stick: "right" },
      },
      switches: [
        { id: "SF", x: 66, positions: 2, lever: "short/long (revision)", side: "left" },
        { id: "SA", x: 128, positions: 3, lever: "short", side: "left" },
        { id: "SB", x: 178, positions: 3, lever: "long", side: "left" },
        { id: "SC", x: 422, positions: 3, lever: "long", side: "right" },
        { id: "SD", x: 472, positions: 3, lever: "short", side: "right" },
        { id: "SH", x: 534, positions: 2, lever: "long", momentary: true, side: "right" },
      ],
      pots: [{ id: "S1", x: 232 }, { id: "S2", x: 368 }],
      buttons: [{ id: "MENU", x: 256, y: 196 }, { id: "PAGE", x: 300, y: 196 }, { id: "EXIT", x: 344, y: 196 }],
      encoder: { id: "ENT", x: 300, y: 240 },
      power: { id: "POWER", x: 300, y: 292 },
      lcd: { x: 240, y: 92, w: 120, h: 78 },
      throttleRatchet: true,             // the throttle axis does not self-centre
      externalModule: { label: "External module bay (rear)" },
    },
    "generic-2stick": {
      id: "generic-2stick",
      name: "Generic two-stick transmitter",
      sources: [],
      verified: [],
      schematic: ["everything except the existence of two sticks"],
      note: "For stock toy transmitters without a hardware profile: sticks only. Switches and buttons are named in text.",
      sticks: { left: { cx: 170, cy: 215 }, right: { cx: 430, cy: 215 } },
      trims: {}, switches: [], pots: [], buttons: [], encoder: null, power: null, lcd: null,
      throttleRatchet: true, externalModule: null,
    },
  };

  /* ------------------------------------------------------------------ configuration
   * config = {profile, mode (1..4 or null), channelOrder (context only), module (text), custom: {ctl: {stick, axis}}}
   * custom entries map controls the stick-mode table does not name (for example a toy's "steering"). */
  function validateConfig(cfg) {
    const out = [];
    if (!cfg || !PROFILES[cfg.profile]) out.push("unknown transmitter profile");
    if (cfg && cfg.mode != null && !STICK_MODES[cfg.mode]) out.push("unsupported stick mode " + cfg.mode);
    if (cfg && cfg.channelOrder && !CHANNEL_ORDERS.includes(cfg.channelOrder)) out.push("unknown channel order");
    for (const [k, v] of Object.entries((cfg && cfg.custom) || {})) {
      if (!v || !["left", "right"].includes(v.stick) || !["h", "v"].includes(v.axis)) out.push("bad mapping for " + k);
    }
    return out;
  }

  /** which physical stick and axis carries a control. Returns {stick, axis, fn, source} or {error, needs}. */
  function locate(ctl, cfg) {
    const name = String(ctl || "").toLowerCase();
    const custom = cfg && cfg.custom && cfg.custom[name];
    if (custom) return { stick: custom.stick, axis: custom.axis, fn: FUNCTION_ALIASES[name] || name, source: "operator mapping" };
    const fn = FUNCTION_ALIASES[name];
    if (!fn) return { error: "unmapped_control", needs: `Which stick and axis is "${name}" on? Set it in the transmitter settings.` };
    if (!cfg || cfg.mode == null) return { error: "unknown_mode", fn, needs: "Stick mode is not set. Choose Mode 1, 2, 3 or 4 before directional guidance is shown." };
    const m = STICK_MODES[cfg.mode];
    if (!m) return { error: "unknown_mode", fn, needs: "Unsupported stick mode." };
    for (const stick of ["left", "right"]) for (const axis of ["h", "v"]) {
      if (m[stick][axis] === fn) return { stick, axis, fn, source: "Mode " + cfg.mode };
    }
    return { error: "unmapped_control", needs: "This control is not on a stick in this mode." };
  }

  /* ------------------------------------------------------------------ positions
   * x: -1 left … +1 right; y: -1 towards the operator (down in the front view) … +1 away (up).
   * Engine position keys (engine.py CONTROL_STEPS, _POS_TEXT, _UD_TEXT):
   *   centred horizontal: left, right, half_left, half_right
   *   elevator/pitch: the engine says FORWARD for "left" and BACK for "right"
   *   one-way throttle: quarter, half, full (rest at the bottom). */
  const H_POS = { left: [-1, "full LEFT", "LEFT"], right: [1, "full RIGHT", "RIGHT"], half_left: [-0.5, "half LEFT", "HALF LEFT"],
    half_right: [0.5, "half RIGHT", "HALF RIGHT"], rest: [0, "CENTRE", "CENTRE"], centre: [0, "CENTRE", "CENTRE"] };
  const UD_POS = { left: [1, "full FORWARD (away from you)", "FORWARD"], right: [-1, "full BACK (towards you)", "BACK"],
    half_left: [0.5, "half FORWARD (away from you)", "HALF FORWARD"], half_right: [-0.5, "half BACK (towards you)", "HALF BACK"],
    rest: [0, "CENTRE", "CENTRE"], centre: [0, "CENTRE", "CENTRE"] };
  const THR_POS = { full: [1, "FULL (all the way up, away from you)", "FULL"], half: [0, "HALF (stick at the middle)", "HALF"],
    quarter: [-0.5, "QUARTER (a quarter of the way up)", "QUARTER"], rest: [-1, "LOW (all the way down)", "LOW"] };
  const UP_DOWN_FNS = ["elevator"];

  function axisValue(fn, axis, pos, centred) {
    if (fn === "throttle") return THR_POS[pos] || null;
    if (axis === "v" && (UP_DOWN_FNS.includes(fn) || centred)) return UD_POS[pos] || null;
    if (axis === "h") return H_POS[pos] || null;
    return null;
  }

  /** a stick action as everything the graphic and the large text need. `ctl` is the engine control name,
   *  `pos` the engine position key. Never invents a direction: returns {error, needs} when unsure. */
  function stickAction(ctl, pos, cfg, kind) {
    const loc = locate(ctl, cfg);
    if (loc.error) return loc;
    const isThrottle = loc.fn === "throttle";
    if (kind === "oneway" && !isThrottle) {
      return { error: "unmapped_direction", needs: "This one-way control has no known rest end; the guidance names it in text only." };
    }
    // the engine words a non-elevator centred control as LEFT/RIGHT; on a vertical axis that would contradict it
    if (!isThrottle && loc.axis === "v" && !UP_DOWN_FNS.includes(loc.fn)) {
      return { error: "direction_conflict", needs: `The instruction says left/right but "${ctl}" is mapped to a vertical axis. Check the mapping.` };
    }
    const av = axisValue(loc.fn, loc.axis, pos, !isThrottle);
    if (!av) return { error: "unknown_position", needs: `No drawing for position "${pos}".` };
    const rest = isThrottle ? -1 : 0;
    const from = loc.axis === "h" ? { x: rest, y: 0 } : { x: 0, y: rest };
    const to = loc.axis === "h" ? { x: av[0], y: 0 } : { x: 0, y: av[0] };
    const fnName = FUNCTION_ALIASES[ctl.toLowerCase()] ? loc.fn : ctl;
    const magnitude = Math.abs(av[0]) === 1 ? "full" : "partial";
    return {
      kind: "stick", ctl, fn: loc.fn, stick: loc.stick, axis: loc.axis, pos, source: loc.source,
      title: (fnName + " " + av[2]).toUpperCase(),
      line: `${cap(loc.stick)} stick — ${loc.axis === "h" ? "horizontal" : "vertical"} axis — ${av[1]}.`,
      from, to, magnitude, baseline: from, baselineText: isThrottle ? "throttle LOW" : "centre",
    };
  }

  function restAction(cfg) {
    const mode = cfg && STICK_MODES[cfg.mode];
    const thr = mode ? (mode.left.v === "throttle" ? "left" : "right") : null;
    return {
      kind: "rest", title: "ALL CONTROLS AT REST",
      line: thr ? `Sticks centred; throttle (${thr} stick) all the way down.` : "Sticks centred; throttle all the way down.",
      sticks: mode ? { left: { x: 0, y: thr === "left" ? -1 : 0 }, right: { x: 0, y: thr === "right" ? -1 : 0 } } : null,
    };
  }

  function switchAction(id, target, cfg) {
    const p = PROFILES[cfg && cfg.profile];
    const sw = p && p.switches.find(s => s.id === String(id).toUpperCase());
    if (!sw) return { error: "unknown_switch", needs: `Switch "${id}" is not on the ${p ? p.name : "selected"} profile.` };
    const names = sw.positions === 3 ? ["UP", "MIDDLE", "DOWN"] : ["UP", "DOWN"];
    const t = typeof target === "number" ? target : names.indexOf(String(target).toUpperCase());
    if (t < 0 || t >= sw.positions) return { error: "unknown_position", needs: `Switch ${sw.id} has no position "${target}".` };
    return { kind: "switch", id: sw.id, target: t, targetName: names[t], positions: sw.positions, momentary: !!sw.momentary,
      title: `SWITCH ${sw.id} ${names[t]}`, line: `${sw.id} (${sw.side} top, ${sw.positions}-position${sw.momentary ? ", momentary" : ""}) — ${names[t]}.` };
  }

  function trimAction(stick, axis, direction, presses, cfg) {
    const p = PROFILES[cfg && cfg.profile];
    const key = stick + "_" + axis;
    if (!p || !p.trims[key]) return { error: "unknown_trim", needs: "This profile has no drawing for that trim." };
    return { kind: "trim", key, stick, axis, direction, presses: presses || 1,
      title: `TRIM ${stick.toUpperCase()} ${axis === "h" ? "HORIZONTAL" : "VERTICAL"}`,
      line: `${cap(stick)} stick ${axis === "h" ? "horizontal" : "vertical"} trim — press ${direction} ${presses ? presses + "×" : "as instructed"}.` };
  }

  const cap = s => s ? s[0].toUpperCase() + s.slice(1) : s;

  /* ------------------------------------------------------------------ SVG rendering */
  const R = 52;                                   // stick travel in px

  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }

  function stickPx(p, st, v) { return { x: st.cx + v.x * R, y: st.cy - v.y * R }; }

  /** static SVG markup of a profile with an optional action highlighted. state.sticks = {left:{x,y}, right:{x,y}}. */
  function svg(profileId, action, state, opts) {
    const p = PROFILES[profileId] || PROFILES["generic-2stick"];
    opts = opts || {};
    const sticks = (state && state.sticks) || { left: { x: 0, y: 0 }, right: { x: 0, y: 0 } };
    const hiStick = action && action.kind === "stick" ? action.stick : null;
    const parts = [];
    parts.push(`<svg class="tx-svg" viewBox="0 0 600 380" role="img" aria-labelledby="txt-${opts.uid || 0}" xmlns="http://www.w3.org/2000/svg">`);
    parts.push(`<title id="txt-${opts.uid || 0}">${esc(p.name)}${action && action.title ? ": " + esc(action.title) + ". " + esc(action.line || "") : ""} Requested position, not measured.</title>`);
    parts.push(`<defs><marker id="ah-${opts.uid || 0}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" class="tx-arrowhead"/></marker></defs>`);
    if (p.externalModule) {
      const em = opts.module ? `${p.externalModule.label}: ${opts.module}` : p.externalModule.label;
      parts.push(`<rect x="130" y="4" width="340" height="26" rx="6" class="tx-module"/><text x="300" y="21" class="tx-modtext" text-anchor="middle">${esc(em)}</text>`);
    }
    parts.push(`<rect x="20" y="38" width="560" height="326" rx="42" class="tx-body"/>`);
    // switches on the top edge
    for (const s of p.switches) {
      const hi = action && action.kind === "switch" && action.id === s.id;
      const cur = hi ? (state && state.switch != null ? state.switch : 0) : 0;
      const lever = s.positions === 3 ? [-14, 0, 14][cur] : [-14, 14][cur];
      parts.push(`<g class="tx-switch${hi ? " hi" : ""}" data-id="${s.id}"><rect x="${s.x - 13}" y="40" width="26" height="22" rx="4" class="tx-swbase"/>` +
        `<line x1="${s.x}" y1="51" x2="${s.x}" y2="${51 - 22}" transform="rotate(${lever * 2} ${s.x} 51)" class="tx-lever"/>` +
        `<text x="${s.x}" y="78" text-anchor="middle" class="tx-label${hi ? " hi" : ""}">${s.id}</text></g>`);
      if (hi) parts.push(switchCallout(s, action));
    }
    for (const pot of p.pots) parts.push(`<circle cx="${pot.x}" cy="62" r="9" class="tx-pot"/><text x="${pot.x}" y="88" text-anchor="middle" class="tx-label">${pot.id}</text>`);
    if (p.lcd) parts.push(`<rect x="${p.lcd.x}" y="${p.lcd.y}" width="${p.lcd.w}" height="${p.lcd.h}" rx="6" class="tx-lcd"/><text x="300" y="${p.lcd.y + p.lcd.h / 2 + 4}" text-anchor="middle" class="tx-lcdtext">LCD</text>`);
    for (const b of p.buttons) parts.push(`<rect x="${b.x - 19}" y="${b.y - 10}" width="38" height="20" rx="5" class="tx-btn"/><text x="${b.x}" y="${b.y + 4}" text-anchor="middle" class="tx-btntext">${b.id}</text>`);
    if (p.encoder) parts.push(`<circle cx="${p.encoder.x}" cy="${p.encoder.y}" r="15" class="tx-btn"/><text x="${p.encoder.x}" y="${p.encoder.y + 4}" text-anchor="middle" class="tx-btntext">ENT</text>`);
    if (p.power) parts.push(`<circle cx="${p.power.x}" cy="${p.power.y}" r="11" class="tx-power"/><text x="${p.power.x}" y="${p.power.y + 26}" text-anchor="middle" class="tx-label">POWER</text>`);
    // trims
    for (const [k, t] of Object.entries(p.trims)) {
      const hi = action && action.kind === "trim" && action.key === k;
      parts.push(`<rect x="${t.x}" y="${t.y}" width="${t.w}" height="${t.h}" rx="5" class="tx-trim${hi ? " hi" : ""}"/>`);
      if (hi) {
        const cx = t.x + t.w / 2, cy = t.y + t.h / 2, d = action.direction === "minus" ? -1 : 1;
        const [x2, y2] = t.axis === "h" ? [cx + d * 40, cy] : [cx, cy - d * 40];
        parts.push(`<line x1="${cx}" y1="${cy}" x2="${x2}" y2="${y2}" class="tx-arrow" marker-end="url(#ah-${opts.uid || 0})"/>` +
          `<text x="${t.axis === "h" ? cx : cx + (t.x < 300 ? 28 : -28)}" y="${t.axis === "h" ? cy + 30 : cy}" text-anchor="middle" class="tx-callout">${action.presses > 1 ? action.presses + "× PRESS" : "PRESS"}</text>`);
      }
    }
    // gimbals
    for (const side of ["left", "right"]) {
      const st = p.sticks[side];
      const hi = hiStick === side;
      parts.push(`<g class="tx-gimbal${hi ? " hi" : ""}" data-stick="${side}">`);
      parts.push(`<rect x="${st.cx - 68}" y="${st.cy - 68}" width="136" height="136" rx="16" class="tx-gbox${hi ? " hi" : ""}"/>`);
      parts.push(`<circle cx="${st.cx}" cy="${st.cy}" r="${R}" class="tx-travel"/><line x1="${st.cx - R}" y1="${st.cy}" x2="${st.cx + R}" y2="${st.cy}" class="tx-cross"/><line x1="${st.cx}" y1="${st.cy - R}" x2="${st.cx}" y2="${st.cy + R}" class="tx-cross"/>`);
      if (hi) {
        const a = stickPx(p, st, action.from), b = stickPx(p, st, action.to);
        parts.push(`<circle cx="${a.x}" cy="${a.y}" r="13" class="tx-start"/>`);
        if (a.x !== b.x || a.y !== b.y) parts.push(`<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" class="tx-arrow" marker-end="url(#ah-${opts.uid || 0})"/>`);
        parts.push(`<circle cx="${b.x}" cy="${b.y}" r="15" class="tx-target"/><text x="${b.x + (action.axis === "h" ? 0 : 20)}" y="${b.y + (action.axis === "h" ? -21 : 4)}" text-anchor="${action.axis === "h" ? "middle" : "start"}" class="tx-callout tx-tgt">TARGET</text>`);
      }
      const v = sticks[side] || { x: 0, y: 0 };
      const c = stickPx(p, st, v);
      parts.push(`<line x1="${st.cx}" y1="${st.cy}" x2="${c.x}" y2="${c.y}" class="tx-shaft"/><circle cx="${c.x}" cy="${c.y}" r="11" class="tx-knob${hi ? " hi" : ""}" data-knob="${side}"/>`);
      parts.push(`<text x="${st.cx}" y="${st.cy + 114}" text-anchor="middle" class="tx-label${hi ? " hi" : ""}">${hi ? "▶ " : ""}${side.toUpperCase()} STICK${hi ? " ◀" : ""}</text>`);
      parts.push(`</g>`);
    }
    parts.push(`<text x="300" y="376" text-anchor="middle" class="tx-caveat">REQUESTED POSITION — not measured${p.schematic.length && p.id !== "generic-2stick" ? " · switch/button placement schematic, identify by label" : ""}</text>`);
    parts.push(`</svg>`);
    return parts.join("");
  }

  function switchCallout(s, a) {
    const names = a.positions === 3 ? ["UP", "MID", "DOWN"] : ["UP", "DOWN"];
    return `<text x="${s.x}" y="104" text-anchor="middle" class="tx-callout">→ ${names[a.target]}</text>`;
  }

  /* ------------------------------------------------------------------ animation
   * mount(el, profileId, action, opts) draws and, unless reduced motion is requested, loops:
   *   show start (0.7 s) → move (0.9 s) → hold at target (1.4 s) → return (0.9 s, only if returnToBaseline) → pause.
   * The loop illustrates the requested movement; it is not tied to the experiment clock. */
  function mount(el, profileId, action, opts) {
    opts = Object.assign({ uid: Math.floor(Math.random() * 1e9) }, opts || {});
    const reduced = opts.reducedMotion != null ? opts.reducedMotion
      : (typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches);
    const base = { left: { x: 0, y: 0 }, right: { x: 0, y: 0 } };
    if (action && action.kind === "rest" && action.sticks) Object.assign(base, action.sticks);
    const p = PROFILES[profileId] || PROFILES["generic-2stick"];
    if (p.throttleRatchet && opts.throttleStick) base[opts.throttleStick] = { x: 0, y: -1 };
    function draw(v) {
      const sticks = JSON.parse(JSON.stringify(base));
      if (action && action.kind === "stick") sticks[action.stick] = v;
      el.innerHTML = svg(profileId, action, { sticks, switch: action && action.kind === "switch" ? opts.switchShown : null }, opts);
    }
    let raf = null, stopped = false;
    if (!action || action.kind !== "stick" || reduced) {
      draw(action && action.kind === "stick" ? action.to : null);
      return { stop() { stopped = true; }, reduced };
    }
    const T = [700, 900, 1400, opts.returnToBaseline ? 900 : 0, 600];
    const total = T.reduce((a, b) => a + b, 0);
    const lerp = (a, b, k) => ({ x: a.x + (b.x - a.x) * k, y: a.y + (b.y - a.y) * k });
    const ease = k => k < .5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
    const t0 = performance.now();
    function frame(now) {
      if (stopped) return;
      let t = (now - t0) % total, v;
      if (t < T[0]) v = action.from;
      else if ((t -= T[0]) < T[1]) v = lerp(action.from, action.to, ease(t / T[1]));
      else if ((t -= T[1]) < T[2]) v = action.to;
      else if ((t -= T[2]) < T[3]) v = lerp(action.to, action.from, ease(t / T[3]));
      else v = opts.returnToBaseline ? action.from : action.to;
      const knob = el.querySelector(`[data-knob="${action.stick}"]`);
      const st = p.sticks[action.stick];
      if (knob && st) {
        const c = stickPx(p, st, v);
        knob.setAttribute("cx", c.x); knob.setAttribute("cy", c.y);
        const shaft = knob.previousElementSibling;
        if (shaft) { shaft.setAttribute("x2", c.x); shaft.setAttribute("y2", c.y); }
      } else draw(v);
      raf = requestAnimationFrame(frame);
    }
    draw(action.from);
    raf = requestAnimationFrame(frame);
    return { stop() { stopped = true; if (raf) cancelAnimationFrame(raf); }, reduced };
  }

  function throttleStick(cfg) {
    const m = cfg && STICK_MODES[cfg.mode];
    return m ? (m.left.v === "throttle" ? "left" : "right") : null;
  }

  const api = { STICK_MODES, CHANNEL_ORDERS, PROFILES, FUNCTION_ALIASES, validateConfig, locate, stickAction, restAction,
    switchAction, trimAction, throttleStick, svg, mount };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else { root.UPL = root.UPL || {}; root.UPL.tx = api; }
})(typeof window !== "undefined" ? window : globalThis);
