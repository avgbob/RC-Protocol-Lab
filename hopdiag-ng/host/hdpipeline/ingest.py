"""Raw instrument records -> discovery-engine PacketRecords, keeping provenance for every field.

Direction (TX initiator vs receiver reply) is NOT measured by a passive receiver: it is inferred here from the
traffic structure (the dominant length class initiates; another class answering within the response window is a
reply) and, separately, from radio signature (RSSI, carrier offset). Each record's meta says which basis was used.
Addresses come from the capture's prior knowledge (configured by the operator) or from blind recovery; never
invented."""
from __future__ import annotations

import statistics

from hopdiag_discovery.models import PacketRecord
import capture_analysis as ca


def records_to_packets(text: str, address_hex: str | None, address_basis: str, *, bitrate_kbps=None,
                       enhanced=None, window_us=2000, segments=None):
    recs = ca.parse(text)
    rx = [r for r in recs if r.kind == "rx"]
    valid = [r for r in rx if r.valid]
    lens = [len(r.data) for r in valid]
    primary = max(set(lens), key=lens.count) if lens else None
    # signature of the primary class (for the second, independent direction basis)
    prim_foff = [int(r.fields["foff"]) for r in valid if len(r.data) == primary and "foff" in r.fields]
    foff_p = statistics.median(prim_foff) if prim_foff else None
    markers = [(r.line_no, r.fields["text"]) for r in recs if r.kind == "marker"]
    addr = bytes.fromhex(address_hex) if address_hex else b""
    out, prev = [], None
    for r in rx:
        tag = ""
        if segments:
            tag = next((name for (a, b, name) in segments if a <= r.line_no <= b), "")
        elif markers:
            last = [t for (ln, t) in markers if ln < r.line_no]
            tag = last[-1] if last else ""
        reply_struct = (prev is not None and len(r.data) != primary and prev.valid and len(prev.data) == primary
                        and 0 < r.t_us - prev.t_us <= window_us)
        foff = int(r.fields["foff"]) if "foff" in r.fields else None
        sig_differs = foff is not None and foff_p is not None and abs(foff - foff_p) > 40
        direction = "RX" if reply_struct else "TX"
        out.append(PacketRecord(
            timestamp_us=r.t_us, channel=r.ch, address=addr, payload=r.data, direction=direction,
            crc_ok=r.valid, enhanced=bool(enhanced) if enhanced is not None else False, bitrate_kbps=bitrate_kbps,
            rssi=int(r.fields["rssi"]) if "rssi" in r.fields else None, phase_tag=tag,
            meta={"line": r.line_no, "foff_khz": foff, "address_basis": address_basis,
                  "direction_basis": "inferred: reply %d us after a primary-class packet%s" % (r.t_us - prev.t_us, "; carrier offset differs from the initiator's" if sig_differs else "")
                  if reply_struct else "inferred: primary length class / not within a response window"}))
        if r.valid:
            prev = r
    return out, {"primary_length": primary, "initiator_foff_median_khz": foff_p, "markers": markers}
