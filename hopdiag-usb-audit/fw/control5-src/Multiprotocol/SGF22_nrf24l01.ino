/*
 This project is free software: you can redistribute it and/or modify
 it under the terms of the GNU General Public License as published by
 the Free Software Foundation, either version 3 of the License, or
 (at your option) any later version.

Multiprotocol is distributed in the hope that it will be useful,
 but WITHOUT ANY WARRANTY; without even the implied warranty of
 MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 GNU General Public License for more details.

 You should have received a copy of the GNU General Public License
 along with Multiprotocol.  If not, see <http://www.gnu.org/licenses/>.
 */
// Compatible with SGF22, ParkTen F22S, KF700 J20, SAYZON F35

#if defined(SGF22_NRF24L01_INO)

#include "iface_xn297.h"

// Bench-only P-51 diagnostic. RX_num selects one fixed, reproducible experiment.
#if defined(P51_DIAG_USB)
struct P51_Config {
	uint8_t high, low, a1_count;
	bool listen, stock_grid, reconnect, cold_a1;
};
static const P51_Config p51_configs[] = {
	{0x08, 0x14, 14, false, false, false, false}, // RX00 stock identity baseline (V13 A1 path)
	{0x09, 0x13, 14, false, false, false, false}, // RX01 same hop row, new identity
	{0x09, 0x13, 28, false, false, false, false}, // RX02 duration only
	{0x09, 0x13, 28, true,  false, false, false}, // RX03 confirmation listen
	{0x09, 0x13, 28, true,  true,  false, false}, // RX04 stock grid (2 extra A0 + grid) and listen
	{0x41, 0x0F, 14, false, false, false, false}, // RX05 generated identity
	{0x41, 0x0F, 28, true,  true,  false, false}, // RX06 generated, stock grid
	{0x09, 0x13,  0, false, false, true,  false}, // RX07 reconnect only
	{0x08, 0x14,  0, false, false, true,  false}, // RX08 reconnect only
	{0x08, 0x14, 14, false, false, false, true }  // RX09 RX00 with power-down after each A1 (conditional)
};
static P51_Config p51_config;
static uint8_t p51_post_ack_a0;
#endif
#if defined(P51_DIAG_USB)
extern "C" uint32 usb_cdcacm_tx(const uint8* buf, uint32 len);
enum P51_Event : uint8_t {
	P51_IDENT, P51_A0_SEND, P51_A0_TX_DONE, P51_A0_TX_TIMEOUT,
	// A0_LISTEN and A0_POST_ACK: length 255 = nothing received, OR a frame that was too long or failed its CRC
	P51_A0_LISTEN, P51_ACK_EMPTY, P51_A1_SEND, P51_A1_TX_DONE,
	P51_A1_TX_TIMEOUT, P51_A1_REPLY, P51_A1_RX_TIMEOUT,
	P51_A1_ECHO_OK, P51_A1_ECHO_BAD, P51_FLIGHT_START,
	P51_OP_REPLY, P51_LOG_OVERFLOW, P51_LOG_METRICS,
	P51_A0_POST_ACK, P51_RECONNECT,
	// consolidated build additions
	P51_EPOCH, P51_SESSION, P51_LOG_TIMING, P51_LOG_COUNTS,
	P51_OFF_TIMING, P51_OFF_COUNTS, P51_A1_TX_LATCHED
#ifdef P51_TIMING_INSTR
	, P51_TI_SVC, P51_TI_MARGIN, P51_TI_ISR, P51_TI_CB, P51_TI_INFO
#endif
};
static const char *const p51_event_name[] = {
	"IDENT", "A0_SEND", "A0_TX_DONE", "A0_TX_TIMEOUT", "A0_LISTEN",
	"ACK_EMPTY", "A1_SEND", "A1_TX_DONE", "A1_TX_TIMEOUT", "A1_REPLY",
	"A1_RX_TIMEOUT", "A1_ECHO_OK", "A1_ECHO_BAD", "FLIGHT_START",
	"OP_REPLY", "LOG_OVERFLOW", "LOG_METRICS", "A0_POST_ACK", "RECONNECT",
	"EPOCH", "SESSION", "LOG_TIMING", "LOG_COUNTS",
	"OFF_TIMING", "OFF_COUNTS", "A1_TX_LATCHED"
#ifdef P51_TIMING_INSTR
	, "TI_SVC", "TI_MARGIN", "TI_ISR", "TI_CB", "TI_INFO"
#endif
};
struct P51_Record {
	uint32_t tick, a, b, c;
	uint16_t seq;
	uint8_t event, raw_len, raw[6];
};
static P51_Record p51_records[64];
static uint8_t p51_head, p51_tail;
static uint16_t p51_seq, p51_log_max_us;
static uint32_t p51_log_dropped, p51_a0_sent;
static char p51_line[112];
static uint8_t p51_line_len, p51_line_pos;
// Kind of the line in p51_line: 0 ring record, 1 LOG_OVERFLOW (count in p51_line_count), 2 other synthesized.
static uint8_t p51_line_kind;
static uint32_t p51_line_count;
// Session, epoch and window state.
static bool p51_connected;              // USB host connected at the previous service call
static uint8_t p51_session_reason;      // next SESSION: 0 USB (re)connection, 1 logging re-enabled
static uint16_t p51_session, p51_epoch;
static uint32_t p51_pre_drops;          // records dropped while no host was connected (pre-capture loss)
static uint16_t p51_partial_lost;       // records lost in flight at a disconnect (since last SESSION)
static bool p51_was_recording = true;   // option state at the previous service call
static uint8_t p51_report_phase;        // 0 idle, 1..3 = SESSION/metrics lines still to emit
static uint8_t p51_report_kind;         // which report is being emitted
// Measurement window counters (reset at option 0->1 and 1->0 transitions; see P51_CONSOLIDATED_DESIGN.md)
struct P51_Window {
	uint16_t service_max_us, late_max_us;
	uint32_t service_hist[8];           // working service calls: <25,<50,<100,<200,<400,<800,<1600,>=1600 us
	uint32_t late25, late100, usb_bytes, dropped, partial, suppressed, callbacks;
	uint8_t high_water;
};
static P51_Window p51_w, p51_off;      // live window, frozen logging-off window awaiting report
static bool p51_off_pending;
static uint8_t p51_skip_late;           // ignore lateness of the first callback after protocol init
// Passive A1 completion: index of the A1 whose TX_DS has not been observed yet (0 = none)
static uint8_t p51_a1_unobserved;
#ifdef P51_USB_CONTROL
// Optional computer control (P51_usb_control.h). Runs only from p51_service() in loop() idle time, never in the
// RF callback. Its only RF effect: the existing protocol restart (as an EdgeTX receiver-number change) with a
// preset from the R2 table, which F35_initialize_identity takes through p51ctl::init_preset().
extern "C" uint32 usb_cdcacm_rx(uint8* buf, uint32 len);
extern "C" uint32 usb_cdcacm_data_available(void);
#define P51CTL_FW_ID "p51r2e2"   // Milestone E rebuild (DEVELOPMENT, never flashed; p51r2e1 8b97eecd was the first): USBCTL3 c4 r3 + runtime
                                 // candidates, computer-initiated bind, CFG readback (milestone-e/RUNTIME_CONFIGURATION_CONTRACT.md).
                                 // Base: USBCTL3 (c4 r3; r2 1fa0363e rejected for RA-01/RA-02; r1 23c1b078 raised a revert during a radio bind): c3x r5 connection semantics + APPLY commit point and output queue (R-01),
                                 // bus-reset boundary (R-02/R-03), autobind refusal and radio-owned restarts (R-04).
                                 // CANDIDATE, HARDWARE-UNVALIDATED: hopdiag-usb-audit/CONTROL_PROTOCOL.md §3.2
