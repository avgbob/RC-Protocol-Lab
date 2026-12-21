// node --test hopdiag-ng/app/ux/tests/test_guidance_units.js
// Stick-mode mapping, directional accuracy against the engine's own wording, parser fallbacks and the
// "requested, not measured" caption. Engine wording comes from engine_prompts.json (regenerate with
// engine_prompt_fixture.py; test_fixture_is_current fails when the engine changes).
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("path");
const fs = require("fs");
const { execFileSync } = require("child_process");
const TX = require("../transmitter.js");
const I = require("../instructions.js");
const FIX = JSON.parse(fs.readFileSync(path.join(__dirname, "engine_prompts.json"), "utf8"));

const qx7 = mode => ({ profile: "frsky-qx7", mode, module: "iRangeX IRX4 Plus (MULTI)" });

test("fixture matches the current engine wording", () => {
  const now = execFileSync("python3", [path.join(__dirname, "engine_prompt_fixture.py")], { encoding: "utf8" });
  assert.deepEqual(JSON.parse(now), FIX, "engine prompts changed: regenerate engine_prompts.json and re-check the parser");
});

test("Mode 1 and Mode 2 put each function on the correct physical stick and axis", () => {
  const expect = {
    1: { aileron: ["right", "h"], elevator: ["left", "v"], rudder: ["left", "h"], throttle: ["right", "v"] },
    2: { aileron: ["right", "h"], elevator: ["right", "v"], rudder: ["left", "h"], throttle: ["left", "v"] },
    3: { aileron: ["left", "h"], elevator: ["left", "v"], rudder: ["right", "h"], throttle: ["right", "v"] },
    4: { aileron: ["left", "h"], elevator: ["right", "v"], rudder: ["right", "h"], throttle: ["left", "v"] },
  };
  for (const [mode, m] of Object.entries(expect)) for (const [fn, [stick, axis]] of Object.entries(m)) {
    const l = TX.locate(fn, qx7(Number(mode)));
    assert.equal(l.stick, stick, `mode ${mode} ${fn} stick`);
    assert.equal(l.axis, axis, `mode ${mode} ${fn} axis`);
  }
});

test("channel order never changes the physical stick", () => {
  for (const order of TX.CHANNEL_ORDERS) {
    const a = TX.locate("throttle", { ...qx7(2), channelOrder: order });
    assert.deepEqual([a.stick, a.axis], ["left", "v"]);
  }
});

test("unknown stick mode withholds every directional instruction", () => {
  for (const p of FIX.prompts.filter(p => /^link_(aileron|elevator|rudder|throttle)_/.test(p.phase))) {
    const ins = I.fromEngine(p, FIX.controls, { profile: "frsky-qx7", mode: null });
    assert.equal(ins.action, null, p.phase);
    assert.equal(ins.kind, "text");
    assert.match(ins.needs, /Stick mode is not set/);
    assert.equal(ins.text, p.text, "original wording kept");
  }
});

test("unmapped toy control (steering) needs an explicit mapping; with one it follows the mapping", () => {
  const p = FIX.prompts.find(p => p.phase === "link_steering_left" && !p.now);
  assert.equal(I.fromEngine(p, FIX.controls, qx7(2)).action, null);
  const ins = I.fromEngine(p, FIX.controls, { ...qx7(2), custom: { steering: { stick: "right", axis: "h" } } });
  assert.equal(ins.action.stick, "right");
  assert.equal(ins.action.to.x, -1);
  const bad = I.fromEngine(p, FIX.controls, { ...qx7(2), custom: { steering: { stick: "right", axis: "v" } } });
  assert.equal(bad.action, null, "left/right wording on a vertical axis is refused");
  assert.match(bad.needs, /vertical axis/);
});

