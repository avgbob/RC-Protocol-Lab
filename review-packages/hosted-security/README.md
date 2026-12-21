# Review package: hosted read-only lab, security and robustness

Independent reviewer, no conversation access. Repository `avgbob/RC-Protocol-Lab`, branch
`claude/unified-protocol-lab-takeover`. Verify the bytes: `python3 review-packages/verify.py hosted-security`.

**Scope:** `hopdiag-ng/hosted/*`, originally by another agent (Grok), integrated with 11 corrections
(`takeover/PR5_HOSTED_INTEGRATION_REVIEW.md`). The operator's rule: **loopback-only until authentication and
production security are implemented and independently evaluated**. This package is for that evaluation, today and
after Grok's authentication work lands.

## Run

```sh
python3 hopdiag-ng/hosted/tests/test_hosted_api.py       # HOSTED API PASSED (includes the 'integration review' negatives)
python3 hopdiag-ng/hosted/tests/test_hosted_browser.py   # needs Chromium
python3 contracts/test_contracts.py                       # hosted manifest conforms to the shared schema
```

## Known answers and claims

| Claim | Status |
|---|---|
| A request with a foreign `Host` gets 421 on every route (DNS rebinding) | observed (test) |
| The API needs `X-HDNG-Token`; there are no CORS headers, so cross-origin pages cannot send it | inferred from code |
| No path opens a serial port for writing, or sends RF or firmware commands | observed (static test) / inferred |
| Negative or non-numeric `Content-Length` and deep JSON → 400 | observed |
| The token is in the page: anyone who can load `/` from an allowed host has full API access | **observed design limitation** |
| No TLS, accounts, rate limits or request timeouts | observed (absent) |
| Docker image builds and runs | **not verified** (no registry access) |

## Criteria for allowing anything beyond loopback (none met today)

1. Per-user authentication; tokens never embedded in a page.
2. TLS termination.
3. CSRF protection that does not rely on a custom header alone.
4. Rate limits and request and body timeouts.
5. Per-user isolation of evidence.
6. An audit log.
7. A threat model reviewed by someone other than its author.

Until all hold: **REJECT any deployment beyond loopback.**