// ---- c3x: USB connection latch (takeover/verification/RECONNECT_LATCH_C3X.md) --------------------------------------
// libmaple calls the CDC interface-setup hook in the USB interrupt for every SET_CONTROL_LINE_STATE, right after it
// stores the new DTR/RTS. The Maple serial class installs its own (bootloader reset: 1200 baud + DTR fall, "1EAF"),
// through usb_cdcacm_set_hooks(). The link flag -Wl,--wrap=usb_cdcacm_set_hooks routes that call here: Maple's hook is
// kept and called unchanged after the latch, so the bootloader resets are Maple's own code, not a copy.
// On every DTR rise (a host opening the port) the latch records the absolute stream position of the last byte already
// in the receive ring (bytes taken by this sketch + bytes unread) and advances a generation. Loop code discards up to
// that position before reading anything else, and the control requires a new HELLO. No service-call timing matters.
extern "C" uint8 usb_cdcacm_get_dtr(void);
extern "C" void __real_usb_cdcacm_set_hooks(unsigned hook_flags, void (*hook)(unsigned, void*));
static void (*volatile p51ctl_maple_iface)(unsigned, void*);
static volatile uint32_t p51ctl_taken;          // bytes this sketch removed from the ring (loop context, IRQs masked)
static volatile uint32_t p51ctl_cut;            // stream position of the last byte present at the latest DTR rise
static volatile uint32_t p51ctl_gen;            // DTR rises seen
static volatile uint8_t p51ctl_dtr_prev;
static void p51ctl_iface_hook(unsigned hook, void *req)
{
	if(req && *(uint8_t *)req == 0x22)                       // USB_CDCACM_SET_CONTROL_LINE_STATE
	{	const uint8_t dtr = usb_cdcacm_get_dtr();
		if(dtr && !p51ctl_dtr_prev) { p51ctl_cut = p51ctl_taken + usb_cdcacm_data_available(); p51ctl_gen++; }
		p51ctl_dtr_prev = dtr; }
	void (*const maple)(unsigned, void*) = p51ctl_maple_iface;
	if(maple) maple(hook, req);                               // Maple's bootloader-reset hook, unchanged
}
extern "C" void __wrap_usb_cdcacm_set_hooks(unsigned hook_flags, void (*hook)(unsigned, void*))
{
	if(hook_flags & 0x2)                                      // USB_CDCACM_HOOK_IFACE_SETUP
	{	p51ctl_maple_iface = hook; __real_usb_cdcacm_set_hooks(0x2, p51ctl_iface_hook); hook_flags &= ~0x2u; }
	if(hook_flags) __real_usb_cdcacm_set_hooks(hook_flags, hook);
}
// c4 (R-02, R-03): a USB bus reset is a connection boundary. libmaple's usbReset() calls SetDeviceAddress(0) and then
// empties both rings, keeping the stored DTR level and calling no CDC hook (usb_cdcacm.c:664-711). The link flag
// -Wl,--wrap=SetDeviceAddress routes that one call here (usb_core.c's own SET_ADDRESS call resolves inside usb_core.o
// and is not wrapped). Nothing stale can survive the reset, the next DTR=1 must count as a rise, and it is a new
// generation whether or not the host sends any line-state request at enumeration.
extern "C" void __real_SetDeviceAddress(uint8_t);
static volatile uint32_t p51ctl_resets;
extern "C" void __wrap_SetDeviceAddress(uint8_t val)
{
	if(val == 0) { p51ctl_cut = p51ctl_taken; p51ctl_dtr_prev = 0; p51ctl_gen++; p51ctl_resets++; }
	__real_SetDeviceAddress(val);
}
static int p51ctl_take() { uint8_t c; noInterrupts(); const uint32_t n = usb_cdcacm_rx(&c, 1); p51ctl_taken += n; interrupts(); return n ? c : -1; }
static uint32_t p51ctl_usb_generation() { return p51ctl_gen; }
// c4 r3 (RA-01): the only way bytes reach libmaple's transmit path. libmaple keeps a 256-byte static ring plus the IN
// endpoint packet and clears both only in usbReset(); nothing reachable from the sketch can recall them at a DTR
// boundary. So bytes are handed over only (a) for the connection generation they were formatted for, (b) when the ring
// is empty and the IN endpoint is idle: at most one packet (<= 64 bytes) of output can ever be outstanding, which
// bounds what an earlier connection can leave behind (CONTROL_PROTOCOL.md §3.2.5). Interrupts are masked across the
// check and usb_cdcacm_tx(): a bus reset or DTR change can no longer interleave with the copy, whose saved head index
// would otherwise be written back over usbReset()'s zeroed indices (reviewer case RA-01c, upstream race).
static uint32_t p51_log_gen;    // c4 r3: the connection generation the logger's current line belongs to (c3x r5 check)
extern "C" uint16 usb_cdcacm_get_pending(void);
extern "C" uint8 usb_cdcacm_is_transmitting(void);
// The driver is idle (its `transmitting` = -1, which libmaple does not expose) exactly when the IN endpoint is NAK with
// no completion pending: a data packet or the zero-length packet after it is VALID until sent, and CTR_TX stays set
// until the completion callback has run. Only then does usb_cdcacm_tx() move the bytes straight into the endpoint
// (vcomDataTxCb), so the ring never holds them: the one packet loaded in the endpoint is all that can be outstanding.
#define P51_EP1R (*(volatile uint32_t *)0x40005C04u)      // USB EP1R (RM0008 23.5.2): CTR_TX bit 7, STAT_TX bits 5:4
static bool p51_usb_idle() { const uint32_t r = P51_EP1R; return !(r & 0x80u) && ((r >> 4) & 3u) == 2u; }
static uint32_t p51_usb_send(uint32_t gen, const uint8_t *p, uint32_t n)
{	uint32_t sent = 0;
	noInterrupts();
	if(gen == p51ctl_gen && usb_cdcacm_get_pending() == 0 && !usb_cdcacm_is_transmitting() && p51_usb_idle()) sent = usb_cdcacm_tx(p, n);
	interrupts();
	return sent; }
// r3: the loop saw no host (DTR low, or not configured: a USB bus reset, which clears the ring but not the stored DTR
// level). Any pending stale claim is void (the absent-host drain owns the ring now), and the next DTR=1 must count
// as a rise even though libmaple still holds DTR=1 from before the reset.
static void p51ctl_note_absent() { noInterrupts(); p51ctl_cut = p51ctl_taken; p51ctl_dtr_prev = 0; interrupts(); }
// c4: stale bytes leave the ring only through p51ctl_take() or a bus reset, so more owed than present means a reset
// emptied the ring (independent review R-02 signal; the SetDeviceAddress wrap above normally re-bases first)
static uint32_t p51ctl_stale_left()
{	noInterrupts();
	int32_t d = (int32_t)(p51ctl_cut - p51ctl_taken);
	if(d > 0 && (uint32_t)d > usb_cdcacm_data_available()) { p51ctl_cut = p51ctl_taken; d = 0; }
	interrupts(); return d > 0 ? (uint32_t)d : 0; }
