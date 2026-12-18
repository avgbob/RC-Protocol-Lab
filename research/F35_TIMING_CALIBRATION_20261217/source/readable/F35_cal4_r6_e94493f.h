// =====================================================================================================================
// F35 V13 physical RF timing calibration console "f35cal 4": BENCH-ONLY DIAGNOSTIC FIRMWARE.
// Not flight firmware. Keep the EDF/motor physically disconnected. Packaged separately from V11, V12 and V13.
//
// Built on the V13 F35 driver (identity-dependent traversal) and the f35cal 3 console used for the 14 Dec W520
// calibration: native USB CDC, all USB work in the idle part of a slot with a time budget, parameters validated and
// applied at the next SEND, validated defaults restored on K, on host loss (DTR ~1 s) and on heartbeat loss (~3 s).
// The STM32 keeps all real-time RF scheduling; the host only configures runs and collects results.
//
// Defaults are V13 production: first flight TX check W=520 us, fallback polls P=95 us up to D=600 us, RX window
// R=700 us, period 3,970 us, V13 traversal, radio powered down after LISTEN, telemetry on, bind first poll 125 us,
// bind poll 25 us. With defaults the RF schedule is the production schedule; only instrumentation is added.
//
// What is measured (MCU-side timer readings; the nRF24L01 has no over-the-air timestamps, so every time below is the
// moment the MCU observed a register state or finished an SPI command, not an RF event):
//   det   TX command (SEND callback entry) -> TX_DS first observed, by start state x first/second packet of the dwell
//   ws    first-check success per scheduled W (per-slot W sweep: completion CDF with one SPI read per slot)
//   turn  duration of the RX_EN command (STATUS clear, RX flush, CONFIG write) after TX_DS was seen
//   pr    RX_DR probe: one extra STATUS read per slot at a cycling offset; CDF of "reply already in the FIFO" vs time
//         since SEND, conditioned on a valid reply at the end of the window
//   cb    callback execution time: SEND (first/second packet), WAIT_TX poll, LISTEN (console time excluded), console
//   rfch  RF_CH write duration (first packet of each dwell only)
//   late  callback start minus programmed deadline: SEND, POLL, LISTEN
//   per   SEND-to-SEND interval minus the scheduled period
//   sch   main-loop scheduler: short-callback path, deadlines within 4 us of "now" (diff==0 race exposure), forced
//         updates, updates inside the wait, updates that overran the deadline, waits > 30 ms (timer-wrap stalls)
//   acq   acquisition (A0) loop with the bind poll constants: detection, polls, poll lateness, A0 period
// =====================================================================================================================
#ifndef SERIAL_USB
	#error "F35_CAL4 needs the Native USB Debugging build (SERIAL_USB)"
#endif
extern "C" uint32 usb_cdcacm_tx(const uint8* buf, uint32 len);
extern "C" uint32 usb_cdcacm_rx(uint8* buf, uint32 len);
extern "C" uint32 usb_cdcacm_data_available(void);
#include <stdarg.h>
#ifndef F35C_HOST
	#include <libmaple/adc.h>
#endif

#define F35C_VERSION        "f35cal 4"
#define F35C_CAPS           "cal4"
#ifndef F35C_SRC
	#define F35C_SRC        "unknown"   // set by the build script: source commit
#endif
#ifndef F35C_BUILD
	#define F35C_BUILD      "unknown"   // set by the build script: build label
#endif
#define F35C_DISC_SLOTS     250         // ~1 s without a host (DTR low) while experimental: stop, restore defaults
#define F35C_HB_SLOTS       756         // ~3 s without a command line while experimental: same
#define F35C_MAX_RUN        60000       // slots (flight) or A0 attempts (acquisition); uint16 histogram bins never wrap
#define F35C_GUARD_US       700         // D + R + guard <= shortest period: LISTEN, power state and console time
#define F35C_IDLE_MIN_US    1200        // console runs only with this much time left before the next SEND deadline
#define F35C_LINE           112
#define F35C_DET_O          400         // det histogram: 100 bins of 2 us from 400 us
#define F35C_DET_N          100
#define F35C_PR_O           500         // probe histogram: 10 us bins from 500 us after SEND
#define F35C_PR_N           144
#define F35C_PR_MIN         80          // probe offset after the RX_EN command, us (keeps the callback deadline >= 40 us ahead)
#define F35C_ACQ_PERIOD     SGF22_F35_BIND_PERIOD
#define F35C_BIND_TRIES     3800        // ~60 s of A0 attempts for an identity bind, then the previous identity is restored
// gated throttle step that completes the aircraft's binding (as HOPDIAG 3.3 INIT AUTO): bench only, motors physically
// disconnected (host confirmation 'X', valid 30 s), radio throttle at minimum, nothing else running. The module sends
// throttle byte 30 (~12 %) for 600 ms, then the radio throttle again. Never above byte 51 (20 %).
#define F35C_INIT_CAP       51
#define F35C_INIT_THR       30
#define F35C_INIT_MS        600
#define F35C_MOTORS_MS      30000
static_assert(F35C_INIT_THR <= F35C_INIT_CAP, "init throttle above its cap");

// ---- parameters ------------------------------------------------------------------------------------------------------
struct F35C_par_t { uint16_t W, P, D, R, F, J; uint8_t T, O, K, E, G, L, V, U, I, C; };
static const F35C_par_t F35C_DEF = { F35_FLIGHT_FIRST_POLL_US, F35_FLIGHT_POLL_US, F35_TX_TIMEOUT_US, F35_RX_WINDOW_US,
                                     F35_FIRST_POLL_US, F35_POLL_US, 0, 0, 0, 1, 0, 0, 0, 1, 1, 0 };
static F35C_par_t F35C_p = F35C_DEF, F35C_np;   // active / staged (applied at the next SEND)
static bool F35C_stage;

// ---- statistics (accumulated only while a run is active; frozen at its end until the next M, A or Z) -----------------
struct F35C_stats_t {
	uint32_t slots, ok, first_ok, to, late, xchk; uint16_t xmax;
	uint32_t cls_n[6], cls_to[6]; uint16_t cls_min[6], cls_max[6];          // class = start (0 cold, 1 warm after timeout,
	uint16_t det[6][F35C_DET_N]; uint32_t det_lo, det_hi;                   //   2 standby) * 2 + second packet of the dwell
	uint16_t ws_n[32][2], ws_ok[32][2]; uint32_t ws_warm;
	uint16_t send_d[2][64];                                                 // 4 us bins, 0..251 (last = overflow)
	uint16_t rfch_d[32];                                                    // 1 us bins
	uint32_t poll_d[64];                                                    // 1 us bins, 0..62 (last = overflow)
	uint16_t lis_d[64];                                                     // 2 us bins
	uint16_t con_d[64];                                                     // 16 us bins
	uint16_t turn[32];                                                      // 1 us bins
	uint16_t trig[2][256];                                                  // SEND entry -> payload upload end (TX trigger), 1 us bins 0..255
	uint16_t pre[64];                                                       // SEND entry -> F35_send_control start (console bookkeeping), 1 us bins
	uint32_t lat[3][32]; uint16_t late_max[3];                             // 1 us bins: SEND, POLL, LISTEN
	uint16_t per[64]; uint32_t per_lo, per_hi, per_gt30; int16_t per_dmin, per_dmax;   // deviation -32..+31 us
	uint16_t pr_n[F35C_PR_N], pr_hit[F35C_PR_N]; uint32_t pr_lo, pr_hi, pr_badend;
	uint32_t sched[8], win[8], rx_e[8], rx_s[8], rx_bad[8];
	uint32_t tel, cmds;
	uint16_t con_max; uint32_t con_sum, drops; uint16_t slack_min; uint32_t slack_n, slack_bad;
	uint32_t s_cb, s_short, s_small, s_force, s_upd, s_long, s_stall; uint16_t s_updmax;
	uint32_t a_n, a_ok, a_to, a_ack, a_polls; uint16_t a_min, a_max, a_pmax;
	uint16_t a_det[64];                                                     // 8 us bins from 0
	uint32_t a_late[32]; uint16_t a_late_max;
	uint16_t a_per_min, a_per_max; uint32_t a_per_off, a_per_gt30;
	uint32_t disc, hbto; uint16_t run_id; uint8_t kind, sat, detached;      // kind 0 flight (M), 1 acquisition (A)
};
static F35C_stats_t F35C;
static uint32_t F35C_s_base[7];
static uint16_t F35C_run_left, F35C_run_id, F35C_acq_left;
static bool F35C_meas, F35C_detached, F35C_acq_test, F35C_report_due, F35C_complete;

