# Unified GUI reuse audit

Baseline: `a013fff` (`codex/p51-r2-recovery-audit`). This inventory is based on source inspection and is a development checkpoint, not hardware validation.

| Component | Source | Decision | Reason |
|---|---|---|---|
| Collections HTTP application | `hopdiag-ng/app/hdng_app.py` | Extend | Local `ThreadingHTTPServer`, token guarded API, collections, sessions, export/import, ports, replay and receive-only capture already exist. |
| Collections browser UI | `hopdiag-ng/app/ui.html` | Extend | Functional dashboard, session progress, captures, comparisons and operator controls exist. |
| Collections evidence store | `hopdiag-ng/host/hdcoll/store.py` | Reuse | Immutable capture and ZIP workflow; verify API behavior in tests. |
| Guided capture | `hopdiag-ng/host/capture_ng/guided.py` and `hopdiag-ng/gui/guided_server.py` | Adapter | Existing timing/operator prompts focus on passive readers. |
| IRX4 receive-only link | `hopdiag-ng/host/irx4/link.py` | Reuse with explicit mode | Existing command allowlist avoids transmit. No new active command path is authorized. |
| MPMv2 bench and Raphael sniffer | `hopdiag-ng/host/third_party/mpmv2_cb6da60`, `hopdiag-ng/contrib/sniffer_web` | Adapter / unvalidated | Preserve vendored sources; bench RX integration exists in the app, but hardware behavior is not validated here. |
| Discovery and fingerprints | `hopdiag-ng/host/third_party/hopdiag_discovery`, `hopdiag-ng/host/autodiscover` | Reuse | Existing fingerprint, planner and frequency tooling should feed recommendations. |
| HOPDIAG 3.x host diagnostics | `hopdiag/3.4.1/tools/hopdiag_host/{hdlab,hdadaptive,hdconsole}.py` | Adapter | Prior command-controlled diagnostics; keep separate from passive capture. |
| P51 R2 recorder and analyzer | `p51-v13/consolidated-build-r2/bench_recorder.py`, `p51-v13/contributor-r2-run/p51_decide.py` | Reuse via read-only integration | Recorder sends no serial commands. Analyzer handles EPOCH discards, A0 timeout alternation and timer anomalies. |
| Windows launchers | `hopdiag-ng/Start-HOPDIAG-NG.cmd`, `p51-v13/contributor-kit/Start-P51-Diagnostic.cmd` | Adapt | Keep Python launch pattern; review package still needs standalone verification. |

Safety boundary: the unified UI may open a diagnostic COM port only on an explicit operator action. It must never issue RF transmit, bind, flash or actuation commands. A complete capture is not evidence of successful binding.

Next implementation milestone: add a capability-aware, read-only P51 R2 workflow to the existing application, with replay and evidence export. Preserve the R2 firmware and original package bytes.
