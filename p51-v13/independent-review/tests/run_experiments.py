"""Quantitative runs of the independent model used in the audit reports.

Every number printed here is a model output under the named parameters, not an MCU
measurement. Run: P51_ROOT=<RC-Protocol-Lab>/p51-v13 python3 run_experiments.py
"""
from collections import Counter

import p51_sim as m


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * (len(xs) - 1)))] if xs else None


print("E1  service calls per 2,750 us operational gap (RX07, reply every slot, 20 s)")
for fmt in (50.0, 120.0, 250.0, 500.0, 1000.0):
    s = m.Sim(variant="diag", rx_num=7, costs=m.Costs(fmt=fmt), track_calls=True).run(20_000_000)
    c = Counter(s.service_calls_per_gap)
    print(f"    fmt={fmt:6.0f} us  calls/gap min={min(c)} max={max(c)} mode={c.most_common(1)[0][0]}"
          f"  overruns={len(s.service_overruns)}  max_lateness_after_bind={max(s.lateness[50:]):.1f} us")

print("\nE2  serialized line lengths, RX03 bind with 50/51 replies then 30 s flight")
s = m.Sim(variant="diag", rx_num=3).run(32_000_000)
by = {}
for line in bytes(s.host_bytes).split(b"\n"):
    if line:
        ev = line.split(b",")[3].decode()
        by.setdefault(ev, []).append(len(line) + 1)
for ev, ls in sorted(by.items()):
    print(f"    {ev:14s} n={len(ls):5d} min={min(ls)} max={max(ls)}")
allv = [l for v in by.values() for l in v]
print(f"    all            n={len(allv)} median={pct(allv, .5)} p99={pct(allv, .99)} max={max(allv)}")
lg = m.Logger(lambda: 0)
print("    synthetic worst (all fields at maximum width):",
      len(lg.format((0xFFFFFFFF, 65535, "A1_RX_TIMEOUT", 0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF, b"\xff" * 6))), "bytes")
op = by.get("OP_REPLY", [])
print(f"    OP_REPLY stream at 251.9/s x max {max(op)} B = {251.9 * max(op):.0f} B/s")

print("\nE3  host drain rate at which RX07 full-rate replies start to drop (20 s)")
for rate in (6000, 8000, 9000, 10000, 11000, 12000, 16000, 64000):
    s = m.Sim(variant="diag", rx_num=7, host=m.Host(rate_Bps=float(rate))).run(20_000_000)
    p, meta = m.classify(s, rx_number=7)
    lost = len(s.logger.produced) - sum(meta["events"].values())
    print(f"    {rate:6d} B/s  produced={len(s.logger.produced):5d} lost={lost:5d} overflow_records={meta['overflow_records']}"
          f" seq_gaps={meta['sequence_gaps']}")

print("\nE4  host stall length vs loss (RX07 full-rate replies, stall starts at 3 s)")
for ms in (50, 150, 220, 250, 300, 500, 1000):
    h = m.Host(stall=[(3_000_000.0, 3_000_000.0 + ms * 1000)])
    s = m.Sim(variant="diag", rx_num=7, host=h).run(6_000_000)
    p, meta = m.classify(s, rx_number=7)
    print(f"    stall {ms:4d} ms  dropped_reported={meta['dropped_events']:4d} overflow_records={meta['overflow_records']}"
          f" data_loss={meta['data_loss']}")

print("\nE5  A0_TX_DONE 'b' (F35_elapsed) versus model TX_DS time; send callback 180 us > first poll 125 us")
s = m.Sim(variant="diag", rx_num=0, aircraft=m.Aircraft(ack_after_a0=50)).run(500_000)
vals = Counter(ev["b"] for ev in (m.diagnostic.parse_line(l + b"\n")[0] for l in bytes(s.host_bytes).split(b"\n") if l)
               if ev and ev["event"] == "A0_TX_DONE")
print("    A0_TX_DONE b values:", dict(vals), "| model TX_DS 500 us after entry; first poll actually ran",
      f"{max(s.lateness):.0f} us late")

print("\nE6  radio state before each transmission (CONFIG value the TX_EN call starts from)")
for variant, rx in (("v13", 0), ("diag", 0), ("diag", 3), ("diag", 4), ("diag", 7), ("diag80", 0), ("diag80", 3)):
    s = m.Sim(variant=variant, rx_num=rx).run(1_500_000)
    pre = s.fw.tx_prestate
    a1 = [c for k, _, c in pre if k == "A1"]
    a0 = [c for k, _, c in pre if k == "A0"]
    ct = [c for k, _, c in pre if k == "CTRL"]
    fmt = lambda xs: (",".join(f"{x:02X}" for x in xs[:3]) + ("..." if len(xs) > 3 else "")) if xs else "-"
    print(f"    {variant:6s} RX{rx:02d}  A0[{fmt(a0)}]  A1#1={a1[0]:02X} A1#2+={sorted(set(a1[1:]))}  first CTRL={ct[0]:02X} later CTRL={sorted(set(ct[1:20]))}"
          if a1 else f"    {variant:6s} RX{rx:02d}  A0[{fmt(a0)}]  no A1  first CTRL={ct[0]:02X} later CTRL={sorted(set(ct[1:20]))}")

print("\nE7  pre-connection records (module init before port open, bind at 3 s)")
for keep in (False, True):
    h = m.Host(connections=[(2_000_000.0, float("inf"))])
    s = m.Sim(variant="diag", rx_num=0, bind=False, host=h, aircraft=m.Aircraft(powered_from=2_500_000.0),
              discard_on_disconnect=not keep).run(6_000_000, rebind_at=3_000_000)
    p, meta = m.classify(s, rx_number=0)
    print(f"    {'bcb056c keep-on-disconnect' if keep else '76d1f7c discard-on-disconnect'}: integrity={meta['integrity']}"
          f" overflow_records={meta['overflow_records']} stage={meta['stage'][:60]!r}")
for rx in (7, 8):
    h = m.Host(connections=[(2_000_000.0, float("inf"))])
    s = m.Sim(variant="diag", rx_num=rx, host=h, aircraft=m.Aircraft(powered_from=3_000_000.0)).run(6_000_000)
    p, meta = m.classify(s, rx_number=rx)
    print(f"    RX{rx:02d} reconnect as instructed: identity={meta['identity_hex']} replies={meta['operational_reply_lengths']}"
          f" stage={meta['stage'][:40]!r}")