static uint32_t p51ctl_rx_pending() { return usb_cdcacm_data_available(); }
static bool p51ctl_autobind() { return IS_AUTOBIND_FLAG_on; }
static uint32_t p51ctl_now_ms() { return millis(); }
static uint8_t p51ctl_option() { return option; }
static uint8_t p51ctl_edgetx_preset() { return RX_num; }
static bool p51ctl_binding() { return IS_BIND_IN_PROGRESS; }
static bool p51ctl_bind_raised;   // e1: control raised the restart flag and also BIND_IN_PROGRESS (computer-initiated bind)
static bool p51ctl_bind_requested() { return p51ctl_bind_raised; }
// e2 (D2): the radio's own bind request, bit 7 of byte 1 of its last serial frame, which update_serial_data() copies to
// cur_protocol before the restart runs. While it is set a bind is the radio's, whatever control has asked for.
static bool p51ctl_radio_asks_bind() { return cur_protocol[1] & 0x80; }
static bool p51ctl_host_present() { return Serial; }
static bool p51ctl_in_scope() { return protocol == PROTO_SGF22 && sub_protocol == SGF22_F35; }
static int p51ctl_read_byte() { if(!Serial || !usb_cdcacm_data_available()) return -1; return p51ctl_take(); }
static int p51ctl_discard_byte() { if(!usb_cdcacm_data_available()) return -1; return p51ctl_take(); }
static bool p51ctl_preset_row(uint8_t i, uint8_t row[7])
{
	if(i >= sizeof(p51_configs) / sizeof(p51_configs[0])) return false;
	const P51_Config &c = p51_configs[i];
	row[0] = c.high; row[1] = c.low; row[2] = c.a1_count; row[3] = c.listen; row[4] = c.stock_grid; row[5] = c.reconnect; row[6] = c.cold_a1;
	return true;
}
static uint16_t p51ctl_epoch() { return p51_epoch; }
#include "P51_usb_control.h"
static bool p51ctl_ready;
static uint32_t p51ctl_restart_count, p51ctl_withdrawn_count;
static bool p51ctl_raised;   // the pending CHANGE_PROTOCOL_FLAG was raised by this code (c2, IV-F001)
void End_Bind();
static bool p51_f35_acquiring();   // e1: the F35 bind is still acquiring (End_Bind ends it cleanly only then)
static bool p51_a1_cancel;         // e2 (CF-27): our bind was revoked in the A1 burst: no further A1, go to flight
static void p51ctl_ensure() { if(!p51ctl_ready) { p51ctl::init(); p51ctl_ready = true; } }
#endif
// EdgeTX SGF22 option 0 records; option 1 suppresses event recording.
static bool p51_recording() { return option != 1; }
static void p51_record(P51_Event event, uint32_t a, uint32_t b, uint32_t c, const uint8_t *raw = 0, uint8_t raw_len = 0)
{
	if(!p51_recording()) { ++p51_w.suppressed; return; }
	const uint32_t start = micros();
	const uint16_t seq = p51_seq++;
	const uint8_t next = (p51_head + 1) & 63;
	if(next == p51_tail)
	{
		++p51_log_dropped; ++p51_w.dropped;
		if(!p51_connected) ++p51_pre_drops;
		return;
	}
	P51_Record &r = p51_records[p51_head];
	r.tick = start; r.seq = seq; r.event = event;
	r.a = a; r.b = b; r.c = c; r.raw_len = raw_len > 6 ? 6 : raw_len;
	for(uint8_t i = 0; i < r.raw_len; ++i) r.raw[i] = raw[i];
	p51_head = next;
	const uint8_t depth = (p51_head - p51_tail) & 63;
	if(depth > p51_w.high_water) p51_w.high_water = depth;
	const uint16_t cost = (uint16_t)(micros() - start);
	if(cost > p51_log_max_us) p51_log_max_us = cost;
}
#define p51_log(event,a,b,c) p51_record(P51_##event,a,b,c)
// Called by the main loop immediately before every RF callback (Multiprotocol.ino).
// TCNT1 counts 0.5 us ticks; the 16-bit difference is valid for lateness below 32.7 ms.
#ifdef P51_TIMING_INSTR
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
	if(p51_skip_late) { --p51_skip_late; return; }
	if(late_ticks & 0x8000) late_ticks = 0;          // compare not yet reached: not late
	const uint16_t late_us = late_ticks >> 1;
	++p51_w.callbacks;
	if(late_us > p51_w.late_max_us) p51_w.late_max_us = late_us;
	if(late_us > 25) ++p51_w.late25;
	if(late_us > 100) ++p51_w.late100;
}
// Experiment boundary (F35_init). Unsent records of the previous experiment are discarded and counted.
static void p51_new_epoch()
{
	uint32_t discarded = (p51_head - p51_tail) & 63;
	if(p51_line_len && p51_line_kind == 0) ++discarded;
	if(p51_line_len && p51_line_kind == 1) p51_log_dropped += p51_line_count;
	if(!p51_connected)
	{	// records of the previous experiment dropped before any host saw them: report here, not in SESSION
		discarded += p51_pre_drops;
		p51_log_dropped = p51_log_dropped > p51_pre_drops ? p51_log_dropped - p51_pre_drops : 0;
		p51_pre_drops = 0;
	}
	p51_tail = p51_head;
	p51_line_len = p51_line_pos = 0;
	p51_a1_unobserved = 0;
	p51_skip_late = 1;
	++p51_epoch;
	p51_record(P51_EPOCH, p51_epoch, RX_num, discarded);
}
static void p51_window_reset(P51_Window &w) { memset(&w, 0, sizeof w); }
static uint16_t p51_p99_us(const P51_Window &w)
{
	static const uint16_t edge[8] = {25, 50, 100, 200, 400, 800, 1600, 65535};
	uint32_t n = 0, k = 0;
	for(uint8_t i = 0; i < 8; ++i) n += w.service_hist[i];
	if(!n) return 0;
	const uint32_t need = n - n / 100;               // ceil-ish 99th percentile rank
	for(uint8_t i = 0; i < 8; ++i) { k += w.service_hist[i]; if(k >= need) return edge[i]; }
	return 65535;
}
static bool p51_service_body();
// Called only from the main loop with a guarded interval before the RF callback.
// The event queue is never formatted or sent to USB inside an RF callback.
#ifdef P51_USB_CONTROL
// 0 nothing, 1 input processed, 2 a reply was formatted or a reply chunk sent (the logger is skipped for this call)
static uint8_t p51_ctl_service()
{
	p51ctl_ensure();
	const uint32_t formatted = p51ctl::S.formatted;
	uint8_t r = p51ctl::poll() ? 1 : 0;
	if(p51ctl::S.formatted != formatted) r = 2;   // a reply was formatted in this call: skip the logger too (one formatting per call)
	// Restart flag ownership (c2 IV-F001, c4 R-04). The control raises CHANGE_PROTOCOL_FLAG only when its stage has been
	// released (CONTROL_PROTOCOL.md §3.2). It may withdraw only a flag it raised itself that no Update_All() has acted on.
	// In serial mode every radio-side request is raised AND consumed inside one Update_All(), except protocol_init()'s
	// WAIT_FOR_BIND early return, which leaves the flag set for the radio (autobind, bind channel low): from then on the
	// flag is the radio's and is never withdrawn. takeover/verification/test_restart_invariant.py guards both facts.
	if(p51ctl_raised && (!IS_CHANGE_PROTOCOL_FLAG_on || IS_WAIT_BIND_on)) { p51ctl_raised = false; p51ctl_bind_raised = false; }
	if(p51ctl_raised && !p51ctl::S.restart_req)
	{	CHANGE_PROTOCOL_FLAG_off; p51ctl_raised = false; ++p51ctl_withdrawn_count;
		if(p51ctl_bind_raised) { BIND_DONE; p51ctl_bind_raised = false; } }   // e1: withdraw our bind request with the flag
	// e1: end our own bind when it is revoked or its window ends. While acquiring, End_Bind (the radio's own way of ending
	// a bind) goes to flight. e2 (CF-27): in the A1 burst a revocation (nothing is overridden any more) stops the burst
	// before its next A1; the end of the window alone lets a started burst finish (at most 40 x 15.9 ms, contract 2.1).
	if(p51ctl::S.end_bind_req)
	{	p51ctl::S.end_bind_req = false;
		if(p51ctl::S.ctl_binding && IS_BIND_IN_PROGRESS)
		{	if(p51_f35_acquiring()) End_Bind();
			else if(p51ctl::S.override_ == p51ctl::NOSEL) p51_a1_cancel = true; } }
	if(p51ctl::S.restart_req && p51ctl::S.ovr_bind && p51ctl_radio_asks_bind()) p51ctl::revoke(p51ctl::W_BIND);   // e2 (D2)
	// c4 r2: never while the radio binds either. A revert owed at that moment waits for the end of the bind (the radio's
	// own bind restart normally settles it first, through init_preset), so control can never re-initialise a bind.
	if(p51ctl::S.restart_req && !IS_CHANGE_PROTOCOL_FLAG_on && !IS_WAIT_BIND_on && !IS_AUTOBIND_FLAG_on && !IS_BIND_IN_PROGRESS && p51ctl_in_scope())
	{ CHANGE_PROTOCOL_FLAG_on; p51ctl_raised = true; ++p51ctl_restart_count;
	  if(p51ctl::S.ovr_bind) { BIND_IN_PROGRESS; p51ctl_bind_raised = true; } }   // e1: computer-initiated bind of the override
	if(!Serial) { p51ctl::out_drop(); return r == 2 ? 1 : r; }
	const char *p;
	const uint16_t avail = p51ctl::out_avail(p);
	if(avail && !p51_line_len && (p51_connected || !p51_recording()))
	{   // replies go between log lines, never inside one; at most one 64-byte chunk per call
		const uint8_t chunk = avail > 64 ? 64 : (uint8_t)avail;
		const uint32_t sent = p51_usb_send(p51ctl::S.usb_gen, (const uint8_t*)p, chunk);   // c4 r3: generation the queue belongs to
		const uint8_t accepted = sent > chunk ? chunk : sent;
		p51ctl::out_consume(accepted);
		p51_w.usb_bytes += accepted;
		return 2;
	}
	return r;
}
#endif
void p51_service()
{
	const uint16_t t0 = TCNT1;
	P51TI_SVC_BEGIN();
	#ifdef P51_USB_CONTROL
		const uint8_t ctl = p51_ctl_service();
		const bool worked = ctl == 2 ? true : (p51_service_body() || ctl);
	#else
	const bool worked = p51_service_body();
	#endif
	P51TI_SVC_END();
	const uint16_t us = (uint16_t)(TCNT1 - t0) >> 1;  // calls are far below the 32.7 ms wrap
	if(us > p51_w.service_max_us) p51_w.service_max_us = us;
	if(worked)
	{
		uint8_t b = 0;
		while(b < 7 && us >= (25u << b)) ++b;
		++p51_w.service_hist[b];
	}
}
static void p51_fill(P51_Record &r, P51_Event event, uint32_t a, uint32_t b, uint32_t c, uint16_t seq)
{
	r.tick = micros(); r.seq = seq; r.event = event; r.a = a; r.b = b; r.c = c; r.raw_len = 0;
}
static bool p51_service_body()
{
	// EdgeTX option is live. A disabled logger must not drain a pending
	// partial USB line or generate a deferred overflow record (35b400c).
	// Measurement counters keep running; the logging-off window is frozen
	// when logging is re-enabled and reported once (OFF_TIMING/OFF_COUNTS).
	if(!p51_recording())
	{
		if(p51_was_recording)
		{   // 0 -> 1: start the logging-off measurement window; queued/pending output is suppressed
			const uint32_t queued = ((p51_head - p51_tail) & 63) + (p51_line_len && p51_line_kind == 0 ? 1 : 0);
			p51_window_reset(p51_w);
			p51_w.suppressed = queued + p51_pre_drops;	// undelivered pre-connection drops end here too
			p51_pre_drops = 0;
			p51_was_recording = false;
			p51_connected = false;	// output resumes with a new SESSION marker when logging is re-enabled
			p51_session_reason = 1;
		}
		p51_tail = p51_head;
		p51_line_len = p51_line_pos = 0;
		p51_log_dropped = 0;
		p51_report_phase = 0;
		return false;
	}
	if(!p51_was_recording)
	{   // 1 -> 0: freeze the logging-off window for one report, start a new live window
		p51_off = p51_w;
		p51_off_pending = true;
		p51_window_reset(p51_w);
		p51_was_recording = true;
	}
	#ifdef P51_USB_CONTROL
	{	// c3x r5: a new USB connection (DTR rise, latched in the USB interrupt) ends the logger session exactly like an
		// observed disconnect, even when no service call saw Serial false: the partial line is not continued to the new
		// host (counted as partial loss) and output resumes with a SESSION marker whose leading '\n' ends any fragment.
		const uint32_t g = p51ctl_usb_generation();
		if(g != p51_log_gen)
		{	p51_log_gen = g;
			if(p51_connected)
			{	if(p51_line_len && p51_line_kind == 0) { ++p51_partial_lost; ++p51_w.partial; }
				if(p51_line_len && p51_line_kind == 1) p51_log_dropped += p51_line_count;
				p51_line_len = p51_line_pos = 0;
				p51_connected = false;
				p51_session_reason = 0; } } }
	#endif
	if(!Serial)
	{   // Keep queued records (drop-newest when full); they are reported after SESSION.
		if(p51_connected)
		{
			if(p51_line_len && p51_line_kind == 0) { ++p51_partial_lost; ++p51_w.partial; }
			if(p51_line_len && p51_line_kind == 1) p51_log_dropped += p51_line_count;
			p51_line_len = p51_line_pos = 0;
			p51_connected = false;
			p51_session_reason = 0;
		}
		return false;
	}
	static uint32_t last_metrics;
	if(!p51_line_len)
	{
		// Marker lines (SESSION, OFF_*, LOG_METRICS/TIMING/COUNTS) carry the sequence number of the
		// next ordinary record and do not consume one, so record sequence numbers stay monotonic
		// even though markers are emitted ahead of queued records.
		const uint16_t next_seq = ((p51_head - p51_tail) & 63) ? p51_records[p51_tail].seq : p51_seq;
		P51_Record r;
		p51_line_kind = 2;
		bool lead_newline = false;
		if(!p51_connected)
		{   // New USB session. Leading '\n' terminates any stale CDC prefix from an earlier session.
			// seq = first sequence number that follows (backlog or next new record); it is not consumed.
			const uint8_t backlog = (p51_head - p51_tail) & 63;
			p51_connected = true;
			++p51_session;
			p51_fill(r, P51_SESSION, p51_session, backlog, p51_pre_drops, next_seq);
			r.raw_len = 5;
			r.raw[0] = p51_partial_lost >> 8; r.raw[1] = p51_partial_lost;
			r.raw[2] = p51_epoch >> 8; r.raw[3] = p51_epoch;
			r.raw[4] = p51_session_reason;
			p51_session_reason = 0;
			// Pre-connection drops are reported here (SESSION.c), not again as LOG_OVERFLOW.
			p51_log_dropped = p51_log_dropped > p51_pre_drops ? p51_log_dropped - p51_pre_drops : 0;
			p51_pre_drops = 0; p51_partial_lost = 0;
			lead_newline = true;
		}
		else if(p51_off_pending)
		{   // Logging re-enabled: report the frozen logging-off window.
			if(p51_report_kind != P51_OFF_TIMING)
			{
				p51_fill(r, P51_OFF_TIMING, p51_off.service_max_us, p51_p99_us(p51_off), p51_off.late_max_us, next_seq);
				p51_report_kind = P51_OFF_TIMING;
			}
			else
			{
				p51_fill(r, P51_OFF_COUNTS, p51_off.late100, p51_off.callbacks, p51_off.suppressed, next_seq);
				const uint16_t l25 = p51_off.late25 > 65535 ? 65535 : p51_off.late25;
				r.raw_len = 2; r.raw[0] = l25 >> 8; r.raw[1] = l25;
				p51_report_kind = 0;
				p51_off_pending = false;
			}
		}
		else if(p51_report_phase)
		{   // second and third line of the once-per-second report (always emitted, even under load)
#ifdef P51_TIMING_INSTR
			if(p51_report_phase >= 4) p51ti_report(r, next_seq);
			else
#endif
			if(p51_report_phase == 2)
			{
				p51_fill(r, P51_LOG_TIMING, p51_w.service_max_us, p51_p99_us(p51_w), p51_w.late_max_us, next_seq);
				p51_w.service_max_us = 0; p51_w.late_max_us = 0;   // maxima are per report interval
				P51TI_SNAPSHOT();
				p51_report_phase = 3;
			}
			else
			{
				p51_fill(r, P51_LOG_COUNTS, p51_w.usb_bytes, p51_w.dropped, p51_w.partial, next_seq);
				const uint16_t l100 = p51_w.late100 > 65535 ? 65535 : p51_w.late100;
				const uint16_t l25 = p51_w.late25 > 65535 ? 65535 : p51_w.late25;
				r.raw_len = 6;
				r.raw[0] = p51_w.high_water;
				r.raw[1] = l100 >> 8; r.raw[2] = l100;
				r.raw[3] = l25 >> 8; r.raw[4] = l25;
				r.raw[5] = p51_epoch;
				p51_report_phase = P51TI_AFTER_COUNTS;
			}
		}
		else if(micros() - last_metrics >= 1000000)
		{   // Once per second, ahead of queued records, so loss stays visible under sustained traffic.
			last_metrics = micros();
			p51_fill(r, P51_LOG_METRICS, p51_log_max_us, (p51_head - p51_tail) & 63, option, next_seq);
			p51_report_phase = 2;
		}
		else if(p51_tail != p51_head)
		{
			r = p51_records[p51_tail];
			p51_tail = (p51_tail + 1) & 63;
			p51_line_kind = 0;
		}
		else if(p51_log_dropped)
		{
			p51_fill(r, P51_LOG_OVERFLOW, p51_log_dropped, p51_log_max_us, 0, p51_seq++);
			p51_line_kind = 1; p51_line_count = p51_log_dropped;
			p51_log_dropped = 0;
		}
		else return false;
		int n = 0;
		if(lead_newline) p51_line[n++] = '\n';
		const int m = snprintf(p51_line + n, sizeof p51_line - n, "P,%u,%lu,%s,%lu,%lu,%lu,",
			(unsigned)r.seq, (unsigned long)r.tick, p51_event_name[r.event],
			(unsigned long)r.a, (unsigned long)r.b, (unsigned long)r.c);
		if(m < 0 || n + m >= (int)sizeof p51_line - 20)
		{   // cannot happen with the current field widths (longest prefix 76 bytes); never lose silently
			if(p51_line_kind == 0) { ++p51_log_dropped; ++p51_w.dropped; }
			return true;
		}
		const int body = n;
		n += m;
		static const char hex[] = "0123456789ABCDEF";
		for(uint8_t i = 0; i < r.raw_len; ++i)
		{
			p51_line[n++] = hex[r.raw[i] >> 4];
			p51_line[n++] = hex[r.raw[i] & 15];
		}
		uint8_t x = 0;
		for(int i = body; i < n; ++i) x ^= (uint8_t)p51_line[i];
		p51_line[n++] = '*'; p51_line[n++] = hex[x >> 4]; p51_line[n++] = hex[x & 15];
		p51_line[n++] = '\n'; p51_line_len = n; p51_line_pos = 0;
	}
	const uint8_t remain = p51_line_len - p51_line_pos;
	const uint8_t chunk = remain > 64 ? 64 : remain;
	#ifdef P51_USB_CONTROL
	const uint32_t sent = p51_usb_send(p51_log_gen, (const uint8_t*)p51_line + p51_line_pos, chunk);   // c4 r3: the line's own generation
	#else
	const uint32_t sent = usb_cdcacm_tx((const uint8_t*)p51_line + p51_line_pos, chunk);
	#endif
	const uint8_t accepted = sent > chunk ? chunk : sent;
	p51_line_pos += accepted;
	p51_w.usb_bytes += accepted;
	if(p51_line_pos == p51_line_len) p51_line_len = p51_line_pos = 0;
	return true;
}
#else
#define p51_log(event,a,b,c) ((void)0)
#endif

