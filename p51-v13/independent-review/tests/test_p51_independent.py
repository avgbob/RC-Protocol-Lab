"""Independent behavioural tests for the P51 diagnostic at RC-Protocol-Lab 76d1f7c.

Run:  P51_ROOT=<RC-Protocol-Lab>/p51-v13 python3 -m unittest -v test_p51_independent

Tests named test_DEFECT_* are characterisation tests: they PASS when the defect is
present in the pinned source, so a later fix will make them fail and they must be
inverted. Every other test asserts a property the source is expected to have.
The model (p51_sim.py) ports the pinned source; parameters it cannot derive from
source are named in p51_sim.Costs/Host/Aircraft and are not MCU measurements.
"""
import importlib.util
import re
import unittest
from pathlib import Path

import p51_sim as m

SRC = m.P51_ROOT / "buildsrc" / "Multiprotocol"
HERE = Path(__file__).resolve().parent


def prestate(sim, kind):
    return [c for k, _, c in sim.fw.tx_prestate if k == kind]


class SourceFacts(unittest.TestCase):
    """Facts read straight from the pinned files (no model)."""

    def test_txrx_off_writes_config_zero_and_returns(self):
        lines = (SRC / "XN297_EMU.ino").read_text().splitlines()
        block = "\n".join(lines[173:179])          # lines 174-179
        self.assertIn("if(mode==TXRX_OFF)", block)
        self.assertIn("NRF24L01_WriteReg(NRF24L01_00_CONFIG, 0);", block)
        self.assertIn("return;", block)
        self.assertNotIn("PRIM_RX", block)

    def test_ce_is_not_driven_on_stm32(self):
        pins = (SRC / "Pins.h").read_text()
        stm32 = pins.split("#else //STM32_BOARD", 1)[1]
        self.assertRegex(stm32, r"#define NRF_CE_on\s*\n\s*#define\s+NRF_CE_off\s*\n")

    def test_debug_prints_are_compiled_out(self):
        cfg = (SRC / "_MyConfig.h").read_text()
        self.assertIn("#define debugln(...) { }", cfg)
        binary = (m.P51_ROOT / "contributor-kit/firmware/P51_CONFIGURABLE_AETR.bin").read_bytes()
        self.assertNotIn(b"F35 bind ACK detected", binary)

    def test_service_loop_is_inside_repeating_update_loop(self):
        loop = (SRC / "Multiprotocol.ino").read_text().splitlines()
        body = "\n".join(loop[789:824])            # 790-824
        self.assertIn("while((TIMER2_BASE->SR & TIMER_SR_CC1IF )==0)", body)
        self.assertIn("if(diff>900*2)", body)
        self.assertIn("for(uint8_t service_count=0; service_count<2; ++service_count)", body)
        self.assertIn("diff=OCR1A-TCNT1;", body.split("p51_service();", 1)[1])


