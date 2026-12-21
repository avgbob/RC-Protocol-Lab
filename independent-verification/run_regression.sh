#!/bin/sh
# Standalone independent regression suite for USBCTL1 (needs only this directory, python3 >= 3.8, pyelftools,
# unicorn, capstone). Runs every check against the original image (defects must be reproduced) and against the IV
# proposal (defects must be absent). Pass ELF=<path> to check another candidate image as "fixed".
set -e
H=$(cd "$(dirname "$0")" && pwd); cd "$H"
(cd fixtures && sha256sum -c --quiet SHA256SUMS)
ORIG=fixtures/usbctl1_510b8ec1.elf.xz; FIX=${ELF:?set ELF=<candidate firmware.elf(.xz)>: the IV proposal e3d40cc6 lacks the IV-F012 drain and no longer passes}
echo "== original 510b8ec1: findings (4 expected failures: F001, F002, F003, F012)"; python3 tests/test_iv_usbctl1_findings.py --elf $ORIG
echo "== original: scope sweep (defect expected)";        python3 tests/test_iv_scope.py --elf $ORIG --expect-defect
echo "== original: differential (defect expected)";       python3 tests/test_iv_differential.py --elf $ORIG --expect-defect
echo "== candidate $FIX: findings (--fixed)";             python3 tests/test_iv_usbctl1_findings.py --elf $FIX --fixed
echo "== candidate: scope sweep";                          python3 tests/test_iv_scope.py --elf $FIX
echo "== candidate: differential";                         python3 tests/test_iv_differential.py --elf $FIX
echo "INDEPENDENT REGRESSION SUITE PASSED"
