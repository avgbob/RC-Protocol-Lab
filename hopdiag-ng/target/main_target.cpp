// HOPDIAG-NG target measurement image (STM32F103, Cortex-M3), NOT flight or bench firmware: the engine, the XN297
// backend adapter, three profiles in flash, and XN297 stand-ins that only touch volatile memory (no radio, no
// peripherals). Built with the MULTI-Module's own compiler and flags, run instruction by instruction in an emulator
// (target/measure.py) to count instructions and stack per callback. Profile choice is a run-time number.
#include <stdint.h>
#include <string.h>
#include "../firmware/hdng.h"
enum TXRX_State { TXRX_OFF, TX_EN, RX_EN };
volatile uint8_t io_sink[64];
volatile uint32_t io_flags;            // bit0 tx done, bit1 rx ready (set by the emulator script)
volatile uint8_t io_rx[32], io_rxlen;
static bool XN297_Configure(bool a, bool b, bool c, bool = false) { io_sink[0] = a | b << 1 | c << 2; return true; }
static void XN297_SetTXAddr(const uint8_t *a, uint8_t l) { for(uint8_t i = 0; i < l; i++) io_sink[1 + i] = a[i]; }
static void XN297_SetRXAddr(const uint8_t *a, uint8_t l) { io_sink[8] = a[0]; io_sink[9] = l; }
static void XN297_SetTxRxMode(TXRX_State m) { io_sink[10] = m; }
static void XN297_RFChannel(uint8_t c) { io_sink[11] = c; }
static void XN297_SetPower() { io_sink[12]++; }
static void XN297_WritePayload(uint8_t *p, uint8_t l) { for(uint8_t i = 0; i < l; i++) io_sink[16 + i] = p[i]; }
static void XN297_WriteEnhancedPayload(uint8_t *p, uint8_t l, uint8_t) { for(uint8_t i = 0; i < l; i++) io_sink[16 + i] = p[i]; }
static void XN297_ReSendPayload() { io_sink[13]++; }
static bool XN297_IsPacketSent() { return io_flags & 1; }
static bool XN297_IsRX() { return io_flags & 2; }
static uint8_t XN297_ReadEnhancedPayload(uint8_t *m, uint8_t l) { uint8_t n = io_rxlen; for(uint8_t i = 0; i < n && i < l; i++) m[i] = io_rx[i]; return n; }
static bool XN297_ReadPayload(uint8_t *m, uint8_t l) { for(uint8_t i = 0; i < l; i++) m[i] = io_rx[i]; return true; }
#include "../firmware/hd_rf_xn297_mpm.h"
#include "../build/f35_v13.hdp.h"
#include "../build/sgf22_f22.hdp.h"
#include "../build/sgf22_j20.hdp.h"

static const uint8_t *const PROFILES[] = { prof_f35_v13, prof_sgf22_f22, prof_sgf22_j20 };
static const uint16_t PLEN[] = { sizeof prof_f35_v13, sizeof prof_sgf22_f22, sizeof prof_sgf22_j20 };
static hd_profile_t g_prof;
static hd_ctx_t g_ctx;
uint16_t Channel_data[16];
static const uint8_t MAP[16] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15};

extern "C" int t_load(int which, int bind)            // decode + validate + protocol init (not real time)
{	int e = hd_profile_decode(&g_prof, PROFILES[which], PLEN[which], &hd_rf_xn297_mpm);
	if(e) return e;
	memset(&g_ctx, 0, sizeof g_ctx);
	for(int i = 0; i < 16; i++) Channel_data[i] = 1024;
	g_ctx.in.ch = Channel_data; g_ctx.in.map = MAP; g_ctx.in.nch = 16;
	static const uint8_t id5[5] = {0x00, 0x00, 0x2F, 0x6A, 0x2A};
	hd_init(&g_ctx, &g_prof, &hd_rf_xn297_mpm, bind != 0, id5);
	return 0; }
extern "C" uint32_t t_cb(void) { return hd_callback(&g_ctx); }    // one scheduler step (real time)
extern "C" uint32_t t_state(void) { return g_ctx.state; }
extern "C" void t_gap(uint32_t us) { hd_gap(&g_ctx, us); }
extern "C" void t_mask(uint32_t m, uint32_t r) { hd_mask(&g_ctx, (uint8_t)m, (uint8_t)r, 0); }
extern "C" void t_bindend(void) { hd_bind_end(&g_ctx); }
extern "C" void Reset_Handler(void) { for(;;) {} }
__attribute__((section(".isr_vector"), used)) static const void *vectors[2] = { (void *)0x20005000, (void *)Reset_Handler };