// ---- slot state -------------------------------------------------------------------------------------------------------
static uint16_t F35C_t_send;          // TCNT1 at SEND entry
static uint32_t F35C_us_send, F35C_us_prev_send;
static uint16_t F35C_send_dl;         // this SEND's deadline (OCR1A)
static uint16_t F35C_period = SGF22_F35_DATA_PERIOD, F35C_prev_period = SGF22_F35_DATA_PERIOD;
static uint8_t F35C_pos, F35C_slot_start, F35C_start = 0, F35C_prev_timeout, F35C_ws_idx, F35C_wslot;
static uint16_t F35C_Wslot, F35C_checks, F35C_det_us, F35C_turn_us, F35C_con_us, F35C_t_trig, F35C_trig_us, F35C_pre_us;
static uint8_t F35C_pr_idx; static uint16_t F35C_pr_k; static bool F35C_pr_pending, F35C_pr_hit; static uint16_t F35C_pr_off;
static uint16_t F35C_win_left;
static int16_t F35C_late_send; static int16_t F35C_perdev; static uint8_t F35C_rx;
static uint16_t F35C_t_acq; static uint32_t F35C_us_acq, F35C_us_prev_acq; static uint16_t F35C_acq_polls;
static uint16_t F35C_acq_dl;           // this A0's deadline (OCR1A)
// identity bind requested over USB
static bool F35C_id_req, F35C_id_binding; static uint8_t F35C_id_new[3], F35C_id_old[3]; static uint16_t F35C_id_tries;
static uint8_t F35C_order_applied = 0xFF;
static uint8_t F35C_msg;              // 1 bind ok, 2 bind timeout, 3 bind ack during A test, 4 init step done
static uint32_t F35C_motors_ms; static bool F35C_motors_ok, F35C_init_active; static uint32_t F35C_init_until; static uint8_t F35C_init_max;
static uint32_t F35C_msg_ms;
// console i/o
static char F35C_out[512]; static uint16_t F35C_oh, F35C_ot;
static char F35C_in[100]; static uint8_t F35C_inlen; static bool F35C_in_over;
static int8_t F35C_rep = -1; static int16_t F35C_hl = -1;
static uint16_t F35C_disc_slots, F35C_hb_slots;
static char F35C_stream[96]; static uint32_t F35C_s_slot[3];
struct F35C_srec_t { uint16_t seq, det, turn, late, checks, pr, dl, trig, pre; int16_t dev; uint8_t pos, rx, hit, w, st; uint32_t upd, force, near; };
static F35C_srec_t F35C_srec; static bool F35C_stream_due; static uint16_t F35C_seq;

static void F35C_add(uint32_t &a, uint32_t v) { if(a > 0xFFFFFFFFUL - v) { a = 0xFFFFFFFFUL; F35C.sat |= 1; } else a += v; }
static void F35C_inc16(uint16_t &a) { if(a == 0xFFFF) F35C.sat |= 1; else a++; }
#define F35C_inc(a) F35C_add(a, 1)
static inline uint16_t F35C_us_since(uint16_t t) { return (uint16_t)(TCNT1 - t) >> 1; }
static inline bool F35C_full() { return F35C_meas && F35C_p.I; }

// ---- hop order ---------------------------------------------------------------------------------------------------------
static void F35C_apply_hops()
{	// V13 order (O=0) or V11 SGF22 table order (O=1) for the identity in rx_tx_addr[1..3]
	static const uint8_t order[4][4] = { { 0, 1, 2, 3 }, { 0, 3, 1, 2 }, { 0, 2, 1, 3 }, { 0, 3, 2, 1 } };
	const uint8_t sum = rx_tx_addr[1] + rx_tx_addr[2] + rx_tx_addr[3];
	SGF22_set_hops(sum, 0);
	if(F35C_p.O == 0)
	{	uint8_t row[SGF22_RF_NUM_CHANNELS];
		memcpy(row, hopping_frequency, SGF22_RF_NUM_CHANNELS);
		for(uint8_t i = 0; i < SGF22_RF_NUM_CHANNELS; ++i)
			hopping_frequency[i] = row[order[sum & 3][i]];
	}
	F35C_order_applied = F35C_p.O;
}
static void F35C_set_identity(const uint8_t *id)
{
	rx_tx_addr[0] = 0x55; rx_tx_addr[1] = id[0]; rx_tx_addr[2] = id[1]; rx_tx_addr[3] = id[2];
	crc8 = 0; crc8_polynomial = 0x07;
	for(uint8_t i = 0; i < 4; ++i) crc8_update(rx_tx_addr[i]);
	rx_tx_addr[4] = crc8;
	F35C_apply_hops();
}

// ---- output -------------------------------------------------------------------------------------------------------------
static uint16_t F35C_free() { return (F35C_ot - F35C_oh - 1) & (sizeof(F35C_out) - 1); }
static void F35C_put(const char *t)
{
	uint16_t n = strlen(t);
	if(!Serial || n > F35C_free()) { F35C_add(F35C.drops, n); return; }
	for(uint16_t i = 0; i < n; i++) { F35C_out[F35C_oh] = t[i]; F35C_oh = (F35C_oh + 1) & (sizeof(F35C_out) - 1); }
}
static void F35C_putf(const char *fmt, ...)
{
	char b[F35C_LINE]; va_list ap; va_start(ap, fmt);
	const int n = vsnprintf(b, sizeof(b), fmt, ap); va_end(ap);
	if(n < 0 || n >= (int)sizeof(b)) { F35C.sat |= 2; F35C_put("@ERR line\r\n"); return; }
	F35C_put(b);
}
static void F35C_flush()
{
	uint8_t tmp[64]; uint8_t n = 0; uint16_t t = F35C_ot;
	while(t != F35C_oh && n < sizeof(tmp)) { tmp[n++] = F35C_out[t]; t = (t + 1) & (sizeof(F35C_out) - 1); }
	if(!n) return;
	uint32_t sent = Serial ? usb_cdcacm_tx(tmp, n) : 0;
	F35C_ot = (F35C_ot + sent) & (sizeof(F35C_out) - 1);
}

