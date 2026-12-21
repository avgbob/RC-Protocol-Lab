# Hosted Protocol Lab — corrected assessment

This replaces the reading of commit `f8c9032`. That commit described a passive recorder whose analyzer stayed a manual export. That was a capture milestone, not the architecture. Treating it as the target was wrong.

## Target

The browser talks to the module. Python runs behind the page. A person who opts in sees the analyzer’s report in the GUI without downloading a file and running it by hand. Raw bytes stay local and exportable. Nothing is published unless a later, separate submission step says so.

```
Browser + USB module
  capture, local buffer, operator cues
        |
        | opt-in .lines text
        v
Python worker (Docker image; this preview runs the same process)
  unmodified f35hd_analyze.py
        |
        v
Browser
  report and ANALYZER CROSS-CHECK
```

Firmware verbs are not part of this page. USB command handling stays on the host-control contract in `hopdiag/3.4.1/docs/F35_HOPDIAG/HOST_CONTROL.md` on `claude/unified-protocol-lab-takeover`: one checksummed line in, one `Z,` acknowledgement out, firmware owns RF timing. Claude’s `hdconsole` / `hdlab` path is that contract. This GUI does not open a second command path and does not send `START`, `INIT`, or any other verb.

AI experiment selection is not implemented here. Community submission is not implemented here.

## What runs now

| Piece | Where | Status |
| --- | --- | --- |
| Web Serial capture, Chrome and Edge | Browser | Passive. Sends no bytes. Survives a dropped network. Host timestamps are receive times. |
| `f35hd_analyze.py` 3.1 | Python worker | Unmodified. SHA-256 `e49ae1d6964e5c3553aef96465380dc7ad84d5a18a2cc2bb3b5ab5fa6e4edd10`. |
| Worker | `python3 worker/serve.py` on 127.0.0.1:8090, image `worker/Dockerfile` | The preview host has no Docker daemon, so the live page starts that process directly. The image is the deployable form of the same command. |
| One-trial fixture | `public/fixtures/one-trial.lines` | Not a bench capture. One reconstructed trial so the cross-check can pass end to end. |
| Calibration console, receiver models, hopdiag firmware, Lua | Existing trees | Unchanged. |

The worker writes the posted text to a temp file and executes the script. It does not reimplement trials, contrasts, or verdicts. Exit status and `report.txt` are what the page shows.

## What the earlier document got right

Web Serial. Desktop Chrome and Edge first. Local capture during a network drop. No mixing of host-receive time with firmware time. Hashes on the exported bytes. No unrestricted firmware control from the browser. No port of the analyzer into JavaScript.

## What it got wrong

It made “export, then run Python yourself” the primary path, and it left the worker unattached. A connected session has to be able to submit a capture and read the result on the same page.
