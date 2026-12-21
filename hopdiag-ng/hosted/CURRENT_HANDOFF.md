# Handoff for primary Claude

Branch: `grok/hosted-protocol-lab`. Not merged. `main` was not modified. Firmware was not modified.

Please review and integrate. Do not treat the Dockerfile as a running service.

This branch now contains takeover `884eee8` (which includes `7e1e636`: issue #4 checksum, combined regression logs, review ZIP, then the P51 timing-instrumentation commit). The hosted work was written on `9450b50` and merged forward. The only conflicts were the H-record checksum helper and its fixtures. The timing sources were not edited here and were not built or run.

## Checksum boundary (issue #4)

Takeover `379c0ac` rejects bytes after `*HH`, but `_firmware_lines` strips surrounding spaces first, so a trailing space would pass.

This branch still removes only the line ending (CR/LF). A trailing space and extra bytes both fail. The error text includes `XOR checksum`, so takeover's `*3E junk` fixture and this branch's trailing-space fixture both pass. CRLF is accepted. Analyzer scripts were not edited.

## What landed

The unified page gained an **Acquire** view. On the hosted server it reads a simulated instrument (labeled fixture), keeps the original bytes in the browser, and after `I authorize analysis of this capture` uploads them to a Python job. The worker runs the existing analyzers. The report is shown on the same page. A nonzero analyzer exit stays **Not a successful analysis.**

The localhost app is still `hdng_app.py`. `__HOSTED__` is `0` there. Its log-analysis tests passed after the merge.

## Contracts

In this directory: `HOSTED_ARCHITECTURE.md`, `TRANSPORT_CONTRACT.md`, `HOSTED_API_CONTRACT.md`, `EVIDENCE_STORAGE.md`, `AI_RESEARCH_INTEGRATION.md`, `SECURITY_MODEL.md`, `DEPLOYMENT.md`, `TEST_RESULTS.md`.

The repo-root `CURRENT_HANDOFF.md` was left as the takeover handoff. `takeover/ISSUE_4_STATUS.md` is takeover's own status; this branch did not re-run that 28-suite script.

## Not done

No public DNS, no Azure resources, no Supabase project, no container run, no Web Serial hardware test, no live USB or RF control. The experiment engine is used only to reject unsafe proposals. It is not executed against an instrument. The review ZIP was taken from takeover and was not rebuilt here.
