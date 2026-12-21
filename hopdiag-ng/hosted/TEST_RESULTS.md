# Test results

Sandbox, after phase 2. Docker was not installed. No container was built or started. No serial device was opened. No RF or firmware command was sent. Playwright Chromium was launched for the browser tests.

| Command | Result |
| --- | --- |
| `python3 hopdiag-ng/hosted/tests/test_phase2.py` | PASSED. Distinct provenance, corrupt blob, full store, atomic claim, cancel-vs-finish, lease recovery, missing blob, non-analyzer exception, pipe drain, legacy unique-hash migration, backup/restore, public-bind refusal, Entra refusal, unreachable Postgres refusal, local login, roles, CSRF, audit, MCP refusal, foreign Host 421, negative and non-numeric Content-Length 400, deep JSON 400, no storage path in state, export cap 413, export temp cleanup, 1200 baud refused in the page. |
| `python3 hopdiag-ng/hosted/tests/test_hosted_serial.py` | PASSED. Fake Web Serial only: deny, partial line, hash, stop/close, reconnect, IndexedDB after close, backpressure, disconnect, consent sentence, duration limit. |
| `python3 hopdiag-ng/hosted/tests/test_hosted_api.py` | PASSED, including `deploy.sh` exit non-zero and the text that nothing was built or started. |
| `python3 hopdiag-ng/hosted/tests/test_hosted_browser.py` | PASSED. Simulated instrument, not Web Serial hardware. |
| `python3 hopdiag-ng/host/tests/test_hopdiag_log_analyze.py` | PASSED. |
| `python3 hopdiag-ng/host/tests/test_hopdiag_log_browser.py` | PASSED. |
| `python3 hopdiag-ng/host/tests/test_hopdiag_log_differential.py` | PASSED. |

Not run: `docker build`, `docker compose up`, the GitHub Actions workflow, PostgreSQL DDL, Supabase, Entra, a physical Web Serial device, takeover's combined regression script, USBCTL2 timing images.
