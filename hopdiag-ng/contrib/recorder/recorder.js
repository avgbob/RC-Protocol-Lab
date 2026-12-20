// HOPDIAG-NG contributor recorder (GPL-3.0-or-later, like the page it is built on): the step cards, prompts,
// countdowns, retry buttons, terminal and save of Raphael Coeffic's sniffer_web page, driven by the HOPDIAG-NG
// application on this computer. The page acquires nothing itself and opens no port: every recording is made and
// checked by the application's discovery engine; the page shows its instructions, answers them, and saves the file.
const TOKEN = "__TOKEN__";
async function api(path, method = "GET", body) {
  const r = await fetch("/api/" + path, { method, headers: { "X-HDNG-Token": TOKEN, "Content-Type": "application/json" },
                                          body: body ? JSON.stringify(body) : undefined });
  if (r.headers.get("Content-Type") === "application/zip") return r;
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}

let PROFILE = null, poll = null, answered = null, auto = null, finished = false, termNext = 0, termSess = null;
const notes = {};
const MARK = { complete: "✓ complete", partial: "◐ partial", insufficient: "✗ not usable yet", unchecked: "◐ recorded, not checked", skipped: "skipped", current: "now", pending: "" };

function stepUi(step, index) {
  const li = document.createElement("li");
  li.className = "step";
  li.id = "step-" + step.id;
  li.innerHTML = `<h3></h3><div class="what"></div>
    <input class="note" placeholder="Note (optional): what you did, which button, what it does...">
    <div class="live"></div>`;
  li.querySelector("h3").textContent = `${index + 1}. ${step.title}`;
  li.querySelector(".what").textContent = step.what;
  li.querySelector(".note").oninput = (e) => { notes[step.id] = e.target.value; };
  $("steps").appendChild(li);
}

async function ports() {
  const sel = $("f-port");
  sel.textContent = "";
  try {
    const r = await api("ports");
    const list = r.ports.filter((p) => p.likely).concat(r.ports.filter((p) => !p.likely));
    for (const p of list) sel.appendChild(new Option(`${p.port}${p.likely ? "  (looks like the module)" : ""}  ${p.description || p.vid_pid || ""}`, p.port));
    status("st-port", list.length ? "Choose the module's port, then press Check the module." :
           "No serial port found. Is the USB cable plugged into the module itself, and the radio on?", list.length ? "" : "warn");
  } catch (e) { status("st-port", e.message, "bad"); }
}

$("b-ports").onclick = ports;
$("b-check").onclick = async () => {
  const port = $("f-port").value;
  if (!port) return;
  status("st-port", "Checking " + port + " (listening only)...");
  try {
    const r = await api("probe", "POST", { port, confirm: "I approve opening " + port });
    if (r.ok) {
      const id = r.identity || {};
      status("st-port", `✓ The module answers: HOPDIAG-NG receive-only firmware hdng-rx ${id.fw || "?"} (tx=${id.tx}, guard=${id.guard || "0"}). You can go on.`, "ok");
      enable("s-record", true);
    } else {
      status("st-port", r.reason === "not_receive_only"
        ? "✗ This module does not run the receive-only firmware. Put the HOPDIAG-NG firmware on it first (see the instructions)."
        : "✗ " + r.message, "bad");
    }
  } catch (e) { status("st-port", "✗ " + e.message, "bad"); }
};

async function start(simulate) {
  try {
    await api("contrib/start", "POST", { port: $("f-port").value, simulate, aircraft: $("f-aircraft").value,
      transmitter: $("f-tx").value, notes: $("f-notes").value, props_off: $("c-props").checked, radio_rf_off: $("c-rf").checked });
  } catch (e) { $("now").hidden = false; $("now-text").textContent = e.message; return; }
  finished = false;
  $("b-start").disabled = $("b-sim").disabled = true;
  $("b-stop").disabled = false;
  $("now").hidden = false;
  enable("s-connect", false);
  enable("s-info", false);
  poll = setInterval(tick, 500);
  tick();
}
$("b-start").onclick = () => start(false);
$("b-sim").onclick = () => start(true);
$("b-stop").onclick = async () => {
  if (!confirm("Stop the recording? Everything recorded so far is kept and can be saved.")) return;
  await api("contrib/stop", "POST", {});
};

function answer(a) {
  clearInterval(auto); auto = null;
  return api("contrib/answer", "POST", { answer: a }).catch(() => {});
}

function button(text, cls, fn) {
  const b = document.createElement("button");
  b.textContent = text;
  if (cls) b.className = cls;
  b.onclick = fn;
  $("now-buttons").appendChild(b);
  return b;
}

const KIND_HINT = {
  confirm: "Do this, then press Done.",
  ready: "",
  armed: "",
  retry: "",
  offer: "",
};

