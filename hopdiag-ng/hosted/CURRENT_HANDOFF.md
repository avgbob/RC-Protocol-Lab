# Handoff for primary Claude

Review surface: draft [PR #6](https://github.com/avgbob/RC-Protocol-Lab/pull/6). Do not treat it as merged. `main` was not modified. `grok/hosted-protocol-lab` is still `55f414f9d0f5acd5e87f6c5315f8f33cfd2efb41`. The takeover branch was not pushed.

Parent of this correction: `6cbc70e6a1fa43747341ae4ef21151c635dad84b`.

## What the independent review found, and what changed

| Id | Defect on `6cbc70e` | Correction |
| --- | --- | --- |
| P2-001 | Recovery requeued jobs with `cancel_requested=1`. Claim skips those rows, so they held a queue slot forever. | Recovery marks them `cancelled`. A queued row that is already cancelled is marked `cancelled` too. |
| P2-002 | A worker whose lease had expired could `finish` or `finish_error` the row after another worker claimed it, including over a terminal state. Heartbeat had no owner. | `claim` returns `(job_id, attempt_id)`. Heartbeat, finish, failure, and recovery update only that attempt. A mismatch writes nothing. |
| P2-003 | `backup.sh` archived `lab.sqlite` and not the WAL. Restore reported success. The restored file had no `evidence` table (`integrity_check` was still `ok`). Reproduced here before the fix. | SQLite online backup into one file, then blob copies and `manifest.json`. Restore requires the evidence table, integrity, and matching blob hashes. Failure deletes the extract and exits 2. |
| P2-004 | `POST /api/hopdiag-log/analyze` wrote `hopdiag-log-originals` and did not use the store cap or the queue. `HOSTED_MAX_STORE_BYTES` was set in Compose and ignored by `server.py`. | The route admits through the evidence store, enqueues one job, and runs `jobs.run_job`. 507 and 429 happen before analysis. No side directory. `HOSTED_MAX_STORE_BYTES`, `HOSTED_QUEUE_LIMIT`, and `HOSTED_MAX_RUNNING` are read by the server and the worker. |
| P2-005 | A contributor called `record_hypothesis` and the tool stored the `contributor` string from the body. | Contributors get 403 on that tool and on `propose_experiment`, on REST and MCP. `author_username` is the session. The supplied name is `described_as`. Evidence `contributor` is the session too; a different name is `described_contributor` in the manifest. |
| P2-006 | Dockerfile `ENTRYPOINT` made Compose run `server.py` plus the worker command, so the worker never started. A fresh volume owned by root was not writable by uid 10001. | `CMD` only. Compose `command` is the process. `/var/lib/protocol-lab` is created as 10001 in the image so a new volume inherits that owner. The worker healthcheck is disabled. `compose-smoke.sh` is the deployment exercise. |

`test_phase2_review.py` failed on `6cbc70e` (cancelled-job unpack, WAL restore with no evidence table, analyze `queue_limit` missing, contributor hypothesis 200, `ENTRYPOINT` present) and passes after these edits.

## Still true

Checksum-valid H records still end at `*HH`. Original bytes are still hashed as submitted. No firmware file, binary, verification image, or reference hash was edited. No serial write, RF command, or firmware verb was added. Localhost `__HOSTED__` stays `0`.

SQLite is the database that ran. `schema.postgres.sql` includes `attempt_id` and the hypothesis author columns so the shape matches, and it was not applied. `pgstore.py` was not executed. Entra and Supabase Auth still refuse to start.

## Not verified here

Docker is not installed in this sandbox. `deploy.sh` still exits 2 and says nothing was built. `compose-smoke.sh` was not executed. GitHub Actions run 50855909309 passed the older standalone `docker run` smoke only. The new Compose job has not been observed. No hardware, no DNS, no public URL. `lab.strugglebussolutions.org` is not configured.

Please review and integrate. I will not merge.
