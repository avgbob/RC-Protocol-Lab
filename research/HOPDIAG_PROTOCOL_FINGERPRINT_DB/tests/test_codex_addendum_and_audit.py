"""Verification tests for the Codex Implementation Research Addendum and Claude e442fa7 audit."""

from __future__ import annotations

import csv
import hashlib
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADDENDUM = ROOT / "IMPLEMENTATION_RESEARCH_ADDENDUM.md"
AUDIT = ROOT / "multi_device_discovery" / "ADVERSARIAL_AUDIT_CLAUDE_E442FA7.md"
RANKING_CSV = ROOT / "multi_device_discovery" / "CODEX_EXPERIMENT_PRIORITY_RANKING.csv"
PS_SCRIPT = ROOT / "multi_device_discovery" / "scripts" / "Run-CodexImplementationCaptures.ps1"
IMPL_VECTORS = ROOT / "validation" / "implementation_test_vectors.json"

EXPECTED_IMPL_VECTORS_SHA256 = (
    "f97d0a22898fd263e0406dec98b9622583c9dafd51d36997857af524fce52d1d"
)


def _bytewise_add_mod256(a_hex: str, b_hex: str) -> str:
    a = bytes.fromhex(a_hex)
    b = bytes.fromhex(b_hex)
    if len(a) != 3 or len(b) != 3:
        raise ValueError("Expected 3-byte hex IDs")
    return bytes((x + y) & 0xFF for x, y in zip(a, b)).hex().upper()


class TestCodexAddendumAndAudit(unittest.TestCase):
    def test_prior_implementation_vectors_untouched(self) -> None:
        actual = hashlib.sha256(IMPL_VECTORS.read_bytes()).hexdigest()
        self.assertEqual(actual, EXPECTED_IMPL_VECTORS_SHA256)

    def test_prospective_tx2_predictions_preserved(self) -> None:
        self.assertEqual(_bytewise_add_mod256("22E456", "63E1E7"), "85C53D")
        self.assertEqual(_bytewise_add_mod256("1AFD28", "FDB451"), "17B179")
        self.assertEqual(_bytewise_add_mod256("43446B", "63E1E7"), "A62552")
        self.assertEqual(_bytewise_add_mod256("43446B", "7825AB"), "BB6916")
        self.assertEqual(_bytewise_add_mod256("43446B", "FDB451"), "40F8BC")

        text = ADDENDUM.read_text(encoding="utf-8")
        for token in ("A6 25 52", "BB 69 16", "40 F8 BC", "85 C5 3D", "17 B1 79", "FD B4 51"):
            self.assertIn(token, text)

    def test_rf_active_window_silent_gap_math_invariants(self) -> None:
        t0_us = 6388.0
        period_us = 109663.8
        claude_act_us = 77259.5
        claude_sil_us = 38765.0
        t_air_us = 36 * 8 / 0.250  # 1152.0 us at 250 kbps

        # Claude's emitters.py double-counted T0: act + sil exceeds period by ~1*T0
        double_count_err = (claude_act_us + claude_sil_us) - period_us
        self.assertLess(abs(double_count_err - t0_us), 100.0)

        # Corrected burst timestamp span closes the superframe
        burst_span_us = period_us - claude_sil_us
        self.assertGreaterEqual(burst_span_us, 70000.0)
        self.assertLessEqual(burst_span_us, 71500.0)
        self.assertAlmostEqual(burst_span_us + claude_sil_us, period_us, places=6)

        # Interarrival gap > RF end-to-start silence > effective RX listen window
        rf_silence_us = claude_sil_us - t_air_us
        self.assertLess(rf_silence_us, claude_sil_us)
        self.assertGreaterEqual(rf_silence_us, 37400.0)
        self.assertLessEqual(rf_silence_us, 37800.0)
        eff_rx_window_us = rf_silence_us - 500.0
        self.assertLess(eff_rx_window_us, rf_silence_us)
        self.assertGreater(eff_rx_window_us / 5340.0, 6.5)

    def test_addendum_and_audit_required_sections_and_privacy(self) -> None:
        add_text = ADDENDUM.read_text(encoding="utf-8")
        aud_text = AUDIT.read_text(encoding="utf-8")
        combined = add_text + "\n" + aud_text
        for required in (
            "emitters.py:window_structure",
            "00 20 A0",
            "00 1F 60",
            "102.4",
            "2AROI",
            "KF606",
            "GENUINELY PREVIOUSLY UNDOCUMENTED PROTOCOL",
            EXPECTED_IMPL_VECTORS_SHA256,
        ):
            self.assertIn(required, combined)

        # Privacy check on all newly added files
        com_pat = re.compile(r"\bCOM[0-9]+\b")
        forbidden_tokens = ("/" + "workspace/", "/" + "home/box/", "C:\\" + "Users", "@" + "gmail.com")
        for path in (ADDENDUM, AUDIT, RANKING_CSV, PS_SCRIPT):
            content = path.read_text(encoding="utf-8")
            self.assertIsNone(com_pat.search(content), f"Hardcoded COM port in {path.name}")
            for tok in forbidden_tokens:
                self.assertNotIn(tok, content, f"Forbidden token {tok!r} in {path.name}")

    def test_ranking_csv_schema_and_held_out_sealed(self) -> None:
        with RANKING_CSV.open(encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        self.assertEqual(len(rows), 7)
        self.assertEqual([int(r["rank"]) for r in rows], list(range(1, 8)))
        ids = {r["experiment_id"]: r for r in rows}
        self.assertEqual(ids["E7_PAIR_TX2_RX2"]["implementation_relevance"], "IMPLEMENTATION_BLOCKING")
        self.assertEqual(ids["E6_TX2_RESTART"]["implementation_relevance"], "IMPLEMENTATION_BLOCKING")
        self.assertEqual(ids["C1_TRIM_AND_BUTTON_TAIL_MAP"]["implementation_relevance"], "IMPLEMENTATION_BLOCKING")
        self.assertEqual(ids["E10_HELDOUT_TX4_RX4"]["status"], "HELD_OUT_SEALED")
        for r in rows:
            self.assertGreaterEqual(len(r["competing_hypotheses_distinguished"].strip()), 30)

    def test_powershell_capture_script_safety(self) -> None:
        ps = PS_SCRIPT.read_text(encoding="utf-8")
        self.assertIn("[switch]$PropellersRemoved", ps)
        self.assertIn("SAFETY INTERLOCK", ps)
        self.assertIn("Invoke-MultiDeviceCapture.ps1", ps)
        self.assertNotIn("E10_HELDOUT_TX4_RX4", ps)


if __name__ == "__main__":
    unittest.main()
