// Host harness for the f35cal 4 calibration console (V13 F35 driver + F35_cal4.h), compiled from the real
// Multiprotocol/SGF22_nrf24l01.ino. Synthetic: it tests the console's logic, bookkeeping and scheduling decisions
// against a simulated nRF24 + aircraft, a 0.5 us scheduler timer and a USB host. It does not measure hardware timing.
//   cal4_host selftest            scripted checks (exit code = number of failures)
//   cal4_host trace N             event trace of N callbacks with no host commands (compare with the production build)
//   cal4_host device PATH         simulated device on a pseudo-terminal (symlink PATH) for the Python host tools
// Build twice from one source: -DF35_CAL4 (console) and without (V13 production) for the equivalence trace.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <string>
#include <deque>
#include <vector>
#include <map>
#include <stdarg.h>
typedef uint32_t uint32; typedef uint8_t uint8; typedef uint16_t uint16;

#define SGF22_NRF24L01_INO
#define SGF22_HUB_TELEMETRY
#ifdef F35_CAL4
	#define F35C_HOST
	#define SERIAL_USB
	#define F35C_SRC "host"
	#define F35C_BUILD "host"
#endif
#define NUM_CHN 16
#define CH5 4
#define CH6 5
#define CH13 12
#define AILERON 0
#define ELEVATOR 1
#define THROTTLE 2
#define RUDDER 3
#define CHANNEL_MIN_COMMAND 409
#define CHANNEL_SWITCH 1106
#define CHANNEL_MAX_COMMAND 1639
#define CHANNEL_MIN_100 204
#define _BV(b) (1 << (b))
#define BIND_IN_PROGRESS	protocol_flags &= ~_BV(7)
#define BIND_DONE			protocol_flags |= _BV(7)
#define IS_BIND_IN_PROGRESS	((protocol_flags & _BV(7)) == 0)
#define GET_FLAG(ch, mask) (ch ? mask : 0)
#define CH5_SW	(Channel_AUX & _BV(0))
#define CH6_SW	(Channel_AUX & _BV(1))
#define CH7_SW	(Channel_AUX & _BV(2))
#define CH8_SW	(Channel_AUX & _BV(3))
#define CH9_SW	(Channel_AUX & _BV(4))
#define CH10_SW	(Channel_AUX & _BV(5))
#define CH11_SW	(Channel_AUX & _BV(6))
#define CH12_SW	(Channel_AUX & _BV(7))
#define CH13_SW	(Channel_data[CH13] > CHANNEL_SWITCH)
#define debug(...) do{}while(0)
#define debugln(...) do{}while(0)
enum { SGF22_F22 = 0, SGF22_F22S = 1, SGF22_J20 = 2, SGF22_CX10 = 3, SGF22_T28 = 4, SGF22_F35 = 5 };
enum TXRX_State { TXRX_OFF, TX_EN, RX_EN };
#define XN297_CRCEN true
#define XN297_SCRAMBLED true
#define XN297_1M false

uint16_t Channel_data[NUM_CHN]; uint8_t Channel_AUX, phase, packet_count, packet_sent, crc8, crc8_polynomial, protocol_flags, sub_protocol;
uint16_t bind_counter; uint8_t rx_tx_addr[5], hopping_frequency[50], packet[50], packet_in[50];
uint8_t flags;
uint8_t v_lipo1, v_lipo2, RX_RSSI, telemetry_link, telemetry_lost; int8_t option;
uint32_t f35s_cb, f35s_short, f35s_small, f35s_force, f35s_upd, f35s_long, f35s_stall; uint16_t f35s_updmax;

// ---- simulated time and scheduler registers ----------------------------------------------------------------------------
static uint32_t now_us;                    // simulated time, us
static uint16_t sim_ocr;
#define TCNT1 ((uint16_t)(now_us * 2))
#define OCR1A sim_ocr
static uint32_t micros() { return now_us; }
static uint32_t millis() { return now_us / 1000; }
static uint32_t rng = 12345;
static uint32_t rnd(uint32_t n) { rng = rng * 1103515245u + 12345u; return (rng >> 8) % n; }

