# Test results

Environment: this sandbox. Docker was not installed (`command -v docker` failed). No container was built or started. No serial device was opened. No RF or firmware command was sent. Playwright Chromium was launched for the browser tests.

| Command | Result |
| --- | --- |
| `python3 hopdiag-ng/host/tests/test_hopdiag_log_analyze.py` | PASSED, including extra bytes and a trailing space after `*HH` |
| `python3 hopdiag-ng/host/tests/test_hopdiag_log_differential.py` | PASSED after the checksum-boundary change. Preserved simulator `X_10_0.log` matches direct 3.1. Historical bench `raw_20261217_230707.log` is not a successful analysis because f35hd exits nonzero; f35sr still matches a direct run. |
| `python3 hopdiag-ng/host/tests/test_hopdiag_log_browser.py` | PASSED |
| `python3 hopdiag-ng/hosted/tests/test_hosted_api.py` | PASSED. Includes hash mismatch, original bytes, direct-report match, failed analyzer, cancel, 413, separate `worker.py --once`, agent refusal, export zip, and `deploy.sh` with no Docker. |
| `python3 hopdiag-ng/hosted/tests/test_hosted_browser.py` | PASSED. Simulated instrument, typed authorization, visible passing report, IndexedDB recovery. Web Serial was not opened. |
| `sh hopdiag-ng/hosted/deploy.sh` | Printed that no image was built. |

Not verified: container build, container startup, PostgreSQL, Supabase, Azure, DNS, Web Serial against a device, hardware.
