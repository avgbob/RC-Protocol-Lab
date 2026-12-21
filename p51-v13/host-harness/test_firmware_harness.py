"""Regression tests that EXECUTE the real diagnostic sources (and, for comparison, V13 0030585a).

Run from p51-v13/host-harness:  python3 -m unittest -v test_firmware_harness
Requires g++ (host build of harness.cpp). Each Sim loads a fresh library instance.

Evidence class: executable behaviour of the actual source above the SPI byte level, under a
modelled scheduler, CPU costs, USB host and aircraft. Not MCU timing, not RF.
"""
import re
import sys
import unittest
from collections import Counter
from pathlib import Path

import fwsim as f

sys.path.insert(0, str(f.ROOT / "contributor-kit"))
import diagnostic as d  # noqa: E402

STOCK = (0x08, 0x14)


def complete_lines(data):
    """Complete lines only; a trailing fragment without newline is not a line (as in the recorder)."""
    return data.split(b"\n")[:-1]


def progress(data, rx, option=0):
    p = d.ConsolidatedProgress("configurable", rx_number=rx, log_option=option)
    for line in complete_lines(data):
        if line:
            p.feed(line + b"\n")
    return p


def events(data):
    out = []
    for line in complete_lines(data):
        ev, err = d.parse_line(line + b"\n", consolidated=True)
        if ev:
            out.append(ev)
    return out


def prestate(sim, kind):
    code = {"A0": sim.st_a0, "A1": sim.st_a1, "CTRL": sim.st_ctrl}[kind]
    return [cfg for t, k, cfg, sent in sim.tx_log() if k == code]


def tx_times(sim, kind):
    code = {"A0": sim.st_a0, "A1": sim.st_a1, "CTRL": sim.st_ctrl}[kind]
    return [t for t, k, cfg, sent in sim.tx_log() if k == code]


def bound_aircraft(ident):
    return f.Aircraft(accepts_identity=ident)


class IdentityAndPresets(unittest.TestCase):
    EXPECT = {0: (0x080014, 0x8F, (21, 52, 36, 68)), 1: (0x090013, 0xF1, (21, 52, 36, 68)),
              2: (0x090013, 0xF1, (21, 52, 36, 68)), 3: (0x090013, 0xF1, (21, 52, 36, 68)),
              4: (0x090013, 0xF1, (21, 52, 36, 68)), 5: (0x41000F, 0x72, (12, 42, 27, 57)),
              6: (0x41000F, 0x72, (12, 42, 27, 57)), 7: (0x090013, 0xF1, (21, 52, 36, 68)),
              8: (0x080014, 0x8F, (21, 52, 36, 68)), 9: (0x080014, 0x8F, (21, 52, 36, 68))}

    def test_identity_crc_hops_for_all_ten_presets(self):
        for rx, (ident, crc, hops) in self.EXPECT.items():
            s = f.Sim(rx=rx, aircraft=f.Aircraft(powered_from=1e12)).run(200_000)
            ev = next(e for e in events(s.capture()) if e["event"] == "IDENT")
            got_hops = tuple((ev["c"] >> sh) & 0xFF for sh in (24, 16, 8, 0))
            self.assertEqual((ev["a"], ev["b"], got_hops), (ident, crc, hops), rx)

    def test_preset_table_matches_task_matrix(self):
        src = (f.SRC / "SGF22_nrf24l01.ino").read_text()
        rows = re.findall(r"\{(0x[0-9A-F]{2}), (0x[0-9A-F]{2}),\s*(\d+), (true|false),\s*(true|false),\s*(true|false),\s*(true|false)\s*\}",
                          src)
        self.assertEqual(len(rows), 10)
        table = [(int(h, 16), int(l, 16), int(n), *(x == "true" for x in rest)) for h, l, n, *rest in rows]
        self.assertEqual([r[:3] for r in table], [(8, 0x14, 14), (9, 0x13, 14), (9, 0x13, 28), (9, 0x13, 28), (9, 0x13, 28),
                                                  (0x41, 0x0F, 14), (0x41, 0x0F, 28), (9, 0x13, 0), (8, 0x14, 0), (8, 0x14, 14)])
        self.assertEqual(table[9][3:], (False, False, False, True))     # RX09: only cold_a1 differs from RX00
        self.assertEqual(table[0][3:], (False, False, False, False))

    def test_reconnect_only_presets_never_bind(self):
        for rx, ident in ((7, (9, 0x13)), (8, STOCK)):
            s = f.Sim(rx=rx, aircraft=bound_aircraft(ident)).run(2_000_000)
            c = Counter(e["event"] for e in events(s.capture()))
            self.assertEqual(c["A0_SEND"] + c["A1_SEND"] + c["ACK_EMPTY"], 0)
            self.assertEqual((c["RECONNECT"], c["FLIGHT_START"]), (1, 1))
            self.assertGreater(c["OP_REPLY"], 400)
            self.assertEqual(prestate(s, "A0") + prestate(s, "A1"), [])


