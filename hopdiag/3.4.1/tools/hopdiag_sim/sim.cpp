// Host simulator for the F35 hop-order diagnostic core. Compiles the SAME F35_hopdiag_core.h as the firmware and
// replays the F35 driver's per-slot call sequence (FLIGHT_SEND -> WAIT_TX -> LISTEN -> service, acquisition
// cycles, controlled gaps) against a simulated aircraft. Built as a shared library and driven from sim_run.py.
#include "../../Multiprotocol/F35_hopdiag_core.h"
#include <stdio.h>
#include <stdlib.h>
#include <string>

// ---------------------------------------------------------------- aircraft model
// models: 0 null, 1 parity rule, 2 row rule, 3 generic ascending, 4 factory references only, 5 parked w/o replies,
// 6 factory-next listener (after an anchor reply the receiver also answers on its factory-next channel 2-3 slots later,
//   probability = effect), 7 factory-next checker (anchor success drops by effect while the factory-next rank is
//   suppressed), 8 stray replies (probability effect per window listened on the anchor channel, independent of TX),
// 9 generic next listener (as 6 but always the ascending neighbour),
// 10 stray replies on the anchor's ascending neighbour channel only (probability effect per window listened there,
//    independent of TX: tests frequency-matched controls), 11 cross-channel leakage (an anchor reply is also heard while
//    the module listens on another channel, probability effect: a reception artefact, not a receiver response),
// 12 retune timing failure: replies on the detour (retune-path control) windows are lost with probability effect,
// 13 payload-change responder (anchor reply probability +effect when the received elevator differs from the previous
//    packet the receiver heard), 14 payload-content responder (+effect when the received elevator is not neutral)
// 3.3 hopping-receiver models (Pascal's retain-one test). The receiver listens on ONE rank per slot and replies only to
// what it hears, on that channel:
// 15 fixed internal order: hops in its own factory order (B1 descending, anything else ascending), dwell 2 slots, phase
//    re-aligned on every packet heard; after RX_MISS consecutive unheard slots it scans its own order (RX_SCAN slots per
//    channel) and resyncs on the first packet heard. 16 first-available locker: listens on its locked rank only; after
//    RX_MISS unheard slots it scans ranks in ascending frequency (RX_SCAN slots each) and locks on the first packet heard,
//    whatever the traversal. 17 transmitted-order follower: hears every transmitted packet (any order), replies to each.
static const int RX_MISS = 12, RX_SCAN = 48;
struct Rx { int idx, sub, miss, scan_left; bool scanning; int ord[4]; int locked; } RX;
static void rx_reset() { RX.idx = 0; RX.sub = 0; RX.miss = 0; RX.scanning = false; RX.scan_left = RX_SCAN; RX.locked = 0;
	// 3.4: model 15 follows the bench mapping v = (id0 + id2) & 3 -> 0 table (1-3-2-4), 1 desc, 2 asc, 3 table reversed (1-4-2-3)
	static const int M4[4][4] = { {0,2,1,3}, {0,3,2,1}, {0,1,2,3}, {0,3,1,2} };
	const int v = (hd::C.id0 + hd::C.id2) & 3; for(int i = 0; i < 4; i++) RX.ord[i] = M4[v][i]; }
struct Plane {
	int model; double effect, p_base, p_migr, p_ret;     // order effect on reply success, base success, migration/slot, return-link
	int bound_id0, bound_id2; bool bound; int anchor_rank; uint8_t pid; double beat_phase, beat_step;
	int bind_delay, bind_left;                           // acquisition cycles before the aircraft answers an A0
} P;
static uint32_t rng = 1;
static double urand() { rng ^= rng << 13; rng ^= rng >> 17; rng ^= rng << 5; return (rng & 0xFFFFFF) / 16777216.0; }

// driver state
static int drv_state;          // 0 flight, 1 acquiring (A0 cycles), 2 confirming (A1 burst)
static int a1_left; static bool bound_flag;
static uint8_t packet_count;
static uint64_t t_us;          // simulated time
static double p_ovr, p_txto, tel_loss, drift_sd, drift_off; static uint32_t drift_slots;
static uint16_t hubw[4]; static int hubn = 4;
static uint32_t frames[4096]; static int nframes; static uint32_t tagcnt[4];

