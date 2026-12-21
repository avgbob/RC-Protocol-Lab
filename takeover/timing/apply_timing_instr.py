#!/usr/bin/env python3
"""Apply the P51_TIMING_INSTR hooks identically to the R2, TFIX1 and USBCTL2 source trees.

Every insertion is inside #ifdef P51_TIMING_INSTR, or is a hook macro that expands to nothing (or to the original
literal) when the option is off, so each tree's uninstrumented image must stay byte-identical to its reference.
fw/build_variants.py asserts that. Each anchor must occur exactly once, or nothing is written.
    python3 takeover/timing/apply_timing_instr.py [--check]"""
import shutil, sys
from pathlib import Path

LAB = Path(__file__).resolve().parents[2]
HEADER = Path(__file__).resolve().parent / "P51_timing_instr.h"
TREES = [LAB / "p51-v13/buildsrc/Multiprotocol", LAB / "hopdiag-usb-audit/fw/timerfix-src/Multiprotocol",
         LAB / "hopdiag-usb-audit/fw/control-src/Multiprotocol"]
MARK = "P51_TIMING_INSTR"

# Below Arduino's generated prototype block (build_manual.py requires the lines above it to stay unchanged).
MULTI = [("""//Serial RX
#ifdef ENABLE_SERIAL
	#ifdef ORANGE_TX
		ISR(USARTC0_RXC_vect)""", """//Serial RX
#ifdef P51_TIMING_INSTR
	#define __irq_usart2 p51ti_usart2_body	// instrumented build: P51_timing_instr.h wraps this handler
#endif
#ifdef ENABLE_SERIAL
	#ifdef ORANGE_TX
		ISR(USARTC0_RXC_vect)""")]

SGF22 = [
 ('''	P51_OFF_TIMING, P51_OFF_COUNTS, P51_A1_TX_LATCHED
''', '''	P51_OFF_TIMING, P51_OFF_COUNTS, P51_A1_TX_LATCHED
#ifdef P51_TIMING_INSTR
	, P51_TI_SVC, P51_TI_MARGIN, P51_TI_ISR, P51_TI_CB, P51_TI_INFO
#endif
'''),
 ('''	"OFF_TIMING", "OFF_COUNTS", "A1_TX_LATCHED"
''', '''	"OFF_TIMING", "OFF_COUNTS", "A1_TX_LATCHED"
#ifdef P51_TIMING_INSTR
	, "TI_SVC", "TI_MARGIN", "TI_ISR", "TI_CB", "TI_INFO"
#endif
'''),
 ('''void p51_note_callback(uint16_t late_ticks)
{
''', '''#ifdef P51_TIMING_INSTR
#include "P51_timing_instr.h"
#define P51TI_SVC_BEGIN() p51ti_svc_begin()
#define P51TI_SVC_END() p51ti_svc_end()
#define P51TI_CALLBACK(skip) p51ti_callback(skip)
#define P51TI_AFTER_COUNTS 4
#define P51TI_SNAPSHOT() p51ti_snapshot()
#else
#define P51TI_SVC_BEGIN()
#define P51TI_SVC_END()
#define P51TI_CALLBACK(skip)
#define P51TI_AFTER_COUNTS 0
#define P51TI_SNAPSHOT()
#endif
void p51_note_callback(uint16_t late_ticks)
{
	P51TI_CALLBACK(p51_skip_late);
'''),
 ('''	const uint16_t t0 = TCNT1;
''', '''	const uint16_t t0 = TCNT1;
	P51TI_SVC_BEGIN();
'''),
 ('''	const uint16_t us = (uint16_t)(TCNT1 - t0) >> 1;''', '''	P51TI_SVC_END();
	const uint16_t us = (uint16_t)(TCNT1 - t0) >> 1;'''),
 ('''			if(p51_report_phase == 2)
''', '''#ifdef P51_TIMING_INSTR
			if(p51_report_phase >= 4) p51ti_report(r, next_seq);
			else
#endif
			if(p51_report_phase == 2)
'''),
 ('''				p51_w.service_max_us = 0; p51_w.late_max_us = 0;   // maxima are per report interval
''', '''				p51_w.service_max_us = 0; p51_w.late_max_us = 0;   // maxima are per report interval
				P51TI_SNAPSHOT();
'''),
 ('''				r.raw[5] = p51_epoch;
				p51_report_phase = 0;''', '''				r.raw[5] = p51_epoch;
				p51_report_phase = P51TI_AFTER_COUNTS;'''),
]


def patch(path, edits, check):
    t = path.read_text()
    if MARK in t:
        return "already"
    for a, _ in edits:
        if t.count(a) != 1:
            raise SystemExit(f"{path}: anchor found {t.count(a)} times: {a[:50]!r}")
    for a, b in edits:
        t = t.replace(a, b)
    if not check:
        path.write_text(t)
    return "patched"


def main():
    check = "--check" in sys.argv
    for tree in TREES:
        r1 = patch(tree / "Multiprotocol.ino", MULTI, check)
        r2 = patch(tree / "SGF22_nrf24l01.ino", SGF22, check)
        if not check:
            shutil.copyfile(HEADER, tree / "P51_timing_instr.h")
        print(f"{tree.relative_to(LAB)}: Multiprotocol.ino {r1}, SGF22_nrf24l01.ino {r2}")


if __name__ == "__main__":
    main()