//#define FORCE_SGF22_ORIGINAL_ID
#define FORCE_SGF22_CX10_ORIGINAL_ID

#define SGF22_PACKET_PERIOD				11950 //10240
#define SGF22_PAYLOAD_SIZE				12
#define SGF22_BIND_COUNT				50
#define SGF22_RF_NUM_CHANNELS			4

#define SGF22_BIND_RF_CHANNEL			78
#define SGF22_F22S_BIND_RF_CHANNEL		10
#define SGF22_J20_BIND_RF_CHANNEL  		28
#define SGF22_CX10_BIND_RF_CHANNEL		48
#define SGF22_T28_BIND_RF_CHANNEL  		28
#define SGF22_F35_BIND_RF_CHANNEL		28

// F35: A0 bind packets every 15.91ms until the plane acknowledges, then an A1 burst, then 3.97ms flight packets
#define SGF22_F35_BIND_PERIOD			15910
#define SGF22_F35_DATA_PERIOD			3970
#define SGF22_F35_A1_COUNT				14		// ~222.7ms confirmation burst
#define SGF22_F35_PAYLOAD_SIZE			9
// The plane answers with an enhanced payload: empty ACK to an A0 packet, 1 byte status to some flight packets.
// On the bench the flight replies came mostly on one pair of hop channel packets. The TX listens after every packet.
#define F35_FIRST_POLL_US				125		// bind: first TX complete check
#define F35_POLL_US						25		// bind: then every 25us
#define F35_FLIGHT_FIRST_POLL_US		520		// flight: TX completes before ~502us on bench, single check at 520us
#define F35_FLIGHT_POLL_US				95		// flight: fallback check, limited to F35_TX_TIMEOUT_US
#define F35_TX_TIMEOUT_US				600
#define F35_RX_WINDOW_US				700		// listen window of this implementation, not a measured stock value

//packet[8]
#define SGF22_FLAG_3D					0x00
#define SGF22_FLAG_LIGHT				0x04
#define SGF22_FLAG_ROLL					0x08
#define SGF22_FLAG_VIDEO				0x10
#define SGF22_FLAG_6G					0x40
#define SGF22_FLAG_VERTICAL				0xC0

#define SGF22_J20_FLAG_HORIZONTAL		0x80
//#define SGF22_J20_FLAG_SPEED			0x01	// Up/Down trim, not implemented

#define SGF22_FX922_FLAG_BALANCEHIGH	0x01
#define SGF22_FX922_FLAG_BALANCE		0x02

#define SGF22_T28_RTH_SET				0x20
#define SGF22_T28_FLAG_OPTIMIZED		0x80

//packet[9]
#define SGF22_FLAG_TRIMRESET			0x04
#define SGF22_FLAG_PHOTO				0x40	// #define SGF22_J20_FLAG_INVERT  0x40
#define SGF22_J20_FLAG_FIXHEIGHT		0x80

#define SGF22_WRITE_TIME				1000

enum {
	SGF22_DATA1,
	SGF22_DATA2,
	SGF22_DATA3,
	SGF22_RX,
};

