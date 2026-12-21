// PC harness for the firmware's control core: compiles fw/control-src/Multiprotocol/P51_usb_control.h unchanged.
// Build: g++ -O1 -shared -fPIC -o libp51ctl.so p51ctl_harness.cpp -I ../fw/control-src/Multiprotocol
#include <stdint.h>
#include <string>
static uint32_t H_now; static uint8_t H_option = 2, H_tx = 0; static bool H_bind, H_host = true, H_scope = true; static uint16_t H_epoch;
static std::string H_in;
static const uint8_t H_tab[10][7] = {   // R2 p51_configs (checked against the image by test_binary_inspection)
	{0x08,0x14,14,0,0,0,0},{0x09,0x13,14,0,0,0,0},{0x09,0x13,28,0,0,0,0},{0x09,0x13,28,1,0,0,0},{0x09,0x13,28,1,1,0,0},
	{0x41,0x0F,14,0,0,0,0},{0x41,0x0F,28,1,1,0,0},{0x09,0x13,0,0,0,1,0},{0x08,0x14,0,0,0,1,0},{0x08,0x14,14,0,0,0,1}};
static uint32_t p51ctl_now_ms() { return H_now; }
static uint8_t p51ctl_option() { return H_option; }
static uint8_t p51ctl_edgetx_preset() { return H_tx; }
static bool p51ctl_binding() { return H_bind; }
static bool p51ctl_host_present() { return H_host; }
static bool p51ctl_in_scope() { return H_scope; }
#ifdef P51CTL_C3X
// c3x glue mirror: absolute byte counters, the DTR-rise latch (USB interrupt) and the masked take (no interrupts on the PC)
static uint32_t H_taken, H_cut, H_gen;
static int p51ctl_take() { if(H_in.empty()) return -1; int c = (uint8_t)H_in[0]; H_in.erase(0, 1); H_taken++; return c; }
static uint32_t p51ctl_usb_generation() { return H_gen; }
static void p51ctl_note_absent() { H_cut = H_taken; }
static uint32_t p51ctl_stale_left() { const int32_t d = (int32_t)(H_cut - H_taken); return d > 0 ? (uint32_t)d : 0; }
static int p51ctl_read_byte() { if(!H_host || H_in.empty()) return -1; return p51ctl_take(); }
static int p51ctl_discard_byte() { if(H_in.empty()) return -1; return p51ctl_take(); }
#else
static int p51ctl_read_byte() { if(!H_host || H_in.empty()) return -1; int c = (uint8_t)H_in[0]; H_in.erase(0, 1); return c; }
static int p51ctl_discard_byte() { if(H_in.empty()) return -1; int c = (uint8_t)H_in[0]; H_in.erase(0, 1); return c; }
#endif
static bool p51ctl_preset_row(uint8_t i, uint8_t row[7]) { if(i >= 10) return false; for(int k = 0; k < 7; k++) row[k] = H_tab[i][k]; return true; }
static uint16_t p51ctl_epoch() { return H_epoch; }
#ifdef P51CTL_C3X
#define P51CTL_FW_ID "p51r2c3x"
#else
#define P51CTL_FW_ID "p51r2c2"
#endif
#include "P51_usb_control.h"
static bool H_flag, H_raised; static uint32_t H_restarts, H_withdrawn;
extern "C" {
void h_reset() { p51ctl::init(); H_now = 1000; H_option = 2; H_tx = 0; H_bind = false; H_host = true; H_epoch = 1; H_in.clear(); H_flag = false; H_restarts = 0;
	H_scope = true; H_raised = false; H_withdrawn = 0;
#ifdef P51CTL_C3X
	H_taken = H_cut = H_gen = 0;
#endif
	p51ctl::init_preset(H_tx, false); }
void h_set(int option, int tx, int bind, int host) { H_option = option; H_tx = tx; H_bind = bind; H_host = host; }
void h_time(uint32_t ms) { H_now = ms; }
void h_scope(int s) { H_scope = s; }
void h_radio_restart() { H_flag = true; }   // a radio-side request: Update_All raises AND consumes it (call h_protocol_init next)
void h_feed(const char *b, int n) { H_in.append(b, n); }
#ifdef P51CTL_C3X
// SET_CONTROL_LINE_STATE with DTR rising, as the c3x interrupt hook latches it
void h_dtr_rise() { H_cut = H_taken + (uint32_t)H_in.size(); H_gen++; }
void h_counters(uint32_t taken) { H_taken = H_cut = taken; }       // start the byte counters anywhere (2^32 wrap tests)
uint32_t h_stale_left() { return p51ctl_stale_left(); }
#endif
int h_pending_in() { return (int)H_in.size(); }
// one service call as the c2 glue does it: poll, withdraw/raise the restart flag, hand over the reply
int h_service(char *out, int max)
{	out[0] = 0;
	const bool had = p51ctl::S.out_len;
	int r = p51ctl::poll() ? 1 : 0;
	if(!had && p51ctl::S.out_len) r = 2;
	if(H_raised && !H_flag) H_raised = false;
	if(H_raised && !p51ctl::S.restart_req) { H_flag = false; H_raised = false; H_withdrawn++; }
	if(p51ctl::S.restart_req && !H_flag && H_scope) { H_flag = true; H_raised = true; H_restarts++; }
	if(!H_host) { p51ctl::out_drop(); return r; }
	const char *p; uint8_t a = p51ctl::out_avail(p); int n = 0;
	while(a && n < max - 1) { int c = a > 64 ? 64 : a; for(int i = 0; i < c; i++) out[n++] = p[i]; p51ctl::out_consume(c); a = p51ctl::out_avail(p); }
	out[n] = 0; return n ? 2 : r; }
// protocol_init as Multiprotocol.ino runs it when the flag is set: new epoch, then F35_initialize_identity
int h_poll_only() { return p51ctl::poll() ? 1 : 0; }   // a host that does not read: replies are not taken
int h_protocol_init() { H_flag = false; H_epoch++; return H_scope ? p51ctl::init_preset(H_tx, H_bind) : -1; }   // other protocols never consult the presets
int h_flag() { return H_flag; }
int h_restarts() { return (int)H_restarts; }
int h_withdrawn() { return (int)H_withdrawn; }
long h_stat(int k)
{	const p51ctl::State &s = p51ctl::S;
	long v[16] = { s.armed, s.requested, s.pending, s.override_, s.active, s.restart_req, s.session, (long)s.lines, (long)s.rejects, (long)s.revokes,
		(long)s.polls, (long)s.bytes_in, (long)s.max_bytes_poll, (long)p51ctl::effective(), s.note, s.out_len };
	return v[k & 15]; }
unsigned long h_cfg_hash(int i) { return p51ctl::cfg_hash((uint8_t)i); }
}