// ---- safety ---------------------------------------------------------------------------------------------------------------
static bool F35C_is_default(const F35C_par_t &p) { return memcmp(&p, &F35C_DEF, sizeof(p)) == 0; }
static bool F35C_experimental()
{	// a detached run at production defaults is the only run allowed to continue without a host
	return (F35C_run_left && !F35C_detached) || F35C_acq_left || !F35C_is_default(F35C_p) || F35C_stage;
}
static void F35C_cancel()
{	F35C_init_active = false; F35C_motors_ok = false; F35C_run_left = 0; F35C_acq_left = 0; F35C_meas = false; F35C_detached = false; F35C_rep = -1; F35C_hl = -1; F35C_inlen = 0; F35C_stream_due = false; }
static void F35C_apply_defaults()
{	// immediately: cancel, defaults in force for the next SEND (an A test returns to flight at its next A0 slot)
	F35C_cancel(); F35C_p = F35C_DEF; F35C_stage = false;
}
static void F35C_stop(const char *msg)
{	F35C_cancel(); F35C_np = F35C_DEF; F35C_stage = true; if(msg) F35C_put(msg); }
static bool F35C_valid(const uint32_t *v)   // W P D R F J T O K E G L V U I C
{
	const uint32_t W = v[0], P = v[1], D = v[2], R = v[3], F = v[4], J = v[5], T = v[6], O = v[7], K = v[8], E = v[9], G = v[10],
	               L = v[11], V = v[12], U = v[13], I = v[14], Cw = v[15];
	if(W < 100 || W > 900) return false;
	if(P != 0 && (P < 50 || P > 200)) return false;              // P < 50 reached the timer-wrap race on 14 Dec
	if(U < 1 || U > 32 || V > 20 || (U > 1 && V == 0)) return false;
	if(D < W + (U - 1) * V || D > 1200) return false;
	if(R < 200 || R > 1500) return false;
	if(D + R + F35C_GUARD_US > 3968) return false;               // shortest period (stock-like 3,968 us)
	if(F < 20 || F > 2000 || J < 20 || J > 500) return false;    // bind constants: only the A test and USB binds use them
	if(T > 1 || O > 1 || K > 1 || E > 1 || G > 1 || L > 1 || I > 1 || Cw > 1) return false;
	if(L && R < F35C_PR_MIN + 40) return false;
	if(G && !I) return false;
	return true;
}
static bool F35C_digits(char *&q, uint32_t &v)
{
	uint8_t nd = 0; v = 0;
	while(*q >= '0' && *q <= '9') { if(++nd > 5) return false; v = v * 10 + (uint32_t)(*q - '0'); q++; }
	return nd && (*q == 0 || *q == ' ');
}
static bool F35C_hex2(char *&q, uint8_t &b)
{
	uint8_t v = 0;
	for(uint8_t i = 0; i < 2; i++)
	{	char c = q[i]; uint8_t d;
		if(c >= '0' && c <= '9') d = c - '0'; else if((c | 0x20) >= 'a' && (c | 0x20) <= 'f') d = (c | 0x20) - 'a' + 10; else return false;
		v = (v << 4) | d; }
	q += 2; b = v; return *q == 0 || *q == ' ';
}
static void F35C_par_line(const char *tag, const F35C_par_t &p)
{
	F35C_putf("%s W=%u P=%u D=%u R=%u F=%u J=%u T=%u O=%u K=%u E=%u G=%u L=%u V=%u U=%u I=%u C=%u stg=%u run=%u\r\n", tag,
	          p.W, p.P, p.D, p.R, p.F, p.J, p.T, p.O, p.K, p.E, p.G, p.L, p.V, p.U, p.I, p.C, F35C_stage ? 1 : 0,
	          (F35C_run_left || F35C_acq_left) ? 1 : 0);
}
static void F35C_id_line()
{
	const uint8_t sum = rx_tx_addr[1] + rx_tx_addr[2] + rx_tx_addr[3];
	F35C_putf("@ID id=%02X%02X%02X row=%u sel=%u ord=%s ch=%u/%u/%u/%u bind=%u\r\n", rx_tx_addr[1], rx_tx_addr[2], rx_tx_addr[3],
	          sum % 5, sum & 3, F35C_order_applied == 1 ? "V11" : "V13", hopping_frequency[0], hopping_frequency[1],
	          hopping_frequency[2], hopping_frequency[3], (F35C_id_req || F35C_id_binding) ? 1 : 0);
}
static void F35C_reset_stats(uint8_t kind)
{
	memset(&F35C, 0, sizeof(F35C));
	for(uint8_t i = 0; i < 6; i++) F35C.cls_min[i] = 0xFFFF;
	F35C.slack_min = 0xFFFF; F35C.a_min = 0xFFFF; F35C.a_per_min = 0xFFFF; F35C.per_dmin = 32767; F35C.per_dmax = -32768;
	F35C.run_id = F35C_run_id; F35C.kind = kind;
	F35C_s_base[0] = f35s_cb; F35C_s_base[1] = f35s_short; F35C_s_base[2] = f35s_small; F35C_s_base[3] = f35s_force;
	F35C_s_base[4] = f35s_upd; F35C_s_base[5] = f35s_long; F35C_s_base[6] = f35s_stall; f35s_updmax = 0;
	F35C_prev_timeout = 0; F35C_us_prev_send = 0; F35C_us_prev_acq = 0; F35C_complete = false;
}
static void F35C_freeze()
{	// end of a run: scheduler deltas, then the report is due
	F35C.s_cb = f35s_cb - F35C_s_base[0]; F35C.s_short = f35s_short - F35C_s_base[1]; F35C.s_small = f35s_small - F35C_s_base[2];
	F35C.s_force = f35s_force - F35C_s_base[3]; F35C.s_upd = f35s_upd - F35C_s_base[4]; F35C.s_long = f35s_long - F35C_s_base[5];
	F35C.s_stall = f35s_stall - F35C_s_base[6]; F35C.s_updmax = f35s_updmax;
	F35C.detached = F35C_detached ? 1 : 0;
	F35C_meas = false; F35C_run_left = 0; F35C_acq_left = 0; F35C_detached = false; F35C_complete = true;
	F35C_report_due = true;
}

