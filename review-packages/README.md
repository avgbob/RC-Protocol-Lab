# Independent reviewer packages

Self-contained briefs for reviewers with no access to the development conversation (e.g. OpenHands or Azure Foundry
agents, or humans). Each has a README (scope, build, tests with known answers, claims labelled observed / inferred /
assumed, questions to challenge, accept/reject criteria) and a machine-generated `MANIFEST.json`.

| Package | Decides |
|---|---|
| `usbctl-comparative/` | USBCTL2 vs c3x r4: whether c3x closes the reconnect gap and supersedes USBCTL2 |
| `timing-instrumentation/` | whether the TI builds and the M/L criteria measure what they claim |
| `hosted-security/` | whether the hosted lab may ever leave loopback (today: no) |

`python3 review-packages/verify.py <package>` re-hashes everything the manifest names.
`python3 tools/build_review_packages.py --check` (run by the combined regression) fails when a manifest is stale.
