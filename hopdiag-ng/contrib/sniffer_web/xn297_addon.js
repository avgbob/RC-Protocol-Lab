// The guided steps: plain instructions, timed prompts, the check each one answers
const XN_HOLD = (c) => [[10, `Move ${c} all the way to one end and hold it`], [10, "Back to the middle"],
                        [10, "Now the other end, and hold it"], [10, "Back to the middle, then let go"]];
const XN_STEPS = [
  { title: "Transmitter on, aircraft off", secs: 60, check: "tx_alone",
    what: "Aircraft OFF. Switch the transmitter ON and don't touch it until the end." },
  { title: "Switch the aircraft on and bind it", secs: 60, check: "bind",
    what: "Propellers off (or motors unplugged). The transmitter stays on. Press Record FIRST, then switch the aircraft on and bind it the way you normally do. Keep it on until the end.",
    prompts: [[5, "Now switch the aircraft on and bind it"], [55, "Bound? Leave everything as it is"]] },
  { title: "Bound, hands off", secs: 60, check: "link_rest",
    what: "Both on and bound. Throttle at the bottom. Don't touch any stick, trim or switch." },
  { title: "Throttle", secs: 40, check: "control", control: "throttle",
    what: "Propellers off! Move only the throttle when the page tells you.",
    prompts: [[10, "Throttle slowly up to the top and hold"], [10, "Back to the bottom"], [10, "Up to the middle and hold"], [10, "Back to the bottom, then let go"]] },
  { title: "Left / right (aileron)", secs: 40, check: "control", control: "aileron", what: "Move only the left/right stick that rolls the aircraft, when the page tells you.", prompts: XN_HOLD("the aileron stick") },
  { title: "Up / down (elevator)", secs: 40, check: "control", control: "elevator", what: "Move only the up/down stick, when the page tells you.", prompts: XN_HOLD("the elevator stick") },
  { title: "Rudder (skip if your radio has none)", secs: 40, check: "control", control: "rudder", optional: true, what: "Move only the rudder stick, when the page tells you.", prompts: XN_HOLD("the rudder stick") },
  { title: "Buttons and switches (optional)", secs: 40, check: "switches", optional: true,
    what: "Press or flip each extra button or switch once, about 5 seconds apart. Write in the note which ones you pressed, in order." },
  { title: "Transmitter off, aircraft on (optional)", secs: 30, check: "rx_alone", optional: true,
    what: "Switch the transmitter OFF and leave the aircraft on." },
];
SYSTEMS.xn297 = { name: "XN297 toy aircraft", file: "xn297", listen: true, modes: ["XN297Dump AUTO (recommended)", "XN297Dump on one channel"],
                  steps: XN_STEPS };
// @@SYSTEM-END (the build puts the part above right after the page's system() lookup)

// ---------------------------------------------------------------------------
// HOPDIAG-NG addition (GPL-3.0-or-later, like the page): toy aircraft with an XN297-family radio, recorded through a
// MULTI-Module that runs the XN297Dump DEBUG firmware. Listen only: the page opens the module's USB port and never
// writes to it. Each recording is checked when it ends (HOPDIAG-NG capture check, spec in CC_SPEC) and the result is
// shown with one plain instruction; the check is stored as an "@check" line in the saved file.

const MAPLE = { usbVendorId: 0x1eaf, usbProductId: 0x0004 };   // MULTI-Module STM32 native USB
const XN_BAUD = 115200;                                         // ignored by USB CDC; as the proven tools open it
const CHECKER = CaptureCheck.create(CC_SPEC);
const xn = { seen: [], state: "none", onLine: null, timer: null, version: null };
// the version of the expected XN297Dump USB-debug build (avgbob/DIY-Multiprotocol-TX-Module 0a44b6ff,
// mm-stm-xn297dump-usbdebug-v1.3.4.77.bin). "Expected", not "tested", until a physical capture has validated it.
const XN_EXPECTED_FW = "1.3.4.77";
const isMulti = (p) => { try { const i = p.getInfo(); return i.usbVendorId === MAPLE.usbVendorId; } catch (e) { return false; } };

