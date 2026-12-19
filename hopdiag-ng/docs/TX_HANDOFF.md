# RX to TX handoff and offline TX vertical slice

## Integration point and ownership

The TX worktree is `RC-Protocol-Lab-codex-tx`, branch `codex/hopdiag-tx`,
created at `6d128e8a8aac9d23003c4acaa7cbead9106e8d2b`, the locally available
`origin/research/hopdiag-ng-irx4-beta` integration ref. The main and corpus
worktrees were clean and preserved. RX/discovery, corpus/import, MPM-v2 adapters,
GUI and firmware receive paths have no changes in this branch.

The proposed `hdng-rx-tx/1` interface uses the collection API already present at
that commit. It is available for Claude's review and requires no RX changes for
this offline slice. Claude acknowledged the interface in RX commit 687e322 (docs/contract/RX_TX_INTERFACE.md). The existing frozen
result is the compatibility boundary until the interface is agreed.

## Existing entry points inspected

| Tool | Actual input | Actual output / limit |
| --- | --- | --- |
| `host/hdng_auto.py` and `host/hdpipeline/auto.py` | MPM-v2 checkout, serial port(s), operator actions | Receive-only AUTO DISCOVER sessions, transcript, report JSON/text/CSV and ZIP. No automatic-send API. |
| `host/hdcoll/runner.py`, `derive.py`, `store.py` | collection session, capture/replay instrument, operator state controls | Frozen `result.json` and `result.sha256`, acquisition index with immutable record and line hashes. Protocol hypotheses generated after freeze. |
| `host/encoding/profile.py` | `hdng-tx-profile/0-experimental` JSON, frame kind, control byte values, INIT flag | Host-only plaintext, inner/outer checks, coded/interleaved bytes, model on-air bytes and explicit schedule. No radio calls. |
| `host/encoding/primitives.py` | framing parameters and plaintext | Generic CRC, convolutional code, 4x4 interleave and PN9, using existing vendored primitives. The existing decoder supports round-trip checks. |
| `host/encoding/verify_ota.py` | recorded transcript plus expected profile and control settings | Reconstructs post-sync coded block, checks decoder, expected frame and observed timing. Read-only. |
| `host/hdprof.py` | different format, `hdng-profile/1` VM program/state JSON | `.hdp` binary profile, disassembly, CRC32. Compiler and firmware validate family, capabilities and limits. |
| `firmware/hdng.c`, `hdng.h` | validated binary profile + `hd_rf_t` backend + input controls | VM callbacks, generic setup/channel/address/mode/send/resend operations, bounded delays and safety gate. `K_SEND` is the existing automatic scheduler. |
| `sim/unit_host.cpp` | `.hdp`, backend family number, capabilities, callback count, optional scripted stimuli | Recording-only backend event trace, delays, registers and safety stats. Compiles the same `hdng.c`. |
| `firmware/hd_rf_xn297_mpm.h` | generic operations mapped onto XN297 emulation | Existing XN297 encoder/backend for F35 V13 and SGF22 profiles. Its send operation adds XN297 framing. The two-motor 30-byte coded block cannot be passed through that framing. |
| `target/main_target.cpp` | three compiled XN297 profiles | STM32F103 measurement image with volatile-memory radio stand-ins. No physical RF implementation in this target. |
| `firmware/irx4_rx/` | receive firmware and simulator | Receive-only, owned by Claude. |

No independent generic automatic-send CLI was found. `hdng.c` is the existing
scheduler. `HD_FAM_NRF24` is reserved and there is no plain nRF24 transmit backend
for the experimental two-motor framing. Existing `sim_raw` is the appropriate
backend for pre-encoded bytes and offline validation. The profile compiler rejects
backend-family mismatches at firmware decode time. A physical TX target requires
a separate plain-nRF24 backend integration and safety authorization; this branch
contains no hardware TX route.

MPM-v2 audit information supplied by the operator: source pinned to
`raphaelcoeffic/mpmv2` `cb6da608`, capture script byte-identical and adapter tests
pass with that archive as `MPMV2_DIR`. These are receive/capture infrastructure
results. The newer Sonoff log archive (five additional raw captures and fuller
`HOP_CHANNEL_VALIDATION.log`) is pending on this integration baseline. Only the
already tracked `HOP_CHANNEL_VALIDATION.log.gz` and existing acceptance/vector
fixtures were used. No new Sonoff capture or personal-information file was copied.

## Versioned contract and review

`schema/hdng-rx-tx-1.schema.json` describes the handoff serialized by
`host/tx/bridge.py`. It is bound to one collection, session and explicit analysis
number and exact SHA-256 of `result.json`. Observations carry the original finding
ID and label, mapped status (`measured`, `inferred`, `unknown`), the exact frozen
value (null for unknown), and capture IDs with hashes of both record and lines.
Canonical handoff, profile and review hashes use SHA-256 of UTF-8 JSON serialized
with sorted keys, compact separators `,` and `:`, default ASCII escaping, and
non-finite numbers refused. Frozen result and capture hashes cover file bytes.
The adapter validates the hashes against the source collection, checks evidence
outcomes and provenance, and rejects ambiguous duplicate finding or capture IDs.
The contract never reads `hypotheses.json`, filename or imported protocol labels.
A replay result from the recorded raw collection is required. An imported file,
a simulated result, or a capture with broken seals is refused in this slice.

