#!/usr/bin/env python3
"""Executable checks for the R2 A0-alternation / timer-wrap investigation.

    python3 -m unittest -v tests/test_r2_research.py          (from p51-v13/r2-research)
    P51_GCC=<xpack .../bin> ...                                 (adds the compiled-ELF instruction-order test)

Classes:
  Evidence      the hardware capture, parsed independently (proven facts)
  Phase         the 7 ms serial-frame phase dependence of the lost compares (statistics on hardware data)
  CompiledTimer facts read from the board package and the compiled ELF (proven facts)
  Concealment   the REAL p51_note_callback reports small lateness while a full revolution is lost (model)
  RadioModel    REAL firmware + nRF24 power-state hypotheses: which hypotheses can produce the observed matrix (model)
  Integrity     diagnostic-infrastructure findings (EPOCH gaps, missing SESSION, summary labels) on hardware data
A passing model test is NOT hardware validation.
"""
import collections
import json
import math
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
RES = HERE.parent
P51 = RES.parent
sys.path[:0] = [str(RES), str(RES / "harness")]
import r2_evidence as ev  # noqa: E402

CAP = RES / "evidence" / "R2-bind-load-rx00-20261220-231839"
ELF = P51 / "consolidated-build-r2" / "firmware.elf"
BOARD = Path(os.environ.get("P51_BOARD", "/home/claude/tc/pkg/hardware/STM32F1/1.3.1"))
GCC = os.environ.get("P51_GCC")
FRAME_P = 6999.5


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = ev.analyse(CAP)
        cls.att = [a for a in cls.d["_attempt_list"] if ev.label(a)]

    def test_framing_checksums_sequence(self):
        self.assertEqual(self.d["records"], 7287)
        self.assertEqual(self.d["rejected_lines"], [])
        self.assertEqual(self.d["sequence_issues"], [])
        self.assertEqual(len(self.d["sessions"]), 1)
        self.assertEqual([(e["epoch"], e["rx"], e["discarded"]) for e in self.d["epochs"]], [(27, 0, 0)])
        self.assertEqual(self.d["trailing_bytes"], "P,")

    def test_outcomes_and_transition_matrix(self):
        self.assertEqual(self.d["outcomes"], {"DONE-475": 1306, "DONE-200": 152, "TIMEOUT-600": 1371})
        self.assertEqual(self.d["transitions"], {
            "DONE-200->DONE-200": 20, "DONE-200->TIMEOUT-600": 132, "DONE-475->DONE-200": 66,
            "DONE-475->TIMEOUT-600": 1239, "TIMEOUT-600->DONE-200": 66, "TIMEOUT-600->DONE-475": 1305})
        self.assertEqual(self.d["alternating_transitions"], 2742)

    def test_excess_is_one_timer_revolution(self):
        self.assertEqual(self.d["excess_by_cur"]["DONE-200"], {32768: 140, 32767: 9, 32769: 3})
        others = [k for lab in ("DONE-475", "TIMEOUT-600") for k in self.d["excess_by_cur"][lab]]
        self.assertLess(max(abs(k) for k in others), 10)

    def test_every_large_gap_is_inside_a_done200_attempt(self):
        r = self.d["_records"]
        gaps = collections.Counter((a["event"], b["event"]) for a, b in zip(r, r[1:])
                                   if 20000 < b["tick"] - a["tick"] < 40000)
        self.assertEqual(gaps, {("A0_SEND", "A0_TX_DONE"): 152})

    def test_wall_clock_schedule_shift(self):
        iv = collections.Counter(b["send_tick"] - a["send_tick"] for a, b in zip(self.att, self.att[1:])
                                 if ev.label(a) == "DONE-200")
        self.assertTrue(all(48670 <= k <= 48690 for k in iv))          # 15,910 + 32,768: real time, not a label

    def test_summary_vs_raw_difference(self):
        s = json.loads((CAP / "summary.json").read_text())
        evl = (CAP / "events.jsonl").read_text().splitlines()
        self.assertEqual(self.d["records"] - len(evl), s["lines_after_capture_end"])
        self.assertEqual(s["events"]["A0_SEND"] + 2, self.d["event_counts"]["A0_SEND"])

    def test_wrap_probability_does_not_depend_on_radio_start_state(self):
        def p(prev):
            pairs = [(a, b) for a, b in zip(self.att, self.att[1:]) if ev.label(a).startswith(prev)]
            return sum(ev.label(b) == "DONE-200" for _, b in pairs) / len(pairs), len(pairs)
        pt, nt = p("TIMEOUT")
        pd, nd = p("DONE-475")
        se = math.sqrt(pt * (1 - pt) / nt + pd * (1 - pd) / nd)
        self.assertLess(abs(pt - pd) / se, 2.0)


