#!/bin/sh
# The commit's own bench package, unpacked.
. "$(dirname "$0")/run_one.inc"
one tools/test_extracted_gui_package.py
