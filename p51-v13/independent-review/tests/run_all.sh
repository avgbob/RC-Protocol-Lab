#!/bin/sh
# Re-run every check used in this review. Usage: P51_ROOT=<RC-Protocol-Lab>/p51-v13 sh run_all.sh
# verify_stage6.py also expects a DIY-Multiprotocol-TX-Module checkout as a sibling of RC-Protocol-Lab.
cd "$P51_ROOT" || exit 2
echo "# pinned commit: $(git rev-parse HEAD)"
for s in verify_stage1.py verify_stage2.py verify_stage3.py verify_stage4.py verify_stage6.py; do
  echo "\$ python3 $s"; python3 "$s"; echo "exit=$?"
done
echo "\$ python3 -m unittest -v test_scheduler_service"; python3 -m unittest -v test_scheduler_service 2>&1; echo "exit=$?"
echo "\$ (cd contributor-kit && python3 -m unittest -v test_recorder)"; (cd contributor-kit && python3 -m unittest -v test_recorder 2>&1); echo "exit=$?"
cd "$(dirname "$0")" 2>/dev/null || cd "$OLDPWD"