class RadioState(unittest.TestCase):
    def test_v13_a1_2_to_14_start_from_powered_ptx_standby(self):
        s = m.Sim(variant="v13", rx_num=0).run(1_200_000)
        a1 = prestate(s, "A1")
        self.assertEqual(len(a1), 14)
        self.assertEqual(a1[0], 0x00)                       # first A1: 100 us after power-down
        self.assertEqual(set(a1[1:]), {m.PWR_UP})           # A1 #2-14: CONFIG=0x02 left from previous A1
        self.assertEqual(prestate(s, "CTRL")[0], m.PWR_UP)  # first flight frame is also warm
        self.assertEqual(set(prestate(s, "CTRL")[1:50]), {0x00})

    def test_pinned_diag_rx00_to_rx02_power_down_between_a1(self):
        for rx in (0, 1, 2):
            s = m.Sim(variant="diag", rx_num=rx).run(1_500_000)
            self.assertEqual(set(prestate(s, "A1")), {0x00}, rx)
            self.assertEqual(prestate(s, "CTRL")[0], 0x00, rx)

    def test_post_pin_80a675f_restores_v13_for_baselines_but_not_listen_presets(self):
        warm = m.Sim(variant="diag80", rx_num=2).run(1_500_000)
        cold = m.Sim(variant="diag80", rx_num=3).run(1_500_000)
        self.assertEqual(set(prestate(warm, "A1")[1:]), {m.PWR_UP})
        self.assertEqual(set(prestate(cold, "A1")), {0x00})  # RX02 vs RX03 now differ in power state AND listening

    def test_no_path_switches_prx_to_ptx_without_power_down(self):
        for variant in ("v13", "diag", "diag80"):
            for rx in range(9):
                s = m.Sim(variant=variant, rx_num=rx).run(1_500_000)
                bad = [o for o in s.radio.ops if o.what.startswith("W 00=02") and o.config_before & m.PRIM_RX]
                self.assertEqual(bad, [], (variant, rx))

    def test_hypothetical_prx_to_ptx_failure_reproduces_historical_confirm_listen_pattern(self):
        # Historical CONFIRM_LISTEN run: A1 #1 reply window, A1 #2-14 all A1_TX_TIMEOUT (13).
        # IF that image skipped power-down after the listen AND the radio does not transmit after a
        # PRX->PTX switch with CE held active, the same pattern follows. Consistency, not proof.
        def run(variant):
            s = m.Sim(variant=variant, rx_num=3, prx_to_ptx_transmits=False,
                      aircraft=m.Aircraft(confirm_from_a1=99))
            s.fw.cfg = (0x09, 0x13, 14, True, False, False)    # 14-A1 listening image
            return m.classify(s.run(1_000_000), rx_number=3)[1]["events"]
        old = run("oldlisten")
        self.assertEqual((old.get("A1_SEND"), old.get("A1_TX_DONE"), old.get("A1_TX_TIMEOUT")), (14, 1, 13))
        pinned = run("diag")     # pinned source powers down after every listen and timeout
        self.assertEqual((pinned.get("A1_TX_DONE"), pinned.get("A1_TX_TIMEOUT", 0)), (14, 0))

    def test_tx_ds_of_each_v13_a1_is_still_latched_at_next_callback(self):
        p = m.Sim(variant="passive", rx_num=0).run(1_200_000)
        v = m.Sim(variant="v13", rx_num=0).run(1_200_000)
        self.assertEqual([i for i, ok in p.fw.passive_a1_evidence if ok], list(range(1, 15)))
        writes = lambda s: [o.what for o in s.radio.ops if not o.what.startswith("R ")]
        self.assertEqual(writes(p), writes(v))               # identical radio writes; only reads added

    def test_diag_timeout_powers_down_a_still_running_transmission(self):
        slow = 650.0   # hypothetical slow radio: TX_DS after the 600 us poll limit
        d = m.Sim(variant="diag", rx_num=0, launch_to_txds=slow).run(1_200_000)
        v = m.Sim(variant="v13", rx_num=0, launch_to_txds=slow, aircraft=m.Aircraft()).run(1_200_000)
        self.assertEqual(m.classify(d, rx_number=0)[1]["events"].get("A0_TX_TIMEOUT", 0) > 0, True)
        # neither path ever listens in time with a 650 us radio: A0 never completes before 600 us
        self.assertEqual(d.fw.state in ("ACQUIRE_SEND_A0", "ACQUIRE_WAIT_TX"), True)
        self.assertEqual(v.fw.state in ("ACQUIRE_SEND_A0", "ACQUIRE_WAIT_TX"), True)

    def test_first_bind_poll_runs_late_because_send_takes_longer_than_125_us(self):
        s = m.Sim(variant="diag", rx_num=0).run(300_000)
        self.assertGreaterEqual(max(s.lateness), m.Costs().send - m.FIRST_POLL - 1)


