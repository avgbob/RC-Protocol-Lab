/* Unified Protocol Lab — structured operator instructions (schema "upl-instr/1").
 *
 * One representation for every physical instruction, built from the sources that already exist:
 *   - engine prompts (hopdiag-ng/host/passive/engine.py: phase id + text + controls), shown in the running session
 *   - experiment-definition operator steps (p51-v13/.../*.experiment.json "operator" arrays)
 *   - P51 R2 workflow steps (hopdiag-ng/app/p51_workflow.py "instruction")
 * The source text is always kept as `text` and stays the authoritative wording; the structure only adds a graphic,
 * a large headline and timing semantics. Anything not recognised falls back to kind "text" (no graphic, no guess).
 * Nothing here changes experiment semantics or timing.
 */
(function (root) {
  "use strict";
  const TX = typeof module !== "undefined" && module.exports ? require("./transmitter.js") : root.UPL.tx;
  const SCHEMA = "upl-instr/1";

  /* timing types
   *   until_next      the step lasts until the operator answers (engine prompts). No target duration exists.
   *   capture_window  a capture is running for a requested number of seconds (reported by the application).
   *   operator_timed  the definition states a duration that starts on a human observation (e.g. "15 s after the
   *                   aircraft responds"); the UI may show an elapsed counter the operator starts, never auto-advance.
   *   none            no timing meaning. */

  function base(src, text) {
    return { schema: SCHEMA, source: src, text: String(text || ""), kind: "text", headline: "", detail: "",
      action: null, power: null, timing: { type: "until_next" }, optional: false, stage: "act", steps: null, settings: null, needs: null };
  }

  function powerFromText(t) {
    const m = /\[State now:([^\]]*)\]/.exec(t);
    const s = m ? m[1] : t;
    const tx = /transmitter\s+(ON|OFF)/i.exec(s), ac = /aircraft\s+(ON|OFF)/i.exec(s);
    if (!tx && !ac) return null;
    return { tx: tx ? tx[1].toUpperCase() : null, aircraft: ac ? ac[1].toUpperCase() : null, binding: /binding/i.test(s) };
  }

  const stripState = t => String(t).replace(/\s*\[State now:[^\]]*\]\s*$/, "").trim();

  /** engine prompt -> instruction. prompt = {phase, text, controls}; controls = collection controls [[name, kind]];
   *  cfg = transmitter configuration; current = running capture {request:{seconds}, running_s} when known. */
  function fromEngine(prompt, controls, cfg, current) {
    const phase = String(prompt && prompt.phase || "");
    const text = String(prompt && prompt.text || "");
    const ins = base({ kind: "engine", phase }, text);
    ins.power = powerFromText(text);
    const kinds = Object.fromEntries((controls || []).map(c => [String(c[0]).toLowerCase(), c[1]]));
    const now = /^NOW:/.test(text) || /capture is already running/.test(text);

    const POWER = { tx_off: "BASELINE: ALL OFF", tx_on: "TRANSMITTER ON", startup: "POWER AIRCRAFT AND BIND", rx_only: "TRANSMITTER OFF",
      final_off: "ALL OFF" };
    if (POWER[phase]) {
      // the engine reuses power phases for other instructions (e.g. "move the transmitter closer"): the power
      // headline is used only when the sentence itself is a power instruction; otherwise its own words are shown
      const body = stripState(text);
      if (/^(baseline:|switch|transmitter (on|off)|power|turn)/i.test(body)) { ins.kind = "power"; ins.headline = POWER[phase]; }
      else { ins.kind = "text"; ins.headline = ""; }
      ins.detail = body;
      return ins;
    }
    if (phase === "link_rest" || phase === "link_settle") {
      ins.kind = "rest"; ins.action = TX.restAction(cfg); ins.headline = "ALL CONTROLS AT REST"; ins.detail = ins.action.line;
      ins.stage = "baseline";
      return ins;
    }
    let m = /^(link|ready|retry)_([a-z0-9]+)_(.+?)(?:_(\d+))?$/.exec(phase);
    if (m && m[1] === "retry" && !m[4]) m = /^(retry)_([a-z0-9]+)_(.+)$/.exec(phase);
    if (m) {
      const [, stage, ctl, pos] = m;
      const ckind = kinds[ctl] || (TX.FUNCTION_ALIASES[ctl] ? (ctl.startsWith("thr") ? "oneway" : "centred") : null);
      ins.control = { name: ctl, kind: ckind };
      ins.position = pos;
      ins.stage = stage === "link" ? (now ? "move_now" : "act") : stage === "ready" ? "prepare" : "retry";
      if (now) ins.timing = { type: "capture_window", seconds: current && current.request && current.request.seconds || null,
        elapsed: current && current.running_s || null, source: "running capture reported by the application" };
      describeControl(ins, ctl, ckind, pos, cfg, text);
      if (stage === "ready") ins.headline = "GET READY: " + ins.headline;
      if (stage === "retry") ins.headline = "AGAIN: " + ins.headline;
      return ins;
    }
    m = /^offer_([a-z0-9]+)$/.exec(phase);
    if (m) {
      ins.kind = "optional"; ins.optional = true; ins.control = { name: m[1], kind: kinds[m[1]] || null };
      ins.headline = "OPTIONAL: " + m[1].toUpperCase(); ins.detail = stripState(text);
      return ins;
    }
    ins.headline = ""; ins.detail = stripState(text);
    return ins;
  }

  function describeControl(ins, ctl, ckind, pos, cfg, text) {
    if (ckind === "centred" || ckind === "oneway") {
      const a = TX.stickAction(ctl, pos, cfg, ckind);
      if (a.error) {
        ins.kind = "text"; ins.needs = a.needs;
        ins.headline = (ctl + " " + pos.replace("_", " ")).toUpperCase();
      } else {
        ins.kind = "stick"; ins.action = a; ins.headline = a.title; ins.returnTo = a.baselineText;
      }
      ins.detail = a.line || stripState(text).replace(/^NOW:\s*/, "");
      return;
    }
    if (ckind === "trim") {
      const n = /press it (\d+) times/i.exec(text);
      ins.kind = "trim"; ins.presses = n ? Number(n[1]) : null;
      ins.headline = `${ctl.toUpperCase()}: ${ins.presses ? ins.presses + "× " : ""}PRESS ${pos === "back" ? "OTHER DIRECTION" : "ONE DIRECTION"}`;
      ins.detail = stripState(text).replace(/^NOW:\s*/, "");
      return;
    }
    if (ckind === "press" || ckind === "hold" || ckind === "free") {
      ins.kind = "press"; ins.headline = ctl.toUpperCase() + ": " + { press: "PRESS TWICE", hold: "PRESS AND HOLD", free: "PRESS / FLIP EACH ONCE" }[ckind];
      ins.detail = stripState(text).replace(/^NOW:\s*/, "");
      return;
    }
    if (ckind === "switch3") {
      ins.kind = "switch"; ins.headline = `${ctl.toUpperCase()} → POSITION ${pos.replace("p", "")}`;
      ins.detail = stripState(text).replace(/^NOW:\s*/, "");
      return;
    }
    ins.kind = "text"; ins.headline = ctl.toUpperCase(); ins.detail = stripState(text);
  }

  /* ------------------------------------------------------------------ experiment definition operator arrays */
  const HOLD = /(\d+(?:\.\d+)?)\s*(?:s|seconds?)\b[^.;]*?\bafter\b([^.;]*)|\bfor\s+(\d+(?:\.\d+)?)\s*(?:s|seconds?)\b([^.;]*)/i;

  function fromExperimentStep(def, step) {
    const ops = (step && step.operator) || [];
    const ins = base({ kind: "experiment", experiment: def && def.id, step: step && step.id }, ops.join(" "));
    ins.kind = "sequence"; ins.stage = "plan"; ins.timing = { type: "none" };
    ins.headline = "STEP " + (step && step.id || "");
    ins.steps = ops.map((t, i) => {
      const s = { n: i + 1, text: t, power: powerFromText(t), timing: { type: "none" } };
      const h = HOLD.exec(t);
      if (h) {
        const sec = Number(h[1] || h[3]);
        s.timing = { type: "operator_timed", seconds: sec, startsOn: (h[2] || h[4] || "").trim() || "your start",
          source: "experiment definition text (operator-timed; not measured)" };
      }
      if (/press record/i.test(t)) s.uiAction = "record";
      if (/\bNOW\b/.test(t)) s.uiAction = "now";
      if (/press stop|then finish|; stop\.?$|stop\.$/i.test(t)) s.uiAction = "finish";
      return s;
    });
    if (step && step.optional) ins.optional = true;
    return ins;
  }

  /* ------------------------------------------------------------------ P51 R2 workflow steps */
  function fromP51Step(step) {
    const t = String(step && step.instruction || "");
    const ins = base({ kind: "p51-step", step: step && step.id }, t);
    ins.kind = "sequence"; ins.stage = "plan"; ins.timing = { type: "none" };
    ins.headline = (step && step.id ? step.id + " · " : "") + (step && step.title || "");
    const settings = [];
    const rx = /\bRX\s?0?(\d{1,2})\b(?:\s*(?:and|\/)\s*RX\s?0?(\d{1,2}))?/i.exec(t);
    if (rx) settings.push({ label: "Receiver number (RX)", value: rx[2] ? `${pad(rx[1])} then ${pad(rx[2])} (separate sessions)` : pad(rx[1]),
      where: "EdgeTX · Model setup · External RF (MULTI)" });
    const op = /option\s+(\d+)/i.exec(t);
    if (op) settings.push({ label: "Option", value: op[1], where: "EdgeTX · Model setup · External RF (MULTI)" });
    ins.settings = settings.length ? settings : null;
    ins.steps = t.split(/(?<=\.)\s+/).filter(Boolean).map((s, i) => ({ n: i + 1, text: s, power: powerFromText(s), timing: { type: "none" },
      safety: /motors disconnected|aircraft off|keep .*off/i.test(s) }));
    return ins;
  }
  const pad = n => String(n).padStart(2, "0");

  /* ------------------------------------------------------------------ cue words (visual + optional speech) */
  function spoken(ins) {
    if (!ins) return "";
    if (ins.kind === "stick" && ins.action) return `${ins.action.stick} stick, ${ins.action.line.split("—").pop().replace(/\(.*?\)/g, "").replace(".", "").trim()}.`;
    if (ins.kind === "rest") return "All controls to rest.";
    if (ins.kind === "power" && ins.power) return `Transmitter ${ins.power.tx || ""}. Aircraft ${ins.power.aircraft || ""}.`;
    return ins.headline ? ins.headline.toLowerCase() + "." : "";
  }

  const api = { SCHEMA, fromEngine, fromExperimentStep, fromP51Step, powerFromText, spoken };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else { root.UPL = root.UPL || {}; root.UPL.instr = api; }
})(typeof window !== "undefined" ? window : globalThis);
