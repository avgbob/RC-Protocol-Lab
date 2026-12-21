# Test results

Sandbox, after the P2-001..P2-006 corrections. Docker was not installed (`NO_DOCKER`). No container was built or started. No serial device was opened. No RF or firmware command was sent. Playwright Chromium was launched for the browser tests.

On `6cbc70e`, before these edits, `python3 hopdiag-ng/hosted/tests/test_phase2_review.py` exited 1. The failures were: claim did not return an attempt, backup/restore left a database with no `evidence` table, `serve()` had no `queue_limit`, a contributor could record a hypothesis as someone else, and the Dockerfile still had an `ENTRYPOINT`.

| Command | Result |
| --- | --- |
| `python3 hopdiag-ng/hosted/tests/test_phase2_review.py` | PASSED after the corrections. |
| `python3 hopdiag-ng/hosted/tests/test_phase2.py` | PASSED. |
| `python3 hopdiag-ng/hosted/tests/test_hosted_api.py` | PASSED, including `deploy.sh` exit non-zero and the text that nothing was built or started. |
| `python3 hopdiag-ng/hosted/tests/test_hosted_serial.py` | PASSED. Fake Web Serial only. |
| `python3 hopdiag-ng/hosted/tests/test_hosted_browser.py` | PASSED. Simulated instrument, not Web Serial hardware. |
| `python3 hopdiag-ng/host/tests/test_hopdiag_log_analyze.py` | PASSED. |
| `python3 hopdiag-ng/host/tests/test_hopdiag_log_browser.py` | PASSED. |
| `python3 hopdiag-ng/host/tests/test_hopdiag_log_differential.py` | PASSED. |

Not run: `docker build`, `docker compose up`, `compose-smoke.sh`, the new GitHub Actions Compose job, PostgreSQL DDL, Supabase, Entra, a physical Web Serial device. Actions run 50855909309 was the previous standalone image smoke, not this commit.