A separate `hdng-tx-review/1` document contains the handoff SHA-256, reviewer
identity assertion, explicitly selected template `two_motor_toy_aircraft`, exact
template byte SHA-256, derived profile and reference-evidence SHA-256 values, scope `neutral-operational-simulator`, and false values for
`hardware_tx_enabled` and `armed`. Review and simulation both check the actual
frozen evidence. The review assertion records the operator's choice of this
specific offline profile. Live-send authorization requires a separate future arm.
The simulator accepts only the locally built recording executable supplied by the
operator, never an executable or backend choice from discovery data.

For the neutral operational slice the following required findings must be present,
resolved and consistent with the supported reviewed template: rate, framing,
check coverage, inner check, link channel, channel membership, control fields,
byte roles, identities and timing. Checks include the 250 kbit/s PHY, 30-byte
coded/15-byte checked plaintext, CCITT and reflected MODBUS coverage, primary
channel 52, operational identity bytes 85C53D, throttle byte 5, steering byte 8,
and all operational identity/constant bytes. The profile has evidence-status
annotations for measured, inferred and explicitly chosen offline settings.
The neutral reference vector must match exactly, the reused decoder must accept
the generated coded block, and the same coded block must be found in an actual
cited recorded raw acquisition. The model preamble/address and coding are
separately identified as reconstruction supported by the profile and references.

The replay has a channel revisit around 4998.69 us, so the explicit simulated
experiment uses a 4999 us interval on the measured primary channel. One neutral
copy per interval is a diagnostic setting. Actual packet cadence, duplicate
count/spacing, hop order, fallback behavior, flag meaning and complete bind/startup
state machine remain unresolved. An unknown required TX observation rejects the
profile. The chosen offline experiment does not require those unresolved physical
protocol behaviors. A full live protocol profile would require resolving them.

The validated profile is neutral-only (throttle 0, steering 128, min=max for both).
Even requesting a non-neutral control or an INIT window cannot change these
values. The existing encoder is reused and passed through the VM via its existing
compiler as a fixed 30-byte coded block. The generated `.hdp` declares only
`sim_raw`, so neither the XN297 family nor reserved native nRF24 family can load
it. The VM simulator uses a high throttle input by default, which cannot change
these statically encoded neutral bytes. Its generic motor gate is independently
covered by the existing engine tests; the static coded block relies on the
neutral-only profile constraint, not on that gate to rewrite the encoded bytes.

A successful simulation writes a separate `tx-sim` collection session with
review, handoff, selected profile, simulator hash, VM source and binary hash,
model on-air and coded bytes, recorded raw evidence capture/line and vector hash,
and trace. Everything is marked SIMULATED and disarmed. Existing RX results and
captures are untouched. No live-send option is implemented. A future live-send
session must require a separate explicit human arm after hardware qualification,
minimum-throttle startup, physical motor isolation and a way to stop/disarm on
fault. This offline review cannot authorize it.

## Reproduction (offline)

Build the existing host recording harness in a Visual Studio x64 developer prompt,
from a temporary build directory. Use absolute paths to the TX worktree:

```text
cl /nologo /EHsc /O2 /std:c++17 /TP /DHDNG_HOST <worktree>/hopdiag-ng/sim/unit_host.cpp <worktree>/hopdiag-ng/firmware/hdng.c /Fe:unit_host.exe
```

The regression creates its own real-capture replay collection, freezes the RX
result, explicitly reviews the offline template, exercises the VM twice, checks
provenance, and tests rejection cases. Optionally specify a collection root to
retain the test artifacts (never commit captured collection files):

```text
python hopdiag-ng/host/tests/test_rx_tx_bridge.py <unit_host.exe> [collection-root]
```

For an existing completed collection replay, use the same global options on each
of the CLI commands below. The handoff command prints the canonical JSON digest.
Read the handoff and use that digest in the explicit review step.

```text
python hopdiag-ng/host/hdng_tx.py --store <root> --collection <id> --session <id> --analysis 001 handoff --out handoff.json
python hopdiag-ng/host/hdng_tx.py --store <root> --collection <id> --session <id> --analysis 001 review --handoff handoff.json --expect-handoff-sha256 <digest> --reviewer <name> --profile two_motor_toy_aircraft --scope neutral-operational-simulator --out review.json
python hopdiag-ng/host/hdng_tx.py --store <root> --collection <id> --session <id> --analysis 001 simulate --handoff handoff.json --review review.json --unit-host <unit_host.exe> --slots 8
```

The output file creation is exclusive. `simulate` compares the VM recording
trace against the host schedule and refuses mismatching bytes, channel, timing,
address, variant, or fault/safety statistics before storing a session.

