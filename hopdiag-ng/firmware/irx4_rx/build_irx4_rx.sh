#!/bin/bash
# SUPERSEDED (2026-12-19). This script used to call arduino-cli with the board package's post-build hook active. On
# Linux that hook appends a fallback MultiProtocol footer (multi-x000000fd-00000000) to an image that is not a
# MultiProtocol firmware; on Windows the same hook fails (Grok, research/hopdiag-independent-audit @ f240f090).
# The single build tool is Codex's compile-only builder, which suppresses only that footer generator and writes an
# explicitly UNSIGNED, INSPECTION-ONLY image with a manifest. It never uploads, detects ports or rewrites signatures:
#   python3 hopdiag-ng/tools/build_irx4_candidate.py --out <new-directory>
#   python3 hopdiag-ng/tools/inspect_irx4_image.py <image>
# This wrapper only forwards to it.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
OUT=${1:?usage: build_irx4_rx.sh NEW_OUT_DIR}
exec python3 "$HERE/../../tools/build_irx4_candidate.py" --out "$OUT"
