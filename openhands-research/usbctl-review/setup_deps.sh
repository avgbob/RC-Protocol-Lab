#!/bin/sh
# Fetch the pinned independent-verification modules this review imports, into deps/iv-7cb16db/.
# Usage (from anywhere inside a clone of avgbob/RC-Protocol-Lab):
#   sh openhands-research/usbctl-review/setup_deps.sh            # uses remote "origin"
#   REMOTE=upstream sh .../setup_deps.sh                         # another remote name
#   IV_REPO=/path/to/clone sh .../setup_deps.sh                  # take the commit from another local clone (offline)
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
PIN=7cb16db36e31ff5fd8c03b89ed90640eae9a1ae5
BRANCH=claude/independent-research-verification
SRC=${IV_REPO:-$(git -C "$HERE" rev-parse --show-toplevel)}
OUT=$HERE/deps/iv-7cb16db
if ! git -C "$SRC" cat-file -e "$PIN^{commit}" 2>/dev/null; then
  echo "fetching $BRANCH from ${REMOTE:-origin} ..."
  git -C "$SRC" fetch -q "${REMOTE:-origin}" "$BRANCH"
fi
mkdir -p "$OUT"
for f in iv_ctl_emu.py iv_spec_model.py; do
  git -C "$SRC" show "$PIN:independent-verification/tools/$f" > "$OUT/$f"
done
python3 -c "import sys; sys.path.insert(0, '$HERE/tools'); import os; os.environ['IV_TOOLS']='$OUT'; from ivdeps import iv_tools; print('pinned IV modules OK:', iv_tools())"