## Validation on 19 Dec 2026

- MSVC 19.44 x64 compiled `sim/unit_host.cpp` and unchanged `firmware/hdng.c`.
- Existing `test_engine.py` against the built harness: zero failures, including
  compiler/decoder refusals, scheduler and motor-gate scenarios.
- Existing `test_tx_profile.py`, `test_encoding_vectors.py`, `test_verify_ota.py`:
  zero failures. All eight implementation vectors checked; five coded blocks
  occur in bundled historical capture windows. OTA checker recognized 1615
  stock TX frames and explicitly reports duplicate spacing unobservable in
  40-byte acquisitions. Synthetic timing check also passed.
- xPack ARM GCC 8.3.1 compiled the unchanged engine core object for Cortex-M3
  (`-mcpu=cortex-m3 -mthumb -Os -x c++ -c`), 7460 byte object. No linkable radio
  firmware or image was produced by this build.
- RX-to-TX regression: real acceptance replay, neutral reference vector and raw
  coded-block matching, deterministic duplicate runs, collection hash checks,
  invalid/resealed observations, missing evidence, template/hash mismatches,
  refusal of live flags and backend-family rejections. CLI handoff/review/simulate
  also exercised on a completed replay collection.
- `test_hdng_auto_cli.py` cannot run here without `MPMV2_DIR` and the production
  world-host/PTY setup. No attempt was made to open a real serial port. Claude's
  reported MPM-v2 adapter test result is not claimed as TX validation.

All tests and builds are offline. Before hardware validation, agree the contract
with Claude, resolve actual duplicate/hop and startup/bind semantics using raw
recorded evidence, implement and test native plain-nRF24 framing/configuration
with explicit live interlocks, qualify against a physically isolated receiver
with motors disconnected, and verify generated RF through independent receive
instrumentation. No hardware validation is claimed.

## Integration at RX 687e322

Published TX history is preserved by merging the RX baseline into the TX branch only. Canonical findings describe the operational link and bind-prefixed findings retain their own stage. `hdng-protocol-spec/1` maps DERIVED to measured per C4, retains scoped contradictions and keeps control encoding requests separate from whole-byte control attribution. The neutral-only KF8XX experiment does not require an unresolved throttle encoding. Moving controls and live protocol use remain blocked. The historical v1 handoff vocabulary was retained at that checkpoint. See the current offline acceptance instructions for the synchronized C4 mapping.

`host/hdcoll/followup.py` requires `resolves` and can accept the nested acquisition request. It chooses actual parameters. Unspecified channels in raw requests are currently refused. A bind survey is a prerequisite, not proof of bind behavior. Follow-up evidence references distinguish parent and child captures using the acquisition sequence and immutable hashes. Reassessment never carries a previous approval forward. The TX side does not change RX files or automatically execute a planner action.

The expanded corpus is available separately at `codex/hopdiag-corpus` commit `3ad89dc`. Existing F35 and SGF22 imports exercise payload-level assessment, including abstention from physical implementation readiness. Its 31 additional parseable ZIP members can extend payload/arrival regression after Claude integrates the corpus parser. The corpus is not merged here and decoded payloads remain distinct from post-sync bytes and raw air bits.

Grok's `f240f090` firmware compatibility audit confirms the Windows missing-Multiprotocol.h hook failure, and EdgeTX's legitimate external-radio-menu rejection of the receive-only footer (missing bootloader-check and telemetry flags). The existing unsigned inspection rebuild matched the packaged 25,024-byte body exactly. Build tooling belongs to TX, RX source and packaging/hardware acceptance belong to Claude. The inspection-only builder stays compile-only. Future USB DFU recovery needs explicit operator approval and validated target identification; no forged footer or radio-menu compatibility claim. No repeat of the resolved hook investigation is needed.

### Verified interoperability regression

At RX 687e322, the protocol feedback test (`host/tests/test_tx_followup_interop.py`) generated five requests from a simulated discovery report. The actual RX planner accepted one passive bind-stage survey and refused four raw requests lacking channel settings. One new immutable capture was acquired in the simulator; parent bytes were unchanged. The new result had its own seal, and reassessment used parent and child references, remaining blocked. A survey alone does not resolve bind timing.

The protocol compiler regression and earlier reviewed bridge regression passed against 687e322. F35 and SGF22 imports remain source-regression-only; 27 F35 and 60 each F22/J20 model sends/resends decoded with the existing MPM-v2 codec and pure-Python discovery decoder. KF8XX generated eight neutral frames decoded by the Q8 transfer path. The new control experiment cites a corpus gap and non-independent repeat; completed captures support the neutral vector, and unresolved encoding remains a live-protocol blocker. The three refreshed schema examples passed Draft202012Validator (jsonschema 4.23.0) and the runtime semantic validator, including five invalid-document cases.

See `docs/TX_OFFLINE_API.md` for the stable GUI-facing service and cross-platform inspection builder. Historical assessment regressions use the published corpus read-only.