// ---- simulated nRF24 + aircraft -----------------------------------------------------------------------------------------
struct Radio {
	bool powered = false, rx = false; uint32_t tx_done = 0, rx_ready = 0, reply_end = 0; int reply_len = -1;
	uint32_t tx_count = 0, a0_count = 0, cold_extra = 140, settle = 130, air = 160;
	int tel_pos = 4; uint32_t p_reply = 80;            // aircraft answers positions tel_pos (status), tel_pos+1 (empty)
	bool aircraft_on = true, aircraft_bind = false;    // bind mode: the aircraft ACKs the 3rd A0 it hears
	bool last_bind = false; FILE *tr = 0;
} R;
static void ev(const char *k, int v) { if(R.tr) fprintf(R.tr, "%u %s %d\n", now_us, k, v); }
static bool XN297_Configure(bool, bool, bool, bool = false) { ev("CFG", 0); return true; }
static void XN297_SetTXAddr(const uint8_t *a, uint8_t l) { ev("TXADDR", a[1] ^ a[3] ^ l); }
static void XN297_SetRXAddr(const uint8_t *a, uint8_t l) { ev("RXADDR", a[1] ^ a[3] ^ l); }
static void XN297_SetTxRxMode(TXRX_State m)
{
	now_us += 8; ev("MODE", m);
	if(m == TXRX_OFF) { R.powered = false; R.rx = false; return; }
	const bool was = R.powered; R.powered = true;
	if(m == TX_EN) { R.rx = false; R.cold_extra = was ? 0 : 135 + rnd(12); return; }
	R.rx = true; R.rx_ready = now_us + R.settle;
}
static void XN297_RFChannel(uint8_t c) { now_us += 3; ev("RFCH", c); }
static void XN297_Hopping(uint8_t i) { now_us += 3; ev("RFCH", hopping_frequency[i]); }
static void XN297_SetPower() { now_us += 3; ev("PWR", 0); }
static void XN297_WritePayload(uint8_t *, uint8_t) {}
static void XN297_ReSendPayload() {}
static void XN297_WriteEnhancedPayload(uint8_t *m, uint8_t l, uint8_t)
{
	now_us += 45; R.tx_count++;
	R.tx_done = now_us + R.cold_extra + R.settle + R.air + rnd(4);
	R.last_bind = (l == 8);
	if(R.last_bind && m[0] == 0xA0) R.a0_count++;
	ev("TXE", m[0]);
	R.reply_len = -1;
	if(!R.aircraft_on) return;
	if(R.last_bind) { if(m[0] == 0xA0 && R.aircraft_bind && R.a0_count >= 3) { R.reply_len = 0; R.reply_end = R.tx_done + 230; } return; }
	const int pos = (packet_count) & 7;                 // F35_send_control increments packet_count after the write
	const int d = pos - R.tel_pos;
	if((d == 0 || d == 1) && rnd(100) < R.p_reply) { R.reply_len = d == 0 ? 1 : 0; R.reply_end = R.tx_done + 290 + rnd(40); }
}
static bool XN297_IsPacketSent() { now_us += 5; return R.tx_count && now_us >= R.tx_done; }
static bool XN297_IsRX()
{	now_us += 5;
	return R.rx && R.reply_len >= 0 && R.rx_ready + 60 <= R.reply_end && now_us >= R.reply_end; }
static uint8_t XN297_ReadEnhancedPayload(uint8_t *m, uint8_t)
{	now_us += 20; m[0] = 0xE1; const int l = R.reply_len; R.reply_len = -1; return (uint8_t)l; }
static void crc8_update(uint8_t b)
{	crc8 ^= b; for(int i = 0; i < 8; i++) crc8 = (crc8 & 0x80) ? (uint8_t)((crc8 << 1) ^ crc8_polynomial) : (uint8_t)(crc8 << 1); }
static uint8_t convert_channel_8b(uint8_t num)
{	uint16_t val = Channel_data[num]; val = ((val << 2) + val) >> 5; if(val <= 32) return 0; if(val >= 288) return 255; return val - 32; }
static void __attribute__((unused)) telemetry_set_input_sync(uint16_t) {}

// ---- simulated USB host -------------------------------------------------------------------------------------------------
struct Host { bool connected = true; std::string out; std::deque<char> in; } H;
struct SerialStub { explicit operator bool() const { return H.connected; } } Serial;
extern "C" uint32 usb_cdcacm_tx(const uint8 *b, uint32 n) { H.out.append((const char *)b, n); now_us += n / 8; return n; }
extern "C" uint32 usb_cdcacm_rx(uint8 *b, uint32 n) { uint32 k = 0; while(k < n && !H.in.empty()) { b[k++] = H.in.front(); H.in.pop_front(); } return k; }
extern "C" uint32 usb_cdcacm_data_available(void) { return H.in.size(); }

