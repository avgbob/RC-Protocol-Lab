// P51_timing_instr.h: instrumented timing build (compile-time option P51_TIMING_INSTR).
// Takeover Milestone D, IV D-10. The SAME file is placed in the R2, TFIX1 and USBCTL2 source trees, so the three
// instrumented images carry identical probes. With P51_TIMING_INSTR undefined this file is not included and every
// hook macro is empty: each uninstrumented image must stay byte-identical to its reference (asserted by the build).
//
// Clock: Cortex-M3 DWT CYCCNT at 72 MHz (13.9 ns per count). 32-bit, wraps every 59.65 s. Every interval here is
// measured as an unsigned difference of two reads and is far below that (service calls, ISRs, callback gaps), so
// wrap is harmless. TCNT1/OCR1A (TIMER2 CNT/CCR1) count 0.5 us ticks, 16-bit.
//
// Probes only store into RAM counters (a few loads/stores each). No formatting, no USB, no blocking anywhere a probe
// runs. The counters are emitted by the existing once-per-second logger report as five extra records (TI_*), from
// p51_service_body(), i.e. in the main loop's guarded idle time like every other record.
//
// What is measured, and where:
//   service wall cycles       p51_service() entry..exit            per-window max, call count
//   service exclusive cycles  wall minus USART2 ISR cycles inside  per-window max (other ISRs NOT subtracted: USB LP,
//                                                                   TIMER3 end-of-frame and SysTick stay in "exclusive")
//   callback margin           (int16)(OCR1A - TCNT1) at p51_service() exit, i.e. time left before the next RF
//                             callback deadline when the service call returns: per-window min, count < 100 us,
//                             count < 0 (deadline already passed)
//   USART2 RX ISR             wrapper around the sketch's __irq_usart2 body   per-window total, max, count
//   callback gap              DWT between consecutive p51_note_callback() calls (immediately before each RF callback),
//                             skipping the first callback after a protocol init. Gaps >= 30 ms are counted: no SGF22/F35
//                             period is longer than 15.91 ms, so such a gap is a late or lost compare (a lost TIMER2
//                             revolution adds 32.768 ms). First such event: its gap and CNT/CCR1 are recorded.
//   probe overhead            two back-to-back CYCCNT reads at enable, reported every second (TI_INFO)
#ifndef P51_TIMING_INSTR_H
#define P51_TIMING_INSTR_H

#define P51TI_DEMCR   (*(volatile uint32_t *)0xE000EDFCu)
#define P51TI_DWTCTRL (*(volatile uint32_t *)0xE0001000u)
#define P51TI_CYCCNT  (*(volatile uint32_t *)0xE0001004u)
#define P51TI_VERSION 1u
#define P51TI_LONG_GAP_CYC (72000u * 30u)      // 30 ms

struct P51_TiWindow {
	uint32_t svc_wall_max, svc_excl_max, svc_calls;
	int32_t margin_min; uint32_t margin_lt100, margin_neg;
	uint32_t isr_w, isr_max, isr_n;
	uint32_t gap_max_cyc, gap_long_n, gap_first_cyc, gap_first_regs;
};
struct P51_TimingInstr {
	bool on;
	uint32_t probe_cyc;                        // cost of one CYCCNT read pair (measured at enable)
	volatile uint32_t isr_run;                 // USART2 ISR cycles since enable (never reset)
	uint32_t svc_t0, svc_isr0;                 // service call in progress
	uint32_t cb_prev;                          // previous callback (DWT)
	P51_TiWindow w;                            // live window
	P51_TiWindow snap;                         // frozen at the LOG_TIMING record; emitted by phases 4..8
};
static P51_TimingInstr p51ti;

static void p51ti_window_reset(P51_TiWindow &w)
{
	memset(&w, 0, sizeof w);
	w.margin_min = 0x7FFFFFFF;
}

// Called where LOG_TIMING samples and resets its own maxima, so the TI_ window is the same interval as
// LOG_TIMING/LOG_COUNTS, windows are contiguous, and nothing measured while the report is emitted is lost.
// USART2 fields are written by the ISR: the copy runs with interrupts masked (about 15 words).
static void p51ti_snapshot()
{
	noInterrupts();
	p51ti.snap = p51ti.w;
	p51ti_window_reset(p51ti.w);
	interrupts();
}

static void p51ti_enable()
{
	P51TI_DEMCR |= (1u << 24);                  // TRCENA
	P51TI_DWTCTRL |= 1u;                        // CYCCNTENA
	const uint32_t a = P51TI_CYCCNT; const uint32_t b = P51TI_CYCCNT;
	p51ti.probe_cyc = b - a;
	p51ti_window_reset(p51ti.w); p51ti_window_reset(p51ti.snap);
	p51ti.on = true;
}

// --- hooks (called from the sketch; each is a handful of instructions)
static inline void p51ti_svc_begin()
{
	if(!p51ti.on) p51ti_enable();
	p51ti.svc_isr0 = p51ti.isr_run;
	p51ti.svc_t0 = P51TI_CYCCNT;
}

