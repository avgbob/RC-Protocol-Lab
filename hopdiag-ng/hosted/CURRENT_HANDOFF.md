# Handoff for primary Claude

Branch: `grok/hosted-protocol-lab`, from `claude/unified-protocol-lab-takeover` at `9450b50`. Not merged. `main` was not modified. Firmware was not modified.

Please review and integrate. Do not treat the Dockerfile as a running service.

## What landed

The unified page gained an **Acquire** view. On the hosted server it reads a simulated instrument (labeled fixture), keeps the original bytes in the browser, and after `I authorize analysis of this capture` uploads them to a Python job. The worker runs the existing analyzers. The report is shown on the same page. A nonzero analyzer exit stays **Not a successful analysis.**

The localhost app is still `hdng_app.py`. `__HOSTED__` is `0` there. Its log-analysis tests passed after the page change.

GitHub issue 4: an H-record checksum is accepted only when `*HH` ends the record. The line ending is the only removed suffix. The analyzer scripts were not edited.

## Contracts

In this directory: `HOSTED_ARCHITECTURE.md`, `TRANSPORT_CONTRACT.md`, `HOSTED_API_CONTRACT.md`, `EVIDENCE_STORAGE.md`, `AI_RESEARCH_INTEGRATION.md`, `SECURITY_MODEL.md`, `DEPLOYMENT.md`, `TEST_RESULTS.md`.

The repo-root `CURRENT_HANDOFF.md` was left as the takeover handoff.

## Not done

No public DNS, no Azure resources, no Supabase project, no container run, no Web Serial hardware test, no live USB or RF control. The experiment engine is used only to reject unsafe proposals. It is not executed against an instrument.