function showPrompt(st) {
  const p = st.prompt, cap = st.capture, step = st.steps.find((s) => s.id === st.current_step);
  $("now-step").textContent = step ? step.title : "";
  const key = p ? p.phase + "|" + p.since : null;
  if (!p) {
    $("now-buttons").textContent = "";
    clearInterval(auto); auto = null; answered = null;
    if (cap) {
      $("now-text").textContent = cap.step === "baseline" || cap.step === "final" ? "Listening: leave everything as it is." : $("now-text").textContent;
    } else if (!finished) {
      $("now-text").textContent = "Working: leave everything as it is.";
    }
  } else if (key !== answered) {
    answered = key;
    $("now-buttons").textContent = "";
    clearInterval(auto); auto = null;
    const text = p.text.replace(" (the capture is already running)", "");
    $("now-text").textContent = text;
    $("now-text").className = "prompt" + (p.kind === "armed" ? " go" : "");
    if (p.kind === "armed") {
      answer("done");                          // the recording is already running: the page only shows the action
    } else if (p.kind === "ready") {
      let n = 5;
      const b = button(`Record (starts by itself in ${n} s)`, "", () => answer("done"));
      button("Wait", "plain", () => { clearInterval(auto); auto = null; b.textContent = "Record"; });
      auto = setInterval(() => { n--; if (n <= 0) answer("done"); else b.textContent = `Record (starts by itself in ${n} s)`; }, 1000);
    } else if (p.kind === "retry") {
      button("Record again", "", () => answer("done"));
      button("Continue (keep what was recorded)", "plain", () => answer("skip"));
    } else if (p.kind === "offer") {
      button("Record this", "", () => answer("done"));
      button("Skip: my transmitter has no such control", "plain", () => answer("skip"));
    } else {
      button("Done", "", () => answer("done"));
      if (p.optional) button("Skip", "plain", () => answer("skip"));
      $("now-live").textContent = KIND_HINT.confirm;
    }
  }
  if (cap && cap.segment === "pre-action") {
    $("now-bar").hidden = true;
    if (!p || p.kind !== "ready") $("now-live").textContent = "Listening: the recording continues while you read.";
  } else if (cap && cap.seconds) {
    $("now-bar").hidden = false;
    $("now-bar").value = Math.min(1, cap.running_s / cap.seconds);
    $("now-live").textContent = `Recording… ${Math.min(cap.seconds, Math.round(cap.running_s))} of ${cap.seconds} s`;
  } else {
    $("now-bar").hidden = true;
    if (!p) $("now-live").textContent = "";
  }
}

function showSteps(st) {
  for (const s of st.steps) {
    const li = $("step-" + s.id);
    if (!li) continue;
    li.className = "step " + s.status;
    const h = li.querySelector("h3");
    h.dataset.mark = MARK[s.status] || "";
    const real = s.attempts.filter((a) => !a.check);
    const pos = s.positions ? Object.entries(s.positions).map(([p, v]) => `${p}: ${v}`).join(", ") + "\n" : "";
    const lines = s.attempts.slice(-4).map((a) => (a.check || a.neutral ? "· " : a.good ? "✓ " : "✗ ") + (a.position ? a.position + ": " : "") + a.text);
    li.querySelector(".live").textContent = (real.length ? `${real.length} recording(s). ` : "") + pos + lines.join("\n");
    li.querySelector(".live").className = "live status " + (s.readiness === "complete" ? "ok" : ["partial", "insufficient"].includes(s.readiness) ? "bad" : "");
  }
}

async function tick() {
  let st;
  try { st = await api("contrib/state"); } catch (e) { return; }
  if (st.status === "idle") return;
  showSteps(st);
  showPrompt(st);
  if ($("term").open) term();
  if (["finished", "stopped", "error"].includes(st.status) && !finished) {
    finished = true;
    clearInterval(poll);
    $("b-stop").disabled = true;
    $("now-buttons").textContent = "";
    $("now-bar").hidden = true;
    const need = st.incomplete_required || [];
    $("now-text").textContent = st.status === "error" ? "The recording stopped with an error: " + st.error +
      ". Everything recorded so far is kept: save the file and send it." :
      (st.status === "stopped" ? "Stopped. " : "Finished. ") + (need.length ? `NOT COMPLETE: ${need.map((s) => s.title + " (" + s.readiness + ")").join(", ")}. The recordings are still useful: save the file and send it, saying it is partial. ` : "All required steps are recorded. ") +
      "Now save the file (step 4).";
    $("now-live").textContent = "";
    enable("s-save", true);
  }
}

async function term() {
  const t = await api("terminal?after=" + termNext).catch(() => null);
  if (!t) return;
  const o = $("termout");
  if (t.session !== termSess) { termSess = t.session; termNext = 0; o.textContent = ""; return; }
  if (t.lines.length) { o.textContent += t.lines.join("\n") + "\n"; termNext = t.next; o.scrollTop = o.scrollHeight;
    if (o.textContent.length > 400000) o.textContent = o.textContent.slice(-300000); }
}
$("term").ontoggle = () => { if ($("term").open) term(); };

$("b-save").onclick = async () => {
  status("st-save", "Saving...");
  try {
    const r = await api("contrib/export", "POST", { step_notes: notes });
    const cd = r.headers.get("Content-Disposition") || "";
    const name = (/filename="([^"]+)"/.exec(cd) || [])[1] || "contribution.zip";
    download(await r.blob(), name);
    status("st-save", `Saved ${name} to your Downloads folder. Send that file, thanks! A copy also stays in the recorder's collections folder.`, "ok");
  } catch (e) { status("st-save", "✗ " + e.message, "bad"); }
};

(async () => {
  const r = await api("contrib/profile");
  PROFILE = r.profile;
  $("f-aircraft").value = PROFILE.aircraft_default;
  PROFILE.steps.forEach(stepUi);
  for (const c of PROFILE.controls) {
    const li = document.createElement("li");
    li.textContent = c.label + (c.optional ? " (optional)" : "") + " — " + { oneway: "stays where you put it", centred: "springs back to the centre",
      switch3: "three positions", press: "short presses", hold: "long press", trim: "trim presses one way and back", free: "each pressed or flipped once" }[c.kind];
    $("prof").appendChild(li);
  }
  if (r.simulator) { $("b-sim").hidden = false; enable("s-record", true); }
  ports();
  const st = await api("contrib/state");
  if (st.status && st.status !== "idle" && !["finished", "stopped", "error"].includes(st.status)) {   // page reloaded mid-session
    $("now").hidden = false; enable("s-record", true); $("b-start").disabled = true; $("b-stop").disabled = false;
    poll = setInterval(tick, 500);
  }
})();
