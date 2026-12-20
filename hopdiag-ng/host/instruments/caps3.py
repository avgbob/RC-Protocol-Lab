"""Operation-level instrument capabilities: the one source the application, the follow-up planner and the hypothesis
layer read (P1-3, Grok roadmap delta audit 8ddbc95).

Descriptors are `hdng-instrument-caps/3` documents in the shape of Grok's proposed schema
(docs/contract/proposed_grok_f642a18/hdng-instrument-contract-v3.schema.json, validated in test_caps3.py). They are
GENERATED here from the implemented capability files, which stay the authority for their own facts:
  host/irx4/caps/irx4-plus-hdng-rx.json            (hdng-instrument-capabilities/2)
  host/instruments/caps/mpmv2-bench-zbdongle-p.json (hdng-instrument-caps/1)
together with the command set the receive path actually issues (host/passive/instruments.py setup_lines,
host/irx4/instrument.py). The validation level of every operation is that of THIS application's path: nothing is
hardware-validated here, whatever upstream measured.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
HOST = os.path.dirname(HERE)
IRX4_FILE = os.path.join(HOST, "irx4", "caps", "irx4-plus-hdng-rx.json")
MPMV2_FILE = os.path.join(HERE, "caps", "mpmv2-bench-zbdongle-p.json")
FORMAT = "hdng-instrument-caps/3"
VALIDATION = {"irx4": "live-unvalidated", "mpmv2": "live-unvalidated", "sim": "simulated", "replay": "recorded",
              "import": "recorded"}


def _irx4(mode):
    src = json.load(open(IRX4_FILE, encoding="utf-8"))
    v = VALIDATION[mode]
    ev = "simulated" if mode == "sim" else "live-unvalidated"
    chips = [
        {"chip_id": "nrf24", "freq_mhz_range": [2400, 2525], "step_khz": 1000,
         "bitrates_bps": {"mode": "discrete", "min": None, "max": None, "values": list(src["chips"]["nrf24"]["rates"])},
         "modulations": ["gfsk"], "max_capture_bytes": 32, "sync_bits_supported": [24, 32, 40], "carrier_sense_blind_rx": False,
         "limits": [src["chips"]["nrf24"]["raw_capture"]], "evidence": {"capture": ev}},
        {"chip_id": "cc2500", "freq_mhz_range": [2400, 2485], "step_khz": 1000,
         "bitrates_bps": {"mode": "range", "min": 1200, "max": 500000, "values": []}, "modulations": ["gfsk", "fsk"],
         "max_capture_bytes": 61, "sync_bits_supported": [16, 32], "carrier_sense_blind_rx": True,
         "limits": [src["chips"]["cc2500"]["raw_capture"]], "evidence": {"capture": ev}},
        {"chip_id": "a7105", "bitrates_bps": {"mode": "discrete", "min": None, "max": None, "values": [500000, 250000, 125000]},
         "max_capture_bytes": 64, "sync_bits_supported": [32], "limits": [src["chips"]["a7105"]["raw_capture"]],
         "evidence": {"capture": ev}},
        {"chip_id": "cyrf6936", "bitrates_bps": {"mode": "discrete", "min": None, "max": None, "values": []}, "max_capture_bytes": 16,
         "limits": [src["chips"]["cyrf6936"]["raw_capture"],
                    "packet capture only for DSM bind frames (fixed public code, preset dsmbind, firmware 0.2.1-candidate); "
                    "data frames need the transmitter's SOP and data codes"],
         "evidence": {"capture": "DSM bind frames only; firmware simulation (test_irx4_cyrf_dsmbind), not run on hardware"}},
    ]
    ops = [{"id": "rx.raw", "chip_id": "nrf24", "available": True, "validation_level": v},
           {"id": "rx.raw", "chip_id": "cc2500", "available": True, "validation_level": v},
           {"id": "rx.raw.second_chip_check", "chip_id": "a7105", "available": True, "validation_level": v},
           {"id": "survey.rssiscan", "chip_id": "cc2500", "available": True, "validation_level": v},
           {"id": "survey.rssitrace", "chip_id": "cc2500", "available": True, "validation_level": v},
           {"id": "survey.rssiscan", "chip_id": "cyrf6936", "available": True, "validation_level": v},
           {"id": "rx.raw", "chip_id": "cyrf6936", "available": False, "validation_level": v,
            "limits": ["no unsynchronised receive mode"]},
           {"id": "rx.raw.dsm_bind", "chip_id": "cyrf6936", "available": True, "validation_level": v,
            "limits": ["DSM bind frames only: fixed public code (PN row 0, column 8), 64-chip SDR, no SOP, no length, no CRC; "
                       "16 bytes; the channel must be found first (bind channel is chosen by the transmitter)"],
            "upstream": "DIY-Multiprotocol-TX-Module DSM.ino via mpm-bench preset dsmbind (cca9d64), GPL-3.0"}]
    return {"format": FORMAT, "instrument_id": "irx4-plus-hdng-rx", "display_name": src["instrument"] + (" (simulated)" if mode == "sim" else ""),
            "role": "default", "tx_policy": "never", "validation_level": v,
            "transport": {"kind": "sim" if mode == "sim" else "usb-cdc", "baud": None},
            "clock_domain": {"id": "stm32_micros_polled", "unit_us": 1.0, "wrap_bits": 32, "reference_point": "rx_dr_polled_minus_airtime"},
            "chips": chips, "operations": ops, "derived_from": [os.path.relpath(IRX4_FILE, HOST).replace(os.sep, "/")]}


def _mpmv2():
    src = json.load(open(MPMV2_FILE, encoding="utf-8"))
    v = VALIDATION["mpmv2"]
    up = {c["id"]: c.get("evidence") for c in src["capabilities"]}
    chips = [{"chip_id": "cc2652p", "freq_mhz_range": [2400, 2485], "step_khz": 1000,
              # the receive path issues "preset nrf250k|nrf1m|nrf2m" (other rates through "phy"; their range is not stated
              # in the capability file, so only the presets are declared)
              "bitrates_bps": {"mode": "discrete", "min": None, "max": None, "values": [250000, 1000000, 2000000]},
              "modulations": ["gfsk"], "max_capture_bytes": 1400, "sync_bits_supported": [8, 16, 24, 32],
              "carrier_sense_blind_rx": False, "reports_foff_khz": True,
              "evidence": {"capture": "upstream: %s; this application: live-unvalidated" % up.get("rx.raw")}}]
    ops = [{"id": "rx.raw", "chip_id": "cc2652p", "available": True, "validation_level": v, "evidence_note": "upstream %s" % up.get("rx.raw")},
           {"id": "survey.rssiscan", "chip_id": "cc2652p", "available": True, "validation_level": v},
           {"id": "survey.rssitrace", "chip_id": "cc2652p", "available": True, "validation_level": v, "limits": ["13 us samples"]},
           {"id": "tx.single_channel", "chip_id": "cc2652p", "available": False, "validation_level": v,
            "limits": ["refused by the adapter in this application"]}]
    return {"format": FORMAT, "instrument_id": "mpmv2-bench-zbdongle-p", "display_name": src["device"], "role": "optional",
            "tx_policy": "never", "validation_level": v,
            "upstream": {"repo": src["upstream"]["repo"], "commit": src["upstream"]["commit"]},
            "transport": {"kind": "cp2102n", "baud": src["transport"]["baud"]},
            "clock_domain": {"id": "cc2652_rf_timer_1us", "unit_us": 1.0, "wrap_bits": 32, "reference_point": "sync_found_hw_timer"},
            "chips": chips, "operations": ops, "derived_from": [os.path.relpath(MPMV2_FILE, HOST).replace(os.sep, "/")]}


def descriptor(mode):
    """the descriptor for a session mode; replay and import have no live operations"""
    if mode in ("irx4", "sim"):
        return _irx4(mode)
    if mode == "mpmv2":
        return _mpmv2()
    return {"format": FORMAT, "instrument_id": "replay" if mode == "replay" else mode,
            "display_name": {"replay": "recorded corpus", "import": "imported file"}.get(mode, mode), "role": "offline",
            "tx_policy": "never", "validation_level": VALIDATION.get(mode, "recorded"), "transport": {"kind": "replay", "baud": None},
            "clock_domain": {"id": "tool_delta_us" if mode == "import" else "cc2652_rf_timer_1us", "unit_us": 1.0},
            "chips": [], "operations": []}


def _rx_chips(mode):
    d = descriptor(mode)
    avail = {o["chip_id"] for o in d["operations"] if o["id"] == "rx.raw" and o.get("available")}
    return [c for c in d["chips"] if c["chip_id"] in avail]


def rx_paths(mode, rate):
    """the chips whose raw receive operation can take this bit rate"""
    out = []
    for c in _rx_chips(mode):
        b = c["bitrates_bps"]
        if rate in b.get("values", []) or (b.get("mode") == "range" and b["min"] <= rate <= b["max"]):
            out.append(c)
    return out


def can_receive(mode, rate):
    return bool(rx_paths(mode, rate))


def max_capture_bytes(mode, rate):
    return max((c["max_capture_bytes"] or 0 for c in rx_paths(mode, rate)), default=0)


def has(mode, op_id):
    return any(o["id"] == op_id and o.get("available") for o in descriptor(mode)["operations"])


def rates_text(mode):
    parts = []
    for c in _rx_chips(mode):
        b = c["bitrates_bps"]
        r = ("%g to %g kbit/s" % (b["min"] / 1000, b["max"] / 1000)) if b.get("mode") == "range" else \
            ", ".join("%g kbit/s" % (x / 1000) for x in b.get("values", []))
        parts.append("%s %s, up to %s bytes" % (c["chip_id"], r, c["max_capture_bytes"]))
    return "; ".join(parts) or "no live receive operation"