// ---- commands -------------------------------------------------------------------------------------------------------------
static void F35C_command(char *c)
{
	switch(c[0])
	{
		case 'B': case 'b': if(c[1]) F35C_put("@ERR syntax B\r\n"); break;
		case 'H': case 'h': case '?':
			F35C_put("@HELP V C G N S(W P D R F J T O K E G L V U I C) D K Z M(n[ d]) A(n) Q Y I(id) X T B\r\n"); break;
		case 'U': case 'u':
		{	// environment: STM32 internal temperature sensor (ADC16) and internal reference (ADC17, typ. 1.20 V). MCU die, not
			// the radio; absolute accuracy is poor (V25 1.34-1.52 V, slope 4.0-4.6 mV/C, Vrefint 1.16-1.24 V): use for drift only.
			uint16_t ts = 0, vr = 0;
		#ifndef F35C_HOST
			ADC1->regs->CR2 |= ADC_CR2_TSVREFE;
			adc_set_sample_rate(ADC1, ADC_SMPR_239_5);
			uint32_t a = 0, b = 0;
			for(uint8_t i = 0; i < 8; i++) { a += adc_read(ADC1, 16); b += adc_read(ADC1, 17); }
			ts = a / 8; vr = b / 8;
		#endif
			const uint32_t vdd = vr ? 1200UL * 4095UL / vr : 0;                       // mV, nominal Vrefint
			const int32_t vs = vr ? (int32_t)ts * 1200 / vr : 0;                      // mV at the sensor
			const int32_t t10 = vr ? (14300 - vs * 10) * 100 / 43 / 10 + 250 : 0;    // 0.1 C, nominal V25 = 1.43 V, 4.3 mV/C
			F35C_putf("@ENV ms=%lu ts_raw=%u vref_raw=%u vdd_mV=%lu t_c10=%ld\r\n", (unsigned long)millis(), ts, vr, (unsigned long)vdd, (long)t10); break; }
		case 'X': case 'x':
			F35C_motors_ok = true; F35C_motors_ms = millis();
			F35C_put("@OK motors disconnected confirmed (30 s)\r\n"); break;
		case 'T': case 't':
		{	const bool fresh = F35C_motors_ok && (uint32_t)(millis() - F35C_motors_ms) < F35C_MOTORS_MS;
			const bool thr_low = Channel_data[THROTTLE] < CHANNEL_MIN_100 + 82;
			const bool busy = F35C_run_left || F35C_acq_left || F35C_id_req || F35C_id_binding || F35C_init_active || F35_state < F35_FLIGHT_SEND;
			if(busy || !fresh || !thr_low)
			{	F35C_putf("@ERR init refused busy=%u motors_confirmed=%u throttle_low=%u\r\n", busy ? 1 : 0, fresh ? 1 : 0, thr_low ? 1 : 0); break; }
			F35C_motors_ok = false;                          // one step per confirmation
			F35C_init_max = 0; F35C_init_until = millis() + F35C_INIT_MS; F35C_init_active = true;
			F35C_putf("@OK init step thr=%u ms=%u cap=%u\r\n", F35C_INIT_THR, F35C_INIT_MS, F35C_INIT_CAP); break; }
		case 'V': case 'v':
			F35C_put("@VER " F35C_VERSION " base=V13 src=" F35C_SRC " build=" F35C_BUILD "\r\n");
			F35C_put("@BUILD " __DATE__ " " __TIME__ "\r\n"); break;
		case 'C': case 'c':
			F35C_put("@CAP " F35C_CAPS " stop=K hb=B hb_slots=756 bounds=W100-900,P0|50-200,D-1200,R200-1500,F20-2000,J20-500,U1-32,V0-20 trig=1\r\n"); break;
		case 'K': case 'k': F35C_stop("@OK stopped\r\n"); break;
		case 'G': case 'g': F35C_par_line("@PAR", F35C_p); break;
		case 'N': case 'n': F35C_id_line(); break;
		case 'S': case 's':
		{	static const char keys[] = "WPDRFJTOKEGLVUIC";
			const F35C_par_t &s = F35C_stage ? F35C_np : F35C_p;
			uint32_t v[16] = { s.W, s.P, s.D, s.R, s.F, s.J, s.T, s.O, s.K, s.E, s.G, s.L, s.V, s.U, s.I, s.C };
			char *q = c + 1; uint8_t nkeys = 0; bool ok = *q == ' ';
			while(*q && ok)
			{	if(*q == ' ') { q++; continue; }
				const char k = *q & ~0x20; const char *kp = strchr(keys, k); uint32_t x;
				if(!k || !kp || q[1] != '=') { ok = false; break; }
				q += 2;
				if(!F35C_digits(q, x)) { ok = false; break; }
				v[kp - keys] = x; nkeys++;
			}
			if(!ok || !nkeys) { F35C_put("@ERR syntax S KEY=n ...\r\n"); break; }
			if(F35C_acq_left) { F35C_put("@ERR busy A\r\n"); break; }
			if(!F35C_valid(v)) { F35C_put("@ERR bounds\r\n"); break; }
			F35C_np.W = v[0]; F35C_np.P = v[1]; F35C_np.D = v[2]; F35C_np.R = v[3]; F35C_np.F = v[4]; F35C_np.J = v[5];
			F35C_np.T = v[6]; F35C_np.O = v[7]; F35C_np.K = v[8]; F35C_np.E = v[9]; F35C_np.G = v[10]; F35C_np.L = v[11];
			F35C_np.V = v[12]; F35C_np.U = v[13]; F35C_np.I = v[14]; F35C_np.C = v[15]; F35C_stage = true;
			F35C_par_line("@OK staged", F35C_np); break; }
		case 'D': case 'd':
			if(c[1]) { F35C_put("@ERR syntax D\r\n"); break; }
			F35C_np = F35C_DEF; F35C_stage = true; F35C_put("@OK defaults staged\r\n"); break;
		case 'Z': case 'z':
			if(c[1]) { F35C_put("@ERR syntax Z\r\n"); break; }
			if(F35C_run_left || F35C_acq_left) { F35C_put("@ERR busy\r\n"); break; }
			F35C_reset_stats(0); F35C_put("@OK zeroed\r\n"); break;
		case 'M': case 'm': case 'A': case 'a':
		{	const bool acq = (c[0] | 0x20) == 'a';
			char *q = c + 1; uint32_t n; bool det = false;
			if(*q != ' ') { F35C_put("@ERR M|A 1..60000\r\n"); break; }
			while(*q == ' ') q++;
			if(!F35C_digits(q, n) || n < 1 || n > F35C_MAX_RUN) { F35C_put("@ERR M|A 1..60000\r\n"); break; }
			while(*q == ' ') q++;
			if(!acq && (*q | 0x20) == 'd' && q[1] == 0) { det = true; q++; }
			if(*q) { F35C_put("@ERR M|A 1..60000\r\n"); break; }
			if(F35C_run_left || F35C_acq_left || F35C_id_req || F35C_id_binding) { F35C_put("@ERR busy\r\n"); break; }
			if(F35C_stage) { F35C_put("@ERR staged change not yet applied\r\n"); break; }
			if(det && (!F35C_is_default(F35C_p))) { F35C_put("@ERR detached runs need defaults\r\n"); break; }
			F35C_run_id++; F35C_reset_stats(acq ? 1 : 0); F35C_report_due = false; F35C_rep = -1; F35C_hl = -1;
			if(acq) { F35C_acq_left = (uint16_t)n; F35C_acq_test = true; }
			else { F35C_run_left = (uint16_t)n; F35C_detached = det; }
			F35C_putf("@RUN id=%u kind=%s n=%lu det=%u\r\n", F35C_run_id, acq ? "acq" : "flight", (unsigned long)n, det ? 1 : 0);
			F35C_par_line("@PAR", F35C_p); break; }
		case 'Q': case 'q': if(F35C_rep < 0 && F35C_hl < 0) { F35C_rep = 0; F35C_put("@LIVE\r\n"); } break;
		case 'Y': case 'y':
			if(!F35C_complete) { F35C_put("@ERR no completed run\r\n"); break; }
			if(F35C_rep < 0 && F35C_hl < 0) F35C_report_due = true; break;
		case 'I': case 'i':
		{	char *q = c + 1; uint8_t id[3]; bool ok = true;
			for(uint8_t i = 0; i < 3 && ok; i++) { while(*q == ' ') q++; ok = F35C_hex2(q, id[i]); }
			if(!ok || *q) { F35C_put("@ERR syntax I hh hh hh\r\n"); break; }
			if(F35C_run_left || F35C_acq_left || F35C_id_req || F35C_id_binding) { F35C_put("@ERR busy\r\n"); break; }
			memcpy(F35C_id_new, id, 3); F35C_id_req = true;
			F35C_putf("@OK bind id=%02X%02X%02X: power-cycle the aircraft now\r\n", id[0], id[1], id[2]); break; }
		default: F35C_put("@ERR unknown (H for help)\r\n");
	}
}
static void F35C_dispatch(char *c)
{	// single-letter commands take no argument; S, M, A, I parse their own
	const char k = c[0] | 0x20;
	if(c[1] && k != 's' && k != 'm' && k != 'a' && k != 'i') { F35C_put("@ERR syntax\r\n"); return; }
	F35C_command(c);
}

