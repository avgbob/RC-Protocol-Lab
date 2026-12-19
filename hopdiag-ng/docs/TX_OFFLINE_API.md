# Offline TX service interface for the collection GUI

Add `hopdiag-ng/host/tx` to the Python import path and import `api`. The service version is `hdng-tx-service/1`. No serial, device, or
live-send API exists here. The UI must provide an existing collection Session
and explicit frozen analysis number, and must never accept an executable path
from browser or capture data. The server configures the trusted locally built
`sim/unit_host` recording harness.

| Call | Returns / effect |
| --- | --- |
| `assess(session, analysis, selected_profile, previous=None)` | `hdng-protocol-spec/1` JSON-compatible dict. With previous report, reassesses the new frozen evidence. Read-only. |
| `prepare_review(session, analysis)` | Handoff, digest, available fixed neutral template and scope. Read-only. Display evidence and digest before approval. |
| `approve_review(session, analysis, handoff, expected_hash, reviewer, selected_profile, scope)` | `hdng-tx-review/1` exact profile and evidence hashes. Explicit reviewer and template choice required. Read-only. |
| `simulate_reviewed(session, analysis, handoff, review, trusted_unit_host, slots=8)` | Creates a separate `tx-sim` collection session, returns collection/session IDs, frame count, SIMULATED provenance and false arm/TX flags. Bounded slots 1–64. |

Use `bridge.Rejected` for invalid evidence/review and ordinary file/process
exceptions for unavailable local dependencies. Return these errors to the UI.
The user must explicitly review the exact handoff and choose the profile before
simulation. Reassessment never reuses an approval from a different frozen result.
Only the neutral operational KF8XX slice supports a reviewed simulation. F35 and
SGF22 source regression profiles are not discovered transmitter implementations.

The missing-information list is sent directly to the existing RX follow-up
planner. The TX service does not choose channels or acquisition parameters.
`reassessment.property_dispositions` separates the planner's reported data
acquisition from the subsequent frozen finding and whether the requirement is
still missing. A newly available finding remains subject to review. There is no
automatic resolution or arm based on activity or a successful acquisition.

## RX build and recovery boundary

Use `python hopdiag-ng/tools/build_irx4_candidate.py --out <new-directory>` with
local Arduino CLI and Multi4in1 STM32F1 1.3.1. The compile-only default suppresses
the MultiProtocol footer generator on Windows, Linux x64 or macOS. The output
is explicitly unsigned and inspection-only; no signature is fabricated. The
manifest carries exact source and application body hashes, board/core version,
compiler command and false authorization flags. `inspect_irx4_image.py` is the
read-only preflight tool. Grok's f240f090 findings rule out radio-menu flashing
of the standalone RX application. Claude owns receive code, packaging and any
future physical validation sequence. The prior Windows unsigned rebuild matched
the packaged application body exactly; Linux/macOS command selection is tested
without claiming an actual build on those hosts.

## Offline acceptance dependencies and exported corpus

The new `hdng-rx-tx/2` and existing `hdng-protocol-spec/1` use C4: MEASURED/DERIVED map to `measured`, INFERRED to
`inferred`, CONTRADICTED to `contradicted`, and missing/UNRESOLVED to
`unresolved`. The original RX label remains attached. The v1 schema is preserved for historical documents. V1 handoffs and approvals
remain historical records; new simulations require a newly reviewed v2 handoff.

From the `hopdiag-ng` directory, use CPython 3.12 and install the pinned
`requirements-test.txt` in an isolated environment (or from a prepared local
wheelhouse with `pip install --no-index --find-links <wheelhouse> -r requirements-test.txt`).
The schema tests are required, including the observation envelope check.
For the full acceptance suite use MSVC x64 with C++17 and C latest support,
and an offline source checkout/archive of raphaelcoeffic/mpmv2 at cb6da608
(containing `src/core/frame.c`, `src/core/frame.h` and `tests/platform.h`).
The vendored bench subset does not contain the C reference codec. Build the
existing recording VM and reference codec with:

```powershell
python tools/build_tx_offline.py --out <new-build-dir> --vcvars <vcvars64.bat> --mpmv2 <pinned-mpmv2-source-dir>
$env:HDNG_TX_BUILD = '<new-build-dir>'
$env:HDNG_UNIT_HOST = '<new-build-dir>/unit_host.exe'
python tools/run_beta_tests.py --tx-acceptance
```

The strict acceptance mode fails for missing dependencies or skipped tests.
On Windows it runs the observation-envelope schema projections for sim, replay
and import; the full MPM-v2 PTY integration requires POSIX `os.openpty` and
can be run separately via `python host/tests/test_contract_envelope.py`.
The package includes manifest-selected public payload sources and the recovery
ZIP under `corpus/portable_sources/`, with their original repository identities
and sealed hashes. Tests use these sources or the original checkout paths;
no Git history is required. An omitted or modified source fails verification.
The historical fixtures remain development regression data at payload level.

`observed-payload-reanalysis/1` carries a separate deterministic current-analysis digest.
The replay/1 blind digest retains the original pre-packet-period-candidate
projection. The additive current RX finding is exercised through current
import assessments; existing raw source and normalized record hashes stay exact.

After RX `ecc2d40`, positive handoff observations require every cited capture
to have completed. Failed control experiments remain separate in the frozen
RX finding and cannot support implementation. A corpus gap cited as positive
evidence causes rejection, including fields, byte roles and control fields.

## Independent QA coordination

DEF-06 returns `abstentions` alongside `refusals` and acquisition results in
`property_dispositions`. Reasons come from the sealed RX result, including
all-abstained runs with no new captures. This is planner metadata and does
not promote an uncited observation. The field is additive for historical
protocol-spec/1 reports. Claude owns displaying those reasons in the GUI.

DEF-23 uses the runner's canonical comparison helper for acquisition matching.
Numbers compare by value; booleans retain their JSON type. The independent QA
assertion comparing this helper with Python dictionary equality expects
True == 1 and therefore conflicts with this acquisition integrity boundary.
Claude owns changes to the canonical helper.

DEF-04 assessment refuses chained follow-up ancestry pending the RX runner's
lineage contract. A single parent/child assessment retains the existing sealed
capture mapping. Claude owns recursive stored replay and collection lineage.

DEF-16 shares the template predicates between compilation and diagnostic
assessment, retaining each independently observed contradictory property.

### QA checkpoint be33e85

The unmodified independent suite from antigravity f92af56 ran against the TX
checkout with 16 passed and 22 failed checks. QA-REG-PAYLOAD-REPLAY-HASH,
QA-REASSESS-KEEPS-ABSTENTIONS, QA-TX-MULTI-CONFLICT and
QA-WIN-RUNNER-COVERAGE passed. QA-REPLAY-BOOL-INT-PARITY still fails its
Python equality expectation; assessment now uses the same helper as replay,
with separate behavioral tests proving True differs from 1 and 2 equals 2.0.
Other failing checks remain in the RX, collection, planner and GUI ownership
areas. This run used the TX baseline through ecc2d40; newer RX fixes at
39f38ea and a45ef7d were fetched and read but have not been merged here.

Focused compiler, schema, all-abstained service reassessment and follow-up
improvement tests passed. Multi-conflict behavioral coverage asserts rate,
framing and timing contradictions simultaneously and all corresponding
missing-evidence requests. Historical replay and assessment tests passed
with the existing fixture bytes. The prior no-Git packaged acceptance at
5c7520c remains the portability checkpoint; no fixture digest was regenerated.
CLI tests now report usage for missing VM/build paths, and schema tests explain
the pinned requirements when jsonschema is absent. Full simulation continues
to require the documented existing MSVC VM and pinned MPM-v2 codec build.
