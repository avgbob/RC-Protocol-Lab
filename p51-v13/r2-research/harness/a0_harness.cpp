// R2 RESEARCH COPY of ../../host-harness/harness.cpp (unchanged there).  Added: an nRF24 power-state
// model.  CONFIG.PWR_UP 0->1 starts the crystal; a payload can only start its TX once the chip has
// reached standby: ready = pwr_up_time + startup(power_down_duration).  startup() is the hypothesis
// under test (h_set_startup): mode 0 none, 1 fixed, 2 long only after a power-down longer than a threshold.
// TX_DS = max(write, ready) + launch.  Power-down cancels a TX not yet completed (FIFO content kept;
// TX restarts at the next power-up).  Each TX start, its ready time and completion are recorded.
//
// Host harness: compiles the REAL diagnostic sources (SGF22_nrf24l01.ino, XN297_EMU.ino,
// NRF24l01_SPI.ino) for x86 and replaces only the hardware below the SPI byte level.
//
//   * SPI_Write/SPI_Read and NRF_CSN_on/off feed an nRF24-compatible SPI emulator that keeps
//     CONFIG/STATUS/FIFO state and logs every SPI transaction (what a logic analyzer on
//     CSN/SCK/MOSI/MISO would capture), with CE permanently active (STM32 NRF_CE_* are empty).
//   * micros()/TCNT1 come from a host clock. Calls into the firmware run at a fixed "now";
//     snprintf and usb_cdcacm_tx add configurable CPU cost to an in-call elapsed counter so
//     that the firmware's own TCNT1/micros() based instrumentation measures something.
//   * usb_cdcacm_tx copies into a 255-byte ring (semantics quoted from STM32F1 1.3.1
//     usb_cdcacm.c:417-445 in LOGGER_REVIEW_CHECKPOINT.md) drained by the Python host model.
//
// Everything above SPI is the unmodified firmware source. Built for one of two sources:
//   -DSRC_DIAG : p51-v13/buildsrc/Multiprotocol (P51_DIAG_USB defined)
//   -DSRC_V13  : V13 0030585a SGF22_nrf24l01.ino with the same XN297/NRF layer (no P51_DIAG_USB)
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <stdarg.h>

typedef uint8_t uint8; typedef uint16_t uint16; typedef uint32_t uint32;
#define NRF24L01_INSTALLED
#define SGF22_NRF24L01_INO
#define SGF22_HUB_TELEMETRY
#ifdef SRC_DIAG
#define P51_DIAG_USB
#endif

// ---------------------------------------------------------------- host clock and costs
static uint32_t h_now;            // us, set by Python before each call
static double h_elapsed;          // us consumed inside the current call (snprintf / CDC cost)
static double h_cost_fmt = 0.0, h_cost_copy = 0.0, h_cost_byte = 0.0;
static inline uint32_t micros() { return h_now + (uint32_t)h_elapsed; }
#define TCNT1 ((uint16_t)((h_now + (uint32_t)h_elapsed) * 2u))
static uint16_t OCR1A;
static void delayMicroseconds(uint32_t us) { h_elapsed += us; }

