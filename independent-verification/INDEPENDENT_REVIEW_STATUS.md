# INDEPENDENT_REVIEW_STATUS (round 2)

**Branch:** `claude/independent-research-verification`. **Takeover head reviewed:** `878127c`.

| Item (operator list, round 2) | State |
|---|---|
| 1 Preserve original image, patches, rejected history | Done: `fixtures/` (510b8ec1 bin + ELF), `blocked/`, `patches/` (current) and `patches/rejected/` (v1); the takeover branch keeps the original under `hopdiag-usb-audit/fw/images/ctl-on` |
| 2 Stable IDs and reproduction | IV-F001–F003 fixed identifiers; REPRODUCTION.md |
| 3 Standalone regression suite | `run_regression.sh`; passes from an isolated copy with `env -i` (original reproduces defects; the proposal is clean) |
| 4 Bind-state ambiguity | Resolved by analysis (unreachable) and specified (FINDINGS IV-F001); tests added |
| 5 Unrelated protocols | `tests/test_iv_scope.py`: 336 combinations; original shows out-of-scope effects; proposal shows none, passive or active |
| 6 Timer semantics vs documentation | TIMER_SEMANTICS_AUDIT.md; silicon probe prepared (not run) |
| 7 Statistics of the four events | Revised (IV-F008): post-hoc band withdrawn; T1/T2/T2b; the deterministic-structure caveat |
| 8 Instrumented timing procedure | HW_TIMING_INSTRUMENTATION.md (needs D-10) |
| 9 TFIX1 separately | Unchanged image; evaluation plan E-5 + instrumentation; correct under both compare models |
| Diagnostic export | Preserved byte-exact; E-0 done: H-T rejected; label/behaviour conflicts documented |
| Parameters | Tiered S/X; no capability removed |
| UPL reconciliation | IV-F014 |
| Two-receiver alignment, F-35, SGF22 | Two-receiver alignment: **restarted and completed** (the round-2 draft was lost): IV-F016 (pairing never matches on hardware, fails safe), IV-F017 (drift unbounded). F-35 and SGF22: not yet advanced |