// F35 sub protocol: own state machine, shares SGF22 RF setup and hop table
enum F35_State {
	F35_ACQUIRE_SEND_A0 = 0,
	F35_ACQUIRE_WAIT_TX,
	F35_ACQUIRE_LISTEN,
	F35_CONFIRM_A1,
	#ifdef P51_DIAG_USB
	F35_CONFIRM_WAIT_TX,
	F35_CONFIRM_LISTEN,
	F35_CONFIRM_COLD_OFF,	// RX09 only: observe TX_DS 600 us after A1, then power down
	#endif
	F35_FLIGHT_SEND,
	F35_FLIGHT_WAIT_TX,
	F35_FLIGHT_LISTEN
};

static F35_State F35_state;
#ifdef P51_USB_CONTROL
static bool p51_f35_acquiring() { return F35_state <= F35_ACQUIRE_LISTEN; }
#endif
static bool F35_seq_high;		// packet[0] bit 7, cleared for the session once CH6 is used
static uint16_t F35_elapsed;	// time since the start of the current packet slot

static void __attribute__((unused)) F35_build_bind_packet(uint8_t type)
{
	if(type == 0xA0)
	{
		packet[0] = 0xA0;
		packet[1] = 0x09;
		packet[2] = 0x0B;
		packet[3] = 0x81;
		packet[4] = 0x00;
	}
	else
	{
		packet[0] = 0xA1;
		packet[1] = 0x00;
		packet[2] = 0x00;
		packet[3] = 0x00;
		packet[4] = 0x00;
	}
	memcpy(packet + 5, rx_tx_addr + 1, 3);
}

static void __attribute__((unused)) F35_send_bind(uint8_t type)
{
	F35_build_bind_packet(type);
	XN297_SetPower();
	XN297_SetTxRxMode(TX_EN);
	XN297_WriteEnhancedPayload(packet, 8, 0);
}

static void __attribute__((unused)) F35_build_control_packet()
{
	if(CH6_SW)
		F35_seq_high = false;

	// packet_count: slot in a 15 cycles x 8 packets sequence, 2 packets per RF channel
	packet[0] = ((packet_count >> 1) & 0x3C) | (packet_count & 1) | (F35_seq_high ? 0x80 : 0);
	packet[1] = convert_channel_8b(THROTTLE);
	packet[2] = convert_channel_8b(RUDDER);
	packet[3] = convert_channel_8b(ELEVATOR);
	packet[4] = convert_channel_8b(AILERON);

	// X-PILOT mode
	if(Channel_data[CH5] > CHANNEL_MAX_COMMAND)
		packet[5] = 0x18;
	else if(Channel_data[CH5] > CHANNEL_MIN_COMMAND)
		packet[5] = 0x14;
	else
		packet[5] = 0x10;

	packet[6] = CH6_SW ? 0x20 : 0x00;
	packet[7] = 0x10; // trims neutral
	packet[8] = 0x42;
}

static void __attribute__((unused)) F35_send_control()
{
	if(!(packet_count & 1))
		XN297_RFChannel(hopping_frequency[(packet_count >> 1) & 3]);
	F35_build_control_packet();
	XN297_SetPower();
	XN297_SetTxRxMode(TX_EN);
	XN297_WriteEnhancedPayload(packet, SGF22_F35_PAYLOAD_SIZE, 0);
	if(++packet_count == 120)
		packet_count = 0;
}

// F35 telemetry: status byte bit 0 = low battery (A1 raw: 255=OK, 0=low), bits 7..4 = relative battery level
// (A2 raw: 0..255), bits 3..1 not decoded. Neither is a voltage, the radio may scale them. Status is dropped
// after 252 packets (~1s) without answer.
#ifdef SGF22_HUB_TELEMETRY
static uint16_t F35_telem_age;
static uint8_t F35_telem_cooldown;
static void F35_telem_reset()
{
	F35_telem_age = 252;
	F35_telem_cooldown = 0;
	telemetry_link &= ~1;
	telemetry_lost = 1;
}
static void F35_telem_tick()
{
	if(F35_telem_cooldown)
		--F35_telem_cooldown;
	if(F35_telem_age < 252 && ++F35_telem_age == 252)
	{
		telemetry_link &= ~1;
		telemetry_lost = 1;
	}
}
static void F35_telem_decode(uint8_t status)
{
	const uint8_t warning = (status & 1) ? 0 : 255;
	const bool urgent = telemetry_lost || v_lipo1 != warning;
	v_lipo1 = warning;
	v_lipo2 = (status >> 4) * 17;
	F35_telem_age = 0;
	telemetry_lost = 0;
	if(urgent || !F35_telem_cooldown)
	{
		telemetry_link |= 1;
		F35_telem_cooldown = 26; // ~9.7Hz, warning changes are sent immediately
	}
}
#endif

static void __attribute__((unused)) F35_start_flight()
{
	p51_log(FLIGHT_START, rx_tx_addr[1], rx_tx_addr[3], packet_count);
	BIND_DONE;
	XN297_SetTXAddr(rx_tx_addr, 5);
	XN297_SetRXAddr(rx_tx_addr, 1);
	packet_count = 0;
	F35_seq_high = true;
	F35_state = F35_FLIGHT_SEND;
	F35_elapsed = 0;
	#ifdef SGF22_HUB_TELEMETRY
		RX_RSSI = 100; // fixed placeholder, not a signal strength
		F35_telem_reset();
	#endif
}

static void __attribute__((unused)) F35_process_status()
{
	if(!XN297_IsRX())
		return;
	uint8_t len = XN297_ReadEnhancedPayload(packet_in, 1);
	p51_log(OP_REPLY, len, len == 1 ? packet_in[0] : 0, packet_count);
	if(len != 1)
		return;
	#ifdef SGF22_HUB_TELEMETRY
		F35_telem_decode(packet_in[0]);
	#endif
}

static void __attribute__((unused)) SGF22_send_packet()
{
	if(IS_BIND_IN_PROGRESS)
	{
		packet[ 0] = 0x5B;
		packet[ 8] = 0x00;								// ??? do they have to be 0 for bind to succeed ?
		packet[ 9] = 0x00;								// ??? do they have to be 0 for bind to succeed ?
		packet[10] = 0xAA;
		packet[11] = 0x55;
	}
	else
	{
		//hop
		XN297_Hopping(packet_sent & 0x03);				// ??? from the dumps I can't really say how hop and seq are sync, there could be an offset (0,1,2,3)...
		//sequence from 02 to 7A by increments of 4, sometimes with a flag 0x80 from 82 to FA, I can't tell from the dumps when the switch happens
		if( (packet_sent & 0x03) == 0x02)
			packet_count = packet_sent;
		packet_sent++;
		if(packet_sent > 0x7B)
			packet_sent = 0;
		//packet
		packet[0] = 0x1B;
		if (sub_protocol != SGF22_CX10)
		{//SGF22_F22,SGF22_F22S,SGF22_J20
			packet[8] = SGF22_FLAG_3D           			// CH5 -100%, F22 & F22S - 3D mode, J20 - Gyro off  
				| GET_FLAG(CH6_SW, SGF22_FLAG_ROLL)			// roll
				| GET_FLAG(CH7_SW, SGF22_FLAG_LIGHT)		// push up throttle trim for light in the stock TX
				| GET_FLAG(CH9_SW, SGF22_FLAG_VIDEO)		// push down throttle trim for video in the stock TX
				| GET_FLAG(CH11_SW, SGF22_FX922_FLAG_BALANCE)
				| GET_FLAG(CH12_SW, SGF22_FX922_FLAG_BALANCEHIGH)
				| GET_FLAG(CH13_SW, SGF22_T28_RTH_SET);
			if(Channel_data[CH5] > CHANNEL_MAX_COMMAND)
				packet[8] |= ( sub_protocol == SGF22_T28 ? SGF22_T28_FLAG_OPTIMIZED : SGF22_FLAG_VERTICAL);  // CH5 100%,  vertical mode (torque)    
			else if(Channel_data[CH5] > CHANNEL_MIN_COMMAND )
				packet[8] |= ( sub_protocol == SGF22_J20 ? SGF22_J20_FLAG_HORIZONTAL : SGF22_FLAG_6G );     // CH5 0%, F22 & F22S - 6G mode, J20 - Horizontal mode
		}
		else //SGF22_CX10 114548
		{
			if(CH6_SW)
				flags = 0x06;								// high rate
			else
				if(Channel_data[CH6] < CHANNEL_MIN_COMMAND)
					flags = 0x04;							// low rate
				else
					flags = 0x05;							// mid rate
			packet[8] = flags
				| GET_FLAG(CH5_SW, 0x08);					// flip
		}
		packet[9] = GET_FLAG(CH8_SW, SGF22_FLAG_PHOTO)		// F22: photo, press in throttle trim in the stock TX, J20: invert flight
			| GET_FLAG(CH10_SW, ( sub_protocol == SGF22_J20 ? SGF22_J20_FLAG_FIXHEIGHT : SGF22_FLAG_TRIMRESET )) ;   // F22: Both sticks down inwards in the stock TX, J20: Altitude hold
		packet[10] = 0x42;									// no fine tune
		packet[11] = 0x10;									// no fine tune
	}
	if(sub_protocol == SGF22_F22S || sub_protocol == SGF22_T28)
		packet[0] += 6;
	else if (sub_protocol == SGF22_J20)
    		packet[0] += 3; 
	else if (sub_protocol == SGF22_CX10)
    		packet[0] += 0x6A; 
	packet[1] = packet_count;								// sequence
	packet[2] = rx_tx_addr[2];
	packet[3] = rx_tx_addr[3];
	packet[4] = convert_channel_8b(THROTTLE);
	packet[5] = convert_channel_8b(RUDDER);
	packet[6] = convert_channel_8b(ELEVATOR);
	packet[7] = convert_channel_8b(AILERON);

	XN297_SetPower();
	XN297_SetTxRxMode(TX_EN);
	if (sub_protocol != SGF22_CX10)
		XN297_WriteEnhancedPayload(packet, SGF22_PAYLOAD_SIZE,0);
	else
		XN297_WritePayload(packet, SGF22_PAYLOAD_SIZE);
	#if 0
		debug_time("");
		for(uint8_t i=0; i<SGF22_PAYLOAD_SIZE; i++)
			debug(" %02X",packet[i]);
		debugln("");
	#endif
}

