#!/bin/sh
# The emulator's symbols without nm.
. "$(dirname "$0")/run_one.inc"
one takeover/verification/test_elf_symbols.py