// Identification from what the module prints (as host/irx4/identify.py): nothing is ever sent
const XN_HOPDIAG = /^([A-Z]),(\d+),(.*)\*([0-9A-Fa-f]{2})$/;
function xnClassify(lines) {
  if (lines.some((l) => XN_HOPDIAG.test(l) || /^Z,\d+,\d+,(OK|ERR),/.test(l))) return "hopdiag";
  if (lines.some((l) => l.startsWith("# hdng-rx ready") || /(^|\s)hdng-rx=1(\s|$)/.test(l))) return "hdngrx";
  if (lines.some((l) => l.startsWith("XN297 dump,") || l.startsWith("RX on channel:") || /^RX:\s*\d+us C=\d+/.test(l))) return "dump";
  if (lines.some((l) => l.startsWith("Protocol selected:") || l.startsWith("Proto="))) return "other";
  return "none";
}
const XN_STATE_TEXT = {
  dump: ["The module is sending XN297Dump output. You can record.", "ok"],
  other: ["The module is running another protocol. On the radio, select protocol XN297Dump with sub-protocol AUTO (see \"How to set up the radio\").", "warn"],
  none: ["Connected. Nothing received yet: switch the radio on with the XN297Dump model selected and the transmitter on. A normal (non-debug) MULTI firmware sends nothing here.", "warn"],
  hopdiag: ["This module runs HOPDIAG, a diagnostic that transmits. It can't be used for recording. Put the XN297Dump debug firmware on it instead.", "bad"],
  hdngrx: ["This module runs the HOPDIAG-NG receive firmware, which this page doesn't support yet. Use the XN297Dump debug firmware.", "bad"],
};
function xnShow() {
  const [t, k] = XN_STATE_TEXT[xn.state];
  // the version number is shown, never used as proof of which binary is installed: other builds can report the same
  // version (the file itself is checked by its hash, outside the page); nothing here depends on it
  const fw = !xn.version ? "" : xn.version === XN_EXPECTED_FW
    ? ` The module reports version ${xn.version}, the version of the expected firmware build. (A version number alone doesn't prove which build is installed.)`
    : ` The module reports version ${xn.version}; the expected firmware build is ${XN_EXPECTED_FW}. Recording may still work.`;
  status("st-multi", t + fw, k);
}
function xnLine(line) {
  const v = /^Multiprotocol version:?\s*([0-9.]+)/.exec(line);
  if (v) { xn.version = v[1]; bench.info = "multi-xn297dump listen-only fw-reported=" + v[1]; xnShow(); }
  if (xn.seen.length < 400) xn.seen.push(line);
  const s = xnClassify(xn.seen.slice(-400));
  if (s !== xn.state && !(xn.state === "dump" && s === "other")) { xn.state = s; xnShow(); }
  if (xn.onLine) xn.onLine(line);
}

async function connectListen() {
  await closeLink();
  link = new Link(port);
  link.onLine = xnLine;
  try {
    await link.open(XN_BAUD);
    // DTR and RTS on, as pyserial leaves them (the proven host tools); no 1200 baud, nothing written: the STM32 boot
    // loader is entered only on 1200 baud or "1EAF" after a DTR fall, which this page never sends
    await link.signals({ dataTerminalReady: true, requestToSend: true });
  } catch (e) {
    status("st-multi", "Can't open the module: " + e.message + "\nClose other programs using it (a terminal, the HOPDIAG app), unplug it, plug it in again and reload this page.", "bad");
    return;
  }
  mode = "listen";
  bench.info = "multi-xn297dump listen-only";
  xn.seen = []; xn.state = "none"; xnShow();
  $("f-system").value = "xn297";
  $("f-system").disabled = true;
  $("f-system").onchange();
  status("st-flash", "Not needed with a MULTI module.", "ok");
  enable("s-flash", false);
  enable("s-info", true);
  enable("s-record", true);
  enable("s-save", true);
}

async function chooseMulti(all) {
  try {
    port = await navigator.serial.requestPort(all ? {} : { filters: [MAPLE] });
  } catch (e) {
    return;
  }
  if (!isMulti(port) && !all) return;
  if (!isMulti(port)) {
    status("st-multi", "That isn't a MULTI-Module USB port (USB ID 1EAF:0004). Choose the module, or use step 1 above for the Sonoff stick.", "warn");
    port = null;
    return;
  }
  await connectListen();
}
$("b-multi").onclick = () => chooseMulti(false);
$("b-multi-any").onclick = () => chooseMulti(true);

const VERDICT_TEXT = {
  valid: ["✓ Good recording.", "ok"],
  "instrument-limited": ["✓ Saved.", "ok"],
  insufficient: ["✗ Not usable yet.", "bad"],
  contradictory: ["✗ Not what this step needs.", "bad"],
  undetermined: ["? Couldn't be checked.", "warn"],
};