// ---- report ---------------------------------------------------------------------------------------------------------------
#define UL(x) ((unsigned long)(x))
static unsigned long F35C_mean(uint32_t s, uint32_t n) { return n ? (unsigned long)(s / n) : 0; }
static bool F35C_report_line()
{
	const F35C_stats_t &t = F35C; const uint8_t L = F35C_rep;
	if(L == 0) F35C_putf("@R0 id=%u kind=%u slots=%lu det=%u complete=%u\r\n", t.run_id, t.kind, UL(t.slots), t.detached, F35C_complete ? 1 : 0);
	else if(L == 1) F35C_par_line("@R1", F35C_p);
	else if(L == 2) { const uint8_t sum = rx_tx_addr[1] + rx_tx_addr[2] + rx_tx_addr[3];
		F35C_putf("@R2 id=%02X%02X%02X row=%u sel=%u ord=%u ch=%u/%u/%u/%u\r\n", rx_tx_addr[1], rx_tx_addr[2], rx_tx_addr[3], sum % 5, sum & 3,
		          F35C_order_applied, hopping_frequency[0], hopping_frequency[1], hopping_frequency[2], hopping_frequency[3]); }
	else if(L == 3) F35C_putf("@R3 ok=%lu first=%lu to=%lu late=%lu xchk=%lu xmax=%u\r\n", UL(t.ok), UL(t.first_ok), UL(t.to), UL(t.late), UL(t.xchk), t.xmax);
	else if(L <= 9) { const uint8_t k = L - 4;
		F35C_putf("@C%u n=%lu to=%lu min=%u max=%u\r\n", k, UL(t.cls_n[k]), UL(t.cls_to[k]), t.cls_min[k] == 0xFFFF ? 0 : t.cls_min[k], t.cls_max[k]); }
	else if(L <= 17) { const uint8_t i = L - 10;
		F35C_putf("@P%u ch=%u sch=%lu win=%lu E=%lu S=%lu bad=%lu\r\n", i, hopping_frequency[i >> 1], UL(t.sched[i]), UL(t.win[i]), UL(t.rx_e[i]), UL(t.rx_s[i]), UL(t.rx_bad[i])); }
	else if(L == 18) F35C_putf("@R18 per_lo=%lu per_hi=%lu per_gt30=%lu dmin=%d dmax=%d\r\n", UL(t.per_lo), UL(t.per_hi), UL(t.per_gt30), t.slots > 1 ? t.per_dmin : 0, t.slots > 1 ? t.per_dmax : 0);
	else if(L == 19) F35C_putf("@R19 det_lo=%lu det_hi=%lu ws_warm=%lu pr_lo=%lu pr_hi=%lu pr_badend=%lu\r\n", UL(t.det_lo), UL(t.det_hi), UL(t.ws_warm), UL(t.pr_lo), UL(t.pr_hi), UL(t.pr_badend));
	else if(L == 20) F35C_putf("@R20 late_max=%u/%u/%u tel=%lu cmds=%lu\r\n", t.late_max[0], t.late_max[1], t.late_max[2], UL(t.tel), UL(t.cmds));
	else if(L == 21) F35C_putf("@R21 con_max=%u con_sum=%lu drops=%lu slack_min=%u slack_n=%lu slack_bad=%lu\r\n", t.con_max, UL(t.con_sum), UL(t.drops), t.slack_n ? t.slack_min : 0, UL(t.slack_n), UL(t.slack_bad));
	else if(L == 22) F35C_putf("@R22 cb=%lu short=%lu small=%lu force=%lu upd=%lu long=%lu stall=%lu updmax=%u\r\n", UL(t.s_cb), UL(t.s_short), UL(t.s_small), UL(t.s_force), UL(t.s_upd), UL(t.s_long), UL(t.s_stall), t.s_updmax);
	else if(L == 23) F35C_putf("@R23 acq n=%lu ok=%lu to=%lu ack=%lu polls=%lu min=%u max=%u pmax=%u\r\n", UL(t.a_n), UL(t.a_ok), UL(t.a_to), UL(t.a_ack), UL(t.a_polls), t.a_min == 0xFFFF ? 0 : t.a_min, t.a_max, t.a_pmax);
	else if(L == 24) F35C_putf("@R24 acq per_min=%u per_max=%u per_off50=%lu per_gt30=%lu late_max=%u\r\n", t.a_per_min == 0xFFFF ? 0 : t.a_per_min, t.a_per_max, UL(t.a_per_off), UL(t.a_per_gt30), t.a_late_max);
	else if(L == 25) F35C_putf("@R25 disc=%lu hbto=%lu sat=%u\r\n", UL(t.disc), UL(t.hbto), t.sat);
	else { F35C_putf("@END id=%u\r\n", t.run_id); return false; }
	return true;
}
// histograms: "@HD name n origin width", then "@H name first v0..v7" for every group of 8 bins with any count, "@HE name total"
struct F35C_hist_t { const char *name; const void *p; uint16_t n; uint8_t sz; int16_t origin; uint8_t width; };
static uint8_t F35C_hist_desc(uint8_t i, F35C_hist_t &h)
{
	const F35C_stats_t &t = F35C;
	static const char *dn[6] = { "det_c1", "det_c2", "det_w1", "det_w2", "det_s1", "det_s2" };
	if(i < 6) { h = { dn[i], t.det[i], F35C_DET_N, 2, F35C_DET_O, 2 }; return 1; }
	switch(i)
	{
		case 6:  h = { "ws_n1", 0, 32, 0, 0, 1 }; return 1;     // sweep tables are interleaved pairs, see F35C_hist_val
		case 7:  h = { "ws_ok1", 0, 32, 0, 0, 1 }; return 1;
		case 8:  h = { "ws_n2", 0, 32, 0, 0, 1 }; return 1;
		case 9:  h = { "ws_ok2", 0, 32, 0, 0, 1 }; return 1;
		case 10: h = { "send1", t.send_d[0], 64, 2, 0, 4 }; return 1;
		case 11: h = { "send2", t.send_d[1], 64, 2, 0, 4 }; return 1;
		case 12: h = { "rfch", t.rfch_d, 32, 2, 0, 1 }; return 1;
		case 13: h = { "poll", t.poll_d, 64, 4, 0, 1 }; return 1;
		case 14: h = { "listen", t.lis_d, 64, 2, 0, 2 }; return 1;
		case 15: h = { "console", t.con_d, 64, 2, 0, 16 }; return 1;
		case 16: h = { "turn", t.turn, 32, 2, 0, 1 }; return 1;
		case 17: h = { "late_send", t.lat[0], 32, 4, 0, 1 }; return 1;
		case 18: h = { "late_poll", t.lat[1], 32, 4, 0, 1 }; return 1;
		case 19: h = { "late_listen", t.lat[2], 32, 4, 0, 1 }; return 1;
		case 20: h = { "per", t.per, 64, 2, -32, 1 }; return 1;
		case 21: h = { "pr_n", t.pr_n, F35C_PR_N, 2, F35C_PR_O, 10 }; return 1;
		case 22: h = { "pr_hit", t.pr_hit, F35C_PR_N, 2, F35C_PR_O, 10 }; return 1;
		case 23: h = { "acq_det", t.a_det, 64, 2, 0, 8 }; return 1;
		case 24: h = { "acq_late", t.a_late, 32, 4, 0, 1 }; return 1;
		case 25: h = { "trig1", t.trig[0], 256, 2, 0, 1 }; return 1;
		case 26: h = { "trig2", t.trig[1], 256, 2, 0, 1 }; return 1;
		case 27: h = { "pre", t.pre, 64, 2, 0, 1 }; return 1;
	}
	return 0;
}
static uint32_t F35C_hist_val(uint8_t i, const F35C_hist_t &h, uint16_t b)
{
	if(i >= 6 && i <= 9) { const uint8_t cls = (i - 6) >> 1; return (i & 1) ? F35C.ws_ok[b][cls] : F35C.ws_n[b][cls]; }
	return h.sz == 2 ? ((const uint16_t *)h.p)[b] : ((const uint32_t *)h.p)[b];
}
static uint8_t F35C_hi; static uint16_t F35C_hb; static uint32_t F35C_htot; static uint8_t F35C_hphase;
static bool F35C_hist_out()
{	// one line per call; returns false when all histograms are out
	F35C_hist_t h;
	while(true)
	{	if(!F35C_hist_desc(F35C_hi, h)) { F35C_putf("@HEND id=%u\r\n", F35C.run_id); return false; }
		if(F35C_hphase == 0) { F35C_putf("@HD %s %u %d %u\r\n", h.name, h.n, h.origin, h.width); F35C_hphase = 1; F35C_hb = 0; F35C_htot = 0; return true; }
		while(F35C_hb < h.n)
		{	uint32_t v[8]; bool any = false;
			for(uint8_t j = 0; j < 8; j++) { v[j] = (F35C_hb + j < h.n) ? F35C_hist_val(F35C_hi, h, F35C_hb + j) : 0; any |= v[j] != 0; F35C_htot += v[j]; }
			const uint16_t first = F35C_hb; F35C_hb += 8;
			if(any) { F35C_putf("@H %s %u %lu %lu %lu %lu %lu %lu %lu %lu\r\n", h.name, first, UL(v[0]), UL(v[1]), UL(v[2]), UL(v[3]), UL(v[4]), UL(v[5]), UL(v[6]), UL(v[7])); return true; }
		}
		F35C_putf("@HE %s %lu\r\n", h.name, UL(F35C_htot)); F35C_hi++; F35C_hphase = 0; return true;
	}
}