static uint32_t sim_slot, last_reply_slot; static uint8_t ctl_pid;
static int stick_wiggle; static uint8_t rx_last_ele = 128; static bool rx_have_ele;
static uint32_t thr_sent_outside_init, thr_sent_inside_init, thr_max_sent, pkts_sent;
static uint8_t conv8(uint16_t v) { uint16_t x = (uint16_t)(((v << 2) + v) >> 5); return x <= 32 ? 0 : x >= 288 ? 255 : (uint8_t)(x - 32); }
static FILE *logfp; static uint32_t log_lines;
// 3.4.1 radio power model (simulator only): the glue powers the nRF24 down after every listen window. A SEND after more
// than PD_LONG us of power-down, without a wake at least XTAL_US earlier, misses the 600 us TX-complete deadline (models the
// 3.4 bench observation). Wake chunks (pl.wake) power the radio up without transmitting. Gap bookkeeping for the checks.
static int sim_wake_on = 1, XTAL_US = 1500, PD_LONG = 4000;
static uint64_t rad_off_t, rad_wake_t, gap_t0; static bool rad_awake, in_gap;
static uint32_t g_n, g_txto_post, g_txto_other, g_emit_in_gap, g_wake_n; static int64_t g_resume_err_max; static uint64_t g_exp_total, g_got_total;
static uint32_t g_lead_min = 0xFFFFFFFF, g_lead_max; static uint64_t g_lead_t; static uint64_t gap_req; static uint8_t g_seq_before; static int g_seq_bad;
static int rx_row = -1;          // 3.4.1: receiver's own hop row (models 15-17); -1 = the row the transmitter uses
static std::string memlog; static bool memlog_on;
static std::string hostin; static char hin[64]; static uint8_t hinlen; static bool hinover;
static void sim_log(const char *line) { if(logfp) fputs(line, logfp); log_lines++; if(memlog_on && memlog.size() < 4000000) memlog += line; }
static void sim_host_input(bool thr_low)        // the glue's USB intake: <= 64 bytes, one line per service call
{	uint8_t n = 0;
	while(n < 64 && !hostin.empty())
	{	char ch = hostin[0]; hostin.erase(0, 1); n++;
		if(ch == '\r' || ch == '\n')
		{	if(!hinlen) continue;
			if(hinover) hd::logl('Z', "0,ERR,LINE_TOO_LONG"); else { hin[hinlen] = 0; hd::host_line(hin, thr_low); }
			hinlen = 0; hinover = false; break; }
		if(hinlen < sizeof(hin) - 1) hin[hinlen++] = ch; else hinover = true; } }
static uint32_t sim_drops() { return 0; }
static int factory_next(int arank, uint8_t id0, uint8_t id2)   // rank after the anchor in the factory traversal of the bound identity
{	if(P.model == 9) return (arank + 1) & 3;
	if(id0 == 0x08 && id2 == 0xB1) return (arank + 3) & 3;        // TX2: descending
	return (arank + 1) & 3; }                                     // TX1 (and anything else, for the model): ascending
static int plane_pref_desc(uint8_t id0, uint8_t id2)    // -1 no preference, 0 prefers asc, 1 prefers desc
{	switch(P.model)
	{	case 1: return hd::predA_desc(id0, id2);
		case 2: return hd::predB_desc(id0, id2);
		case 3: return 0;
		case 4: if(id0 == 0x08 && id2 == 0x92) return 0; if(id0 == 0x08 && id2 == 0xB1) return 1; return -1; }
	return -1; }

static void start_flight(bool bound)
{	drv_state = 0; packet_count = 0; hd::on_flight_start(bound);
	if(bound) { P.bound = true; P.bound_id0 = hd::C.id0; P.bound_id2 = hd::C.id2; P.anchor_rank = (int)(urand() * 4) & 3; }
	rx_reset(); RX.locked = P.anchor_rank; rad_awake = true; rad_wake_t = 0; }   // after A1 the radio is still powered (PTX)

