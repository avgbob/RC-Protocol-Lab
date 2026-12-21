# Independent review of USBCTL2 (c2) and c3x: how to reproduce

Branch `openhands/qwen-usbctl-review`. The branch name is historical: the review was done by an independent Claude session.

The review's reports, logs, findings and verdicts are unchanged by the portability commit. That commit only adds:

- `setup_deps.sh`, `run_review.sh`;
- `tools/ivdeps.py`, `tools/compare_recorded.py`;
- the path changes in `tools/adv_*.py`.

| File | Content |
|---|---|
| `FINDINGS.md` | Verdict on the reviewer-handoff questions; findings R-01 to R-07 |
| `STATIC_REVIEW.md`, `ADVERSARIAL_CASES.md` | Phase 3 and Phase 4 |
| `ENVIRONMENT.md`, `REPRODUCTION.md` | Phase 1 and Phase 2: hashes, rebuilds, existing test suites |
| `UNVERIFIED_ASSUMPTIONS.md`, `NEXT_STEPS.md` | Open points |
| `USBCTL3_ACCEPTANCE_CHECKLIST.md` | What the next candidate must show (prepared after the review) |
| `logs/` | Raw output of every command, as recorded on 2026-12-21 |
| `tools/` | The review's emulator cases (compiled images in Unicorn) |

## Dependency (pinned)

The cases import two modules from the independent-verification branch:

| Item | Value |
|---|---|
| Branch | `claude/independent-research-verification` |
| Commit | `7cb16db36e31ff5fd8c03b89ed90640eae9a1ae5` |
| `independent-verification/tools/iv_ctl_emu.py` | git blob `a1fe008375bd54060c894401a4d21964c9a1eb2b` |
| `independent-verification/tools/iv_spec_model.py` | git blob `e09d2c3980a0de92f67fd30653477917d2203c66` |

`tools/ivdeps.py` refuses any other version unless `IV_ALLOW_UNPINNED=1` is set.

Later IV commits, from 25fb0c0 onward, change `iv_ctl_emu.py` (a different USB stub). They are not the code this review ran.

## Fresh workspace

```sh
git clone --branch openhands/qwen-usbctl-review https://github.com/avgbob/RC-Protocol-Lab.git
cd RC-Protocol-Lab
python3 -m venv /tmp/rv && . /tmp/rv/bin/activate
pip install unicorn==2.1.4 pyelftools==0.33 capstone==5.0.9     # versions used by the review
sh openhands-research/usbctl-review/setup_deps.sh                 # fetches the pinned IV commit from origin
sh openhands-research/usbctl-review/run_review.sh /tmp/review-out
```

`run_review.sh` does the following:

1. Extracts the committed c2 and c3x ELFs.
2. Prints their SHA-256. The recorded values are c2 `c546df2c…` and c3x `416e4b97…` (`logs/elf_hashes.txt`).
3. Runs the 19 adversarial results and the per-call instruction counts.
4. Compares both with `logs/`, then prints `REPRODUCED` (exit 0) or the differences (exit 1).

No toolchain, hardware or network is needed after `setup_deps.sh`.

**Options:**

- `IV_REPO=/path/to/clone`: `setup_deps.sh` takes the pinned commit from another local clone, offline.
- `REMOTE=<name>`: fetch from another remote.
- `IV_TOOLS=<dir>`: use modules already present in a directory. They are still checked against the pinned blobs.
- `C2_ELF=… C3X_ELF=…`: run the same cases on other images. The comparison then reports the differences from the recorded run, which is expected for a new candidate.

Phase 1 and 2 checks (rebuilds, the author's suites) need the xPack 8.3.1 toolchain and the STM32F1 1.3.1 board package. The commands are in `REPRODUCTION.md`, with `GCC_BIN` and `BOARD` set as in `ENVIRONMENT.md`.

## Verified

Portable run from a fresh clone at `ab4a7b3`, in a clean environment (`env -i`, isolated venv):

- `setup_deps.sh`: pinned IV modules OK.
- `run_review.sh`: ELF hashes `c546df2c…` and `416e4b97…`. Adversarial cases IDENTICAL (19 results, 5 FAIL). Instruction costs IDENTICAL (9,315 and 9,643). REPRODUCED.
- Pin check: with `IV_TOOLS` pointing to the IV head 76b12e5 copy, the run is refused ("differ from the pinned commit").