// ---------------------------------------------------------------- MULTI globals used by the sources
enum TXRX_State { TXRX_OFF, TX_EN, RX_EN };
#define _BV(b) (1u << (b))
uint8_t option, RX_num, sub_protocol = 5 /*SGF22_F35*/, protocol, packet_count, packet_sent, phase;
uint8_t crc8, crc8_polynomial, prev_power, protocol_flags;
uint16_t bind_counter, crc, crc16_polynomial = 0x1021;
uint8_t packet[64], packet_in[64], rx_tx_addr[5], hopping_frequency[64];
uint16_t Channel_data[16]; uint8_t Channel_AUX;
uint8_t telemetry_link, telemetry_lost, v_lipo1, v_lipo2, RX_RSSI;
#define BIND_IN_PROGRESS	protocol_flags &= ~_BV(7)
#define BIND_DONE			protocol_flags |= _BV(7)
#define IS_BIND_DONE		( ( protocol_flags & _BV(7) ) !=0 )
#define IS_BIND_IN_PROGRESS	( ( protocol_flags & _BV(7) ) ==0 )
#define IS_POWER_FLAG_on	( ( protocol_flags & _BV(2) ) !=0 )
#define IS_RANGE_FLAG_on	( ( protocol_flags & _BV(3) ) !=0 )
#define GET_FLAG(ch, mask) ( ch ? mask : 0)
#define CH5_SW	(Channel_AUX & _BV(0))
#define CH6_SW	(Channel_AUX & _BV(1))
#define CH7_SW	(Channel_AUX & _BV(2))
#define CH8_SW	(Channel_AUX & _BV(3))
#define CH9_SW	(Channel_AUX & _BV(4))
#define CH10_SW	(Channel_AUX & _BV(5))
#define THROTTLE 2
#define RUDDER 3
#define ELEVATOR 1
#define AILERON 0
#define CH5 4
#define CHANNEL_MAX_COMMAND 1638
#define CHANNEL_MIN_COMMAND 410
#define CHANNEL_MAX_100 1844
#define CHANNEL_MIN_100 204
enum { SGF22_F22 = 0, SGF22_F22S = 1, SGF22_J20 = 2, SGF22_CX10 = 3, SGF22_T28 = 4, SGF22_F35 = 5 };
enum { NRF_POWER_0 = 0, NRF_POWER_1 = 1, NRF_POWER_2 = 2, NRF_POWER_3 = 3 };
#define NRF_HIGH_POWER NRF_POWER_3
#define NRF_LOW_POWER NRF_POWER_1
#define NRF_BIND_POWER NRF_POWER_0
#define NRF24L01_ENABLE_LOW_POWER
#define SW_NRF 0
static void rf_switch(uint8_t) {}
#define debug(...) {}
#define debugln(...) {}
#define debug_time(...) {}

// copied verbatim from Multiprotocol.ino 1995-2023 and Convert.ino 51-58 (checked by test)
static uint8_t __attribute__((unused)) bit_reverse(uint8_t b_in)
{
    uint8_t b_out = 0;
    for (uint8_t i = 0; i < 8; ++i)
	{
        b_out = (b_out << 1) | (b_in & 1);
        b_in >>= 1;
    }
    return b_out;
}
static void __attribute__((unused)) crc16_update(uint8_t a, uint8_t bits)
{
	crc ^= a << 8;
    while(bits--)
        if (crc & 0x8000)
            crc = (crc << 1) ^ crc16_polynomial;
		else
            crc = crc << 1;
}
static void __attribute__((unused)) crc8_update(uint8_t byte)
{
	crc8 = crc8 ^ byte;
	for ( uint8_t j = 0; j < 8; j++ )
		if ( crc8 & 0x80 )
			crc8 = (crc8<<1) ^ crc8_polynomial;
		else
			crc8 <<= 1;
}
uint8_t convert_channel_8b(uint8_t num)
{
	uint16_t val=Channel_data[num];
	val=((val<<2)+val)>>5;
	if(val<=32) return 0;
	if(val>=288) return 255;
	return val-32;
}

// ---------------------------------------------------------------- USB CDC and Serial
static uint8_t h_cdc[256]; static uint32_t h_cdc_len; static uint32_t h_cdc_cap = 255;
static bool h_serial;
struct HSerial { operator bool() const { return h_serial; } } Serial;
extern "C" uint32 usb_cdcacm_tx(const uint8* buf, uint32 len)
{
	uint32 n = h_cdc_cap - h_cdc_len; if(n > len) n = len;
	memcpy(h_cdc + h_cdc_len, buf, n); h_cdc_len += n;
	h_elapsed += h_cost_copy + h_cost_byte * n;
	return n;
}
static int h_snprintf(char* s, size_t n, const char* f, ...)
{
	va_list ap; va_start(ap, f); int r = vsnprintf(s, n, f, ap); va_end(ap);
	h_elapsed += h_cost_fmt;
	return r;
}
#define snprintf h_snprintf

