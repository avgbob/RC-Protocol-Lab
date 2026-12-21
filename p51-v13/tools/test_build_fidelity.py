#!/usr/bin/env python3
"""Build-fidelity regression tests (R2).

These tests inspect what is COMPILED, never the buildsrc text on its own:
  * the generated translation unit (amalgamated.cpp) from build_manual.amalgamate(),
  * the compiler-preprocessed translation unit (g++ -E),
  * the linked protocol table (multi_protocols[]) in firmware.elf and in the flashable image.

    python3 tools/test_build_fidelity.py                    # translation-unit and artifact tests
    P51_BOARD=<STM32F1/1.3.1> P51_GCC=<xpack/bin> python3 tools/test_build_fidelity.py   # + compiled builds

Background: images 7298e090 (80a675f), 0d42c629 (35b400c) and 6673e126 (c060cb7) were built with a splice
that compiled only loop() and the SGF22 section from buildsrc; Multi_Protos.ino (SGF22 OPTION_OPTION) came
from the stock template.  See consolidated-build-r2/BUILD_FIDELITY_AUDIT.md.
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tools"))
import build_manual as recipe            # noqa: E402
import audit_source_fidelity as audit    # noqa: E402
import inspect_protocol_table as table   # noqa: E402

SRC = HERE / "buildsrc/Multiprotocol"
R2_DIR = HERE / "consolidated-build-r2"
R2_BIN = R2_DIR / "P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin"
HISTORICAL_BIN = HERE / "consolidated-build/P51_BENCH_CONSOLIDATED_UNVALIDATED_AETR.bin"
HISTORICAL_SHA = "6673e126ed3175ab02c5cb82317fc8a7ddda7a2206071983abcf265d5b126df6"
SGF22_ENTRY = re.compile(r"\{PROTO_SGF22,\s*STR_SGF22,\s*STR_SUBTYPE_SGF22,\s*6,\s*(OPTION_\w+)")
BOARD, GCC = os.environ.get("P51_BOARD"), os.environ.get("P51_GCC")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def section(cpp, name):
    marks = list(recipe.SECTION.finditer(cpp))
    for i, m in enumerate(marks):
        if m["name"] == name:
            end = marks[i + 1].start() if i + 1 < len(marks) else len(cpp)
            return m.end() + 1, end
    raise KeyError(name)


class TranslationUnit(unittest.TestCase):
    """The generated amalgamation is checked file by file against buildsrc."""

    @classmethod
    def setUpClass(cls):
        cls.cpp = recipe.amalgamate()
        cls.legacy = recipe.amalgamate_legacy()

    def test_every_buildsrc_ino_compiled_verbatim(self):
        rows = audit.audit(self.cpp, SRC)
        self.assertEqual(len(rows), len(list(SRC.glob("*.ino"))))
        self.assertEqual([r for r in rows if r["status"] != "verbatim"], [])

    def test_sgf22_metadata_in_generated_translation_unit(self):
        a, b = section(self.cpp, "Multi_Protos.ino")
        body = self.cpp[a:b]
        diag = body.index("#ifdef P51_DIAG_USB\n\t\t{PROTO_SGF22")
        options = SGF22_ENTRY.findall(body[diag:diag + 400])
        self.assertEqual(options, ["OPTION_OPTION", "OPTION_NONE"])     # diagnostic branch, then production #else

    def test_legacy_splice_is_detected_as_unfaithful(self):
        rows = {r["file"]: r for r in audit.audit(self.legacy, SRC) if r["status"] != "verbatim"}
        self.assertEqual({k: v["status"] for k, v in rows.items()}, {
            "Multi_Protos.ino": "STALE", "Redpine_cc2500.ino": "STALE", "SGF22_nrf24l01.ino": "MISATTRIBUTED",
            "SHENQI2_nrf24l01.ino": "MISSING", "SHENQI_nrf24l01.ino": "MISSING", "SLT_ccnrf.ino": "MISSING"})
        self.assertFalse(recipe.verify_translation_unit(self.legacy)["faithful"])

    def test_gate_detects_a_one_character_change_in_any_radio_or_protocol_section(self):
        for name in ("XN297_EMU.ino", "NRF24l01_SPI.ino", "SGF22_nrf24l01.ino", "Multi_Protos.ino",
                     "Multiprotocol.ino", "Telemetry.ino", "Convert.ino"):
            a, b = section(self.cpp, name)
            k = a + (b - a) * 2 // 3
            while self.cpp[k] in " \t\n":
                k += 1
            mutated = self.cpp[:k] + ("X" if self.cpp[k] != "X" else "Y") + self.cpp[k + 1:]
            with self.subTest(name=name):
                self.assertEqual(recipe.verify_translation_unit(mutated)["mismatched"], [name])

    def test_gate_rejects_code_smuggled_into_the_prototype_block(self):
        a, b = section(self.cpp, "Multiprotocol.ino")
        body = self.cpp[a:b]
        at = body.index("\nvoid setup();\n") + len("\nvoid setup();\n")
        mutated = self.cpp[:a] + body[:at] + "int smuggled = 1;\n" + body[at:] + self.cpp[b:]
        with self.assertRaises(SystemExit):
            recipe.verify_translation_unit(mutated)

    def test_gate_rejects_missing_and_duplicated_sections(self):
        a, b = section(self.cpp, "XN297_EMU.ino")
        marker_start = self.cpp.rindex("#line 1 ", 0, a)
        dropped = self.cpp[:marker_start] + self.cpp[b:]
        self.assertEqual(recipe.verify_translation_unit(dropped)["missing"], ["XN297_EMU.ino"])
        doubled = self.cpp + self.cpp[marker_start:b]
        self.assertEqual(recipe.verify_translation_unit(doubled)["duplicated"], ["XN297_EMU.ino"])


class HistoricalArtifact(unittest.TestCase):
    """The hardware-tested image is preserved unchanged and decodes as the known defect."""

    def test_historical_image_preserved_and_known_defective(self):
        self.assertEqual(sha(HISTORICAL_BIN), HISTORICAL_SHA)
        self.assertEqual(table.decode_bin(HISTORICAL_BIN)["optionName"], "OPTION_NONE")


@unittest.skipUnless(R2_BIN.exists(), "R2 image not committed yet (source commit precedes artifact commit)")
class R2Artifact(unittest.TestCase):
    """The flashable R2 image is decoded directly (no ELF needed)."""

    def test_r2_image_advertises_option_field(self):
        self.assertEqual(sha(R2_BIN), (R2_DIR / "EXPECTED_SHA256.txt").read_text().split()[0])
        entry = table.decode_bin(R2_BIN)
        self.assertEqual((entry["protocol"], entry["nbrSubProto"], entry["optionName"]), (97, 6, "OPTION_OPTION"))

    def test_r2_differs_from_historical_only_in_the_sgf22_option_nibble(self):
        old, new = HISTORICAL_BIN.read_bytes(), R2_BIN.read_bytes()
        self.assertEqual(len(old), len(new))
        diff = [i for i in range(len(old)) if old[i] != new[i]]
        entry = table.decode_bin(R2_BIN)
        self.assertEqual(diff, [entry["offset"] + 9])
        self.assertEqual((old[diff[0]], new[diff[0]]), (0x06, 0x16))


@unittest.skipUnless(BOARD and GCC, "set P51_BOARD and P51_GCC to run compiled-build tests")
class CompiledBuilds(unittest.TestCase):
    """Real builds with the pinned toolchain; the protocol table is read from the linked ELF."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="p51fid-"))
        prod_src = cls.tmp / "prodsrc"
        shutil.copytree(SRC, prod_src)
        cfg = prod_src / "_MyConfig.h"
        text = cfg.read_text()
        assert "\n#define P51_DIAG_USB\n" in text
        cfg.write_text(text.replace("\n#define P51_DIAG_USB\n", "\n"))
        cls.builds = {}
        for key, extra in (("diag", []), ("legacy", ["--legacy-amalgamation"]), ("prod", ["--src", str(prod_src)])):
            out = cls.tmp / key
            subprocess.run([sys.executable, str(HERE / "build_bench_reproducible.py"), "--board", BOARD, "--gcc", GCC,
                            "--out", str(out), "--name", "image.bin", "--label", "TEST ONLY", *extra],
                           check=True, stdout=subprocess.DEVNULL)
            cls.builds[key] = out

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def elf_entry(self, key):
        out = self.builds[key]
        rows = table.decode(out / "firmware.elf", out / "image.bin", GCC)
        return next(r for r in rows if r["init"] == "SGF22_init()")

    def test_diagnostic_build_table_advertises_option(self):
        self.assertEqual(self.elf_entry("diag")["optionName"], "OPTION_OPTION")
        self.assertEqual(table.decode_bin(self.builds["diag"] / "image.bin")["optionName"], "OPTION_OPTION")

    def test_diagnostic_preprocessed_unit_has_option(self):
        ii = (self.builds["diag"] / "preprocessed.ii").read_text()
        self.assertEqual(SGF22_ENTRY.findall(ii), ["OPTION_OPTION"])

    def test_production_configuration_keeps_option_none(self):
        self.assertEqual(self.elf_entry("prod")["optionName"], "OPTION_NONE")
        ii = (self.builds["prod"] / "preprocessed.ii").read_text()
        self.assertEqual(SGF22_ENTRY.findall(ii), ["OPTION_NONE"])
        self.assertNotIn("p51_service", ii)

    @unittest.skipUnless(R2_BIN.exists(), "R2 image not committed yet")
    def test_diagnostic_build_is_the_committed_r2_image(self):
        self.assertEqual(sha(self.builds["diag"] / "image.bin"), sha(R2_BIN))

    def test_legacy_mode_reproduces_historical_image(self):
        self.assertEqual(sha(self.builds["legacy"] / "image.bin"), HISTORICAL_SHA)
        self.assertEqual(self.elf_entry("legacy")["optionName"], "OPTION_NONE")

    def test_no_instruction_changes_between_historical_and_r2(self):
        dis = {}
        for key in ("diag", "legacy"):
            text = subprocess.check_output([str(Path(GCC) / "arm-none-eabi-objdump"), "-d",
                                            str(self.builds[key] / "firmware.elf")], text=True)
            dis[key] = text.split("\n", 2)[2]          # drop the file-name header line
        self.assertEqual(dis["diag"], dis["legacy"])
        ii = {k: [l for l in (self.builds[k] / "preprocessed.ii").read_text().split("\n")
                  if l.strip() and not l.startswith("#")] for k in ("diag", "legacy")}
        changed = [(a, b) for a, b in zip(ii["legacy"], ii["diag"]) if a != b]
        self.assertEqual(len(ii["legacy"]), len(ii["diag"]))
        self.assertEqual(len(changed), 1)
        self.assertIn("OPTION_NONE", changed[0][0])
        self.assertIn("OPTION_OPTION", changed[0][1])


if __name__ == "__main__":
    unittest.main(verbosity=2)