class Phase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = ev.analyse(CAP)
        att = [a for a in d["_attempt_list"] if ev.label(a)]
        t0 = att[0]["send_tick"]
        cls.rows = [(a["send_tick"] - t0, ev.label(a) == "DONE-200") for a in att]

    def rayleigh(self, P):
        c = s = 0.0
        n = 0
        for t, w in self.rows:
            if w:
                ph = 2 * math.pi * (t % P) / P
                c += math.cos(ph); s += math.sin(ph); n += 1
        return (c * c + s * s) / n

    def test_wraps_phase_lock_to_a_7ms_source(self):
        self.assertGreater(self.rayleigh(FRAME_P), 40.0)
        # control: periods far from any alias show no locking
        self.assertLess(max(self.rayleigh(P) for P in (5000.0, 9000.0, 11000.0, 20000.0)), 10.0)

    def test_wraps_confined_to_half_the_frame_cycle(self):
        inw = [lo for lo in ((t % FRAME_P) for t, w in self.rows if w) if 1650 <= lo < 5250]
        n = sum(w for _, w in self.rows)
        self.assertGreater(len(inw) / n, 0.94)
        outside = [w for t, w in self.rows if not (1650 <= t % FRAME_P < 5250)]
        self.assertLess(sum(outside) / len(outside), 0.01)


class CompiledTimer(unittest.TestCase):
    def test_board_package_timer_configuration(self):
        src = (P51 / "buildsrc/Multiprotocol/Multiprotocol.ino").read_text()
        self.assertIn("TIMER2_BASE->PSC = 35;", src)
        self.assertIn("TIMER2_BASE->ARR = 0xFFFF;", src)
        if BOARD.is_dir():
            timer_c = (BOARD / "cores/maple/libmaple/timer.c").read_text()
            self.assertIn("timer_oc_set_mode(dev, channel, TIMER_OC_MODE_ACTIVE_ON_MATCH, 0);", timer_c)  # no OC1PE
            setup = (BOARD / "variants/generic_stm32f103c/wirish/boards_setup.cpp").read_text()
            self.assertIn("RCC_APB1_HCLK_DIV_2", setup)       # APB1 36 MHz -> timer clock x2 = 72 MHz
        self.assertEqual(65536 * (35 + 1) / 72.0, 32768.0)

    @unittest.skipUnless(GCC and ELF.exists(), "set P51_GCC to disassemble the committed R2 ELF")
    def test_compiled_loop_order(self):
        dis = subprocess.check_output([str(Path(GCC) / "arm-none-eabi-objdump"), "-d", "--no-show-raw-insn",
                                       "--start-address=0x08006fbe", "--stop-address=0x08006fe2", str(ELF)], text=True)
        ins = [l.split("\t", 1)[1].strip() for l in dis.splitlines() if re.match(r"\s+8006f[bcdef][0-9a-f]:", l)]
        text = "\n".join(ins)
        order = [text.index("str\tr2, [r3, #52]"), text.index("str\tr2, [r3, #16]"),
                 text.index("ldr\tr4, [r3, #52]"), text.index("ldr\tr3, [r3, #36]")]
        self.assertEqual(order, sorted(order))     # CCR1 store, SR clear, CCR1 read, CNT read
        self.assertIn("movw\tr2, #7773", text)      # 0x1E5D = 0x1E5F & ~CC1IF
        self.assertIn("cpsid\ti", text)


class Concealment(unittest.TestCase):
    def test_real_lateness_hook_cannot_see_a_lost_revolution(self):
        from a0sim import Params, Sim
        s = Sim(Params(startup_mode=1, cost_poll=10.83, isr_byte_us=0.5, frame_jitter_us=20, isr_jitter_us=0.3,
                       seed=5)).run(20e6)
        self.assertGreater(len(s.lost), 10)
        d = s.capture_analysis()
        late_max = max(r["c"] for r in d["_records"] if r["event"] == "LOG_TIMING")
        self.assertLess(late_max, 100)             # firmware reports < 100 us while 32,768 us were lost
        self.assertEqual(set(d["excess_by_cur"]["DONE-200"]), {32768})