static void F35C_stream_format()
{	// ~seq pos det_us turn_us late_send_us checks period_dev_us rx(0 none,1 E,2 S,3 bad) probe_us probe_hit w_index start
	//  send_deadline(TIMER2 ticks: phase in the 32.768 ms wrap) updates forced_updates short_or_near_deadlines (this exchange)
	const F35C_srec_t &r = F35C_srec;
	snprintf(F35C_stream, sizeof(F35C_stream), "~%u %u %u %u %u %u %d %u %u %u %u %u %u %lu %lu %lu %u %u\r\n", r.seq, r.pos, r.det, r.turn, r.late,
	         r.checks, r.dev, r.rx, r.pr, r.hit, r.w, r.st, r.dl, UL(r.upd), UL(r.force), UL(r.near), r.trig, r.pre);
	F35C_put(F35C_stream);
}
// ---- idle-time console ------------------------------------------------------------------------------------------------------
static int16_t F35C_remaining_us()
{	// time left before the absolute deadline of the next SEND; negative = past it
	return (int16_t)(uint16_t)(F35C_send_dl + 2 * F35C_period - TCNT1) / 2;
}
static void F35C_service(int16_t remaining)
{
	F35C_con_us = 0;
	if(remaining < F35C_IDLE_MIN_US) return;
	const uint16_t t0 = TCNT1;
	while(Serial && usb_cdcacm_data_available())
	{	uint8_t ch; usb_cdcacm_rx(&ch, 1);
		if(ch == '\r' || ch == '\n')
		{	if(F35C_inlen)
			{	F35C_hb_slots = 0;
				if(F35C_meas) F35C_inc(F35C.cmds);
				if(F35C_in_over) F35C_put("@ERR long\r\n");
				else { F35C_in[F35C_inlen] = 0; F35C_dispatch(F35C_in); }
				F35C_inlen = 0; F35C_in_over = false; }
			break; }
		if(F35C_inlen < sizeof(F35C_in) - 1) F35C_in[F35C_inlen++] = ch; else F35C_in_over = true;
	}
	if(Serial && F35C_free() >= F35C_LINE)
	{	if(F35C_stream_due) { F35C_stream_format(); F35C_stream_due = false; }
		else if(F35C_msg)
		{	if(F35C_msg == 1) F35C_putf("@BIND ok ms=%lu\r\n", UL(F35C_msg_ms));
			else if(F35C_msg == 2) F35C_put("@BIND timeout: previous identity restored\r\n");
			else if(F35C_msg == 3) F35C_put("@WARN bind ACK during A test: aircraft rebound to this identity\r\n");
			else F35C_putf("@INIT done max=%u\r\n", F35C_init_max);
			if(F35C_msg <= 2) F35C_id_line();
			F35C_msg = 0; }
		else if(F35C_rep < 0 && F35C_hl < 0 && F35C_report_due) { F35C_report_due = false; F35C_rep = 0; F35C_hi = 0; F35C_hphase = 0; F35C_hl = -2; }
		else if(F35C_rep >= 0) { if(!F35C_report_line()) { F35C_rep = -1; if(F35C_hl == -2) F35C_hl = 0; } else F35C_rep++; }
		else if(F35C_hl >= 0) { if(!F35C_hist_out()) F35C_hl = -1; }
	}
	F35C_flush(); F35C_flush();
	const uint16_t dt = F35C_us_since(t0);
	F35C_con_us = dt;
	if(F35C_meas)
	{	const int16_t slack = remaining - (int16_t)dt;        // against the deadline the caller passed (flight or A0)
		F35C_inc(F35C.slack_n);
		if(slack <= 0) { F35C_inc(F35C.slack_bad); F35C.slack_min = 0; }
		else if((uint16_t)slack < F35C.slack_min) F35C.slack_min = slack;
		if(dt > F35C.con_max) F35C.con_max = dt;
		F35C_add(F35C.con_sum, dt);
		uint16_t b = dt / 16; if(b > 63) b = 63; if(F35C_p.I) F35C_inc16(F35C.con_d[b]);
	}
}
static void F35C_safety()
{	// once per SEND / A0: host gone (DTR) ~1 s or no command line ~3 s while experimental -> defaults
	if(Serial) F35C_disc_slots = 0;
	else if(F35C_disc_slots < F35C_DISC_SLOTS) F35C_disc_slots++;
	if(F35C_hb_slots < F35C_HB_SLOTS) F35C_hb_slots++;
	if(F35C_experimental())
	{	if(F35C_disc_slots >= F35C_DISC_SLOTS) { F35C_apply_defaults(); F35C_inc(F35C.disc); }
		else if(F35C_hb_slots >= F35C_HB_SLOTS) { F35C_apply_defaults(); F35C_inc(F35C.hbto); F35C_put("@WARN heartbeat timeout: defaults restored\r\n"); }
	}
}

