# Combined regression on the frozen Codex candidate `483d9e2` (reproduction of Codex's claim)

**Command.**

```
git worktree add --detach /tmp/frozen483 483d9e249d7e3b7188720274df05f6162be8f3bc
cd /tmp/frozen483
GCC_BIN=/home/claude/tc/xpack-arm-none-eabi-gcc-8.3.1-1.4/bin BOARD=/home/claude/tc/pkg/hardware/STM32F1/1.3.1 \
  sh takeover/run_combined_regression.sh /tmp/alrev/combined_483d9e2
```

**Result.** 39 PASS, 2 FAIL (`logs/SUMMARY_combined_483d9e2.txt`). This matches Codex's report of "39 passes, two inherited failures".

**The two failures:**
- `review_manifests`: the stale `usbctl-comparative` manifest on the `df0ceca` base. The takeover regenerated it later in `3c617d0`.
- `verify_stage6`: needs a `DIY-Multiprotocol-TX-Module` checkout (`P51_MULTI_REPO`), which is absent here.

**Notes.**
- `host_harness` passed here (43 tests).
- Browser suites ran with `/usr/bin/google-chrome`.
