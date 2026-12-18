"""Unit tests for guided capture analysis, safety filtering, planners, and adversarial guards."""

from __future__ import annotations

import unittest

from hopdiag_discovery.frequency import generate_row_rule_hypotheses
from hopdiag_discovery.guided_capture import GuidedCaptureSegment, analyze_guided_capture
from hopdiag_discovery.models import (
    ExperimentCost,
    ExperimentOutcome,
    ExperimentSpec,
    Hypothesis,
    PacketRecord,
    PlannerStatus,
)
from hopdiag_discovery.planner import (
    EntropyInfoGainPlanner,
    MinimaxSeparationPlanner,
    is_experiment_safe_and_supported,
    run_planner_loop,
)
from hopdiag_discovery.benchmark import DeterministicOracle


class TestGuidedCaptureAndPlanners(unittest.TestCase):
    def test_guided_capture_detectors_and_rx_distinction(self) -> None:
        # Packet layout: [seq, thr, rud, ele, ail, mode, checksum_sum8]
        def mk_pkt(i: int, thr: int, rud: int, ele: int, ail: int, mode: int, crc_ok: bool = True) -> PacketRecord:
            body = bytes([i & 0xFF, thr, rud, ele, ail, mode])
            chk = sum(body) & 0xFF
            return PacketRecord(i * 4000, 24, b"\x55\x08\x00\x92\x14", body + bytes([chk]), "TX", i & 3, crc_ok)

        base_seg = GuidedCaptureSegment(
            instruction="center_all_sticks",
            packets=tuple(mk_pkt(i, 0, 128, 128, 128, 0x10) for i in range(20)),
        )
        # Aileron sweep with stable endpoints + tiny extraneous rudder jitter (128->130)
        ail_vals = [128] * 4 + [10] * 5 + [128] * 3 + [245] * 5 + [128] * 3
        ail_seg = GuidedCaptureSegment(
            instruction="move_aileron_lr",
            packets=tuple(mk_pkt(i, 0, 128 + (i % 3), 128, ail_vals[i], 0x10) for i in range(20)),
            rx_servo_or_output_confirmed=False,
        )
        # Low-quality segment (too few packets)
        bad_seg = GuidedCaptureSegment(
            instruction="move_elevator_ud",
            packets=tuple(mk_pkt(i, 0, 128, 200, 128, 0x10) for i in range(4)),
        )

        findings = {f.instruction: f for f in analyze_guided_capture(base_seg, [ail_seg, bad_seg])}
        f_ail = findings["move_aileron_lr"]
        self.assertTrue(f_ail.valid_movement)
        self.assertEqual(f_ail.primary_bytes, (4,))
        self.assertIn(2, f_ail.extraneous_movement_bytes)
        self.assertIn(0, f_ail.unrelated_counter_bytes)
        self.assertIn(6, f_ail.derived_checksum_bytes)
        self.assertTrue(f_ail.tx_output_changed)
        self.assertFalse(f_ail.rx_acceptance_confirmed)
        self.assertEqual(f_ail.verdict, "TX_FIELD_MAPPED_RX_UNCONFIRMED")

        self.assertEqual(findings["move_elevator_ud"].verdict, "INSUFFICIENT_QUALITY")

    def test_safety_and_capability_filter(self) -> None:
        unsafe = ExperimentSpec("e1", "flight", "Flight test", {}, ExperimentCost(), safety_tags=("flight_test",))
        ok, reason = is_experiment_safe_and_supported(unsafe, {"controlled_tx_emulation"})
        self.assertFalse(ok)
        self.assertIn("flight_test", reason or "")

        missing_cap = ExperimentSpec("e2", "spi", "SPI sniff", {}, ExperimentCost(), required_capabilities=("spi_sniffer",))
        ok2, reason2 = is_experiment_safe_and_supported(missing_cap, {"controlled_tx_emulation"})
        self.assertFalse(ok2)
        self.assertIn("spi_sniffer", reason2 or "")

    def test_minimax_misspecification_and_abstention(self) -> None:
        raw = generate_row_rule_hypotheses(3, 5)
        hyps = [
            Hypothesis(r.rule_id, "row", r.description, {}, lambda e, rule=r: (rule.predict_row(e.parameters["id_bytes"]),))
            for r in raw
        ]
        # Misspecification: true rule outside unweighted-sum space
        probes = [
            ExperimentSpec(f"p{i}", "row", f"probe {i}", {"id_bytes": idb}, ExperimentCost(30, 1, 1, 1, 1.0))
            for i, idb in enumerate([[0x08, 0x00, 0x92], [0x08, 0x02, 0xF7], [0x88, 0x00, 0x92], [0x11, 0x22, 0x33]])
        ]
        p = MinimaxSeparationPlanner(hyps, probes, set())
        oracle = DeterministicOracle(lambda e: ((3 * e.parameters["id_bytes"][0] + 1) & 0xFF) % 5, set())
        res = run_planner_loop(p, oracle)
        self.assertEqual(res["terminal_status"], PlannerStatus.MODEL_MISSPECIFICATION.value)
        self.assertEqual(res["surviving_hypotheses"], [])

        # Abstention: only id1=00 probes available -> cannot separate id0+id2 from id0+id1+id2
        probes_zero = [
            ExperimentSpec(f"z{i}", "row", f"z {i}", {"id_bytes": idb}, ExperimentCost(30, 1, 1, 1, 1.0))
            for i, idb in enumerate([[0x08, 0x00, 0x92], [0x88, 0x00, 0x92], [0x2F, 0x00, 0x3D]])
        ]
        p2 = MinimaxSeparationPlanner(hyps, probes_zero, set())
        oracle2 = DeterministicOracle(lambda e: (sum(e.parameters["id_bytes"]) & 0xFF) % 5, set())
        res2 = run_planner_loop(p2, oracle2)
        self.assertEqual(res2["terminal_status"], PlannerStatus.ABSTAIN_UNRESOLVABLE.value)
        self.assertGreater(len(res2["surviving_hypotheses"]), 1)

    def test_entropy_planner_warns_when_uncalibrated(self) -> None:
        raw = generate_row_rule_hypotheses(3, 5)
        hyps = [
            Hypothesis(r.rule_id, "row", r.description, {}, lambda e, rule=r: (rule.predict_row(e.parameters["id_bytes"]),))
            for r in raw
        ]
        probes = [ExperimentSpec("p1", "row", "p1", {"id_bytes": [0x08, 0x02, 0xF7]}, ExperimentCost())]
        p = EntropyInfoGainPlanner(hyps, probes, set())
        step = p.propose_next()
        self.assertTrue(any("Calibrated priors unavailable" in w for w in step.warnings))


if __name__ == "__main__":
    unittest.main()