// ---- flight hooks -------------------------------------------------------------------------------------------------------------
static void F35C_lateness(uint8_t kind, uint16_t t_entry)
{
	if(!F35C_full()) return;
	const uint16_t l = (uint16_t)(t_entry - OCR1A) >> 1;
	if(l & 0x4000) return;                               // early: not a lateness sample
	F35C_inc(F35C.lat[kind][l > 31 ? 31 : l]);
	if(l > F35C.late_max[kind]) F35C.late_max[kind] = l;
	if(kind == 0) F35C_late_send = l;
}
// called at FLIGHT_SEND entry, before F35_send_control; returns false if the slot was taken over (bind / A test)
static bool F35C_on_send(uint16_t t_entry)
{
	F35C_send_dl = OCR1A; F35C_t_send = t_entry; F35C_us_send = micros();
	// the previous slot ended: run end, safety, staged parameters, identity bind or A test requests
	if(F35C_run_left && F35C.slots >= F35C_run_left) F35C_freeze();
	F35C_safety();
	if(F35C_stage) { F35C_p = F35C_np; F35C_stage = false; }
	if(F35C_id_req)
	{	F35C_id_req = false; F35C_id_binding = true; F35C_id_tries = 0;
		F35C_id_old[0] = rx_tx_addr[1]; F35C_id_old[1] = rx_tx_addr[2]; F35C_id_old[2] = rx_tx_addr[3];
		F35C_set_identity(F35C_id_new); F35C_msg_ms = millis();
		SGF22_RF_init(); XN297_SetRXAddr((uint8_t*)"\xC7\x95\x3C\xBB\xA5", 0);
		F35_state = F35_ACQUIRE_SEND_A0; bind_counter = 0xFFFF; return false; }
	if(F35C_acq_left)
	{	SGF22_RF_init(); XN297_SetRXAddr((uint8_t*)"\xC7\x95\x3C\xBB\xA5", 0);
		F35_state = F35_ACQUIRE_SEND_A0; bind_counter = 0xFFFF; F35C_meas = true; return false; }
	if(F35C_run_left && !F35C_meas) F35C_meas = true;
	// period of the slot that just ended, against the period it was scheduled with
	if(F35C_meas && F35C_us_prev_send)
	{	const uint32_t d = F35C_us_send - F35C_us_prev_send;
		const int32_t dev = (int32_t)d - (int32_t)F35C_prev_period;
		if(d > 30000) F35C_inc(F35C.per_gt30);
		if(dev < -32) F35C_inc(F35C.per_lo); else if(dev > 31) F35C_inc(F35C.per_hi); else if(F35C_p.I) F35C_inc16(F35C.per[dev + 32]);
		const int16_t dv = dev > 32767 ? 32767 : dev < -32768 ? -32768 : (int16_t)dev;
		if(dv < F35C.per_dmin) F35C.per_dmin = dv;
		if(dv > F35C.per_dmax) F35C.per_dmax = dv;
		F35C_perdev = dv;
	}
	F35C_us_prev_send = F35C_meas ? F35C_us_send : 0;
	if(F35C_meas && F35C_prev_timeout && XN297_IsPacketSent()) F35C_inc(F35C.late);
	F35C_pos = packet_count & 7;
	F35C_slot_start = F35C_start;
	F35C_s_slot[0] = f35s_upd; F35C_s_slot[1] = f35s_force; F35C_s_slot[2] = f35s_small + f35s_short;
	F35C_period = F35C_p.T ? ((F35C_pos & 1) ? 3988 : 3968) : SGF22_F35_DATA_PERIOD;
	F35C_prev_period = F35C_period;
	if(F35C_p.U > 1) { F35C_wslot = F35C_ws_idx % F35C_p.U; F35C_ws_idx++; } else F35C_wslot = 0;
	F35C_Wslot = F35C_p.W + F35C_wslot * F35C_p.V;
	F35C_checks = 0; F35C_det_us = 0; F35C_turn_us = 0; F35C_rx = 0; F35C_pr_pending = false; F35C_pr_hit = false; F35C_pr_off = 0;
	F35C_late_send = 0;
	if(F35C_meas) { F35C_inc(F35C.slots); F35C_inc(F35C.sched[F35C_pos]); }
	return true;
}
// TX trigger: payload upload finished (CE is held active on this board, so the radio starts its TX sequence from here)
static void F35C_on_trigger()
{
	F35C_trig_us = (uint16_t)(F35C_t_trig - F35C_t_send) >> 1;
	if(!F35C_full()) return;
	F35C_inc16(F35C.trig[F35C_pos & 1][F35C_trig_us > 255 ? 255 : F35C_trig_us]);
	F35C_inc16(F35C.pre[F35C_pre_us > 63 ? 63 : F35C_pre_us]);
}
// gated init step: applied to the built control packet (byte 1 = throttle)
static void F35C_throttle_hook()
{
	if(!F35C_init_active) return;
	if((int32_t)(millis() - F35C_init_until) < 0) packet[1] = F35C_INIT_THR;
	else { F35C_init_active = false; F35C_msg = 4; }
	if(packet[1] > F35C_INIT_CAP) packet[1] = F35C_INIT_CAP;
	if(packet[1] > F35C_init_max) F35C_init_max = packet[1];
}
// RF_CH write at the first packet of a dwell (timed), and the traversal change at a tour boundary
static void F35C_rfchannel(uint8_t ch)
{
	const uint16_t t0 = TCNT1;
	XN297_RFChannel(ch);
	if(F35C_full()) { const uint16_t d = F35C_us_since(t0); F35C_inc16(F35C.rfch_d[d > 31 ? 31 : d]); }
}
static void F35C_tour_boundary()
{
	if((packet_count & 7) == 0 && F35C_order_applied != F35C_p.O) F35C_apply_hops();
}
static void F35C_on_detect()
{
	const uint8_t cls = F35C_start * 2 + (F35C_pos & 1);
	F35C_prev_timeout = 0;
	if(!F35C_meas) return;
	F35C_inc(F35C.ok); F35C_inc(F35C.win[F35C_pos]);
	if(F35C_checks == 1) F35C_inc(F35C.first_ok);
	else { const uint32_t x = F35C_checks - 1; F35C_add(F35C.xchk, x); if(x > F35C.xmax) F35C.xmax = x > 0xFFFF ? 0xFFFF : x; }
	F35C_inc(F35C.cls_n[cls]);
	if(F35C_det_us < F35C.cls_min[cls]) F35C.cls_min[cls] = F35C_det_us;
	if(F35C_det_us > F35C.cls_max[cls]) F35C.cls_max[cls] = F35C_det_us;
	if(F35C_p.I)
	{	if(F35C_det_us < F35C_DET_O) F35C_inc(F35C.det_lo);
		else if(F35C_det_us >= F35C_DET_O + 2 * F35C_DET_N) F35C_inc(F35C.det_hi);
		else F35C_inc16(F35C.det[cls][(F35C_det_us - F35C_DET_O) >> 1]);
		F35C_inc16(F35C.turn[F35C_turn_us > 31 ? 31 : F35C_turn_us]);
	}
	if(F35C_start == 1) F35C_inc(F35C.ws_warm);
	else { F35C_inc16(F35C.ws_n[F35C_wslot][F35C_pos & 1]); if(F35C_checks == 1) F35C_inc16(F35C.ws_ok[F35C_wslot][F35C_pos & 1]); }
}
static void F35C_on_timeout()
{
	const uint8_t cls = F35C_start * 2 + (F35C_pos & 1);
	F35C_prev_timeout = 1;
	if(!F35C_meas) return;
	F35C_inc(F35C.to); F35C_inc(F35C.cls_n[cls]); F35C_inc(F35C.cls_to[cls]);
	if(F35C_checks > 1) F35C_add(F35C.xchk, F35C_checks - 1);
	if(F35C_start != 1) F35C_inc16(F35C.ws_n[F35C_wslot][F35C_pos & 1]); else F35C_inc(F35C.ws_warm);
}
static void F35C_on_reply(uint8_t len)
{	// called for every RX_DR at the end of the window: len 0 empty, 1 status, other = CRC error / unexpected
	F35C_rx = len == 0 ? 1 : len == 1 ? 2 : 3;
	if(!F35C_meas) return;
	if(len == 0) F35C_inc(F35C.rx_e[F35C_pos]); else if(len == 1) F35C_inc(F35C.rx_s[F35C_pos]); else F35C_inc(F35C.rx_bad[F35C_pos]);
}
static void F35C_probe_record()
{	// after the end-of-window read: the probe counts only in slots that ended with a valid reply
	if(!F35C_meas || !F35C_p.L || !F35C_pr_off) return;
	if(F35C_rx == 3) { if(F35C_pr_hit) F35C_inc(F35C.pr_badend); return; }
	if(F35C_rx == 0) return;
	if(F35C_pr_off < F35C_PR_O) { F35C_inc(F35C.pr_lo); return; }
	const uint16_t b = (F35C_pr_off - F35C_PR_O) / 10;
	if(b >= F35C_PR_N) { F35C_inc(F35C.pr_hi); return; }
	F35C_inc16(F35C.pr_n[b]); if(F35C_pr_hit) F35C_inc16(F35C.pr_hit[b]);
}
static void F35C_stream_line()
{	// snapshot only (cheap); the line is formatted by the console service, whose time is measured and excluded from LISTEN
	if(!F35C_meas || !F35C_p.G) return;
	F35C_srec_t &r = F35C_srec;
	r.seq = F35C_seq++; r.pos = F35C_pos; r.det = F35C_det_us; r.turn = F35C_turn_us; r.late = F35C_late_send; r.checks = F35C_checks;
	r.dev = F35C_perdev; r.rx = F35C_rx; r.pr = F35C_pr_off; r.hit = F35C_pr_hit ? 1 : 0; r.w = F35C_wslot; r.st = F35C_slot_start;
	r.trig = F35C_trig_us; r.pre = F35C_pre_us;
	r.dl = F35C_send_dl; r.upd = f35s_upd - F35C_s_slot[0]; r.force = f35s_force - F35C_s_slot[1]; r.near = f35s_small + f35s_short - F35C_s_slot[2];
	F35C_stream_due = true;
}

