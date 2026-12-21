# Environment

Workspace `/workspace/RC-Protocol-Lab`; fresh clone from `https://github.com/avgbob/RC-Protocol-Lab.git`. Starting takeover and merge base: `cedcc1c973e28888fdfb461fd143832b0a9b65b5`; Phase 3: `03b19236d70280b6ec16a1bb2bc76d43e2099c1b`; Phase 2: `a9ab0480bb17d89a2c90b56412cd2cff3cfbcc18`. Takeover remote remained at `cedcc1c` on initial and subsequent checks. Merge commit: `63b7ffa23f7f54171a881f84fd46551c633b6e90`.

Initial `/workspace` contained no Git checkout; 30 GB available. Python 3.12.14, Docker 29.9.2, Git 2.56.1. Docker COPY preserved this environment's restrictive `0600` source modes, requiring local `a+r` permission repair for Compose. Git contents and index modes did not change. Browser tests used a downloaded Playwright headless shell under `/workspace/.pw`.
