// Runs the golden vectors against the JavaScript implementation:  node contrib/web/test_capture_check_golden.js
"use strict";
const fs = require("fs"), path = require("path"), zlib = require("zlib");
const H = path.resolve(__dirname, "..", "..");
const spec = JSON.parse(fs.readFileSync(path.join(H, "host", "hdcoll", "capture_check_spec.json"), "utf8"));
const vec = JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(H, "host", "tests", "vectors", "capture_check_golden.json.gz"))).toString("utf8"));
const cc = require("./capture_check.js").create(spec);
let fails = 0;
if (vec.spec_version !== spec.version) { console.log("FAIL vectors are for spec " + vec.spec_version + ", spec is " + spec.version); fails++; }
const ctx = {};
for (const v of vec.cases) {
  const r = cc.check(v.text, v.step, v.control, ctx[v.session] || []);
  if (v.add_to_context && (r.verdict === "valid" || r.verdict === "instrument-limited")) (ctx[v.session] = ctx[v.session] || []).push(r);
  const got = cc.golden(r), exp = v.expect;
  const same = JSON.stringify(got) === JSON.stringify(exp);
  console.log((same ? "ok   " : "FAIL ") + v.session + "/" + v.case + ": " + got.verdict + " " + JSON.stringify(got.reasons));
  if (!same) { console.log("     expected " + JSON.stringify(exp) + "\n     got      " + JSON.stringify(got)); fails++; }
}
console.log("FAILURES: " + fails);
process.exit(fails ? 1 : 0);