// ---------------------------------------------------------------- nRF24 SPI emulator
struct Txn { uint32_t t; uint8_t n; uint8_t b[40]; uint8_t config_before; };
static Txn h_log[200000]; static uint32_t h_nlog;
static bool h_csn_low; static Txn h_cur;
static uint8_t r_config = 0x08, r_status = 0x0E, r_regs[32];
static bool r_txfifo; static double r_tx_done_at = -1; static double r_launch = 500.0, r_launch_a1 = -1;
static uint8_t h_state_at_entry_fwd;
static bool r_came_from_prx, r_prx_to_ptx_transmits = true;
static double r_rx_since = -1;
static double r_pu_at = 0, r_pd_since = -1e9, r_pd_len = 0;     // power-up time, power-down start/length
static int r_su_mode = 0; static double r_su_long = 1500, r_su_short = 0, r_su_thr = 5000;
static bool r_pending; static double r_pending_write;               // payload in FIFO, TX not yet completed
struct TxEv { double write, ready, done; double pd_len; uint8_t state; };
static TxEv h_txev[100000]; static uint32_t h_ntxev; static int32_t h_cur_txev = -1;
static double r_startup() {
	if(r_su_mode == 0) return 0;
	if(r_su_mode == 1) return r_su_long;
	return r_pd_len >= r_su_thr ? r_su_long : r_su_short;
}
static void r_schedule() {                                            // (re)compute completion of the pending payload
	if(!r_pending || !(r_config & 2) || (r_config & 1)) { r_tx_done_at = -1; return; }
	const double ready = r_pu_at + r_startup();
	const double start = r_pending_write > ready ? r_pending_write : ready;
	r_tx_done_at = start + r_launch;
	if(h_cur_txev >= 0) { h_txev[h_cur_txev].ready = ready; h_txev[h_cur_txev].done = r_tx_done_at; h_txev[h_cur_txev].pd_len = r_pd_len; }
}
struct Frame { double vis; uint8_t n; uint8_t b[32]; };
static Frame r_air[64]; static uint32_t r_nair;
static uint8_t r_rxfifo[32]; static uint8_t r_rxlen; static uint32_t r_missed;
struct TxRec { uint32_t t; uint8_t kind; uint8_t config_at_entry; uint8_t transmitted; };
static TxRec h_tx[100000]; static uint32_t h_ntx; static uint8_t h_config_at_entry, h_state_at_entry;