static void __attribute__((unused)) SGF22_set_hops(uint8_t high, uint8_t low)
{
	// Row = (uint8_t)(high+low) % 5, the sum wrapping at 8 bits. Same result as the original
	// ((high<<8)|low) % 5 with its carry correction, since 256 = 1 mod 5
	uint8_t val = uint8_t(high + low) % 5;

	static const uint8_t hop[5][4] =
	{ { 0x0C, 0x2A, 0x1B, 0x39 },
	  { 0x0F, 0x2D, 0x1E, 0x3D },
	  { 0x12, 0x31, 0x21, 0x41 },
	  { 0x15, 0x34, 0x24, 0x44 },
	  { 0x18, 0x37, 0x27, 0x47 } };
	memcpy(hopping_frequency, &hop[val], SGF22_RF_NUM_CHANNELS);

	/*//Same code size...
	hopping_frequency[0] = 0x0C + 3 * val;
	hopping_frequency[1] = hopping_frequency[0] + 0x1E;
	if(val > 1) hopping_frequency[1]++;
	hopping_frequency[2] = hopping_frequency[0] + 0x0F;
	hopping_frequency[3] = hopping_frequency[1] + 0x0F;
	if(val    ) hopping_frequency[3]++;*/

}

static void __attribute__((unused)) SGF22_initialize_txid()
{
	SGF22_set_hops(rx_tx_addr[2], rx_tx_addr[3]);
	#ifdef FORCE_SGF22_ORIGINAL_ID
		rx_tx_addr[2] = 0x1F;	// TX2:27 TX3:2B
		rx_tx_addr[3] = 0x61;	// TX2:51 TX3:0C
		memcpy(hopping_frequency,"\x15\x34\x24\x44", SGF22_RF_NUM_CHANNELS);    //Original dump=>21=0x15,52=0x34,36=0x24,68=0x44
	#endif
	#ifdef FORCE_SGF22_CX10_ORIGINAL_ID
		if(sub_protocol == SGF22_CX10)
		{
			if(rx_tx_addr[3] & 1)
			{
				rx_tx_addr[2] = 0x4C;
				rx_tx_addr[3] = 0xD7;
				memcpy(hopping_frequency, "\x37\x42\x47\x3c", SGF22_RF_NUM_CHANNELS);
			}
			else
			{
				rx_tx_addr[2] = 0x50;
				rx_tx_addr[3] = 0xE1;
				memcpy(hopping_frequency, "\x3b\x4b\x46\x41", SGF22_RF_NUM_CHANNELS);
			}
		}
	#endif
	#if 0
		debug("ID: %02X %02X, C: ",rx_tx_addr[2],rx_tx_addr[3]);
		for(uint8_t i=0; i<SGF22_RF_NUM_CHANNELS; i++)
			debug(" %02X",hopping_frequency[i]);
		debugln("");
	#endif
}

static void __attribute__((unused)) SGF22_RF_init()
{
	XN297_Configure(XN297_CRCEN, XN297_SCRAMBLED, XN297_1M);
	XN297_SetTXAddr((uint8_t*)"\xC7\x95\x3C\xBB\xA5", 5);
	#ifdef SGF22_HUB_TELEMETRY
		XN297_SetRXAddr((uint8_t*)"\xC7\x95\x3C\xBB\xA5", SGF22_PAYLOAD_SIZE);
	#endif

	const uint8_t bind_chan[] = {SGF22_BIND_RF_CHANNEL, SGF22_F22S_BIND_RF_CHANNEL, SGF22_J20_BIND_RF_CHANNEL, SGF22_CX10_BIND_RF_CHANNEL, SGF22_T28_BIND_RF_CHANNEL, SGF22_F35_BIND_RF_CHANNEL};
	XN297_RFChannel(bind_chan[sub_protocol]);	// Set bind channel
}

static void __attribute__((unused)) F35_set_hops()
{
	// Hop row and channel order from the 8-bit sum of the three identity bytes sent in the
	// bind packet and flight address (rx_tx_addr[1..3]): row = sum % 5, order = sum & 3.
	// Orders are positions in the SGF22 hop table row, e.g. row 4 = 24,55,39,71:
	// 0: table order 24,55,39,71 | 1: descending 24,71,55,39 | 2: ascending 24,39,55,71 | 3: table reversed 24,71,39,55
	static const uint8_t order[4][4] = { { 0, 1, 2, 3 }, { 0, 3, 1, 2 }, { 0, 2, 1, 3 }, { 0, 3, 2, 1 } };
	const uint8_t sum = rx_tx_addr[1] + rx_tx_addr[2] + rx_tx_addr[3];
	SGF22_set_hops(sum, 0);
	uint8_t row[SGF22_RF_NUM_CHANNELS];
	memcpy(row, hopping_frequency, SGF22_RF_NUM_CHANNELS);
	for(uint8_t i = 0; i < SGF22_RF_NUM_CHANNELS; ++i)
		hopping_frequency[i] = row[order[sum & 3][i]];
}

#ifdef P51_USB_CONTROL
// e1: identity of a runtime candidate. Derivation is the same rule as F35_initialize_identity / F35_set_hops
// (CRC-8/0x07 over a0 id0 id1 id2; selector = id0+id1+id2; row = selector % 5; order = selector & 3), then each
// explicit override replaces its derived value. The effective values are captured from the variables themselves.
static void F35_initialize_candidate(const p51ctl::Cand &c)
{
	rx_tx_addr[0] = c.a0; rx_tx_addr[1] = c.id[0]; rx_tx_addr[2] = c.id[1]; rx_tx_addr[3] = c.id[2];
	crc8 = 0;
	crc8_polynomial = 0x07;
	for(uint8_t i = 0; i < 4; ++i)
		crc8_update(rx_tx_addr[i]);
	rx_tx_addr[4] = (c.ov & p51ctl::OV_CRC) ? c.crc : crc8;
	static const uint8_t order[4][4] = { { 0, 1, 2, 3 }, { 0, 3, 1, 2 }, { 0, 2, 1, 3 }, { 0, 3, 2, 1 } };
	const uint8_t sum = rx_tx_addr[1] + rx_tx_addr[2] + rx_tx_addr[3];
	const uint8_t row = (c.ov & p51ctl::OV_ROW) ? c.row : sum % 5;
	const uint8_t ord = (c.ov & p51ctl::OV_ORD) ? c.ord : sum & 3;
	SGF22_set_hops(row, 0);				// row % 5 == row for 0..4
	uint8_t r[SGF22_RF_NUM_CHANNELS];
	memcpy(r, hopping_frequency, SGF22_RF_NUM_CHANNELS);
	for(uint8_t i = 0; i < SGF22_RF_NUM_CHANNELS; ++i)
		hopping_frequency[i] = r[order[ord][i]];
	if(c.ov & p51ctl::OV_HOP)
		memcpy(hopping_frequency, c.hop, SGF22_RF_NUM_CHANNELS);
	p51ctl::note_effective(p51ctl::CUSTOM, rx_tx_addr, hopping_frequency, row, ord, c.a1, c.fl, c.ov, p51_epoch);
}
#endif

static void __attribute__((unused)) F35_initialize_identity()
{
	rx_tx_addr[0] = 0x55;
	rx_tx_addr[1] = rx_tx_addr[2];
	rx_tx_addr[2] = 0;
	#ifdef P51_DIAG_USB
		// As in f192b16 F35_select_identity, the radio receiver number
		// selects the complete identity before CRC and hop derivation.
		#ifdef P51_USB_CONTROL
			p51ctl_ensure();
			// e1: a bind is ours only if this restart was raised by control with a bind request, and (e2) the radio does
			// not ask for one itself: its request can arrive in the very Update_All that acts on ours
			const uint8_t p51_preset = p51ctl::init_preset(RX_num, IS_BIND_IN_PROGRESS, p51ctl_raised && p51ctl_bind_raised && !p51ctl_radio_asks_bind(), millis());
			p51ctl_bind_raised = false;
			if(p51_preset == p51ctl::CUSTOM)
			{	const p51ctl::Cand &c = p51ctl::active_cand();
				p51_config.high = c.id[0]; p51_config.low = c.id[2]; p51_config.a1_count = c.a1;
				p51_config.listen = c.fl & p51ctl::FL_LIS; p51_config.stock_grid = c.fl & p51ctl::FL_GRID;
				p51_config.reconnect = c.fl & p51ctl::FL_RC; p51_config.cold_a1 = c.fl & p51ctl::FL_COLD;
				F35_initialize_candidate(c);
				return; }
			p51_config = p51_configs[p51_preset < sizeof(p51_configs) / sizeof(p51_configs[0]) ? p51_preset : 0];
		#else
		p51_config = p51_configs[RX_num < sizeof(p51_configs) / sizeof(p51_configs[0]) ? RX_num : 0];
		#endif
		rx_tx_addr[1] = p51_config.high;
		rx_tx_addr[3] = p51_config.low;
	#endif
	crc8 = 0;
	crc8_polynomial = 0x07;
	for(uint8_t i = 0; i < 4; ++i)
		crc8_update(rx_tx_addr[i]);
	rx_tx_addr[4] = crc8;
	F35_set_hops();
	#ifdef P51_USB_CONTROL
	{	const uint8_t sum = rx_tx_addr[1] + rx_tx_addr[2] + rx_tx_addr[3];
		const uint8_t fl = (p51_config.stock_grid ? p51ctl::FL_GRID : 0) | (p51_config.listen ? p51ctl::FL_LIS : 0)
			| (p51_config.cold_a1 ? p51ctl::FL_COLD : 0) | (p51_config.reconnect ? p51ctl::FL_RC : 0);
		p51ctl::note_effective(p51ctl::S.active, rx_tx_addr, hopping_frequency, sum % 5, sum & 3, p51_config.a1_count, fl, 0, p51_epoch); }
	#endif
}

