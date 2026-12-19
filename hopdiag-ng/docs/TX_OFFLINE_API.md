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