static void service_and_telemetry(uint16_t c14, uint16_t c15, uint16_t c16, uint16_t thr)
{	sim_host_input(thr < 204 + 82);
	hd::service((uint32_t)(t_us / 1000), c14, c15, c16, thr < 204 + 82);
	if(hubn >= 4 && hd::pop((uint32_t)(t_us / 1000), hubw)) hubn = 0;
	if(hubn < 4)       // one hub frame per service call, as the glue does when the link is free
	{	static const uint8_t id[4] = { 0x24, 0x25, 0x26, 0x28 };
		if(urand() >= tel_loss && nframes < 4096) frames[nframes++] = ((uint32_t)id[hubn] << 16) | hubw[hubn];
		hd::on_hub_frame();
		hubn++; } }

extern "C" {
void sim_init(uint32_t seed, int model, double effect, double p_base, double p_migr, double p_ret, int bind_delay,
              double povr, double ptxto, double tloss)
{	rng = seed ? seed : 1;
	P.model = model; P.effect = effect; P.p_base = p_base; P.p_migr = p_migr; P.p_ret = p_ret; P.bind_delay = bind_delay;
	P.pid = 0; P.beat_phase = 0; P.beat_step = 1.0 / 25.0;
	p_ovr = povr; p_txto = ptxto; tel_loss = tloss;
	hd::init(0x08, 0x92, 1);             // module's own identity = 08 00 92 (row 4), assumed already bound
	P.bound = true; P.bound_id0 = 0x08; P.bound_id2 = 0x92; P.anchor_rank = 2;
	drv_state = 0; packet_count = 0; t_us = 1000000; hubn = 4; nframes = 0; sim_slot = 0; last_reply_slot = 0; ctl_pid = 0;
	stick_wiggle = 0; rx_have_ele = false; thr_sent_outside_init = thr_sent_inside_init = thr_max_sent = pkts_sent = 0;
	hd::set_log(sim_log, sim_drops, "sim"); log_lines = 0; rad_awake = true; rad_wake_t = 0; rad_off_t = t_us; in_gap = false; }

// advance simulated time by ms; channel values as the module receives them (0..2047)
int sim_step(int ms, uint16_t c14, uint16_t c15, uint16_t c16, uint16_t thr, uint32_t *out, int maxout)
{	nframes = 0;
	uint64_t end = t_us + (uint64_t)ms * 1000;
	while(t_us < end)
	{	if(drv_state == 1)                 // acquisition: A0, listen, service; aircraft answers after bind_delay cycles
		{	if(hd::bind_cancel()) { uint8_t a, b, c; hd::current_identity(a, b, c); start_flight(false); continue; }
			hd::on_acq_cycle();
			if(P.bind_left > 0) P.bind_left--;
			bool ack = P.bind_delay >= 0 && P.bind_left == 0;
			service_and_telemetry(c14, c15, c16, thr);
			t_us += 15910;
			if(ack) { drv_state = 2; a1_left = 14; }
			continue; }
		if(drv_state == 2) { t_us += 15910; if(--a1_left == 0) start_flight(true); continue; }
		// FLIGHT_SEND
		uint8_t id0, id1, id2;
		if(hd::take_bind_request(id0, id1, id2)) { drv_state = 1; P.bind_left = P.bind_delay >= 0 ? P.bind_delay + 1 : 1; P.bound = false; t_us += 15910; continue; }
		const uint32_t rng_saved = rng;
		uint64_t jitter = (urand() < p_ovr) ? 120 : (uint64_t)(urand() * 6);
		hd::SlotPlan pl = hd::slot_begin(packet_count & 7, (uint32_t)(t_us + jitter), ctl_pid, packet_count);
		// 3.4.1 splits the last chunk of a gap into an extra wake chunk; give that extra call back its random draws so
		// 3.4 and 3.4.1 runs stay on the same random stream (regression comparison only)
		if(!pl.send && pl.wake && in_gap) rng = rng_saved;
		if(!pl.send)
		{	if(!in_gap) { in_gap = true; gap_t0 = t_us; gap_req = hd::C.lw_gap; g_seq_before = packet_count; g_lead_t = 0; }
			if(pl.wake && sim_wake_on) { rad_awake = true; rad_wake_t = t_us; g_wake_n++; g_lead_t = t_us; }
			t_us += pl.gap; continue; }
		bool post_gap = false;
		if(in_gap)
		{	in_gap = false; post_gap = true; g_n++;
			const int64_t got = (int64_t)(t_us - gap_t0); g_got_total += got; g_exp_total += gap_req;
			const int64_t err = got - (int64_t)gap_req; if((err < 0 ? -err : err) > g_resume_err_max) g_resume_err_max = err < 0 ? -err : err;
			if(g_lead_t) { uint32_t l = (uint32_t)(t_us - g_lead_t); if(l < g_lead_min) g_lead_min = l; if(l > g_lead_max) g_lead_max = l; }
			if(packet_count != g_seq_before) g_seq_bad++; }
		sim_slot++;
		ctl_pid = (ctl_pid + 1) & 3;                    // control PID advances for sent and suppressed packets alike
		if(pl.elev) { for(int r = 0; r < 4; r++) if(hd::C.sorted[r] == pl.channel) tagcnt[r]++; }
		// the glue's payload path: radio sticks (optionally wiggled), throttle cap, override, tag, then slot_payload
		uint8_t pk[7]; pk[1] = conv8(thr); uint8_t wig = stick_wiggle ? (uint8_t)((sim_slot / 64) % 2 ? stick_wiggle : 0) : 0;
		pk[2] = 128; pk[3] = (uint8_t)(128 + wig); pk[4] = 128; pk[5] = 0x10; pk[6] = 0x00;
		const uint8_t raw_r = pk[2], raw_e = pk[3], raw_a = pk[4];
		pk[1] = pl.thr_force ? pl.thr_force : pl.thr_cap ? (pk[1] < pl.thr_cap ? pk[1] : pl.thr_cap) : 0;
		if(pl.pay) { pk[2] = pl.rud; pk[3] = pl.ele; pk[4] = pl.ail; }
		if(pl.elev) { int e = pk[3] + pl.elev; pk[3] = (uint8_t)(e < 0 ? 0 : e > 255 ? 255 : e); }
		hd::slot_payload(pk + 1, raw_a, raw_e, raw_r);
		pkts_sent++; if(pk[1] > thr_max_sent) thr_max_sent = pk[1];
		if(pk[1]) { if(pl.thr_cap || pl.thr_force) thr_sent_inside_init++; else thr_sent_outside_init++; }
		bool sent = pl.suppress ? false : urand() >= p_txto;
		if(!pl.suppress)
		{	const bool slow = rad_awake ? (t_us - rad_wake_t < (uint64_t)XTAL_US) : (t_us - rad_off_t > (uint64_t)PD_LONG);
			if(slow) { sent = false; if(post_gap) g_txto_post++; else g_txto_other++; }
			if(sent) hd::slot_txdone(330);
			hd::slot_tx(sent); }
		rad_awake = false; rad_off_t = t_us + 1100;     // listen window, then power-down
		if(sent || pl.suppress)
		{	// aircraft: parked on one rank of the identity it is bound to; replies go out on the channel it received on
			bool same_id = P.bound && P.bound_id0 == hd::C.id0 && P.bound_id2 == hd::C.id2;
			int rank = -1, rxr = -1; for(int r = 0; r < 4; r++) { if(hd::C.sorted[r] == pl.channel) rank = r; if(hd::C.sorted[r] == pl.rx) rxr = r; }
			if(rx_row >= 0 && P.model >= 15 && P.model <= 17)
			{	uint8_t rs[4]; hd::sort4(hd::HOP[rx_row], rs); rank = rxr = -1;      // the receiver knows only its own row's channels
				for(int r = 0; r < 4; r++) { if(rs[r] == pl.channel) rank = r; if(rs[r] == pl.rx) rxr = r; } }
			int8_t len = -1; uint8_t pid = 0; int reply_rank = -1;
			if(P.model >= 15 && P.model <= 17 && same_id && rank >= 0)
			{	int listen;                                  // rank the receiver listens on in this slot
				if(P.model == 17) listen = rank;
				else if(P.model == 16) listen = RX.scanning ? RX.idx : RX.locked;
				else listen = RX.ord[RX.idx];
				bool heard = sent && rank == listen;
				if(heard && urand() < P.p_base)
				{	P.pid = (P.pid + 1) & 3; if(urand() < P.p_ret) { len = (urand() < 0.5) ? 1 : 0; pid = P.pid; reply_rank = rank; } }
				if(heard) { RX.miss = 0;
					if(P.model == 15) { RX.scanning = false; for(int i = 0; i < 4; i++) if(RX.ord[i] == rank) RX.idx = i; RX.sub = packet_count & 1; }
					if(P.model == 16) { RX.scanning = false; RX.locked = rank; } }
				else if(++RX.miss >= RX_MISS && !RX.scanning && P.model != 17) { RX.scanning = true; RX.scan_left = RX_SCAN; if(P.model == 16) RX.idx = RX.locked; }
				// advance the receiver's own schedule
				if(P.model == 15 && !RX.scanning) { if(++RX.sub >= 2) { RX.sub = 0; RX.idx = (RX.idx + 1) & 3; } }
				else if(RX.scanning && --RX.scan_left <= 0) { RX.scan_left = RX_SCAN; RX.idx = (RX.idx + 1) & 3; }
				if(reply_rank >= 0 && rxr != reply_rank) len = -1;
				if(P.model == 16) P.anchor_rank = RX.locked;
				hd::slot_listen(len, pid, len >= 0 ? 'a' : '-', len == 1 ? 0xF1 : 0);
				packet_count = (uint8_t)((packet_count + 1) % 120);
				service_and_telemetry(c14, c15, c16, thr);
				t_us += pl.period; continue; }
			if(sent && same_id && rank == P.anchor_rank) { /* the receiver hears this packet: remember its elevator after the reply decision */ }
			if(sent && same_id && rank == P.anchor_rank && P.model != 5)
			{	double p = P.p_base + drift_off;
				int pref = plane_pref_desc(hd::C.id0, hd::C.id2);
				if(pref >= 0) { uint8_t o = hd::C.order; if((pref == 0 && o == hd::O_ASC) || (pref == 1 && o == hd::O_DESC)) p += P.effect; }
				if(P.model == 7 && ((hd::C.supp >> factory_next(P.anchor_rank, hd::C.id0, hd::C.id2)) & 1)) p -= P.effect;
				if(P.model == 13 && rx_have_ele && pk[3] != rx_last_ele) p += P.effect;
				if(P.model == 14 && pk[3] != 128) p += P.effect;
				if(urand() < p)
				{	P.pid = (P.pid + 1) & 3;
					bool first = !(packet_count & 1);
					P.beat_phase += P.beat_step; if(P.beat_phase >= 1) P.beat_phase -= 1;
					bool status = first ? (P.beat_phase > 0.15) : (P.beat_phase <= 0.15);
					last_reply_slot = sim_slot;
					if(urand() < P.p_ret) { len = status ? 1 : 0; pid = P.pid; reply_rank = rank; } } }
			else if(sent && same_id && (P.model == 6 || P.model == 9) && rank == factory_next(P.anchor_rank, hd::C.id0, hd::C.id2)
			        && (sim_slot - last_reply_slot == 2 || sim_slot - last_reply_slot == 3) && urand() < P.effect)
			{	P.pid = (P.pid + 1) & 3; len = 0; pid = P.pid; reply_rank = rank; }
			if(reply_rank >= 0 && rxr != reply_rank && !(P.model == 11 && urand() < P.effect)) { len = -1; }   // listening elsewhere: missed
			if(P.model == 12 && pl.detour && urand() < P.effect) len = -1;      // 12: retune timing failure on the detour path
			if(len < 0 && P.model == 10 && rxr == ((P.anchor_rank + 1) & 3) && urand() < P.effect) { len = 0; pid = (uint8_t)(urand() * 4); }
			if(len < 0 && P.model == 8 && rxr == P.anchor_rank && urand() < P.effect) { len = 0; pid = (uint8_t)(urand() * 4); }
			if(sent && same_id && rank == P.anchor_rank) { rx_last_ele = pk[3]; rx_have_ele = true; }
			hd::slot_listen(len, pid, len >= 0 ? (urand() < 0.9 ? 'a' : 'b') : '-', len == 1 ? 0xF1 : 0); }
		packet_count = (uint8_t)((packet_count + 1) % 120);
		if(++drift_slots >= 1000) { drift_slots = 0; double u = 0; for(int k = 0; k < 12; k++) u += urand(); drift_off = drift_sd * (u - 6); }
		if(P.p_migr > 0 && urand() < P.p_migr) P.anchor_rank = (P.anchor_rank + 1 + (int)(urand() * 3)) & 3;
		service_and_telemetry(c14, c15, c16, thr);
		t_us += pl.period; }
	int n = nframes < maxout ? nframes : maxout;
	for(int i = 0; i < n; i++) out[i] = frames[i];
	return n; }

int sim_state() { return hd::C.state; }
int sim_tagcnt(int r) { int v = (int)tagcnt[r & 3]; return v; }
void sim_tagreset() { for(int r = 0; r < 4; r++) tagcnt[r] = 0; }
int sim_anchor_rank() { return P.anchor_rank; }
void sim_drift(double sd) { drift_sd = sd; drift_off = 0; drift_slots = 0; }
int sim_verdict() { return hd::C.verdict; }
int sim_trials() { return hd::C.tr_n; }
int sim_err() { return hd::C.err; }
int sim_cfg(int k) { const hd::Cfg &c = hd::C.cfg; int v[8] = { c.mode, c.ident, c.order, c.timing, c.rounds, c.comp, c.passes, c.gap }; return v[k & 7]; }
// trial k: ident, cond, rp, anchor, succ, flags
int sim_trial(int k, int f) { const hd::TrialRec &t = hd::C.tr[k % hd::RING]; int v[8] = { t.ident, t.cond, t.rp, t.anchor, t.succ, t.flags, t.lat, t.pidx }; return v[f & 7]; }
int sim_contrast(int id, int cid, int f) { const hd::Contrast &c = hd::C.res[id][cid]; int v[8] = { c.a, c.b, c.n, c.verdict, c.mean, c.ci95, c.ci90, c.p10k }; return v[f & 7]; }
int sim_pair(int k, int f) { const hd::Contrast &c = hd::C.pairs[k]; int v[8] = { c.a, c.b, c.n, c.verdict, c.mean, c.ci95, c.ci90, c.p10k }; return v[f & 7]; }
int sim_vinfo(int f) { int v[4] = { hd::C.verdict, hd::C.vflags, hd::C.vmean, hd::C.vp10k }; return v[f & 3]; }
int sim_order_channels(int ident, int order, int rot, uint8_t *out)   // channel sequence per dwell for checks
{	uint8_t id0 = ident ? hd::ID_TAB[ident][0] : 0x08, id2 = ident ? hd::ID_TAB[ident][1] : 0x92, s[4];
	hd::sort4(hd::HOP[hd::row_of(id0, id2)], s);
	for(int d = 0; d < 4; d++) out[d] = s[hd::ORD[order][(d + rot) & 3]];
	return hd::row_of(id0, id2); }
int sim_ovr_total() { return (int)hd::C.ovr_total; }
}
extern "C" int sim_finp(int k) { return k ? hd::fin_p2 : hd::fin_p1; }
extern "C" int sim_dv(int id, int i) { return i < 0 ? hd::C.dn[id] : hd::C.dv[id][i]; }

