# Security model

- The hosted process binds to `127.0.0.1` unless `HOSTED_BIND` is set. Compose publishes `127.0.0.1:8088` only.
- API calls need `X-HDNG-Token`. The page embeds that token the same way the localhost app does. This is single-operator access, not accounts. Do not expose it to the public internet without a reviewed proxy and a real login. Neither was added.
- Analysis and upload require the exact authorization sentence.
- Transports cannot write. The worker does not import a serial-port constructor.
- Experiment proposals that are not receive-only are rejected.
- Agent tools cannot bypass that list.
- Containers are non-root (uid 10001), read-only, `cap_drop: ALL`, `no-new-privileges`. The Docker socket is not mounted. No GPU is requested.
- Uploads over the configured size are 413. The queue has a cap. Analyzers have a timeout and can be cancelled.
- Original bytes are stored only after the hash check. A mismatch stores nothing.
- `lab.strugglebussolutions.org` was not created. No cloud resource was created.

## Added in the takeover integration review (2026-12-21)

- **Host allowlist.** Every request whose `Host` is not a loopback name, or one listed in `HOSTED_ALLOWED_HOSTS`, gets 421. Without this, DNS rebinding would let a hostile web page read the token from `/`.
- **Request validation.** `Content-Length` must be a non-negative number, and malformed or deeply nested JSON is a 400.
- **Export limits.** Each export's temporary directory is removed, and exports are capped (`HOSTED_EXPORT_MAX_BYTES`).
- **Job recovery.** Stale `running` jobs are failed with a reason.
- **Web Serial.** It refuses 1200 baud, the Maple reset-to-bootloader signal.
- **Still not provided:** accounts, TLS, per-user isolation, rate limits and request timeouts. Loopback and a single operator only. See `takeover/PR5_HOSTED_INTEGRATION_REVIEW.md`.
