#!/bin/sh
# The serial adapter, and the link's existing cases over it.
. "$(dirname "$0")/run_one.inc"
one hopdiag-ng/host/tests/test_serial_transport.py
one hopdiag-ng/host/tests/test_link_over_serial.py