extern "C" void sim_logfile(const char *path) { if(logfp) fclose(logfp); logfp = path && *path ? fopen(path, "w") : 0; }
extern "C" void sim_logclose() { if(logfp) fclose(logfp); logfp = 0; }
extern "C" int sim_loglines() { return (int)log_lines; }
// direct configuration, bypassing the radio (power runs)
extern "C" void sim_direct(int mode, int ident, int rounds, int order, int gap, int comp, int passes)
{	hd::Cfg &c = hd::C.cfg; c.mode = mode; c.ident = ident; c.rounds = rounds; c.order = order; c.gap = gap; c.comp = comp; c.passes = passes; c.timing = 0;
	hd::session_start(); }
extern "C" int sim_vpart(int part, int f)
{	using namespace hd;
	int v[3];
	switch(part) { case 1: v[0] = C.verdictA; v[1] = C.vflagsA; v[2] = C.vmeanA; break; case 2: v[0] = C.verdictB; v[1] = C.vflagsB; v[2] = C.vmeanB; break;
		case 8: v[0] = C.verdictX; v[1] = C.vflagsX; v[2] = C.vmean; break; case 9: v[0] = C.verdictS; v[1] = C.vflagsS; v[2] = C.vmeanS; break;
		case 10: v[0] = C.verdictM; v[1] = C.vflagsM; v[2] = C.vmeanM; break; default: v[0] = C.verdict; v[1] = C.vflags; v[2] = C.vmean; }
	return v[f % 3]; }
