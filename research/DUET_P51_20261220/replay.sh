#!/bin/bash
# From this directory, pass the original research ZIP and diagnostic kit ZIP.
set -euo pipefail
archive=$(realpath "$1")
kit=$(realpath "$2")
echo "1aefea54c14d0ac17abf3ab1d7ffdd3b02669fc5fbca5b4767ed4401c3b7952c  $archive" | sha256sum -c -
echo "f54ea7c756e746672a08a40c8fd2fb682d4ce18fb35ca80ca3a94541f10bb372  $kit" | sha256sum -c -
w=$(mktemp -d)
echo "Replay in $w"
o=$w/out
git clone -q --shared --no-checkout ../.. "$w/rcpl-irx4"
git -C "$w/rcpl-irx4" checkout -q --detach 63c8ff0a5a84cc9e3244033c80766387421e1546
git init -q --bare "$w/diy.git"
realpath ../../../DIY-Multiprotocol-TX-Module/.git/objects > "$w/diy.git/objects/info/alternates"
while read -r sha ref; do git -C "$w/diy.git" update-ref "$ref" "$sha"; done < <(cat tx.heads tx.tags)
cp -R original/scripts "$w/scripts"
sh "$w/scripts/run_all.sh" "$w" "$o"
unzip -q "$archive" '*/supplied/*.zip' -d "$w"
python3 -I original/scripts/p51_verify_exports.py "$w/rcpl-irx4/hopdiag-ng/tests/fixtures/c1_hw_20261219" "$w"/*/supplied/*.zip > "$o/logs/08_verify_supplied_exports.log"
python3 -I original/scripts/p51_closing_checks.py "$o/data" "$kit" "$o/data/comparison/closing_checks.json" > "$o/logs/09_closing_checks.log"
python3 verification/compare.py "$o"