static inline void p51ti_svc_end()
{
	const uint32_t t1 = P51TI_CYCCNT;
	const int16_t margin = (int16_t)(uint16_t)(OCR1A - TCNT1);   // ticks (0.5 us) left before the RF deadline
	const uint32_t wall = t1 - p51ti.svc_t0;
	const uint32_t isr = p51ti.isr_run - p51ti.svc_isr0;
	const uint32_t excl = wall > isr ? wall - isr : 0;
	++p51ti.w.svc_calls;
	if(wall > p51ti.w.svc_wall_max) p51ti.w.svc_wall_max = wall;
	if(excl > p51ti.w.svc_excl_max) p51ti.w.svc_excl_max = excl;
	if(margin < p51ti.w.margin_min) p51ti.w.margin_min = margin;
	if(margin < 200) ++p51ti.w.margin_lt100;
	if(margin < 0) ++p51ti.w.margin_neg;
}

static inline void p51ti_callback(uint8_t skip)
{
	if(!p51ti.on) return;
	const uint32_t now = P51TI_CYCCNT;
	if(!skip && p51ti.cb_prev)
	{
		const uint32_t gap = now - p51ti.cb_prev;
		if(gap > p51ti.w.gap_max_cyc) p51ti.w.gap_max_cyc = gap;
		if(gap >= P51TI_LONG_GAP_CYC)
		{
			if(!p51ti.w.gap_long_n) { p51ti.w.gap_first_cyc = gap; p51ti.w.gap_first_regs = ((uint32_t)(uint16_t)TCNT1 << 16) | (uint16_t)OCR1A; }
			++p51ti.w.gap_long_n;
		}
	}
	p51ti.cb_prev = now;
}

// USART2 RX ISR wrapper: the sketch's handler body is renamed p51ti_usart2_body (see the hook in Multiprotocol.ino).
#undef __irq_usart2
void p51ti_usart2_body();   // the sketch handler, renamed (C++ linkage)
extern "C" void __irq_usart2(void)
{
	const uint32_t a = P51TI_CYCCNT;
	p51ti_usart2_body();
	const uint32_t d = P51TI_CYCCNT - a;
	p51ti.isr_run += d; p51ti.w.isr_w += d; ++p51ti.w.isr_n;
	if(d > p51ti.w.isr_max) p51ti.w.isr_max = d;
}

// Report: phases 4..8 of the once-per-second logger report, after LOG_TIMING (2) and LOG_COUNTS (3), from the
// snapshot taken at LOG_TIMING (same interval as LOG_TIMING's service_max/late_max).
// Record fields (a, b, c; raw[] where noted). Cycle values are DWT counts at 72 MHz.
//   TI_SVC     a wall max cyc            b exclusive max cyc         c service calls
//   TI_MARGIN  a min margin ticks (int32; 0.5 us; 0x7FFFFFFF = no call)   b calls with < 100 us left   c calls with < 0
//   TI_ISR     a USART2 cycles in window b USART2 max cyc            c USART2 invocations
//   TI_CB      a gaps >= 30 ms           b max gap cyc               c first long gap cyc; raw[0..3] CNT,CCR1 then
//   TI_INFO    a probe overhead cyc      b core clock Hz (72e6)      c instrumentation version
static void p51ti_report(P51_Record &r, uint16_t seq)
{
	r.tick = micros(); r.seq = seq; r.raw_len = 0;
	switch(p51_report_phase)
	{
		case 4: r.event = P51_TI_SVC;    r.a = p51ti.snap.svc_wall_max; r.b = p51ti.snap.svc_excl_max; r.c = p51ti.snap.svc_calls; break;
		case 5: r.event = P51_TI_MARGIN; r.a = (uint32_t)p51ti.snap.margin_min; r.b = p51ti.snap.margin_lt100; r.c = p51ti.snap.margin_neg; break;
		case 6: r.event = P51_TI_ISR;    r.a = p51ti.snap.isr_w; r.b = p51ti.snap.isr_max; r.c = p51ti.snap.isr_n; break;
		case 7: r.event = P51_TI_CB;     r.a = p51ti.snap.gap_long_n; r.b = p51ti.snap.gap_max_cyc; r.c = p51ti.snap.gap_first_cyc;
		        r.raw_len = 4; r.raw[0] = p51ti.snap.gap_first_regs >> 24; r.raw[1] = p51ti.snap.gap_first_regs >> 16;
		        r.raw[2] = p51ti.snap.gap_first_regs >> 8; r.raw[3] = p51ti.snap.gap_first_regs; break;
		default: r.event = P51_TI_INFO;  r.a = p51ti.probe_cyc; r.b = 72000000u; r.c = P51TI_VERSION; break;
	}
	if(p51_report_phase >= 8) p51_report_phase = 0;
	else ++p51_report_phase;
}

#endif