#include "../../Multiprotocol/SGF22_nrf24l01.ino"

// ---- scheduler: Multiprotocol.ino main loop (absolute deadlines in 0.5 us ticks, 16-bit), with the diff == 0 race --------
static uint32_t deadline_us;
static uint64_t ncb;
static void step()
{
	if(now_us < deadline_us) now_us = deadline_us;   // wait for the compare
	sim_ocr = (uint16_t)(deadline_us * 2);
	const uint16_t ret = SGF22_callback();
	ncb++;
	deadline_us += ret;
	const uint16_t diff = (uint16_t)((uint16_t)(deadline_us * 2) - (uint16_t)(now_us * 2));
	f35s_cb++;
	if((diff & 0x8000) && !((ret << 1) & 0x8000)) f35s_short++;
	else if(diff < 8) { f35s_small++; if(diff == 0) { deadline_us = now_us + 32768; f35s_stall++; } }   // compare missed: full wrap
	ev("RET", ret);
}
static uint32_t sends() { return R.tx_count; }
static void run_us(uint32_t us) { const uint32_t end = now_us + us; while(now_us < end) step(); }
static void run_tx(uint32_t n) { const uint32_t t = R.tx_count + n; while(R.tx_count < t) step(); }
static void host_send(const char *c) { for(const char *p = c; *p; p++) H.in.push_back(*p); H.in.push_back('\n'); }
static std::vector<std::string> all;
static std::vector<std::string> lines()
{	std::vector<std::string> v; size_t s = 0, e;
	while((e = H.out.find("\r\n", s)) != std::string::npos) { v.push_back(H.out.substr(s, e - s)); all.push_back(v.back()); s = e + 2; }
	H.out.erase(0, s); return v; }
static void start(uint32_t id, bool bind)
{	sub_protocol = SGF22_F35; protocol_flags = bind ? 0 : 0x80; crc8_polynomial = 0x31;
	rx_tx_addr[0] = id >> 24; rx_tx_addr[1] = id >> 16; rx_tx_addr[2] = id >> 8; rx_tx_addr[3] = id;
	for(int c = 0; c < NUM_CHN; c++) Channel_data[c] = 1024; Channel_data[THROTTLE] = 204;
	SGF22_init(); deadline_us = now_us + 100; }

#ifdef F35_CAL4
static int fails = 0;
#define CHECK(c, ...) do { if(c) printf("  [PASS] "); else { printf("  [FAIL] "); fails++; } printf(__VA_ARGS__); printf("\n"); } while(0)
typedef std::map<std::string, long> KV;
static KV kv(const std::string &l)
{	KV m; size_t p = 0;
	while((p = l.find('=', p)) != std::string::npos) { size_t k = l.rfind(' ', p); m[l.substr(k + 1, p - k - 1)] = atol(l.c_str() + p + 1); p++; }
	return m; }
struct Rep { std::map<std::string, KV> r; std::map<std::string, std::vector<long>> h; std::map<std::string, long> he; std::vector<std::string> seen; bool ok = false; };
static Rep collect(const char *end = "@HEND", uint32_t max_us = 60000000)
{	Rep R2; const uint32_t t_end = now_us + max_us; uint32_t hb = now_us;
	while(now_us < t_end)
	{	step();
		if(now_us - hb > 500000) { hb = now_us; host_send("B"); }
		for(auto &l : lines())
		{	R2.seen.push_back(l);
			const std::string tag = l.substr(0, l.find(' '));
			if(tag == "@H")
			{	char name[32]; unsigned first; long v[8];
				if(sscanf(l.c_str(), "@H %31s %u %ld %ld %ld %ld %ld %ld %ld %ld", name, &first, v, v+1, v+2, v+3, v+4, v+5, v+6, v+7) == 10)
				{	auto &h = R2.h[name]; if(h.size() < first + 8) h.resize(first + 8, 0); for(int j = 0; j < 8; j++) h[first + j] = v[j]; } }
			else if(tag == "@HE") { char name[32]; long t; if(sscanf(l.c_str(), "@HE %31s %ld", name, &t) == 2) R2.he[name] = t; }
			else R2.r[tag] = kv(l);
			if(tag == end) { R2.ok = true; return R2; }
		} }
	return R2; }