class RadioModel(unittest.TestCase):
    """Which radio hypotheses can produce the hardware transition matrix (REAL firmware, model radio)."""

    def run_mode(self, mode, kind="diag", rx=0, bind=True, secs=20e6, **kw):
        from a0sim import Params, Sim
        p = dict(startup_mode=mode, kind=kind, rx=rx, bind=bind, cost_poll=10.83, isr_byte_us=0.5,
                 frame_jitter_us=20, isr_jitter_us=0.3, seed=5)
        p.update(kw)
        return Sim(Params(**p)).run(secs)

    def test_no_startup_delay_cannot_produce_timeouts(self):
        d = self.run_mode(0).capture_analysis()
        self.assertNotIn("TIMEOUT-600", d["outcomes"])

    def test_power_down_startup_reproduces_every_forbidden_transition(self):
        for mode in (1, 2):
            d = self.run_mode(mode).capture_analysis()
            allowed = {"DONE-200->DONE-200", "DONE-200->TIMEOUT-600", "DONE-475->DONE-200",
                       "DONE-475->TIMEOUT-600", "TIMEOUT-600->DONE-200", "TIMEOUT-600->DONE-475"}
            self.assertTrue(set(d["transitions"]) <= allowed, (mode, d["transitions"]))
            self.assertIn("TIMEOUT-600->DONE-475", d["transitions"])
            self.assertEqual({k.split("-")[1] for k in d["outcomes"] if k.startswith("DONE")}, {"475", "200"})

    def test_v13_source_alternates_identically(self):
        s = self.run_mode(1, kind="v13", serial=False, secs=3e6)
        listens = [st for (_, st, _, _, _) in s.events if st in (0, 2)]       # V13 enum: 0 SEND_A0, 2 LISTEN
        seq = []
        for st in listens:
            if st == 0:
                seq.append("S")
            else:
                seq[-1] = "L"
        body = "".join(seq[2:-1])
        self.assertNotIn("LL", body)
        self.assertNotIn("SS", body)

    def test_flight_discriminates_fixed_from_duration_dependent_startup(self):
        def flight_lat(mode):
            s = self.run_mode(mode, rx=7, bind=False, serial=False, secs=2e6)
            return collections.Counter(int(round(e["done"] - e["write"], -1)) for e in s.txev()[5:] if e["done"] > 0)
        self.assertTrue(any(k > 600 for k in flight_lat(1)))         # H-R1a: flight also alternates
        self.assertTrue(all(k < 520 for k in flight_lat(2)))         # H-R1b: flight never late


class Integrity(unittest.TestCase):
    def test_epoch_discards_are_counted_as_sequence_gaps(self):
        d = ev.analyse(RES / "evidence" / "R2-startup-rx07-20261220-230900")
        epochs = {e["seq"]: e["discarded"] for e in d["epochs"]}
        self.assertEqual(len(d["sequence_issues"]), 2)
        for g in d["sequence_issues"]:
            self.assertEqual(g["event"], "EPOCH")
            self.assertEqual(g["missing"], epochs[g["got"]])                 # gap == records discarded at EPOCH
        s = json.loads((RES / "evidence" / "R2-startup-rx07-20261220-230900" / "summary.json").read_text())
        self.assertEqual(s["integrity"], "corrupt_or_overflow")              # recorder misclassifies intent as loss

    def test_capture_without_session_marker(self):
        d = ev.analyse(RES / "evidence" / "R2-load-rx00-20261220-231240")
        self.assertEqual(d["sessions"], [])
        r = d["_records"]
        self.assertLess(r[3]["tick"], r[0]["tick"])                          # queued pre-reopen records follow markers

    def test_zero_loss_bind_capture_is_labelled_incomplete(self):
        s = json.loads((CAP / "summary.json").read_text())
        self.assertEqual((s["integrity"], s["data_loss"], s["tail_verified"]), ("incomplete_evidence", False, True))


if __name__ == "__main__":
    unittest.main(verbosity=2)