static void r_update()
{
	double t = h_now + h_elapsed;
	if(r_tx_done_at >= 0 && t >= r_tx_done_at) { r_status |= 0x20; r_txfifo = false; r_tx_done_at = -1; r_pending = false; h_cur_txev = -1; }
	for(uint32_t i = 0; i < r_nair; )
	{
		if(t >= r_air[i].vis)
		{
			if(r_rx_since >= 0 && r_rx_since <= r_air[i].vis - 270.0)
			{ r_status |= 0x40; memcpy(r_rxfifo, r_air[i].b, 32); r_rxlen = r_air[i].n; }
			else ++r_missed;
			r_air[i] = r_air[--r_nair];
		}
		else ++i;
	}
}
static void r_set_config(uint8_t v)
{
	const uint8_t before = r_config;
	if((before & 3) == 3 && (v & 3) == 2) r_came_from_prx = true;      // PRX -> PTX, CE active, no power-down
	else if(!(v & 2)) r_came_from_prx = false;
	const double now = h_now + h_elapsed;
	r_update();
	if(!(before & 2) && (v & 2)) { r_pu_at = now; r_pd_len = now - r_pd_since; }
	if((before & 2) && !(v & 2)) { r_pd_since = now; }
	r_config = v;
	r_schedule();
	r_rx_since = ((v & 3) == 3) ? (double)(h_now + h_elapsed) : -1.0;
}
static void r_start_tx()
{
	r_update();
	bool tx = (r_config & 2) && !(r_config & 1);
	if(tx && r_came_from_prx && !r_prx_to_ptx_transmits) tx = false;
	// test radio: optional different completion time for packets sent from the CONFIRM_A1 state (3)
	const double launch = (r_launch_a1 >= 0 && h_state_at_entry_fwd == 3) ? r_launch_a1 : r_launch;
	(void)launch;
	if(tx) {
		r_txfifo = true; r_pending = true; r_pending_write = h_now + h_elapsed;
		if(h_ntxev < 100000) { h_cur_txev = h_ntxev++; h_txev[h_cur_txev] = { r_pending_write, 0, -1, 0, h_state_at_entry }; }
		r_schedule();
	}
	if(h_ntx < 100000) h_tx[h_ntx++] = { h_now, h_state_at_entry, h_config_at_entry, (uint8_t)tx };   // kind = F35 state at callback entry
}
static void NRF_CSN_off_fn() { h_csn_low = true; h_cur.n = 0; h_cur.t = h_now; h_cur.config_before = r_config; }
static void NRF_CSN_on_fn()
{
	h_csn_low = false;
	if(h_cur.n == 0) return;
	const uint8_t cmd = h_cur.b[0];
	if((cmd & 0xE0) == 0x20 && h_cur.n >= 2)
	{
		const uint8_t reg = cmd & 0x1F;
		if(reg == 0x07) { r_update(); r_status &= ~(h_cur.b[1] & 0x70); }
		else if(reg == 0x00) r_set_config(h_cur.b[1]);
		else r_regs[reg] = h_cur.b[1];
	}
	else if(cmd == 0xA0 || cmd == 0xB0) r_start_tx();
	else if(cmd == 0xE1) { r_update(); r_txfifo = false; r_tx_done_at = -1; r_pending = false; h_cur_txev = -1; }
	else if(cmd == 0xE2) { r_rxlen = 0; }
	if(h_nlog < 200000) h_log[h_nlog++] = h_cur;
}
#define NRF_CSN_off NRF_CSN_off_fn()
#define NRF_CSN_on NRF_CSN_on_fn()
#define NRF_CE_on
#define NRF_CE_off
static uint8_t h_rx_index;
void SPI_Write(uint8_t command)
{
	if(h_cur.n < 40) h_cur.b[h_cur.n] = command;
	++h_cur.n;
	if(h_cur.n == 1) h_rx_index = 0;
}
uint8_t SPI_Read(void)
{
	// MISO byte for the current transaction: register value or RX payload byte
	const uint8_t cmd = h_cur.b[0];
	uint8_t v = 0;
	if(cmd < 0x20) { r_update(); v = (cmd & 0x1F) == 0x07 ? r_status : (cmd & 0x1F) == 0x00 ? r_config : r_regs[cmd & 0x1F]; }
	else if(cmd == 0x61) { v = h_rx_index < 32 ? r_rxfifo[h_rx_index] : 0; ++h_rx_index; }
	if(h_cur.n < 40) h_cur.b[h_cur.n] = v;   // record MISO data in the transaction log
	++h_cur.n;
	return v;
}

// forward declarations normally produced by the Arduino preprocessor
void NRF24L01_Initialize(); void NRF24L01_WriteReg(uint8_t, uint8_t); void NRF24L01_WriteRegisterMulti(uint8_t, uint8_t*, uint8_t);
void NRF24L01_WritePayload(uint8_t*, uint8_t); uint8_t NRF24L01_ReadReg(uint8_t); void NRF24L01_FlushTx(); void NRF24L01_FlushRx();
void NRF24L01_SetBitrate(uint8_t); void NRF24L01_SetPower(); void NRF24L01_SetTxRxMode(enum TXRX_State);
enum { PKT_PENDING = 0, PKT_ACKED, PKT_TIMEOUT };
#define CH11_SW	(Channel_AUX & _BV(6))
#define CH12_SW	(Channel_AUX & _BV(7))
#define CH13_SW	(0)
#define CH6 5
uint8_t flags;
// ---------------------------------------------------------------- real sources
#include "iface_nrf24l01.h"
#include "NRF24l01_SPI.ino"
#include "XN297_EMU.ino"
#include FIRMWARE_SGF22

