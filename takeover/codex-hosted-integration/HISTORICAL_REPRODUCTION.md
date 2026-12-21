# Historical reproduction

The disposable `/workspace/rc-historical` worktree was created at `e676804` and merged Phase 2 `a9ab048` with `git merge --no-commit --no-ff a9ab048`. Git reported six conflicted paths: `app/ui.html`, `hosted/SECURITY_MODEL.md`, `hosted/jobs.py`, `hosted/server.py`, `hosted/store.py`, `hosted/tests/test_hosted_api.py`; `git diff --cc | rg -c '^\+\+<<<<<<<'` returned **16**. This worktree was not used for integration.

Run `sh takeover/codex-hosted-integration/reproduce_historical.sh`: Phase 2 lacks `deploybadge`, `data-nav="acquire"`, `Apply state:`, and the hosted `/ux/` route. The prior review at `takeover/PR6_INTEGRATION_REVIEW.md` records executable failures for deeply nested JSON (I4), export cap (I5), and changed lease API (I6). I5 and I6 were unproven on Phase 2, rather than demonstrated runtime failures. I7 is a deliberate standalone PostgreSQL stack; the old test assumed a profile in default Compose.
