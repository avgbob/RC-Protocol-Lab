# Hopdiag log analysis handoff

Branch: `grok/unified-gui-hopdiag-analyze`. Do not merge it. `main` was not modified.

The branch includes `claude/unified-protocol-lab-takeover` through `765e009` (USBCTL2 F012). Those firmware and verification files were merged as published and were not edited here.

Please review this branch and integrate it. The unified page is still `hopdiag-ng/app/hdng_app.py` and `ui.html`. Log analysis is the **Log analysis** view. It does not open a serial port and it does not send a firmware command.

This is a localhost Python integration. It is not a hosted zero-install deployment and it is not hardware-validated. `analyze.Dockerfile` runs `hopdiag_log_analyze.py` once and exits. It is not an HTTP server. No hosted HTTP image was added, because Docker is not available in the environment that produced this note and an untested service would not be evidence.

## What the operator does

Open the page on this computer, choose Log analysis, pick a `.lines`, `.log`, `.txt`, or text logger `.raw` file, and type `I authorize analysis of this capture`. The page posts the original file bytes, base64-encoded, to `POST /api/hopdiag-log/analyze`. The SHA-256 is of those bytes. A working copy may gain a trailing newline; that does not change the stored original or the reported hash. Original bytes are kept under `hopdiag-log-originals/<sha>`.

A binary `.raw` file is refused. There is no conversion from binary evidence into the text analyzer. A `.raw` file is accepted only when it is already UTF-8 logger text.

The build comes only from checksum-valid H records. `hopdiag 3.1` and `hopdiag,3.1` are both accepted. `3.4-usb` selects 3.4 and `3.4.1-usb` selects 3.4.1. A token such as `hopdiag341-usb` or `sim` is not parsed as a build. A bad checksum, two builds, or an unknown build is an error and does not fall back to 3.1. `*HH` must be the end of the H record. The line ending is the only suffix that is removed. Extra bytes, including a space or more hex digits, are rejected and the build token is not used. That is the checksum boundary in GitHub issue #4. The analyzer scripts were not modified.

HTTP 200 means `ok` is true, which requires every analyzer that ran to exit 0. A nonzero exit is HTTP 422. The report is still returned, and the page shows it under **Not a successful analysis.** A retain-one report does not override a failed `f35hd_analyze.py` run.

## Which analyzer runs

| Build | f35hd_analyze.py | f35sr_analyze.py |
| --- | --- | --- |
| 3.0 | own file | none in this tree |
| 3.1 | own file | none in this tree |
| 3.2 | own path; bytes match 3.3, 3.4 and 3.4.1 | none in this tree |
| 3.3 | that shared f35hd file | own file, only for mode S (C mode 9) or a D record |
| 3.4 | that shared f35hd file | own file, only for mode S or a D record |
| 3.4.1 | that shared f35hd file | own file, with `--full-ident`, only for mode S or a D record |

`GET /api/hopdiag-log/compatibility` returns `deployment: localhost-python`, `hosted: false`, and `default_build: null`.

## Evidence that was actually compared

| Evidence | What it is | Result checked |
| --- | --- | --- |
| `hopdiag/sim_logs_3.1_to_3.4.1/X_10_0.log` | Preserved simulator log. All four logs in that directory are `hopdiag 3.1`. Not a bench capture. X_10_0 has no mode S and no D record. | Same report as direct `hopdiag/3.1/.../f35hd_analyze.py`. Exit 0. No retain-one run. |
| `research/F35_V11_V13_CONFIRMATION_RUN_20261217/raw/hdagent_lab/raw_20261217_230707.log` | Historical bench log. H records are `hopdiag 3.4.1-usb` with build field `hopdiag341-usb`. Contains mode 0, mode 9, and D records. | f35hd 3.4.1 exits nonzero and the cross-check fails, so the result is not successful. f35sr 3.4.1 `--full-ident` exits 0. Both outputs match direct runs. |
| 3.0, 3.2, 3.3, plain 3.4 | No preserved capture in the tree. | Checksum-valid fixtures only, labeled fixture. 3.3 and 3.4 fixtures add mode 9 and a D record so their own `f35sr_analyze.py` runs. |

The one-trial and 3.4 files under `hopdiag-ng/host/tests/data/` are fixtures. They are not bench evidence.

## Tests run for this note

```
python3 hopdiag-ng/host/tests/test_hopdiag_log_analyze.py
python3 hopdiag-ng/host/tests/test_hopdiag_log_browser.py
python3 hopdiag-ng/host/tests/test_hopdiag_log_differential.py
```

All three printed PASSED in this environment. The browser test launched Playwright Chromium, selected a file, typed the authorization, and read the visible report. It fails if Playwright is missing; it does not skip. The API test is not a substitute for it.

## Not validated

Hardware was not used. Docker was not run. The Dockerfile was not built. Nothing was merged.