class Logger(unittest.TestCase):
    def test_DEFECT_more_than_two_service_calls_per_operational_gap(self):
        s = m.Sim(variant="diag", rx_num=7, track_calls=True).run(4_000_000)
        self.assertGreater(max(s.service_calls_per_gap), 2)

    def test_sustained_operational_logging_no_loss_no_lateness(self):
        for fmt in (120.0, 480.0):
            s = m.Sim(variant="diag", rx_num=7, costs=m.Costs(fmt=fmt)).run(30_000_000)
            p, meta = m.classify(s, rx_number=7)
            self.assertEqual(meta["dropped_events"], 0, fmt)
            self.assertEqual(meta["sequence_gaps"], 0, fmt)
            self.assertGreater(meta["operational_reply_lengths"].get(1, 0), 7000, fmt)
            self.assertEqual(max(s.lateness[100:]), 0.0, fmt)

    def test_deadline_is_protected_only_while_one_service_call_stays_below_1500_us(self):
        # Stress: Update_All cost drawn uniformly 10-1,300 us (seeded) so service calls start at varied remaining times.
        def run(fmt):
            return m.Sim(variant="diag", rx_num=7, costs=m.Costs(fmt=fmt, update_all=10.0, update_all_max=1300.0)
                         ).run(20_000_000)
        self.assertGreater(len(run(1600.0).service_overruns), 0)
        self.assertEqual(run(1480.0).service_overruns, [])

    def test_worst_case_line_is_82_bytes_and_real_lines_are_shorter(self):
        lg = m.Logger(lambda: 0)
        worst = lg.format((0xFFFFFFFF, 65535, "A1_RX_TIMEOUT", 0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF, b"\xff" * 6))
        self.assertEqual(len(worst), 82)
        s = m.Sim(variant="diag", rx_num=3).run(5_000_000)
        lengths = [len(l) + 1 for l in bytes(s.host_bytes).split(b"\n") if l]
        self.assertLessEqual(max(lengths), 60)

    def test_temporary_backpressure_drops_and_reports_then_recovers(self):
        h = m.Host(stall=[(3_000_000, 3_600_000)])
        s = m.Sim(variant="diag", rx_num=7, host=h).run(6_000_000)
        p, meta = m.classify(s, rx_number=7)
        self.assertGreater(meta["dropped_events"], 0)
        self.assertEqual(meta["overflow_records"], 1)
        self.assertTrue(meta["data_loss"])
        produced = {q for q, _ in s.logger.produced}
        received = set()
        for line in bytes(s.host_bytes).split(b"\n"):
            ev, err = m.diagnostic.parse_line(line + b"\n")
            if ev:
                received.add(ev["sequence"])
        self.assertEqual(len(produced - received), meta["dropped_events"])   # accounting closes

    def test_DEFECT_overflow_report_is_deferred_while_replies_continue(self):
        h = m.Host(rate_Bps=7_000.0)          # below the ~9-10 kB/s reply stream
        s = m.Sim(variant="diag", rx_num=7, host=h).run(20_000_000)
        p, meta = m.classify(s, rx_number=7)
        produced = len(s.logger.produced)
        self.assertGreater(produced - sum(meta["events"].values()), 1000)
        self.assertLess(meta["overflow_records"], 3)          # most loss visible only as sequence gaps

    def test_DEFECT_disconnect_mid_line_loses_record_uncounted_and_splices_next_capture(self):
        found = None
        for cut in range(2_000_000, 2_200_000, 3_971):
            h = m.Host(connections=[(0.0, float(cut)), (2_500_000.0, float("inf"))], stall=[(cut - 100_000, cut)])
            s = m.Sim(variant="diag", rx_num=7, host=h).run(3_500_000)
            if s.logger.discarded_inflight:
                found = s
                break
        self.assertIsNotNone(found)
        lost = found.logger.discarded_inflight[0]
        first, second = bytes(found.captures[0]), bytes(found.captures[1])
        _, meta2 = m.classify(second, rx_number=7)
        self.assertGreater(meta2["invalid_lines"].get("checksum", 0) + meta2["invalid_lines"].get("format", 0)
                           + meta2["invalid_lines"].get("other", 0), 0)       # spliced stale prefix
        received = set()
        for l in (first + second).split(b"\n"):
            ev = m.diagnostic.parse_line(l + b"\n")[0]
            if ev:
                received.add(ev["sequence"])
        produced = {q for q, _ in found.logger.produced}
        self.assertNotIn(lost, received)
        self.assertGreater(len(produced - received), meta2["dropped_events"])   # loss exceeds what is reported

    def test_DEFECT_records_before_port_open_mark_every_bind_capture_as_data_loss(self):
        # Module boots and runs F35_init before the launcher opens the port; bind pressed later.
        h = m.Host(connections=[(2_000_000.0, float("inf"))])
        ac = lambda: m.Aircraft(powered_from=2_500_000.0)
        s = m.Sim(variant="diag", rx_num=0, bind=False, host=h, aircraft=ac()).run(6_000_000, rebind_at=3_000_000)
        p, meta = m.classify(s, rx_number=0)
        self.assertEqual(meta["events"].get("ACK_EMPTY"), 1)
        self.assertEqual(meta["events"].get("FLIGHT_START"), 1)
        self.assertTrue(meta["data_loss"])
        self.assertTrue(meta["stage"].startswith("DATA LOSS"))
        keep = m.Sim(variant="diag", rx_num=0, bind=False, host=h, aircraft=ac(), discard_on_disconnect=False).run(
            6_000_000, rebind_at=3_000_000)
        self.assertFalse(m.classify(keep, rx_number=0)[1]["data_loss"])   # bcb056c behaviour

    def test_DEFECT_rx07_rx08_procedure_cannot_produce_a_clean_reconnect_classification(self):
        for rx, ident in ((7, 0x090013), (8, 0x080014)):
            h = m.Host(connections=[(2_000_000.0, float("inf"))])
            s = m.Sim(variant="diag", rx_num=rx, host=h,
                      aircraft=m.Aircraft(powered_from=3_000_000.0)).run(6_000_000)
            p, meta = m.classify(s, rx_number=rx)
            self.assertIsNone(meta["identity_hex"])
            self.assertGreater(meta["operational_reply_lengths"].get(1, 0), 500)
            self.assertTrue(meta["stage"].startswith("DATA LOSS"))

    def test_DEFECT_complete_capture_with_unsent_tail(self):
        # Host stops reading 200 ms before capture end: queued records are never seen, no gap results.
        h = m.Host(connections=[(0.0, 4_000_000.0)], stall=[(3_800_000.0, 4_000_000.0)])
        s = m.Sim(variant="diag", rx_num=3, host=h,
                  aircraft=m.Aircraft(confirm_from_a1=99)).run(4_000_000)
        cut = bytes(s.host_bytes)
        cut = cut[: cut.rfind(b"\n") + 1]
        p, meta = m.classify(cut, rx_number=3)
        unseen = len(s.logger.produced) - sum(meta["events"].values())
        self.assertGreater(unseen, 10)
        self.assertEqual(meta["integrity"], "complete_capture")

    def test_logging_disabled_produces_no_records_and_same_radio_writes(self):
        on = m.Sim(variant="diag", rx_num=3, option=0).run(2_000_000)
        off = m.Sim(variant="diag", rx_num=3, option=1).run(2_000_000)
        self.assertEqual(off.logger.produced, [])
        self.assertEqual(bytes(off.host_bytes), b"")
        self.assertEqual([o.what for o in on.radio.ops], [o.what for o in off.radio.ops])
        self.assertEqual(m.classify(off, rx_number=3, log_option=1)[1]["integrity"], "logging_disabled")

    def test_sequence_wrap_is_not_a_gap(self):
        p = m.diagnostic.Progress("configurable", rx_number=7)
        p.feed(m.diagnostic.encode_event(65535, 1, "IDENT", 0x090013))
        p.feed(m.diagnostic.encode_event(0, 2, "RECONNECT", 7))
        self.assertEqual(p.sequence_gaps, 0)

    def test_rx07_rx08_classification_when_port_open_before_init(self):
        for rx in (7, 8):
            s = m.Sim(variant="diag", rx_num=rx).run(3_000_000)
            meta = m.classify(s, rx_number=rx)[1]
            self.assertIn("reconnect recorded", meta["stage"])
            self.assertIsNone(m.diagnostic.Progress("configurable", rx_number=rx).recommendation()[0])

    def test_DEFECT_pinned_recorder_reports_exact_v13_baseline_as_unverified(self):
        s = m.Sim(variant="diag80", rx_num=0).run(2_000_000)
        meta = m.classify(s, rx_number=0)[1]
        self.assertIn("unverified", meta["stage"])

    def test_post_pin_recorder_marks_exact_v13_completion_deliberately_unobserved(self):
        path = HERE / "ref_80a675f" / "diagnostic.py"
        if not path.exists():
            self.skipTest("80a675f recorder not extracted")
        spec = importlib.util.spec_from_file_location("diag80", path)
        d80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(d80)
        s = m.Sim(variant="diag80", rx_num=0).run(2_000_000)
        prog = d80.Progress("configurable", rx_number=0)
        for line in bytes(s.host_bytes).split(b"\n"):
            if line:
                prog.feed(line + b"\n")
        self.assertEqual(prog.summary()["a1_tx_completion"], "deliberately_unobserved")


if __name__ == "__main__":
    unittest.main()
