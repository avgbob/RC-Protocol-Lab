#!/bin/sh
# Re-run this review's independent cases on the committed images and compare with the recorded results.
# Prerequisites: python3 with unicorn 2.1.x, pyelftools and capstone (see ENVIRONMENT.md), xz, and setup_deps.sh run once.
# Usage: sh openhands-research/usbctl-review/run_review.sh [OUTDIR]
#   C2_ELF / C3X_ELF override the images (e.g. to evaluate a new candidate; the comparison then reports differences).
set -eu
HERE=$(cd "$(dirname "$0")" && pwd); ROOT=$(git -C "$HERE" rev-parse --show-toplevel)
OUT=${1:-$(mktemp -d)}; mkdir -p "$OUT"
IMG=$ROOT/hopdiag-usb-audit/fw/images
if [ -z "${C2_ELF:-}" ]; then C2_ELF=$OUT/c2.elf; xz -dkc "$IMG/ctl-on-c2/firmware.elf.xz" > "$C2_ELF"; fi
if [ -z "${C3X_ELF:-}" ]; then C3X_ELF=$OUT/c3x.elf; xz -dkc "$IMG/experimental/ctl3x/firmware.elf.xz" > "$C3X_ELF"; fi
echo "== ELF hashes (recorded: c2 c546df2c..., c3x 416e4b97...)"; sha256sum "$C2_ELF" "$C3X_ELF" | tee "$OUT/elf_hashes.txt"
echo "== adversarial cases"; python3 "$HERE/tools/adv_cases.py" --c2 "$C2_ELF" --c3x "$C3X_ELF" --json "$OUT/results_adv.json" | tee "$OUT/adv_cases.txt"
echo "== per-call instruction cost"; python3 "$HERE/tools/adv_cost.py" "$C2_ELF" "$C3X_ELF" | tee "$OUT/adv_cost.txt"
echo "== comparison with the recorded run (logs/)"; python3 "$HERE/tools/compare_recorded.py" "$HERE/logs" "$OUT"