static long hsum(Rep &r, const char *n) { long s = 0; for(long v : r.h[n]) s += v; return s; }
static bool any_line(Rep &r, const char *p) { for(auto &l : r.seen) if(l.rfind(p, 0) == 0) return true; return false; }
static Rep cmd(const char *c, const char *end, uint32_t us = 2000000) { host_send(c); return collect(end, us); }
static Rep measure(const char *set, int n)
{	if(set) { host_send(set); run_us(20000); lines(); }
	char m[24]; snprintf(m, sizeof m, "M %d", n); host_send(m); return collect(); }
static bool hists_consistent(Rep &r)
{	bool ok = true; for(auto &e : r.he) { long s = 0; for(long v : r.h[e.first]) s += v; if(s != e.second) { ok = false; printf("    hist %s sum %ld != %ld\n", e.first.c_str(), s, e.second); } }
	return ok; }

static int selftest()
{
	start(0x00002F3D, false);                            // module ID bytes as the bench records: identity 2F 00 3D
	run_us(100000); lines();
	printf("T1 identification and defaults\n");
	{	Rep v = cmd("V", "@BUILD"); CHECK(any_line(v, "@VER f35cal 4 base=V13"), "@VER f35cal 4");
		Rep g = cmd("G", "@PAR"); KV &p = g.r["@PAR"];
		CHECK(p["W"] == 520 && p["P"] == 95 && p["D"] == 600 && p["R"] == 700 && p["F"] == 125 && p["J"] == 25 && p["T"] == 0 && p["O"] == 0 && p["K"] == 0 && p["E"] == 1,
		      "defaults = V13 production (W520 P95 D600 R700, bind 125/25)");
		Rep n = cmd("N", "@ID"); KV &i = n.r["@ID"];
		CHECK(i["row"] == 3 && i["sel"] == 0, "own identity 2F003D: row 3, selector 0");
		CHECK(hopping_frequency[0] == 0x15 && hopping_frequency[1] == 0x34 && hopping_frequency[2] == 0x24 && hopping_frequency[3] == 0x44, "own hops 21/52/36/68");
	}
	printf("T2 bounds and syntax are rejected\n");
	{	const char *bad[] = { "S W=99", "S W=901", "S P=20", "S P=49", "S D=1300", "S D=500", "S R=100", "S R=1600", "S T=2", "S O=2", "S K=2",
		                      "S U=33", "S U=4", "S V=21", "S W=520 V=10 U=10", "S J=19", "S F=19", "S G=1 I=0", "S X=1", "S W=", "S W=123456", "SW=520", "M 0", "M 60001", "A", "I 2F 00", "I 2G 00 3D", "Z1x" };
		int rej = 0; for(auto b : bad) { host_send(b); run_us(20000); for(auto &l : lines()) if(l.rfind("@ERR", 0) == 0) rej++; }
		CHECK(rej == (int)(sizeof bad / sizeof *bad), "%d of %zu malformed or out-of-range commands rejected", rej, sizeof bad / sizeof *bad);
		Rep g = cmd("G", "@PAR"); CHECK(g.r["@PAR"]["stg"] == 0, "nothing staged after rejected commands"); }
	printf("T3 baseline run at defaults: bookkeeping\n");
	{	Rep r = measure(0, 3000); CHECK(r.ok, "report complete");
		KV &r0 = r.r["@R0"], &r3 = r.r["@R3"]; KV &r18 = r.r["@R18"], &r21 = r.r["@R21"], &r22 = r.r["@R22"], &r25 = r.r["@R25"];
		CHECK(r0["slots"] == 3000 && r3["ok"] + r3["to"] == 3000, "ok + to = slots (%ld + %ld)", r3["ok"], r3["to"]);
		CHECK(r3["first"] == r3["ok"] && r3["to"] == 0, "W520 single check succeeds in every slot (model completion ~500 us)");
		long sch = 0; for(int i = 0; i < 8; i++) sch += r.r["@P" + std::to_string(i)]["sch"];
		CHECK(sch == 3000, "per-position scheduled = slots");
		CHECK(hsum(r, "det_c1") + hsum(r, "det_c2") + r.r["@R19"]["det_lo"] + r.r["@R19"]["det_hi"] == r3["ok"], "det histogram = detections");
		CHECK(hsum(r, "per") + r18["per_lo"] + r18["per_hi"] == 2999, "period histogram = slots - 1");
		CHECK(r18["per_lo"] == 0 && r18["per_hi"] == 0 && r18["per_gt30"] == 0, "periods within +-31 us of 3,970");
		CHECK(hsum(r, "send1") + hsum(r, "send2") == 3000, "SEND execution samples = slots");
		CHECK(hsum(r, "send1") == 1500 && hsum(r, "rfch") == 1500, "RF_CH written on first packets only (1,500)");
		CHECK(hsum(r, "turn") == r3["ok"] && hsum(r, "listen") == 3000, "turnaround and LISTEN samples");
		CHECK(hsum(r, "late_send") <= 3000 && hsum(r, "poll") == 3000, "one WAIT_TX callback per slot at W520");
		CHECK(r21["slack_bad"] == 0 && r21["slack_min"] >= 300 && r21["drops"] == 0, "console slack ok (min %ld us), no drops", r21["slack_min"]);
		CHECK(r22["stall"] == 0 && r22["small"] == 0, "no deadline within 4 us of now at defaults (short=%ld)", r22["short"]);
		CHECK(r25["sat"] == 0 && r25["hbto"] == 0 && r25["disc"] == 0, "no saturation or safety events");
		CHECK(hists_consistent(r), "every histogram's lines add up to its total");
		bool len_ok = true; for(auto &l : all) if(l.size() + 2 > F35C_LINE) len_ok = false;
		CHECK(len_ok, "all output lines fit the %d-byte line budget", F35C_LINE);
		const long rx = r.r["@P4"]["S"] + r.r["@P5"]["E"]; CHECK(rx > 750 * 75 / 100 && r.r["@P0"]["S"] == 0, "replies at the simulated reply pair only (%ld of 750 opportunities)", rx);
		Rep y = cmd("Y", "@HEND"); CHECK(y.ok && y.r["@R0"]["slots"] == 3000, "Y repeats the frozen report"); }
	printf("T4 W sweep (one first check per slot at W + k*V)\n");
	{	Rep r = measure("S W=470 V=4 U=16 D=600", 3200);
		bool mono = true; long prev = -1; int n0 = 0;
		for(int k = 0; k < 16; k++) { long n = r.h["ws_n1"].size() > (size_t)k ? r.h["ws_n1"][k] + r.h["ws_n2"][k] : 0, o = r.h["ws_ok1"].size() > (size_t)k ? r.h["ws_ok1"][k] + r.h["ws_ok2"][k] : 0;
			if(n) { long cdf = o * 1000 / n; if(cdf + 30 < prev) mono = false; prev = cdf; n0++; } }
		CHECK(n0 == 16, "all 16 W values sampled"); CHECK(mono, "first-check success rises with W");
		CHECK(r.r["@R3"]["xchk"] > 0, "misses fall back to P95 polls (%ld extra checks)", r.r["@R3"]["xchk"]); }
	printf("T5 spin (P=0): counted checks\n");
	{	Rep r = measure("S W=470 V=0 U=1 P=0", 1000);
		CHECK(r.r["@R3"]["to"] == 0 && r.r["@R3"]["xchk"] > 1000, "spin detects every packet with extra checks");
		CHECK(r.r["@R22"]["stall"] == 0, "spin returns no near-zero deadlines"); }
	printf("T6 RX_DR probe (L=1)\n");
	{	Rep r = measure("S W=520 P=95 L=1", 6000);
		long n = hsum(r, "pr_n"), hit = hsum(r, "pr_hit"); const long rx = r.r["@P4"]["S"] + r.r["@P5"]["E"];
		CHECK(n == rx, "probe counted in every slot with a valid end-of-window reply (%ld = %ld)", n, rx);
		CHECK(hit > 0 && hit < n, "probe CDF has misses before and hits after arrival");
		long first_full = -1; auto &hn = r.h["pr_n"], &hh = r.h["pr_hit"];
		for(size_t b = 0; b < hn.size(); b++) if(hn[b] && hh[b] == hn[b]) { first_full = b; break; }
		CHECK(first_full >= 0, "CDF reaches 100%% at %ld us after SEND", first_full < 0 ? -1 : F35C_PR_O + 10 * first_full);
		CHECK(r.r["@R22"]["small"] == 0, "probe deadlines stay clear of now"); }
	printf("T7 standby between slots (K=1) and stock-like timing (T=1)\n");
	{	Rep r = measure("S L=0 K=1 T=1 P=0 W=300", 2000);
		CHECK(r.r["@C4"]["n"] + r.r["@C5"]["n"] == 2000, "all slots start from standby (class s)");
		CHECK(r.r["@R18"]["per_lo"] == 0 && r.r["@R18"]["per_hi"] == 0, "alternating 3,968 / 3,988 us periods matched");
		CHECK(r.r["@C4"]["max"] < 450 && r.r["@C4"]["min"] > 300, "spin sees the earlier standby completion in the model (%ld..%ld us)", r.r["@C4"]["min"], r.r["@C4"]["max"]); }
	printf("T8 traversal switch (O) at a tour boundary\n");
	{	host_send("S K=0 T=0 O=1"); run_us(20000); lines(); run_tx(16);
		CHECK(hopping_frequency[0] == 0x15 && hopping_frequency[1] == 0x34 && hopping_frequency[2] == 0x24 && hopping_frequency[3] == 0x44, "own identity: V11 order = V13 order (selector 0)");
		Rep r = measure(0, 800); CHECK(r.r["@R2"]["ord"] == 1, "report states V11 order"); }
	printf("T9 identity bind over USB (aircraft in bind mode) and V13 vs V11 order\n");
	{	host_send("D"); run_us(20000); lines(); R.aircraft_bind = true; R.a0_count = 0;
		Rep b = cmd("I 08 00 92", "@ID", 30000000); R.aircraft_bind = false;
		CHECK(any_line(b, "@BIND ok"), "bind acknowledged");
		CHECK(b.r["@ID"]["row"] == 4 && b.r["@ID"]["sel"] == 2, "08 00 92: row 4, selector 2");
		CHECK(hopping_frequency[0] == 24 && hopping_frequency[1] == 39 && hopping_frequency[2] == 55 && hopping_frequency[3] == 71, "V13 order ascending 24-39-55-71 (stock TX1)");
		host_send("S O=1"); run_us(20000); lines(); run_tx(16);
		CHECK(hopping_frequency[0] == 24 && hopping_frequency[1] == 55 && hopping_frequency[2] == 39 && hopping_frequency[3] == 71, "O=1: V11 table order 24-55-39-71");
		host_send("S O=0"); run_us(20000); lines(); run_tx(16);
		CHECK(hopping_frequency[1] == 39, "O=0: back to V13 order"); }
	printf("T10 identity bind timeout restores the previous identity\n");
	{	host_send("D"); run_us(20000); lines(); R.aircraft_bind = false;
		Rep b = cmd("I 2F 00 40", "@ID", 70000000);
		CHECK(any_line(b, "@BIND timeout"), "timeout reported");
		CHECK(rx_tx_addr[1] == 0x08 && rx_tx_addr[3] == 0x92 && hopping_frequency[1] == 39, "previous identity 08 00 92 and its hops restored"); }
	printf("T11 acquisition test (aircraft off): bind poll constants\n");
	{	R.aircraft_on = false; const uint8_t h0 = hopping_frequency[1];
		Rep r = measure(0, 0 ? 1 : 1); (void)r;   // a 1-slot flight run to clear state
		host_send("A 300"); Rep a = collect("@HEND", 20000000);
		KV &q = a.r["@R23"], &p = a.r["@R24"];
		CHECK(a.ok && a.r["@R0"]["kind"] == 1 && q["n"] == 300 && q["ok"] + q["to"] == 300, "300 A0 attempts, ok + to = n");
		CHECK(p["per_min"] > 15800 && p["per_max"] < 16100 && p["per_gt30"] == 0, "A0 period %ld..%ld us", p["per_min"], p["per_max"]);
		CHECK(q["ack"] == 0, "no ACK with the aircraft off");
		CHECK(a.r["@R21"]["slack_bad"] == 0 && a.r["@R21"]["slack_n"] > 0, "console slack against the A0 deadline (min %ld us)", a.r["@R21"]["slack_min"]);
		run_tx(20);
		CHECK(F35_state >= F35_FLIGHT_SEND && hopping_frequency[1] == h0 && rx_tx_addr[3] == 0x92, "back to flight, identity and hops unchanged");
		R.aircraft_on = true;
		host_send("S F=125 J=50"); run_us(20000); lines();
		host_send("A 200"); Rep a2 = collect("@HEND", 20000000);
		CHECK(a2.r["@R23"]["n"] == 200 && a2.r["@R1"]["J"] == 50, "A test with J=50 recorded with its parameters"); host_send("D"); run_us(20000); lines(); }
	printf("T12 telemetry off (E=0) and raw stream (G=1)\n");
	{	Rep a = measure("S E=1", 1000); Rep b = measure("S E=0 G=1", 1000);
		CHECK(a.r["@R20"]["tel"] > 0 && b.r["@R20"]["tel"] == 0, "telemetry frames %ld with E=1, 0 with E=0", a.r["@R20"]["tel"]);
		int nstream = 0; bool parse = true; for(auto &l : b.seen) if(l[0] == '~') { nstream++; long f[18]; if(sscanf(l.c_str() + 1, "%ld %ld %ld %ld %ld %ld %ld %ld %ld %ld %ld %ld %ld %ld %ld %ld %ld %ld", f, f+1, f+2, f+3, f+4, f+5, f+6, f+7, f+8, f+9, f+10, f+11, f+12, f+13, f+14, f+15, f+16, f+17) != 18) parse = false; }
		CHECK(nstream == 1000 && parse, "one parseable raw line per slot (%d)", nstream);
		CHECK(b.r["@R21"]["drops"] == 0 && b.r["@R21"]["slack_bad"] == 0, "stream fits the console budget (slack min %ld us)", b.r["@R21"]["slack_min"]); }
	printf("T13 safety: heartbeat loss, host loss, detached run at defaults\n");
	{	host_send("S W=505"); run_us(20000); lines();
		run_us(3500000); bool warn = false; for(auto &l : lines()) if(l.rfind("@WARN heartbeat", 0) == 0) warn = true;
		Rep g = cmd("G", "@PAR");
		CHECK(g.r["@PAR"]["W"] == 520, "heartbeat loss restored W=520");
		CHECK(warn, "heartbeat warning emitted");
		host_send("S P=50"); run_us(20000); lines(); H.connected = false; run_us(1500000); H.connected = true;
		g = cmd("G", "@PAR"); CHECK(g.r["@PAR"]["P"] == 95, "host loss (DTR) restored P=95");
		host_send("D"); run_us(20000); lines();
		host_send("M 600 d"); run_us(20000); lines(); H.connected = false; run_us(3000000); H.connected = true;
		Rep d = collect("@HEND", 5000000);
		CHECK(d.ok && d.r["@R0"]["slots"] == 600 && d.r["@R0"]["det"] == 1, "detached run completed and reported after reconnection");
		host_send("S W=505"); run_us(20000); lines(); host_send("M 100 d"); run_us(20000);
		bool rej = false; for(auto &l : lines()) if(l.rfind("@ERR detached", 0) == 0) rej = true;
		CHECK(rej, "detached runs refused with non-default parameters"); host_send("D"); run_us(20000); lines(); }
	printf("T14 live query during a run, K stop\n");
	{	host_send("M 5000"); run_us(500000); Rep q = cmd("Q", "@END"); CHECK(q.ok && q.r["@R0"]["complete"] == 0, "Q gives a live, incomplete report");
		host_send("K"); run_us(100000); Rep g = cmd("G", "@PAR"); CHECK(g.r["@PAR"]["run"] == 0, "K stops the run"); }
	printf("T16 TX trigger timestamps and RF_CH on every packet (C=1)\n");
	{	Rep a = measure("S C=0", 1000); Rep b = measure("S C=1", 1000);
		CHECK(hsum(a, "trig1") == 500 && hsum(a, "trig2") == 500 && hsum(a, "pre") == 1000, "trigger and pre-trigger samples per packet class");
		CHECK(hsum(a, "rfch") == 500 && hsum(b, "rfch") == 1000, "C=1 writes RF_CH on every packet (%ld)", hsum(b, "rfch"));
		auto med = [](Rep &r, const char *n) { long t = 0, h = 0; for(long v : r.h[n]) t += v; for(size_t i = 0; i < r.h[n].size(); i++) { h += r.h[n][i]; if(2 * h >= t) return (long)i; } return -1L; };
		CHECK(med(a, "trig1") > med(a, "trig2") && med(b, "trig1") == med(b, "trig2"), "first packets trigger later (%ld vs %ld us); with C=1 both classes equal", med(a, "trig1"), med(a, "trig2"));
		host_send("D"); run_us(20000); lines(); }
	{	Rep e = cmd("U", "@ENV"); CHECK(e.r.count("@ENV") && e.r["@ENV"].count("vdd_mV"), "U reports the environment line"); }
	printf("T15 gated init step (binding confirmation)\n");
	{	host_send("T"); run_us(30000); bool ref1 = false; for(auto &l : lines()) if(l.rfind("@ERR init refused", 0) == 0 && l.find("motors_confirmed=0") != std::string::npos) ref1 = true;
		CHECK(ref1, "refused without the motors-disconnected confirmation");
		Channel_data[THROTTLE] = 1000; host_send("X"); run_us(30000); host_send("T"); run_us(30000);
		bool ref2 = false; for(auto &l : lines()) if(l.rfind("@ERR init refused", 0) == 0 && l.find("throttle_low=0") != std::string::npos) ref2 = true;
		CHECK(ref2, "refused with the radio throttle up");
		Channel_data[THROTTLE] = 204; host_send("X"); run_us(30000); lines(); host_send("T");
		int hi = 0, n30 = 0, after = 0; uint8_t mx = 0; const uint32_t t0 = now_us; uint32_t last = R.tx_count;
		while(now_us - t0 < 1500000) { step(); if(R.tx_count != last) { last = R.tx_count; if(packet[1] > mx) mx = packet[1]; if(packet[1] == 30) n30++; else if(n30) after++; if(packet[1] > 51) hi++; } }
		bool done = false; for(auto &l : lines()) if(l.rfind("@INIT done max=30", 0) == 0) done = true;
		CHECK(n30 >= 140 && n30 <= 160 && hi == 0 && mx == 30, "throttle byte 30 for ~600 ms (%d packets), never above 51", n30);
		CHECK(after > 100 && done, "then back to the radio throttle (0), @INIT done reported");
		host_send("X"); run_us(30000); host_send("M 2000"); run_us(20000); host_send("T"); run_us(30000);
		bool ref3 = false; for(auto &l : lines()) if(l.rfind("@ERR init refused busy=1", 0) == 0) ref3 = true;
		CHECK(ref3, "refused while a run is active"); host_send("K"); run_us(50000); lines(); }
	printf("\n%d failure(s)\n", fails);
	return fails;
}
#endif

