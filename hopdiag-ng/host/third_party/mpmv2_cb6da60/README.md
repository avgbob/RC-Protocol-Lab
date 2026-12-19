# Vendored from mpm-v2 at commit cb6da60883eed6183e11b6d31d16efda0027a960

Only the files HOPDIAG-NG's MPM-v2 bench adapter needs, copied unmodified, so that the optional MPM-v2 instrument works
without a separate mpm-v2 checkout or `pip install`:

| File | From mpm-v2 | Licence |
|---|---|---|
| `tools/bench/mpm_bench.py` | `tools/bench/mpm_bench.py` | GPL-3.0 (`LICENSE`) |
| `lib/pyserial/` | `lib/pyserial/` (pyserial 3.5 from the PyPI wheel, trimmed by mpm-v2; see its README) | BSD-3-Clause (`lib/pyserial/serial/LICENSE.txt`) |

`SHA256SUMS` lists every file; `host/tests/test_vendored_mpmv2.py` checks them against these hashes and, when a pinned
checkout is available (`MPMV2_DIR`), against the checkout byte for byte. A checkout named by `MPMV2_DIR` still takes
precedence, so the bench can be used with a newer mpm-v2 deliberately.

The bench firmware itself (on the Sonoff ZBDongle-P) is not part of this folder and is not modified by HOPDIAG-NG.
