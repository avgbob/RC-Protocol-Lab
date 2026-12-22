#!/bin/sh
# The page with the module link and with the port.
. "$(dirname "$0")/run_one.inc"
one tools/ux/test_module_link_gui.py
one tools/ux/test_real_port_gui.py