#ifdef P51_DIAG_USB
// Bounded version of the preserved CONFIRM_LISTEN decoder. RX width is ten
// for a six-byte response; XN297_ReceivePayload(raw, 8) adds two CRC bytes.
// Never trust a corrupt PCF length.
extern bool xn297_crc;
extern uint8_t xn297_addr_len;
extern uint8_t xn297_rx_addr[5];
static void XN297_scramble_init();
static uint8_t XN297_unscramble_crc(uint8_t);
static uint8_t p51_read_confirm()
{
	uint8_t raw[10];
	XN297_ReceivePayload(raw, 8);
	crc = 0xFFFF;
	XN297_scramble_init();
	for(uint8_t i = 0; i < xn297_addr_len; ++i)
		XN297_unscramble_crc(xn297_rx_addr[xn297_addr_len - i - 1]);
	uint8_t n = XN297_unscramble_crc(raw[0]) >> 1;
	if(n > 6) return 255;
	for(uint8_t i = 0; i < n; ++i)
	{
		packet_in[i] = bit_reverse(((raw[i + 1] << 2) | (raw[i + 2] >> 6)) ^ (xn297_lfsr >> 22));
		XN297_unscramble_crc(raw[i + 1]);
	}
	crc16_update((raw[n + 1] ^ (xn297_lfsr >> 24)) & 0xC0, 2);
	if(!xn297_crc) return n;
	crc = ~crc ^ (xn297_lfsr >> 14);
	uint16_t seen = (raw[n + 1] << 10) | (raw[n + 2] << 2) | (raw[n + 3] >> 6);
	return crc == seen ? n : 255;
}
#endif

static void __attribute__((unused)) F35_init()
{
	#ifdef P51_DIAG_USB
		p51_new_epoch();	// experiment boundary: unsent records of the previous experiment are discarded and counted
	#endif
	F35_initialize_identity();
	#ifdef P51_DIAG_USB
		p51_a0_sent = 0;
		p51_post_ack_a0 = 0;
		#ifdef P51_USB_CONTROL
			p51_a1_cancel = false;
		#endif
	#endif
	SGF22_RF_init();
	p51_log(IDENT, ((uint32_t)rx_tx_addr[1] << 16) | ((uint32_t)rx_tx_addr[2] << 8) | rx_tx_addr[3], rx_tx_addr[4], ((uint32_t)hopping_frequency[0] << 24) | ((uint32_t)hopping_frequency[1] << 16) | ((uint32_t)hopping_frequency[2] << 8) | hopping_frequency[3]);
	#ifdef P51_DIAG_USB
		if(p51_config.reconnect)
		{
			p51_log(RECONNECT, RX_num, 0, 0);
			F35_start_flight();
			return;
		}
	#endif
	if(!IS_BIND_IN_PROGRESS)
	{
		F35_start_flight();
		return;
	}
	F35_state = F35_ACQUIRE_SEND_A0;
	bind_counter = 0xFFFF;
	XN297_SetRXAddr((uint8_t*)"\xC7\x95\x3C\xBB\xA5", 0);
}

