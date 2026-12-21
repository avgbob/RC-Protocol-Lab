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