// ---------------------------------------------------------------- C API for Python
extern "C" {
void h_set_now(uint32_t t) { h_now = t; }
double h_take_elapsed() { double e = h_elapsed; h_elapsed = 0; return e; }
void h_set_costs(double fmt, double copy, double per_byte) { h_cost_fmt = fmt; h_cost_copy = copy; h_cost_byte = per_byte; }
void h_set_option(uint8_t o) { option = o; }
void h_set_rx(uint8_t r) { RX_num = r; }
void h_set_serial(int ok) { h_serial = ok != 0; }
void h_set_bind(int in_progress) { if(in_progress) BIND_IN_PROGRESS; else BIND_DONE; }
void h_set_ocr(uint16_t v) { OCR1A = v; }
void h_set_radio(double launch, int prx_to_ptx_transmits) { r_launch = launch; r_prx_to_ptx_transmits = prx_to_ptx_transmits != 0; }
void h_set_identity(uint8_t a2, uint8_t a3) { rx_tx_addr[2] = a2; rx_tx_addr[3] = a3; }  // MULTI ID bytes used by the V13 identity
void h_init()
{
	for(int i = 0; i < 16; ++i) Channel_data[i] = 1024;
	Channel_data[THROTTLE] = 204;
	SGF22_init();
}
uint16_t h_callback() { h_config_at_entry = r_config; h_state_at_entry = h_state_at_entry_fwd = (uint8_t)F35_state; return SGF22_callback(); }
void h_set_launch_a1(double us) { r_launch_a1 = us; }
void h_set_startup(int mode, double longus, double shortus, double thr) { r_su_mode = mode; r_su_long = longus; r_su_short = shortus; r_su_thr = thr; }
uint32_t h_ntxev_get() { return h_ntxev; }
void h_txev_get(uint32_t i, double* w, double* r, double* d, double* pd, uint8_t* st) { *w = h_txev[i].write; *r = h_txev[i].ready; *d = h_txev[i].done; *pd = h_txev[i].pd_len; *st = h_txev[i].state; }
void h_end_bind() { if(bind_counter > 2) bind_counter = 2; }
#ifdef SRC_DIAG
void h_service() { p51_service(); }
void h_note(uint16_t late) { p51_note_callback(late); }
#else
void h_service() {}
void h_note(uint16_t) {}
#endif
uint32_t h_cdc_take(uint8_t* out, uint32_t max)
{
	uint32_t n = h_cdc_len < max ? h_cdc_len : max;
	memcpy(out, h_cdc, n); memmove(h_cdc, h_cdc + n, h_cdc_len - n); h_cdc_len -= n;
	return n;
}
uint32_t h_cdc_len_get() { return h_cdc_len; }
void h_air(double vis, const uint8_t* b, uint8_t n) { if(r_nair < 64) { r_air[r_nair].vis = vis; r_air[r_nair].n = n; memcpy(r_air[r_nair].b, b, n > 32 ? 32 : n); ++r_nair; } }
uint32_t h_missed() { return r_missed; }
uint8_t h_config() { return r_config; }
uint32_t h_nlog_get() { return h_nlog; }
uint32_t h_log_get(uint32_t i, uint8_t* out, uint32_t* t, uint8_t* cfg) { *t = h_log[i].t; *cfg = h_log[i].config_before; uint8_t n = h_log[i].n > 40 ? 40 : h_log[i].n; memcpy(out, h_log[i].b, n); return h_log[i].n; }
uint32_t h_ntx_get() { return h_ntx; }
void h_tx_get(uint32_t i, uint32_t* t, uint8_t* kind, uint8_t* cfg, uint8_t* sent) { *t = h_tx[i].t; *kind = h_tx[i].kind; *cfg = h_tx[i].config_at_entry; *sent = h_tx[i].transmitted; }
uint8_t h_state() { return (uint8_t)F35_state; }
uint8_t h_bind_done() { return IS_BIND_DONE; }
// Encoder (use a separate library instance): returns the bytes an nRF receiver whose RX_ADDR is the
// scrambled 5-byte XN297 address delivers, i.e. the TX FIFO image minus its 5 address bytes.
uint32_t h_encode(const uint8_t* addr, const uint8_t* msg, uint8_t len, uint8_t* out)
{
	h_nlog = 0;          // encoder instance keeps no history (its log would otherwise fill up)
	XN297_Configure(XN297_CRCEN, XN297_SCRAMBLED, XN297_1M);
	XN297_SetTXAddr(addr, 5);
	const uint32_t before = h_nlog;
	r_config = 0x00;     // power-down: payload is captured, not transmitted
	XN297_WriteEnhancedPayload((uint8_t*)msg, len, 0);
	for(uint32_t i = h_nlog; i-- > before; )
		if(h_log[i].b[0] == 0xA0) { uint32_t n = h_log[i].n - 1; if(n > 40) n = 39; memcpy(out, h_log[i].b + 1, n); return n; }
	return 0;
}
}