// the direction the engine's text states must be the direction the graphic draws
function textDirection(t) {
  if (/halfway to the LEFT|all the way to the LEFT/.test(t)) return ["h", /halfway/.test(t) ? -0.5 : -1];
  if (/halfway to the RIGHT|all the way to the RIGHT/.test(t)) return ["h", /halfway/.test(t) ? 0.5 : 1];
  if (/FORWARD/.test(t)) return ["v", /halfway/.test(t) ? 0.5 : 1];
  if (/BACK \(/.test(t)) return ["v", /halfway/.test(t) ? -0.5 : -1];
  if (/all the way UP/.test(t)) return ["v", 1];
  if (/halfway UP/.test(t)) return ["v", 0];
  if (/quarter of the way UP/.test(t)) return ["v", -0.5];
  return null;
}

for (const mode of [1, 2, 3, 4]) test(`mode ${mode}: every stick prompt draws the direction its text states`, () => {
  let n = 0;
  for (const p of FIX.prompts.filter(p => /^link_(aileron|elevator|rudder|throttle)_/.test(p.phase))) {
    const ins = I.fromEngine(p, FIX.controls, qx7(mode));
    const want = textDirection(p.text);
    assert.ok(want, "direction readable in: " + p.text);
    assert.equal(ins.kind, "stick", p.phase);
    assert.equal(ins.action.axis, want[0], p.phase);
    assert.equal(want[0] === "h" ? ins.action.to.x : ins.action.to.y, want[1], p.phase + " " + p.text);
    assert.equal(ins.action.stick, TX.locate(ins.control.name, qx7(mode)).stick);
    n++;
  }
  assert.ok(n >= 20, "covered " + n);
});

test("structured headline examples", () => {
  const p = FIX.prompts.find(p => p.phase === "link_aileron_right" && !p.now);
  const ins = I.fromEngine(p, FIX.controls, qx7(2));
  assert.equal(ins.headline, "AILERON RIGHT");
  assert.equal(ins.action.line, "Right stick — horizontal axis — full RIGHT.");
  const thr = I.fromEngine(FIX.prompts.find(p => p.phase === "link_throttle_full" && !p.now), FIX.controls, qx7(2));
  assert.equal(thr.headline, "THROTTLE FULL");
  assert.equal(thr.action.stick, "left");
  assert.deepEqual(thr.action.from, { x: 0, y: -1 }, "throttle starts low");
});

test("NOW prompts carry the capture window from the application, never an invented duration", () => {
  const p = FIX.prompts.find(p => p.phase === "link_aileron_left" && p.now);
  const a = I.fromEngine(p, FIX.controls, qx7(2));
  assert.equal(a.stage, "move_now");
  assert.equal(a.timing.type, "capture_window");
  assert.equal(a.timing.seconds, null, "no seconds without a reported capture");
  const b = I.fromEngine(p, FIX.controls, qx7(2), { request: { seconds: 6 }, running_s: 2.5 });
  assert.equal(b.timing.seconds, 6);
  const plain = I.fromEngine(FIX.prompts.find(p => p.phase === "link_aileron_left" && !p.now), FIX.controls, qx7(2));
  assert.equal(plain.timing.type, "until_next");
});

test("ready/retry/power/rest/trim/switch/press fall into the right kinds", () => {
  const by = (ph, now) => I.fromEngine(FIX.prompts.find(p => p.phase === ph && !!p.now === !!now), FIX.controls, qx7(2));
  assert.equal(by("ready_aileron_left").stage, "prepare");
  assert.equal(by("retry_aileron_right_1").stage, "retry");
  const off = by("tx_off");
  assert.equal(off.kind, "power");
  assert.deepEqual([off.power.tx, off.power.aircraft], ["OFF", "OFF"]);
  const rx = by("rx_only");
  assert.deepEqual([rx.power.tx, rx.power.aircraft], ["OFF", "ON"]);
  assert.equal(by("link_rest").kind, "rest");
  const trim = by("link_trimx_away");
  assert.equal(trim.kind, "trim");
  assert.equal(trim.presses, 4);
  assert.equal(by("link_sw_p2").kind, "switch");
  assert.equal(by("link_btn_press").kind, "press");
});

test("a power phase reused for another instruction keeps the engine's own words", () => {
  const ins = I.fromEngine({ phase: "tx_off", text: "Move the transmitter you are studying and the aircraft to about 30 cm from the module's antenna (a closer survey). Do not switch anything on or off: Transmitter OFF, aircraft OFF." }, [], qx7(2));
  assert.equal(ins.kind, "text");
  assert.equal(ins.headline, "");
  assert.match(ins.detail, /^Move the transmitter/);
  assert.deepEqual([ins.power.tx, ins.power.aircraft], ["OFF", "OFF"]);
});

test("unknown phases fall back to text with the original wording", () => {
  const ins = I.fromEngine({ phase: "something_new", text: "Do the new thing." }, [], qx7(2));
  assert.equal(ins.kind, "text");
  assert.equal(ins.detail, "Do the new thing.");
  assert.equal(ins.action, null);
});

test("experiment-definition steps: operator-timed holds are labelled, never automatic", () => {
  const def = JSON.parse(fs.readFileSync(path.join(__dirname, "../../../../p51-v13/contributor-r2-run/p51_transition_capture.experiment.json"), "utf8"));
  const a = I.fromExperimentStep(def, def.steps.find(s => s.id === "A"));
  assert.equal(a.kind, "sequence");
  assert.equal(a.text, def.steps[0].operator.join(" "));
  const hold = a.steps.find(s => s.timing.type === "operator_timed");
  assert.equal(hold.seconds === undefined ? hold.timing.seconds : hold.seconds, 15);
  assert.match(hold.timing.startsOn, /aircraft responds/);
  assert.match(hold.timing.source, /not measured/);
  assert.equal(a.steps.find(s => /Press Record/.test(s.text)).uiAction, "record");
});

test("P51 R2 steps: EdgeTX settings extracted, safety lines flagged", () => {
  const ins = I.fromP51Step({ id: "D1", title: "RX08 stock reconnect", instruction: "Aircraft motors disconnected. Select RX08, option 0 in EdgeTX. Start the read-only recorder before enabling External RF. Power the aircraft only when ready." });
  assert.deepEqual(ins.settings.map(s => [s.label, s.value]), [["Receiver number (RX)", "08"], ["Option", "0"]]);
  assert.equal(ins.steps.length, 4);
  assert.ok(ins.steps[0].safety);
  const d4 = I.fromP51Step({ id: "D4", instruction: "Record RX07 and RX08 in separate sessions. Do not initiate binding." });
  assert.match(d4.settings[0].value, /07 then 08/);
});

test("SVG always says requested, not measured", () => {
  const a = TX.stickAction("aileron", "right", qx7(2), "centred");
  for (const prof of ["frsky-qx7", "generic-2stick"]) {
    const s = TX.svg(prof, a, null, { uid: 1 });
    assert.match(s, /REQUESTED POSITION — not measured/);
    assert.match(s, /Requested position, not measured/);
    assert.doesNotMatch(s, /detected|measured movement|observed/i);
  }
});

test("Q X7 profile contains only the manual's switches with their position counts", () => {
  const sw = Object.fromEntries(TX.PROFILES["frsky-qx7"].switches.map(s => [s.id, s.positions]));
  assert.deepEqual(sw, { SA: 3, SB: 3, SC: 3, SD: 3, SF: 2, SH: 2 });
  assert.ok(TX.PROFILES["frsky-qx7"].switches.find(s => s.id === "SH").momentary);
  assert.equal(TX.switchAction("SE", "UP", qx7(2)).error, "unknown_switch", "no invented switches");
  assert.equal(TX.switchAction("SF", "MIDDLE", qx7(2)).error, "unknown_position", "2-position switch has no middle");
  assert.equal(TX.switchAction("SB", "MIDDLE", qx7(2)).title, "SWITCH SB MIDDLE");
});