static uint16_t __attribute__((unused)) F35_callback()
{
	// Bind stopped by the radio (End_Bind sets bind_counter) before the plane answered: go to flight without A1
	if(F35_state <= F35_ACQUIRE_LISTEN && bind_counter != 0xFFFF)
	{
		XN297_SetTxRxMode(TXRX_OFF);
		if(bind_counter <= 1)
		{
			bind_counter = 0;
			F35_start_flight();
		}
		else
			--bind_counter;
		return SGF22_F35_BIND_PERIOD;
	}

	switch(F35_state)
	{
		case F35_ACQUIRE_SEND_A0:
			p51_log(A0_SEND, p51_a0_sent + 1, 0, 0);
			F35_send_bind(0xA0);
			#ifdef P51_DIAG_USB
				++p51_a0_sent;
			#endif
			F35_elapsed = F35_FIRST_POLL_US;
			F35_state = F35_ACQUIRE_WAIT_TX;
			return F35_FIRST_POLL_US;

		case F35_ACQUIRE_WAIT_TX:
		case F35_FLIGHT_WAIT_TX:
		{
			const bool acquiring = F35_state == F35_ACQUIRE_WAIT_TX;
			if(!XN297_IsPacketSent())
			{
				if(F35_elapsed < F35_TX_TIMEOUT_US)
				{
					uint16_t poll_us = acquiring ? F35_POLL_US : F35_FLIGHT_POLL_US;
					if(!acquiring && poll_us > F35_TX_TIMEOUT_US - F35_elapsed)
						poll_us = F35_TX_TIMEOUT_US - F35_elapsed;
					F35_elapsed += poll_us;
					return poll_us;
				}
				F35_state = acquiring ? F35_ACQUIRE_SEND_A0 : F35_FLIGHT_SEND;
				if(acquiring) p51_log(A0_TX_TIMEOUT, p51_a0_sent, F35_elapsed, 0);
				return (acquiring ? SGF22_F35_BIND_PERIOD : SGF22_F35_DATA_PERIOD) - F35_elapsed;
			}
			if(acquiring) p51_log(A0_TX_DONE, p51_a0_sent, F35_elapsed, 0);
			XN297_SetTxRxMode(RX_EN);
			F35_elapsed += F35_RX_WINDOW_US;
			F35_state = acquiring ? F35_ACQUIRE_LISTEN : F35_FLIGHT_LISTEN;
			return F35_RX_WINDOW_US;
		}

		case F35_ACQUIRE_LISTEN:
		{
			bool ack = false;
			bool rx = XN297_IsRX();
			uint8_t len = 255;
			if(rx) { len = XN297_ReadEnhancedPayload(packet_in, 0); ack = len == 0; }
			XN297_SetTxRxMode(TXRX_OFF);
			#ifdef P51_DIAG_USB
				p51_log(A0_LISTEN, p51_a0_sent, rx ? len : 255, F35_elapsed);
				if(p51_post_ack_a0)
				{
					p51_log(A0_POST_ACK, 3 - p51_post_ack_a0, rx ? len : 255, 0);
					if(--p51_post_ack_a0 == 0)
					{
						F35_state = F35_CONFIRM_A1;
						bind_counter = p51_config.a1_count;
						if(p51_config.listen)
							XN297_SetRXAddr((uint8_t*)"\xC7\x95\x3C\xBB\xA5", 6);
					}
					else F35_state = F35_ACQUIRE_SEND_A0;
					return F35_elapsed >= SGF22_F35_BIND_PERIOD ? F35_POLL_US : SGF22_F35_BIND_PERIOD - F35_elapsed;
				}
			#endif
			if(ack)
			{
				p51_log(ACK_EMPTY, p51_a0_sent, F35_elapsed, 0);
				#ifdef P51_DIAG_USB
					if(p51_config.stock_grid)
					{
						p51_post_ack_a0 = 2;
						F35_state = F35_ACQUIRE_SEND_A0;
						return F35_elapsed >= SGF22_F35_BIND_PERIOD ? F35_POLL_US : SGF22_F35_BIND_PERIOD - F35_elapsed;
					}
				#endif
				debugln("F35 bind ACK detected");
				F35_state = F35_CONFIRM_A1;
				#ifdef P51_DIAG_USB
					bind_counter = p51_config.a1_count;
					if(p51_config.listen)
						XN297_SetRXAddr((uint8_t*)"\xC7\x95\x3C\xBB\xA5", 6);
				#else
					bind_counter = SGF22_F35_A1_COUNT;
				#endif
				return 100;
			}
			F35_state = F35_ACQUIRE_SEND_A0;
			if(F35_elapsed >= SGF22_F35_BIND_PERIOD)
				return F35_POLL_US;
			return SGF22_F35_BIND_PERIOD - F35_elapsed;
		}

		case F35_CONFIRM_A1:
			#ifdef P51_USB_CONTROL
				if(p51_a1_cancel)
				{	// e2 (CF-27): the computer's bind was revoked: same exit as a finished burst, without another A1
					p51_a1_cancel = false; p51_a1_unobserved = 0;
					XN297_SetTxRxMode(TXRX_OFF);
					F35_start_flight();
					return SGF22_F35_BIND_PERIOD;
				}
			#endif
			#ifdef P51_DIAG_USB
				// Passive completion check of the previous A1: one STATUS read, no register write.
				// TX_DS stays latched until F35_send_bind -> XN297_SetTxRxMode(TX_EN) clears it below.
				if(p51_a1_unobserved)
				{
					p51_log(A1_TX_LATCHED, p51_a1_unobserved, XN297_IsPacketSent() ? 1 : 0, SGF22_F35_BIND_PERIOD);
					p51_a1_unobserved = 0;
				}
				p51_log(A1_SEND, p51_config.a1_count - bind_counter + 1, bind_counter, 0);
			#else
				p51_log(A1_SEND, SGF22_F35_A1_COUNT - bind_counter + 1, bind_counter, 0);
			#endif
			F35_send_bind(0xA1);
			#ifdef P51_DIAG_USB
				// RX00/01/02/05 preserve V13's confirmation radio-register writes. TX_DS of
				// this A1 is read passively at the next callback (A1_TX_LATCHED).
				if(!p51_config.listen && !p51_config.stock_grid && !p51_config.cold_a1)
				{
					p51_a1_unobserved = p51_config.a1_count - bind_counter + 1;
					if(--bind_counter == 0) F35_start_flight();
					return SGF22_F35_BIND_PERIOD;
				}
				if(p51_config.cold_a1)
				{	// RX09: same A1 write and start time; one extra callback at +600 us
					p51_a1_unobserved = p51_config.a1_count - bind_counter + 1;
					--bind_counter;
					F35_state = F35_CONFIRM_COLD_OFF;
					return F35_TX_TIMEOUT_US;
				}
				--bind_counter;
				F35_elapsed = F35_FIRST_POLL_US;
				F35_state = F35_CONFIRM_WAIT_TX;
				return F35_FIRST_POLL_US;
			#else
				if(--bind_counter == 0)
					F35_start_flight();
				return SGF22_F35_BIND_PERIOD;
			#endif

		#ifdef P51_DIAG_USB
		case F35_CONFIRM_WAIT_TX:
		{
			if(!XN297_IsPacketSent())
			{
				if(F35_elapsed < F35_TX_TIMEOUT_US)
				{
					F35_elapsed += F35_POLL_US;
					return F35_POLL_US;
				}
				p51_log(A1_TX_TIMEOUT, p51_config.a1_count - bind_counter, F35_elapsed, 0);
				// No power-down: V13 never interrupts an A1. Completion is re-checked
				// passively at the next callback.
				p51_a1_unobserved = p51_config.a1_count - bind_counter;
			}
			else
			{
				p51_log(A1_TX_DONE, p51_config.a1_count - bind_counter, F35_elapsed, 0);
				if(p51_config.listen)
				{
					XN297_SetTxRxMode(RX_EN);
					F35_elapsed += F35_RX_WINDOW_US;
					F35_state = F35_CONFIRM_LISTEN;
					return F35_RX_WINDOW_US;
				}
				XN297_SetTxRxMode(TXRX_OFF);
			}
			if(!bind_counter) F35_start_flight(); else F35_state = F35_CONFIRM_A1;
			return SGF22_F35_BIND_PERIOD - F35_elapsed;
		}

		case F35_CONFIRM_LISTEN:
		{
			const bool rx = XN297_IsRX();
			const uint8_t n = rx ? p51_read_confirm() : 255;
			XN297_SetTxRxMode(TXRX_OFF);
			if(rx)
			{
				p51_record(P51_A1_REPLY, n, p51_config.a1_count - bind_counter, 0,
					n <= 6 ? packet_in : 0, n <= 6 ? n : 0);
				if(n == 6 && (packet_in[0] == 0x50 || packet_in[0] == 0x51))
					p51_record((packet_in[3] == rx_tx_addr[1] && packet_in[4] == rx_tx_addr[2] && packet_in[5] == rx_tx_addr[3]) ? P51_A1_ECHO_OK : P51_A1_ECHO_BAD,
						packet_in[0], p51_config.a1_count - bind_counter, 0);
			}
			else p51_log(A1_RX_TIMEOUT, p51_config.a1_count - bind_counter, F35_elapsed, 0);
			// Return to V13's inter-A1 state (powered PTX standby) through power-down:
			// never a direct PRX->PTX switch while CE is held active.
			XN297_SetTxRxMode(TX_EN);
			if(!bind_counter) F35_start_flight(); else F35_state = F35_CONFIRM_A1;
			return SGF22_F35_BIND_PERIOD - F35_elapsed;
		}

		case F35_CONFIRM_COLD_OFF:
		{	// RX09: observe completion 600 us after the A1 deadline; power down only after TX_DS
			// so an unfinished transmission is never truncated.
			const bool done = XN297_IsPacketSent();
			p51_log(A1_TX_LATCHED, p51_a1_unobserved, done ? 1 : 0, F35_TX_TIMEOUT_US);
			if(done)
			{
				XN297_SetTxRxMode(TXRX_OFF);
				p51_a1_unobserved = 0;
			}
			if(!bind_counter) F35_start_flight(); else F35_state = F35_CONFIRM_A1;
			return SGF22_F35_BIND_PERIOD - F35_TX_TIMEOUT_US;
		}
		#endif

		case F35_FLIGHT_SEND:
			#ifdef P51_DIAG_USB
				if(p51_a1_unobserved)
				{	// last A1: read before F35_send_control's TX_EN clears STATUS
					p51_log(A1_TX_LATCHED, p51_a1_unobserved, XN297_IsPacketSent() ? 1 : 0, SGF22_F35_BIND_PERIOD);
					p51_a1_unobserved = 0;
				}
			#endif
			#ifdef SGF22_HUB_TELEMETRY
				F35_telem_tick();
			#endif
			F35_send_control();
			F35_elapsed = F35_FLIGHT_FIRST_POLL_US;
			F35_state = F35_FLIGHT_WAIT_TX;
			return F35_FLIGHT_FIRST_POLL_US;

		case F35_FLIGHT_LISTEN:
			F35_process_status();
			XN297_SetTxRxMode(TXRX_OFF);

			F35_state = F35_FLIGHT_SEND;
			if(F35_elapsed >= SGF22_F35_DATA_PERIOD)
				return F35_POLL_US;
			return SGF22_F35_DATA_PERIOD - F35_elapsed;

	}
	return SGF22_F35_DATA_PERIOD;

}

uint16_t SGF22_callback()
{
	#ifdef P51_DIAG_USB
		// Callback lateness: loop() adds the return value to OCR1A only after this callback returns,
		// so OCR1A still holds the deadline that fired. Includes the TX_MAIN_PAUSE/tx_pause() path
		// between the compare flag and this point (a few us). 2 register reads, 0.5 us ticks.
		p51_note_callback((uint16_t)(TCNT1 - OCR1A));
	#endif
	if(sub_protocol == SGF22_F35)
		return F35_callback();

	#ifdef SGF22_HUB_TELEMETRY
		bool rx = false;
		static uint8_t telem_count = 0;
	#endif

	switch(phase)
	{
		case SGF22_DATA1:
			#ifdef MULTI_SYNC
				telemetry_set_input_sync(SGF22_PACKET_PERIOD);
			#endif
	#ifdef SGF22_HUB_TELEMETRY
			rx = XN297_IsRX();
			XN297_SetTxRxMode(TXRX_OFF);
	#endif
			SGF22_send_packet();
			if(IS_BIND_IN_PROGRESS)
			{
				if(--bind_counter==0)
					BIND_DONE;
			}
	#ifdef SGF22_HUB_TELEMETRY
			if(rx)
			{
				uint8_t p_len = XN297_ReadEnhancedPayload(packet_in, SGF22_PAYLOAD_SIZE);
				if(p_len == 3 && packet_in[0] == rx_tx_addr[2] && packet_in[1] == rx_tx_addr[3])
				{//packets: 00 0B 00 -> 00 0B 01
					telemetry_link = 1;
					v_lipo1 = packet_in[2] ? 0 : 255;	//2.9V for 1S, 7.0V for 2S
					telemetry_lost = 0;
					telem_count = 0;
				}
				#if 0
					debug("L %d ",p_len);
					debug("RX");
					for(uint8_t i=0; i<SGF22_PAYLOAD_SIZE; i++)
						debug(" %02X",packet_in[i]);
					debugln("");
				#endif
			}
			if(telem_count > 4*63)				// Around 3.5sec with no telemetry
				telemetry_lost = 1;
			else
			{
				telem_count++;
				if(!telemetry_lost && (telem_count & 0x3F) == 0)
				{// Should have received a telem packet but... Send telem to the radio to keep it alive
					telemetry_link = 1;
					#if 0
						debugln("Miss");
					#endif
				}
			}

	#endif
			phase++;
			break;
		case SGF22_DATA2:
		case SGF22_DATA3:
			//send 3 times in total the same packet
			XN297_ReSendPayload();
			phase++;
			break;
		default: //SGF22_RX
	#ifdef SGF22_HUB_TELEMETRY
			/*{ // Wait for packet to be sent before switching to receive mode
				uint16_t start=(uint16_t)micros(), count=0;
				while ((uint16_t)((uint16_t)micros()-(uint16_t)start) < 500)
				{
					if(XN297_IsPacketSent())
						break;
					count++;
				}
				debugln("%d",count);
			}*/
			//Switch to RX
			XN297_SetTxRxMode(TXRX_OFF);
			XN297_SetTxRxMode(RX_EN);
	#endif
			phase = SGF22_DATA1;
			return SGF22_PACKET_PERIOD - 3*1550;
	}
	return 1550;
}

void SGF22_init()
{
	if(sub_protocol == SGF22_F35)
	{
		F35_init();
		return;
	}

	BIND_IN_PROGRESS;	// autobind protocol
	SGF22_initialize_txid();
	SGF22_RF_init();
	bind_counter=SGF22_BIND_COUNT;
	packet_sent = packet_count = 0x26;	// TX2:26 TX3:26
	phase = SGF22_DATA1;
	#ifdef SGF22_HUB_TELEMETRY
		RX_RSSI = 100;		// Dummy value
		telemetry_lost = 1;
	#endif
}

#endif
