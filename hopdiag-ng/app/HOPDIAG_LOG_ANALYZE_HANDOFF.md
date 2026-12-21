# Hopdiag log analysis handoff

Branch: `grok/unified-gui-hopdiag-analyze`, based on `claude/unified-protocol-lab-takeover`. Not on `main`.

The unified page is still `hopdiag-ng/app/hdng_app.py` and `ui.html`. Log analysis is the **Log analysis** view. It does not open a serial port and it does not add a firmware command.

## What the operator does

Open the page, choose Log analysis, pick a `.lines` or `.raw` file, and type `I authorize analysis of this capture`. The page posts that text to `POST /api/hopdiag-log/analyze`. The report, the cross-check line, the analyzer path, and the SHA-256 of the submitted text come back on the same view. The file the operator picked is not modified.

A missing or unrecognised build token is an error. The service does not assume 3.1. If the script file is absent, the error names the capture hash and the next submission still gets an answer.

## Which analyzer runs

The H line's build field selects the copy. `3.4-usb` uses the 3.4 copy.

| Build | f35hd_analyze.py | f35sr_analyze.py |
| --- | --- | --- |
| 3.0 | own file | none |
| 3.1 | own file | none |
| 3.2 | own path; bytes match 3.3, 3.4 and 3.4.1 | none |
| 3.3 | that shared f35hd file | own file, only for mode S or a D record |
| 3.4 | that shared f35hd file | own file, only for mode S or a D record |
| 3.4.1 | that shared f35hd file | own file, with `--full-ident`, only for mode S or a D record |

`GET /api/hopdiag-log/compatibility` returns these paths and the SHA-256 of each file that is present.

The earlier browser proof of concept remains a 3.1-only reference. This page does not replace it and does not send every log to that script.

## Test

`python3 hopdiag-ng/host/tests/test_hopdiag_log_analyze.py`

The one-trial fixture is constructed so the 3.1 analyzer can reconstruct a trial. It is not a bench capture. The 3.4 fixture only checks that a 3.4 token selects the 3.4 copy. Neither fixture is hardware evidence.

## Not validated

Hardware was not used. A container was not run in the environment that produced this handoff unless a later note in the test output says a container result matched a direct run.