class RadioFidelity(unittest.TestCase):
    def pair(self, rx, ident, until=2_500_000):
        diag = f.Sim(rx=rx).run(until)
        v13 = f.Sim(kind="v13", identity=ident).run(until)
        return diag, v13

    def test_exact_presets_reproduce_v13_register_writes(self):
        for rx, ident in ((0, STOCK), (1, (9, 0x13)), (5, (0x41, 0x0F))):
            diag, v13 = self.pair(rx, ident)
            self.assertEqual(f.writes_only(diag.spi_log()), f.writes_only(v13.spi_log()), rx)

    def test_only_additions_are_status_reads_and_they_are_reads(self):
        diag, v13 = self.pair(0, STOCK)
        extra = len(diag.spi_log()) - len(v13.spi_log())
        reads = Counter(b[0] for t, b, c in diag.spi_log()) - Counter(b[0] for t, b, c in v13.spi_log())
        self.assertEqual(dict(reads), {0x07: extra})                      # R STATUS only
        self.assertEqual(extra, 14)                                       # one per A1, last one at first flight send

    def test_transmission_schedule_identical_to_v13(self):
        diag, v13 = self.pair(0, STOCK)
        self.assertEqual([(t, k) for t, k, c, s in v13.tx_log()],
                         [(t, {7: 4}.get(k, k)) for t, k, c, s in diag.tx_log()])

    def test_v13_inter_a1_state_and_first_flight_frame(self):
        diag, v13 = self.pair(0, STOCK)
        for s in (diag, v13):
            a1 = prestate(s, "A1")
            self.assertEqual((a1[0], set(a1[1:])), (0x00, {0x02}))
            self.assertEqual(prestate(s, "CTRL")[0], 0x02)

    def test_passive_completion_indices_and_final_a1(self):
        s = f.Sim(rx=0).run(1_500_000)
        ev = events(s.capture())
        seq = [(e["event"], e["a"]) for e in ev if e["event"] in ("A1_SEND", "A1_TX_LATCHED", "FLIGHT_START")]
        expect = [("A1_SEND", 1)]
        for k in range(1, 14):
            expect += [("A1_TX_LATCHED", k), ("A1_SEND", k + 1)]
        expect += [("FLIGHT_START", 8), ("A1_TX_LATCHED", 14)]
        self.assertEqual(seq, expect)
        self.assertTrue(all(e["b"] == 1 and e["c"] == 15910 for e in ev if e["event"] == "A1_TX_LATCHED"))
        comp = progress(s.capture(), 0).a1_completion()
        self.assertEqual((comp["class"], comp["latched"]), ("completed", 14))

    def test_passive_completion_reports_not_completed(self):
        # Test radio whose A1 never completes within the slot (A0 normal so the bind proceeds).
        s = f.Sim(rx=0, launch_a1=20_000.0).run(1_500_000)
        lat = [(e["a"], e["b"]) for e in events(s.capture()) if e["event"] == "A1_TX_LATCHED"]
        self.assertEqual(len(lat), 14)
        self.assertTrue(all(b == 0 for a, b in lat))
        comp = progress(s.capture(), 0).a1_completion()
        self.assertEqual(comp["class"], "not_completed_by_observation_deadline")
        self.assertIn("Do not use this run as a negative binding test", progress(s.capture(), 0).stage())

    def test_rx09_differs_from_rx00_only_by_inter_a1_power_down(self):
        r0 = f.Sim(rx=0).run(1_500_000)
        r9 = f.Sim(rx=9).run(1_500_000)
        self.assertEqual(tx_times(r0, "A1"), tx_times(r9, "A1"))          # same A1 start times
        self.assertEqual(tx_times(r0, "CTRL")[:200], tx_times(r9, "CTRL")[:200])
        self.assertEqual(set(prestate(r9, "A1")[1:]), {0x00})
        self.assertEqual(prestate(r9, "CTRL")[0], 0x00)
        w0, w9 = f.writes_only(r0.spi_log()), f.writes_only(r9.spi_log())
        # RX09 = RX00 + (W STATUS=0x70, W CONFIG=0x00) after each A1, nothing else
        extra = Counter(map(bytes, w9)) - Counter(map(bytes, w0))
        self.assertEqual(dict(extra), {bytes([0x27, 0x70]): 14, bytes([0x20, 0x00]): 14})
        self.assertEqual(Counter(map(bytes, w0)) - Counter(map(bytes, w9)), Counter())

    def test_rx09_never_truncates_unfinished_tx(self):
        s = f.Sim(rx=9, launch_a1=650.0).run(1_500_000)
        lat = [(e["a"], e["b"], e["c"]) for e in events(s.capture()) if e["event"] == "A1_TX_LATCHED"]
        # not complete at the 600 us check -> no power-down in that slot -> completion seen at the next slot
        expect = []
        for k in range(1, 15):
            expect += [(k, 0, 600), (k, 1, 15910)]
        self.assertEqual(lat, expect)
        self.assertEqual(set(prestate(s, "A1")[1:]), {0x02})            # radio was never powered down early
        ok = f.Sim(rx=9, launch_a1=550.0).run(1_500_000)
        lat = [(e["a"], e["b"], e["c"]) for e in events(ok.capture()) if e["event"] == "A1_TX_LATCHED"]
        self.assertEqual(lat, [(k, 1, 600) for k in range(1, 15)])

    def test_listening_presets_return_to_powered_ptx_between_a1(self):
        for rx in (3, 4, 6):
            s = f.Sim(rx=rx).run(1_500_000)
            a1 = prestate(s, "A1")
            self.assertEqual((a1[0], set(a1[1:])), (0x00, {0x02}), rx)
            self.assertEqual(prestate(s, "CTRL")[0], 0x02, rx)

    def test_no_prx_to_ptx_switch_in_any_preset(self):
        for rx in range(10):
            s = f.Sim(rx=rx, aircraft=bound_aircraft((9, 0x13))).run(1_500_000)
            bad = [b for t, b, cfg in s.spi_log() if b[0] == 0x20 and len(b) > 1 and b[1] == 0x02 and cfg & 1]
            self.assertEqual(bad, [], rx)

    def test_listening_timeout_does_not_truncate_or_move_deadline(self):
        s = f.Sim(rx=3, launch_a1=650.0).run(1_500_000)
        ev = events(s.capture())
        c = Counter(e["event"] for e in ev)
        self.assertEqual(c["A1_TX_TIMEOUT"], 28)
        lat = [(e["a"], e["b"], e["c"]) for e in ev if e["event"] == "A1_TX_LATCHED"]
        self.assertEqual(lat, [(k, 1, 15910) for k in range(1, 29)])  # each one completed, seen later
        a1 = tx_times(s, "A1")
        self.assertEqual({b - a for a, b in zip(a1, a1[1:])}, {15910})
        self.assertEqual(set(prestate(s, "A1")[1:]), {0x02})            # no power-down on timeout
        self.assertEqual(prestate(s, "CTRL")[0], 0x02)

    def test_rx04_puts_a1_on_a0_grid_after_two_extra_a0(self):
        s = f.Sim(rx=4).run(1_500_000)
        a0, a1 = tx_times(s, "A0"), tx_times(s, "A1")
        c = Counter(e["event"] for e in events(s.capture()))
        self.assertEqual(c["A0_POST_ACK"], 2)
        self.assertEqual((a1[0] - a0[0]) % 15910, 0)
        r3 = f.Sim(rx=3).run(1_500_000)
        self.assertNotEqual((tx_times(r3, "A1")[0] - tx_times(r3, "A0")[0]) % 15910, 0)

    def test_confirmation_listening_records_51_echo(self):
        s = f.Sim(rx=3, aircraft=f.Aircraft(confirm_from_a1=6)).run(1_000_000)
        c = Counter(e["event"] for e in events(s.capture()))
        self.assertGreater(c["A1_ECHO_OK"], 15)
        self.assertEqual(c["A1_ECHO_BAD"], 0)