async function recordListen(step, index, li) {
  if (running) return;
  const go = li.querySelector(".go"), live = li.querySelector(".live");
  if (mode !== "listen" || !link) {
    live.textContent = "Connect the radio's MULTI module first (step 1).";
    live.className = "live status bad";
    return;
  }
  if (xn.state === "hopdiag" || xn.state === "hdngrx") { xnShow(); live.textContent = $("st-multi").textContent; live.className = "live status bad"; return; }
  const rec = { step: index + 1, title: step.title, system: "XN297Dump" + (step.control ? " control=" + step.control : ""),
                note: li.querySelector(".note").value.trim(), time: new Date().toISOString(), lines: [], packets: 0, good: 0,
                check: null, checkStep: step.check || null, control: step.control || null };
  const promptEl = li.querySelector(".prompt") || (() => {
    const el = document.createElement("div"); el.className = "prompt"; live.before(el); return el; })();
  promptEl.textContent = "";
  const t0 = performance.now();
  let recent = [], lastShown = 0, promptTimer = null, stopped = false;
  const show = () => {
    const secs = Math.round((performance.now() - t0) / 1000);
    live.textContent = `${secs} / ${step.secs} s · ${rec.packets} packets · ${recent.length}/s`;
    live.className = "live status" + (recent.length ? " ok" : "");
  };
  xn.onLine = (line) => {
    rec.lines.push(line);
    if (/^RX/.test(line)) {
      rec.packets++;
      const now = performance.now();
      recent.push(now);
      while (recent.length && now - recent[0] > 1000) recent.shift();
      if (now - lastShown > 200) { lastShown = now; show(); }
    }
  };
  const tick = setInterval(show, 500);
  go.textContent = "Stop";
  const timer = setTimeout(() => running && running.stop(), step.secs * 1000);
  if (step.prompts) {
    const next = (i) => {
      if (stopped || i >= step.prompts.length) return;
      const [secs, text] = step.prompts[i];
      promptEl.textContent = `${i + 1}/${step.prompts.length}: ${text}`;
      rec.lines.push(`@mark ${Math.round(performance.now() - t0)} ${text}`);
      promptTimer = setTimeout(() => next(i + 1), secs * 1000);
    };
    next(0);
  }
  running = {
    li,
    stop: async () => {
      if (stopped) return;
      stopped = true;
      clearTimeout(timer); clearTimeout(promptTimer); clearInterval(tick);
      xn.onLine = null;
      running = null;
      promptEl.textContent = "";
      const old = recordings.findIndex((r) => r.li === li);
      rec.li = li;
      if (old >= 0) recordings.splice(old, 1);
      // the check: this recording's device lines, against the latest take of every other step
      let msg = rec.packets ? "  ✓ saved" : "  — nothing received: is the transmitter on, and the radio on the XN297Dump model?";
      let kind = rec.packets ? "ok" : "warn";
      if (rec.checkStep) {
        const others = recordings.filter((r) => r.check && r.li !== li);
        const text = rec.lines.filter((l) => !l.startsWith("@")).join("\n") + "\n";
        try {
          const r = CHECKER.check(text, rec.checkStep, rec.control, others.map((o) => o.check));
          rec.check = r;
          const g = CHECKER.golden(r);
          rec.lines.push("@check " + JSON.stringify({ spec: CC_SPEC.version, step: rec.checkStep, control: rec.control, ...g,
                                                     context: others.filter((o) => o.check.verdict === "valid" || o.check.verdict === "instrument-limited")
                                                                    .map((o) => ({ step: o.step, time: o.time })) }));
          const [head, k] = VERDICT_TEXT[r.verdict];
          msg = "  " + head + (r.instruction ? " " + r.instruction : "");
          kind = k;
          li.classList.toggle("redo", r.repeat);
        } catch (e) {
          msg = "  (the check failed: " + e.message + "; the recording is kept)";
          kind = "warn";
        }
      }
      recordings.push(rec);
      recordings.sort((a, b) => a.step - b.step);
      unsaved = true;
      show();
      live.textContent += msg;
      live.className = "live status " + kind;
      go.textContent = "Record again";
      $("st-save").textContent = `${recordings.length} recording(s) ready to save.` + xnSummary();
    },
  };
}

function xnSummary() {
  if (system() !== SYSTEMS.xn297) return "";
  const need = XN_STEPS.map((s, i) => ({ s, i })).filter(({ s }) => !s.optional);
  const missing = need.filter(({ i }) => { const r = recordings.find((x) => x.step === i + 1); return !r || !r.check || r.check.repeat; });
  return missing.length ? ` Still to do: ${missing.map(({ i }) => "step " + (i + 1)).join(", ")}.` : " All required steps are done.";
}
