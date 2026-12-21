# Milestone E requirements: runtime-configurable protocol experimentation

**Goal.** One compatible module. One firmware flash. One GUI. Arbitrary identity candidates. Reproducible experiments.

**Branch.** `claude/milestone-e-runtime-config`, isolated.
- Baseline: USBCTL3 c4 r2, `1fa0363e…`, source `1dd2fd3`, integration checkpoint `9d9b248`. It is **provisional**: the independent review is pending.
- The frozen c4 r2 tree and every historical image stay untouched.
- TFIX1 is not included.

| # | Requirement | Where it is met |
|---|---|---|
| R1 | A single module is sufficient; supplementary instruments optional | `SINGLE_INSTRUMENT_ARCHITECTURE.md`; no Milestone E step needs a second instrument |
| R2 | Arbitrary identity candidates supplied at runtime, with no recompile or reflash | `fw=p51r2e1` candidate verbs (`RUNTIME_CONFIGURATION_CONTRACT.md`) |
| R3 | Parameters derived by a stated rule or explicitly overridden; competing derivation hypotheses testable without recompiling | `crc` / `row` / `ord` / `hop` / `a0` overrides; inventory §1–2 |
| R4 | Validation by both the host and the firmware, with the same error codes | `CANDIDATE_SCHEMA.md`; firmware `VALIDATE` |
| R5 | Effective configuration read back from firmware variables, with a digest | `CFG`, `dg` |
| R6 | Historical presets reproduced exactly through the runtime path, and kept immutable | `REFERENCE_CANDIDATE_EQUIVALENCE.md` |
| R7 | Every c4 r2 guarantee preserved | the USBCTL3 matrix run on `p51r2e1` (`MILESTONE_E_TEST_REPORT.md`) |
| R8 | Evidence identifies the exact effective configuration | `EXPERIMENT_INTEGRATION.md` §3 |
| R9 | A documented and tested GUI interface, with a simulated backend that never claims hardware | `GUI_BACKEND_INTERFACE.md`, `milestone-e/backend` |
| R10 | Resource and timing impact measured; the 500 µs criterion kept; emulated timing labelled as such | `MILESTONE_E_TEST_REPORT.md` §resources |
| R11 | The shortest single-module hardware sequence prepared; **not run** | `SINGLE_MODULE_BENCH_PLAN.md` |

**First release, deliberately excluded:**
- operational counter, first hop, sequence flag, slot and start-delay timing (scheduler changes);
- separating `grid` into its two parts;
- listen windows other than 700 µs;
- queued multi-candidate automation (the interfaces are prepared);
- a combined receive-only observe mode.

**Prohibited:** flashing, RF transmission, merges into the frozen candidate, `main` or PR #6.