class CaptureIntegrity(unittest.TestCase):
    def test_capture_starting_before_init_is_complete_after_drain(self):
        s = f.Sim(rx=7, aircraft=bound_aircraft((9, 0x13))).run(5_000_000)
        p = progress(s.capture(), 7)
        m = p.summary()
        self.assertFalse(m["data_loss"])
        self.assertEqual(m["identity_hex"], "090013")
        self.assertEqual(m["precapture"]["dropped_before_connect"], 0)

    def test_late_connection_keeps_init_records_and_reports_precapture(self):
        # Module initialised 2 s before the port opens (the 19-drop hardware observation).
        h = f.Host(connections=[(2_000_000.0, float("inf"))])
        s = f.Sim(rx=7, host=h, aircraft=f.Aircraft(powered_from=1e12)).run(5_000_000)
        m = progress(s.capture(), 7).summary()
        self.assertFalse(m["data_loss"])
        self.assertEqual(m["identity_hex"], "090013")
        self.assertIn("reconnect", m["stage"])
        self.assertGreaterEqual(m["precapture"]["backlog_delivered"], 4)

    def test_late_connection_with_full_ring_reports_precapture_drops_not_capture_loss(self):
        h = f.Host(connections=[(3_000_000.0, float("inf"))])
        s = f.Sim(rx=7, host=h, aircraft=bound_aircraft((9, 0x13))).run(6_000_000)
        m = progress(s.capture(), 7).summary()
        self.assertGreater(m["precapture"]["dropped_before_connect"], 500)
        self.assertEqual(m["in_capture_loss"]["sequence_gap_records"], 0)
        self.assertFalse(m["data_loss"])
        self.assertEqual(m["identity_hex"], "090013")          # oldest records (IDENT...) are kept

    def test_new_experiment_discards_and_counts_old_records(self):
        h = f.Host(connections=[(4_000_000.0, float("inf"))])
        s = f.Sim(rx=0, bind=False, host=h, aircraft=bound_aircraft(STOCK)).run(6_000_000, rebind_at=3_000_000)
        p = progress(s.capture(), 0)
        m = p.summary()
        self.assertEqual(m["identity_hex"], "080014")
        self.assertEqual(len(m["earlier_experiments"]["epochs_in_capture"]), 1)   # only the new epoch delivered
        ev = events(s.capture())
        epoch = next(e for e in ev if e["event"] == "EPOCH")
        self.assertEqual(epoch["a"], 2)                       # second experiment since boot
        self.assertGreater(epoch["c"], 0)                     # stale records of experiment 1 were discarded
        self.assertFalse(m["data_loss"])

    def test_menu_navigation_epochs_inside_one_capture(self):
        s = f.Sim(rx=0, bind=False, aircraft=f.Aircraft(powered_from=1e12)).run(3_000_000, rebind_at=1_500_000)
        m = progress(s.capture(), 0).summary()
        self.assertEqual(len(m["earlier_experiments"]["epochs_in_capture"]), 2)
        self.assertEqual(m["events"].get("EPOCH"), 1)          # evidence counters belong to the last epoch only

    def test_disconnect_mid_line_is_counted_and_stale_prefix_is_isolated(self):
        found = None
        for cut in range(2_000_000, 2_400_000, 3_971):
            h = f.Host(connections=[(0.0, float(cut)), (2_600_000.0, float("inf"))], stall=[(cut - 120_000, cut)])
            s = f.Sim(rx=7, host=h, aircraft=bound_aircraft((9, 0x13))).run(3_500_000)
            m2 = progress(s.capture(1), 7).summary()
            if m2["precapture"]["partial_lost_at_previous_disconnect"]:
                found = (s, m2)
                break
        self.assertIsNotNone(found)
        s, m2 = found
        self.assertEqual(m2["invalid_lines"], {})               # stale bytes did not corrupt the new capture
        self.assertGreaterEqual(m2["stale_lines_before_session"] + m2["earlier_session_records"], 1)
        self.assertEqual(m2["precapture"]["partial_lost_at_previous_disconnect"], 1)
        self.assertFalse(m2["data_loss"])

    def test_disconnect_during_capture_is_in_capture_loss(self):
        # One recorder session that loses the link briefly: the second SESSION marks a break.
        # link down 50 ms (long enough for the firmware's service loop to see !Serial)
        h = f.Host(connections=[(0.0, 2_000_000.0), (2_050_000.0, float("inf"))], stall=[(1_880_000, 2_000_000)])
        s = f.Sim(rx=7, host=h, aircraft=bound_aircraft((9, 0x13))).run(3_000_000)
        joined = s.capture(0) + s.capture(1)
        m = progress(joined, 7).summary()
        self.assertTrue(m["data_loss"])
        self.assertEqual(m["in_capture_loss"]["session_breaks"], 1)

    def test_sustained_backpressure_loss_visible_while_queue_never_empties(self):
        h = f.Host(rate_Bps=6_000.0)
        s = f.Sim(rx=7, host=h, aircraft=bound_aircraft((9, 0x13))).run(20_000_000)
        ev = events(s.capture())
        c = Counter(e["event"] for e in ev)
        self.assertGreaterEqual(c["LOG_COUNTS"], 18)              # reported every second despite load
        m = progress(s.capture(), 7).summary()
        self.assertTrue(m["data_loss"])
        self.assertGreater(m["in_capture_loss"]["counter_loss"], 1000)
        self.assertEqual(m["invalid_lines"], {})                  # partial writes never corrupt lines

    def test_temporary_backpressure_recovers(self):
        h = f.Host(stall=[(3_000_000.0, 3_200_000.0)])
        s = f.Sim(rx=7, host=h, aircraft=bound_aircraft((9, 0x13))).run(6_000_000)
        m = progress(s.capture(), 7).summary()
        self.assertFalse(m["data_loss"])
        self.assertGreaterEqual(m["timing"]["high_water"], 40)

    def test_tail_verified_only_after_drained_metrics(self):
        s = f.Sim(rx=7, aircraft=bound_aircraft((9, 0x13))).run(5_000_000)
        data = s.capture()
        self.assertFalse(progress(b"", 7).tail_verified)
        lines = complete_lines(data)
        ev = [d.parse_line(l + b"\n", consolidated=True)[0] for l in lines]
        idx = max(i for i, e in enumerate(ev) if e and e["event"] == "LOG_METRICS")
        metric = ev[idx]
        # stop exactly when the records queued at the last metrics marker have all arrived
        target = (metric["sequence"] + metric["b"] - 1) & 0xFFFF
        end = idx if metric["b"] == 0 else next(i for i in range(idx + 1, len(ev))
                                                  if ev[i] and ev[i]["event"] not in d.MARKERS and ev[i]["sequence"] == target)
        upto = b"\n".join(lines[: end + 1]) + b"\n"
        self.assertTrue(progress(upto, 7).tail_verified)
        self.assertEqual(progress(upto, 7).summary()["integrity"], "complete_capture")
        short = b"\n".join(lines[: idx + 1]) + b"\n"
        self.assertEqual(progress(short, 7).tail_verified, metric["b"] == 0)
        # a capture ending at a metrics marker whose queued records never arrived is not complete
        if metric["b"]:
            self.assertEqual(progress(short, 7).summary()["integrity"], "tail_unverified")

    def test_unusual_but_valid_reply_is_an_observation_not_corruption(self):
        s = f.Sim(rx=7, aircraft=f.Aircraft(accepts_identity=(9, 0x13), unusual_reply_len=2)).run(2_000_000)
        m = progress(s.capture(), 7).summary()
        self.assertFalse(m["data_loss"])
        # F35_process_status asks XN297_ReadEnhancedPayload for ONE byte. The reader receives only len+2 = 3 bytes into
        # an uninitialised 32-byte stack buffer, then trusts the frame's own length (2) and unscrambles and CRC-checks
        # buffer[3..5], which were never written (XN297_EMU.ino, upstream MULTI code in the reference firmware). The
        # verdict, length 2 or 255, is therefore decided by leftover stack contents and differs between compilers:
        # Codex's environment logs 255 for every reply (9348540), this one logs 2 (g++ 13.3). Neither is asserted.
        # What IS deterministic: no data loss, every flight reply is logged as an OP_REPLY, and each is either the
        # unusual length 2 or the CRC failure 255 (takeover/codex-hosted-integration/HARNESS_UB_FINDING.md).
        ops = [e["a"] for e in events(s.capture()) if e["event"] == "OP_REPLY"]
        self.assertGreater(len(ops), 300)
        self.assertTrue(set(ops) <= {2, 255}, set(ops))
        self.assertEqual(m["unusual_reply_lengths"].get(2, 0) + m["crc_fail_replies"], len(ops))

        # The log parser's unusual-length classification is tested separately
        # from that one-byte firmware read path.
        session = d.encode_event(0, 0, "SESSION", 1, 0, 0, bytes(5))
        unusual = d.encode_event(1, 1, "OP_REPLY", 2, 0, 0)
        parsed = progress(session + unusual, 7).summary()
        self.assertEqual(parsed["unusual_reply_lengths"].get(2, 0), 1)
        self.assertEqual(parsed["crc_fail_replies"], 0)

    def test_sequence_wrap(self):
        s = f.Sim(rx=7, aircraft=bound_aircraft((9, 0x13))).run(270_000_000)
        ev = events(s.capture())
        self.assertTrue(any(e["sequence"] < 100 for e in ev[1000:]))
        m = progress(s.capture(), 7).summary()
        self.assertFalse(m["data_loss"])


