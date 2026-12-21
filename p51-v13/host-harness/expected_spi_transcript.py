#!/usr/bin/env python3
"""Print the SPI transactions the actual source performs, for comparison with a logic-analyzer trace.

    python3 expected_spi_transcript.py --rx 1 --slots a1     # A1 phase only
    python3 expected_spi_transcript.py --rx 7 --slots flight --count 4
Each line: scheduled time (us), MOSI bytes (command first; MISO data shown for reads), CONFIG before.
The transcript comes from the real SGF22/XN297/NRF24 sources run in host-harness (see fwsim.py).
"""
import argparse

import fwsim as f


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rx", type=int, default=1)
    ap.add_argument("--slots", choices=("a0", "a1", "flight", "all"), default="a1")
    ap.add_argument("--count", type=int, default=3)
    a = ap.parse_args()
    s = f.Sim(rx=a.rx, aircraft=f.Aircraft(accepts_identity=(f.CONFIGS[a.rx][0], f.CONFIGS[a.rx][1]))).run(1_200_000)
    tx = s.tx_log()
    code = {"a0": s.st_a0, "a1": s.st_a1, "flight": s.st_ctrl}
    starts = [t for t, k, c, sent in tx if a.slots == "all" or k == code[a.slots]][: a.count]
    log = s.spi_log()
    for i, t0 in enumerate(starts):
        t1 = starts[i + 1] if i + 1 < len(starts) else t0 + (f.BIND_PERIOD if a.slots != "flight" else f.DATA_PERIOD)
        print(f"--- slot starting {t0} us")
        for t, b, cfg in log:
            if t0 <= t < t1:
                print(f"{t - t0:6d}  {b.hex(' ')}  (CONFIG before {cfg:02X})")


if __name__ == "__main__":
    main()