// ---- acquisition hooks (A test and USB identity binds) ----------------------------------------------------------------------------
static bool F35C_acq_send()
{	// at ACQUIRE_SEND_A0: returns false when the A test or a bind attempt limit ends acquisition (back to flight)
	F35C_safety();
	if(F35C_acq_test && !F35C_acq_left)
	{	// A test finished or cancelled: back to flight with the unchanged identity (no rebind)
		if(F35C_meas) F35C_freeze();
		F35C_acq_test = false; F35C_meas = false; bind_counter = 0; F35_start_flight(); return false; }
	if(F35C_id_binding && ++F35C_id_tries > F35C_BIND_TRIES)
	{	F35C_id_binding = false; F35C_set_identity(F35C_id_old); bind_counter = 0; F35_start_flight(); F35C_msg = 2; return false; }
	F35C_t_acq = TCNT1; F35C_us_acq = micros(); F35C_acq_polls = 0;
	if(F35C_acq_test && F35C_meas)
	{	if(F35C_us_prev_acq)
		{	const uint32_t d = F35C_us_acq - F35C_us_prev_acq;
			const uint16_t p = d > 0xFFFF ? 0xFFFF : (uint16_t)d;
			if(p < F35C.a_per_min) F35C.a_per_min = p;
			if(p > F35C.a_per_max) F35C.a_per_max = p;
			if(d > F35C_ACQ_PERIOD + 50 || d + 50 < F35C_ACQ_PERIOD) F35C_inc(F35C.a_per_off);
			if(d > 30000) F35C_inc(F35C.a_per_gt30);
		}
		F35C_us_prev_acq = F35C_us_acq;
		F35C_inc(F35C.a_n);
		if(F35C_acq_left) F35C_acq_left--;
	}
	return true;
}
static void F35C_acq_poll(uint16_t t_entry)
{
	F35C_acq_polls++;
	if(!(F35C_acq_test && F35C_meas)) return;
	F35C_inc(F35C.a_polls);
	const uint16_t l = (uint16_t)(t_entry - OCR1A) >> 1;
	if(!(l & 0x4000)) { F35C_inc(F35C.a_late[l > 31 ? 31 : l]); if(l > F35C.a_late_max) F35C.a_late_max = l; }
}
static void F35C_acq_result(bool sent)
{
	if(!(F35C_acq_test && F35C_meas)) return;
	if(F35C_acq_polls > F35C.a_pmax) F35C.a_pmax = F35C_acq_polls;
	if(!sent) { F35C_inc(F35C.a_to); return; }
	const uint16_t d = F35C_us_since(F35C_t_acq);
	F35C_inc(F35C.a_ok);
	if(d < F35C.a_min) F35C.a_min = d;
	if(d > F35C.a_max) F35C.a_max = d;
	F35C_inc16(F35C.a_det[d / 8 > 63 ? 63 : d / 8]);
}
static void F35C_acq_ack()
{
	if(F35C_acq_test) { if(F35C_meas) F35C_inc(F35C.a_ack); F35C_acq_test = false; F35C_acq_left = 0; if(F35C_meas) F35C_freeze(); F35C_msg = 3; }
}
static void F35C_bind_done()
{	// A1 burst finished: flight on the new identity
	if(F35C_id_binding) { F35C_id_binding = false; F35C_msg_ms = millis() - F35C_msg_ms; F35C_msg = 1; }
}