class OptionHandling(unittest.TestCase):
    def test_option1_whole_run_emits_nothing(self):
        s = f.Sim(rx=7, option=1, aircraft=bound_aircraft((9, 0x13))).run(3_000_000)
        self.assertEqual(s.capture(), b"")
        self.assertEqual(progress(b"", 7, option=1).summary()["integrity"], "logging_disabled")

    def test_live_transitions_suppress_then_report_off_window(self):
        sched = [(2_000_000, 1), (4_000_000, 0)]
        s = f.Sim(rx=7, option_schedule=sched, aircraft=bound_aircraft((9, 0x13))).run(6_000_000)
        ev = events(s.capture())
        during = [e for e in ev if 2_010_000 < e["firmware_tick_us"] < 4_000_000]
        self.assertEqual(during, [])
        names = [e["event"] for e in ev]
        i = names.index("OFF_TIMING")
        self.assertEqual(names[i - 1:i + 2], ["SESSION", "OFF_TIMING", "OFF_COUNTS"])
        off = ev[i + 1]
        self.assertGreater(off["b"], 1000)                         # callbacks measured while logging was off
        self.assertGreater(off["c"], 400)                          # suppressed records
        m = progress(s.capture(), 7).summary()
        self.assertFalse(m["data_loss"])
        self.assertEqual(len(m["logging_off_windows"]), 1)

    def test_initialisation_while_disabled_then_enabled(self):
        s = f.Sim(rx=7, option=1, option_schedule=[(1_000_000, 0)], aircraft=bound_aircraft((9, 0x13))).run(3_000_000)
        m = progress(s.capture(), 7).summary()
        self.assertIsNone(m["identity_hex"])                        # IDENT was suppressed, not lost
        self.assertFalse(m["data_loss"])
        self.assertGreaterEqual(m["suppressed_by_option1"], 3)

    def test_unexpected_logging_classification_preserved(self):
        s = f.Sim(rx=7, aircraft=bound_aircraft((9, 0x13))).run(2_000_000)
        self.assertEqual(progress(s.capture(), 7, option=1).summary()["integrity"], "unexpected_logging_while_disabled")

    def test_option_metadata_only_in_diagnostic_build(self):
        # SOURCE TEXT ONLY: the harness compiles buildsrc directly, not the amalgamation, so it cannot
        # see build-pipeline omissions (it passed for the defective image 6673e126).  The compiled
        # protocol table is tested in tools/test_build_fidelity.py.
        protos = (f.SRC / "Multi_Protos.ino").read_text()
        self.assertIn("#ifdef P51_DIAG_USB\n\t\t{PROTO_SGF22,      STR_SGF22,     STR_SUBTYPE_SGF22,     6, OPTION_OPTION", protos)
        self.assertIn("6, OPTION_NONE,    0, 0, SW_NRF,    SGF22_init", protos)

    def test_logging_on_off_radio_writes_identical(self):
        on = f.Sim(rx=3).run(2_000_000)
        off = f.Sim(rx=3, option=1).run(2_000_000)
        self.assertEqual(f.writes_only(on.spi_log()), f.writes_only(off.spi_log()))


