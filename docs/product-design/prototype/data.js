/* Protocol Lab prototype data.
 * Every record carries `prov`: how we know it.
 *   verified  - taken from a file in this repository (path given in `src`); not re-measured here
 *   operator  - entered by an operator (here: written for the prototype, standing in for operator entry)
 *   inferred  - derived by analysis; may be wrong
 *   simulated - invented for the prototype to show a layout; never a fact about real equipment
 * Nothing here is connected to hardware. Device capabilities are only those stated in the cited files. */
"use strict";
window.LAB = {
  meta: {simulatedNotice: "Prototype with representative data. Items marked SIMULATED are invented; items marked VERIFIED cite a repository file. Nothing is connected to hardware."},
  devices: [
    {id: "AC-0001", kind: "aircraft", model: "SAYZON / Park10 F-35", instance: "unit 1", rev: "unknown", prov: "operator",
     protocol: "SGF22 sub 5 (F35)", status: "in use", tags: ["F-35", "SGF22", "bench"], location: "Bench A",
     specs: [
       {k: "Radio family", v: "XN297 (nRF24L01-compatible)", prov: "verified", src: "hopdiag-ng/profiles/f35_v13.json"},
       {k: "Hop channels", v: "4", prov: "verified", src: "hopdiag-ng/profiles/f35_v13.json (nhops)"},
       {k: "Bind channel", v: "28", prov: "verified", src: "hopdiag-ng/profiles/f35_v13.json (bindch)"},
       {k: "Bind address", v: "C7 95 3C BB A5", prov: "verified", src: "hopdiag-ng/profiles/f35_v13.json (bindaddr)"},
       {k: "A0 period (observed)", v: "15,919 µs", prov: "inferred", src: "A048 grid fit, takeover/alignment-completion"},
       {k: "Battery", v: "1S 3.7 V (example)", prov: "simulated"}],
     notes: "Example note (simulated): propeller removed for bench work.", maintenance: [{d: "2026-12-19", t: "Example entry: propeller removed; motors disconnected", prov: "simulated"}]},
    {id: "AC-0002", kind: "aircraft", model: "SAYZON / Park10 F-35", instance: "unit 2", rev: "unknown", prov: "simulated",
     protocol: "SGF22 sub 5 (F35)", status: "spare", tags: ["F-35", "SGF22"], location: "Cabinet 2", specs: [
       {k: "Radio family", v: "XN297 (nRF24L01-compatible)", prov: "verified", src: "hopdiag-ng/profiles/f35_v13.json"}],
     notes: "SIMULATED second instance, added to show how two units of one model are recorded.", maintenance: []},
    {id: "AC-0003", kind: "aircraft", model: "SAYZON P-51", instance: "unit 1", rev: "unknown", prov: "operator",
     protocol: "SGF22 sub 5 (F35 family)", status: "in use", tags: ["P-51", "SGF22", "R2"], location: "Bench A", specs: [
       {k: "Stock bind payload (A0)", v: "a0 09 0b 81 00 + 3 identity bytes", prov: "verified", src: "takeover/alignment-repair/PACKET_BOUNDARY.md"}],
     notes: "Subject of the P51 R2 research programme.", maintenance: []},
    {id: "TX-0001", kind: "transmitter", model: "FrSky Taranis Q X7 (EdgeTX)", instance: "unit 1", rev: "", prov: "operator",
     status: "in use", tags: ["EdgeTX", "external module bay"], location: "Bench A", specs: [
       {k: "Layout profile", v: "Q X7 (from FrSky manuals)", prov: "verified", src: "hopdiag-ng/app/ux/transmitter.js"},
       {k: "Stick mode", v: "Mode 2 (example)", prov: "simulated"}], notes: "", maintenance: []},
    {id: "RF-0001", kind: "rf-module", model: "iRangeX IRX4 Plus 4-in-1", instance: "module A (MULTI)", rev: "STM32F103CB", prov: "operator",
     status: "in use", tags: ["MULTI", "P51 R2"], location: "in TX-0001 bay", firmware: "FW-R2", specs: [
       {k: "MCU", v: "STM32F103CB", prov: "verified", src: "hopdiag-ng/host/irx4/caps/irx4-plus-hdng-rx.json"},
       {k: "Transmit capable", v: "yes, with MULTI firmware", prov: "verified", src: "MULTI production firmware (caps 'existing_firmware')"}],
     notes: "Carries the P51 R2 bench image.", maintenance: [{d: "2026-12-20", t: "Example entry: R2 e41004b8 loaded", prov: "simulated"}]},
    {id: "INS-0001", kind: "instrument", model: "iRangeX IRX4 Plus 4-in-1", instance: "receiver 1 (hdng-rx)", rev: "STM32F103CB", prov: "operator",
     status: "in use", tags: ["receive-only", "instrument"], location: "USB hub port 1", firmware: "FW-HDRX020", specs: [
       {k: "Transmit policy", v: "never (receive-only firmware)", prov: "verified", src: "irx4-plus-hdng-rx.json tx_policy"},
       {k: "Hardware validated", v: "no", prov: "verified", src: "irx4-plus-hdng-rx.json hardware_validated"},
       {k: "Timestamp", v: "micros() at polled RX_DR minus airtime; jitter not measured", prov: "verified", src: "irx4-plus-hdng-rx.json"}],
     notes: "", maintenance: []},
    {id: "INS-0002", kind: "instrument", model: "iRangeX IRX4 Plus 4-in-1", instance: "receiver 2 (hdng-rx)", rev: "STM32F103CB", prov: "operator",
     status: "available", tags: ["receive-only", "instrument"], location: "Cabinet 1", firmware: "FW-HDRX020", specs: [
       {k: "Transmit policy", v: "never (receive-only firmware)", prov: "verified", src: "irx4-plus-hdng-rx.json tx_policy"}],
     notes: "Second instance: needed for the two-receiver session.", maintenance: []},
    {id: "INS-0003", kind: "instrument", model: "Sonoff USB dongle (bench)", instance: "unit 1", rev: "", prov: "operator",
     status: "available", tags: ["dongle"], location: "Cabinet 1", specs: [], notes: "Identified by the Hardware check page as a candidate only.", maintenance: []},
    {id: "ACC-0001", kind: "accessory", model: "Powered USB hub, 4 port", instance: "", rev: "", prov: "simulated", status: "in use", tags: [], location: "Bench A", specs: [], notes: "", maintenance: []}
  ],
  firmware: [
    {id: "FW-R2", name: "P51 R2 bench (MULTI)", target: "IRX4 Plus (MULTI)", sha: "e41004b8e0a93db663ab6face0e4a4c754fa98b18d29dbd6f3e4f7fd675652e4", bytes: 63060, status: "bench", prov: "verified", src: "hopdiag-usb-audit/fw/images/variants.json", rf: true},
    {id: "FW-C1", name: "USBCTL1 (c1)", target: "IRX4 Plus (MULTI)", sha: "510b8ec18043cf885cc2b214fd402e7f6e239dc70f053851b131fee122d1d1cc", bytes: 67716, status: "blocked", prov: "verified", src: "fw/images/ctl-on/BENCH_PROVENANCE.json", rf: true},
    {id: "FW-C2", name: "USBCTL2 (c2)", target: "IRX4 Plus (MULTI)", sha: "5a45c491a0625758fe6d90bb1d2376467b9f3ccd165b13ab07f3c938686066e2", bytes: 67916, status: "candidate", prov: "verified", src: "fw/images/ctl-on-c2/BENCH_PROVENANCE.json", rf: true},
    {id: "FW-C3X", name: "c3x (experimental)", target: "IRX4 Plus (MULTI)", sha: "273095974b1c34f226249f9e29d2d125507ee283d349cdf793c1e8fba0071638", bytes: 68332, status: "rejected", prov: "verified", src: "openhands-research/usbctl-review", rf: true},
    {id: "FW-C4", name: "USBCTL3 c4 r2", target: "IRX4 Plus (MULTI)", sha: "1fa0363e06946a96c6a09a2798ee4c207bab3c8e5eb6c93fee81717f3007af8a", bytes: 68964, status: "candidate", prov: "verified", src: "fw/images/ctl-on-c4/BENCH_PROVENANCE.json", rf: true},
    {id: "FW-TFIX1", name: "TFIX1 timer fix", target: "IRX4 Plus (MULTI)", sha: "b3be0d3549e1cc2467e16f4c4c9e8a101b8d378d749ebb320289f8f16557f26b", bytes: 63076, status: "candidate", prov: "verified", src: "fw/images/tfix/BENCH_PROVENANCE.json", rf: true},
    {id: "FW-HDRX020", name: "hdng-rx 0.2.0 (receive-only)", target: "IRX4 Plus (instrument)", sha: "4287b5e85ae81353ed1dde3c8ca8003049780328fa77f639b4bd020a9a9103e8", bytes: null, status: "untested", prov: "verified", src: "hopdiag-ng/firmware/irx4_rx/bin/*.sha256", rf: false}
  ],
  captures: [
    {id: "A048", project: "P-ALIGN", device: "INS-0001", ch: 28, frames: 928, span: "20.6 s", integrity: "degraded (usbdrop 1170 B)", sha: "dcf51036b9f3ebd9a0f08f09b432360c0b51d8565c277b9cf4b3b619af393d54", prov: "verified", src: "hopdiag-ng/tests/fixtures/c1_hw_20261219/P51-R2-20261220-105630/captures/A048.lines"},
    {id: "A047", project: "P-F35", device: "INS-0001", ch: 28, frames: null, span: "", integrity: "complete", sha: "", prov: "verified", src: "hopdiag-ng/tests/fixtures/c1_hw_20261219/A047_xn297_preamble_ch28.lines"},
    {id: "P051", project: "P-F35", device: "INS-0001", ch: null, frames: 5916, span: "1,011 s", integrity: "complete", sha: "", prov: "verified", src: "fixtures/c1_hw_20261219/P051-20261220-053251/transcript.log"},
    {id: "P51-R2", project: "P-P51", device: "RF-0001", ch: null, frames: 26583, span: "1,642 s", integrity: "complete", sha: "", prov: "verified", src: "fixtures/c1_hw_20261219/P51-R2-20261220-105630"},
    {id: "SIM-0007", project: "P-F35", device: "INS-0002", ch: 21, frames: 3120, span: "48 s", integrity: "complete", sha: "SIMULATED", prov: "simulated", src: ""}
  ],
  projects: [
    {id: "P-ALIGN", name: "Two-receiver timing alignment", status: "conditional", lead: "research", updated: "2026-12-21",
     summary: "Can two independent receivers be put on one timeline for the F-35/P-51 bind stream?",
     devices: ["INS-0001", "INS-0002", "AC-0003", "TX-0001"], firmware: ["FW-HDRX020"], captures: ["A048"],
     findings: ["F-1", "F-2", "F-3", "F-4", "F-5"], questions: ["Q-1", "Q-2"], next: "One receive-only two-receiver bind session on ch 28, no retune (5 repeats)."},
    {id: "P-P51", name: "P51 R2 A1-to-control transition", status: "in progress", lead: "research", updated: "2026-12-21",
     summary: "Which identity and handover lead from bind to operational control on the P-51?",
     devices: ["AC-0003", "TX-0001", "RF-0001", "INS-0001"], firmware: ["FW-R2", "FW-C2", "FW-C4", "FW-TFIX1"], captures: ["P51-R2"],
     findings: ["F-6"], questions: ["Q-3"], next: "D1 stock reconnect, then D2 novel identity."},
    {id: "P-F35", name: "F-35 SGF22 hop and timing study", status: "simulated example", lead: "learn", updated: "2026-12-20",
     summary: "Representative project built from real F-35 profile facts and SIMULATED captures to show the layout.",
     devices: ["AC-0001", "AC-0002", "INS-0002"], firmware: [], captures: ["A047", "P051", "SIM-0007"],
     findings: ["F-7"], questions: [], next: "Capture all four hop channels with a second receiver."}
  ],
  findings: [
    {id: "F-1", text: "The decoded A0 bind payload is identical across all 917 A0 frames of A048.", state: "confirmed", level: "MEASURED", chain: ["A048", "decode: frames.decode_line", "count of distinct fingerprints = 1"], src: "takeover/alignment-completion/INDEPENDENT_FINDINGS_483d9e2.md AR-10"},
    {id: "F-2", text: "The two-receiver offset can be fixed from the A0→A1 boundary when neither receiver loses a boundary frame.", state: "conditional", level: "DERIVED", chain: ["SGF22_nrf24l01.ino bind state machine", "A048 grid continuity", "2,400 simulated replays, 0 wrong accepted intervals"], src: "takeover/alignment-completion/INVESTIGATIONS.md §6"},
    {id: "F-3", text: "Fingerprints unique within two captures establish shared transmissions.", state: "refuted", level: "DERIVED", chain: ["probe Q2: valid result with 60 ms error on frozen 483d9e2"], src: "INDEPENDENT_FINDINGS_483d9e2.md AR-01"},
    {id: "F-4", text: "A 10 µs per-timestamp error bound holds for hdng-rx.", state: "refuted", level: "MEASURED", chain: ["A048 grid residuals −98…+76 µs"], src: "results/a048_grid_residuals.json"},
    {id: "F-5", text: "The slow A0 timing wander originates in the transmitter (common to both receivers).", state: "unverified", level: "INFERRED", chain: ["single-receiver wander sd 45.6 µs", "needs two-receiver capture"], src: "results/a0_sequence_context.json"},
    {id: "F-6", text: "USBCTL2 accepted with conditions for aircraft-off bench steps.", state: "conditional", level: "DERIVED", chain: ["independent review R-01…R-07", "reproduced builds"], src: "openhands-research/usbctl-review/FINDINGS.md"},
    {id: "F-7", text: "SIMULATED: channel 21 carries operational frames within 40 ms of the first A1.", state: "unverified", level: "INFERRED", chain: ["SIM-0007 (simulated)"], src: "simulated"}
  ],
  questions: [
    {id: "Q-1", text: "What is the timestamp error between two hdng-rx receivers?", blocks: ["F-2"]},
    {id: "Q-2", text: "Is host receipt time usable as a coarse reference on a µs-resolution host?", blocks: []},
    {id: "Q-3", text: "Does the alternate confirmation handover change operational replies?", blocks: []}
  ],
  protocols: [
    {id: "SGF22-F35", name: "SGF22 sub 5 (F35)", family: "XN297", chans: "bind 28; 4 hop channels", status: "documented from source", prov: "verified", src: "hopdiag-ng/profiles/f35_v13.json"},
    {id: "SGF22-F22", name: "SGF22 (F22 variant)", family: "XN297", chans: "see profile", status: "profile only", prov: "verified", src: "hopdiag-ng/profiles/sgf22_f22.json"},
    {id: "SGF22-J20", name: "SGF22 (J20 variant)", family: "XN297", chans: "see profile", status: "profile only", prov: "verified", src: "hopdiag-ng/profiles/sgf22_j20.json"}
  ],
  experiments: [
    {id: "EXP-D", name: "Two receivers, shared reference", project: "P-ALIGN", steps: ["Instruments verified receive-only", "Both receivers on ch 28", "Record + NOW", "Power on in assigned order, bind as usual", "Hold sticks at rest 10 s, finish"], gate: "Retune only with a VALID alignment (none possible today)"},
    {id: "EXP-D1", name: "D1 · RX08 stock reconnect", project: "P-P51", steps: ["Aircraft motors disconnected", "EdgeTX: RX 08, option 0", "Start read-only recorder", "Power the aircraft"], gate: "Read-only recording"}
  ]
};