static int trace(uint32_t n, const char *path)
{	R.tr = fopen(path, "w"); start(0x00002F3D, false); for(uint32_t i = 0; i < n; i++) step(); fclose(R.tr); R.tr = 0; return 0; }

#ifdef F35_CAL4
#include <fcntl.h>
#include <unistd.h>
#include <time.h>
static int device(const char *link)
{	// real-time simulated device on a pseudo-terminal: the Python host talks to it exactly as to COM4
	int m = posix_openpt(O_RDWR | O_NOCTTY); grantpt(m); unlockpt(m); unlink(link); symlink(ptsname(m), link);
	fcntl(m, F_SETFL, O_NONBLOCK); start(0x00002F3D, false);
	timespec t0; clock_gettime(CLOCK_MONOTONIC, &t0); const uint32_t s0 = now_us;
	for(;;)
	{	timespec t; clock_gettime(CLOCK_MONOTONIC, &t);
		const uint32_t real = (t.tv_sec - t0.tv_sec) * 1000000u + (t.tv_nsec - t0.tv_nsec) / 1000;
		while(now_us - s0 < real) step();
		// simulated aircraft: power off while the file LINK.off exists; in bind mode while LINK.bind exists
		std::string off = std::string(link) + ".off", bnd = std::string(link) + ".bind";
		R.aircraft_on = access(off.c_str(), F_OK) != 0; const bool bm = access(bnd.c_str(), F_OK) == 0;
		if(bm && !R.aircraft_bind) R.a0_count = 0;
		R.aircraft_bind = bm;
		char b[256]; ssize_t k = read(m, b, sizeof b); for(ssize_t i = 0; i < k; i++) H.in.push_back(b[i]);
		if(!H.out.empty()) { ssize_t w = write(m, H.out.data(), H.out.size()); if(w > 0) H.out.erase(0, w); }
		usleep(2000); }
}
#endif

int main(int argc, char **argv)
{
	if(argc >= 3 && !strcmp(argv[1], "trace")) return trace(atoi(argv[2]), argc > 3 ? argv[3] : "trace.txt");
#ifdef F35_CAL4
	if(argc >= 2 && !strcmp(argv[1], "selftest")) return selftest();
	if(argc >= 3 && !strcmp(argv[1], "device")) return device(argv[2]);
#endif
	fprintf(stderr, "usage: cal4_host selftest | trace N [file] | device PATH\n"); return 2;
}