class SchedulerAndTiming(unittest.TestCase):
    def test_service_call_count_is_bounded_by_time_not_two(self):
        s = f.Sim(rx=7, aircraft=bound_aircraft((9, 0x13))).run(5_000_000)
        self.assertGreater(max(s.calls_per_gap), 2)

    def test_single_call_under_1500_us_never_makes_callback_late(self):
        c = f.Costs(fmt=1450.0, update_all=10.0, update_all_max=800.0)
        s = f.Sim(rx=7, costs=c, aircraft=bound_aircraft((9, 0x13))).run(20_000_000)
        self.assertEqual(s.service_overruns, [])
        c = f.Costs(fmt=1700.0, update_all=10.0, update_all_max=1200.0)
        s = f.Sim(rx=7, costs=c, aircraft=bound_aircraft((9, 0x13))).run(20_000_000)
        self.assertGreater(len(s.service_overruns), 0)

    def test_firmware_instrumentation_reports_modelled_costs(self):
        c = f.Costs(fmt=137.0, copy=5.0, per_byte=0.0)
        s = f.Sim(rx=0, costs=c, aircraft=bound_aircraft(STOCK)).run(4_000_000)
        m = progress(s.capture(), 0).summary()
        self.assertEqual(m["timing"]["service_max_us"], 142)       # measured by p51_service via TCNT1
        self.assertEqual(m["timing"]["service_p99_us"], 200)        # histogram bin edge containing 142
        ev = events(s.capture())
        lat = max(e["c"] for e in ev if e["event"] == "LOG_TIMING")
        self.assertGreaterEqual(lat, 0)

    def test_bind_first_poll_lateness_is_measured_as_structural(self):
        s = f.Sim(rx=3, aircraft=f.Aircraft(powered_from=1e12)).run(3_000_000)     # A0 only
        ev = events(s.capture())
        tim = [e for e in ev if e["event"] == "LOG_TIMING"]
        self.assertEqual({e["c"] for e in tim}, {55})               # send 180 us vs 125 us poll
        cnt = [e for e in ev if e["event"] == "LOG_COUNTS"]
        late100 = [(bytes.fromhex(e["raw_hex"])[1] << 8) | bytes.fromhex(e["raw_hex"])[2] for e in cnt]
        self.assertEqual(set(late100), {0})

    def test_realistic_stream_rate_and_conservative_line_bound(self):
        s = f.Sim(rx=7, aircraft=bound_aircraft((9, 0x13))).run(20_000_000)
        lines = [l for l in s.capture().split(b"\n") if l]
        self.assertLessEqual(max(len(l) + 1 for l in lines), 60)
        rate = len(s.capture()) / 20.0
        self.assertTrue(9_000 < rate < 11_000, rate)
        worst = f"P,65535,4294967295,A1_TX_LATCHED,4294967295,4294967295,4294967295,{'FF' * 6}*00\n"
        self.assertEqual(len(worst), 82)                            # conservative per-line bound (unchanged)

    def test_host_drain_threshold(self):
        def lost(rate):
            s = f.Sim(rx=7, host=f.Host(rate_Bps=rate), aircraft=bound_aircraft((9, 0x13))).run(15_000_000)
            return progress(s.capture(), 7).summary()["data_loss"]
        self.assertTrue(lost(8_000.0))
        self.assertFalse(lost(12_000.0))


if __name__ == "__main__":
    unittest.main()