extern "C" int sim_xcell(int ps, int c, int f) { return f == 0 ? hd::C.xc_n[ps][c] : f == 1 ? hd::C.xc_hit[ps][c] : hd::C.xc_bad[ps][c]; }
extern "C" int sim_mcell(int ps, int c, int f) { return f == 0 ? hd::C.mc_n[ps][c] : f == 1 ? hd::C.mc_hit[ps][c] : f == 2 ? hd::C.mc_mig[ps][c] : (int)hd::C.mc_drop[ps][c]; }
extern "C" int sim_ref_anchor() { return hd::C.ref_anchor; }
extern "C" int sim_done() { return hd::C.trials_done; }
extern "C" int sim_total() { return hd::C.trials_total; }

extern "C" void sim_sticks(int wiggle) { stick_wiggle = wiggle; }
extern "C" int sim_thr(int f) { return f == 0 ? (int)thr_sent_outside_init : f == 1 ? (int)thr_sent_inside_init : f == 2 ? (int)thr_max_sent : (int)pkts_sent; }
extern "C" int sim_act(int ident) { return hd::C.act[ident % hd::NID]; }
extern "C" int sim_init_open() { return hd::C.init_open; }

extern "C" void sim_memlog(int on) { memlog_on = on; memlog.clear(); }
extern "C" int sim_logread(char *out, int max) { int n = (int)memlog.size() < max ? (int)memlog.size() : max; memcpy(out, memlog.data(), n); memlog.erase(0, n); return n; }
extern "C" void sim_host(const char *bytes, int n) { hostin.append(bytes, n); }

extern "C" void sim_radio(int wake_on, int xtal_us, int pd_long) { sim_wake_on = wake_on; XTAL_US = xtal_us; PD_LONG = pd_long; }
extern "C" void sim_rxrow(int r) { rx_row = r; }
extern "C" void sim_gapreset() { g_n = g_txto_post = g_txto_other = g_emit_in_gap = g_wake_n = 0; g_resume_err_max = 0; g_exp_total = g_got_total = 0; g_lead_min = 0xFFFFFFFF; g_lead_max = 0; g_seq_bad = 0; in_gap = false; }
// 0 gaps, 1 TXTO on first post-gap packet, 2 TXTO elsewhere, 3 wake chunks, 4 max |resume - requested| us, 5 min lead us, 6 max lead us, 7 sequence advanced across a gap (count)
extern "C" long sim_gapstat(int k) { long v[8] = { (long)g_n, (long)g_txto_post, (long)g_txto_other, (long)g_wake_n, (long)g_resume_err_max, g_lead_min == 0xFFFFFFFF ? -1L : (long)g_lead_min, (long)g_lead_max, (long)g_seq_bad }; return v[k & 7]; }
extern "C" int sim_hostcmd_row(int r) { return r; }
