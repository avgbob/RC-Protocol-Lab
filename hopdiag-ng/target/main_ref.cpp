// Reference measurement image: the production SGF22 driver (compiled unmodified, path in -DSGF22_SRC) with the same
// volatile-memory XN297 stand-ins as main_target.cpp, so the emulator compares the native driver's cost per callback
// with the engine's. Not firmware.
#include <stdint.h>
#include <string.h>
enum TXRX_State { TXRX_OFF, TX_EN, RX_EN };
volatile uint8_t io_sink[64];
volatile uint32_t io_flags;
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
#define SGF22_NRF24L01_INO
#define SGF22_HUB_TELEMETRY
#define AILERON 0
#define ELEVATOR 1
#define THROTTLE 2
#define RUDDER 3
#define CH5 4
#define CH6 5
#define CH13 12
#define CHANNEL_MIN_COMMAND 409
#define CHANNEL_SWITCH 1106
#define CHANNEL_MAX_COMMAND 1639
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
#define debug_time(...) do{}while(0)
#define XN297_CRCEN true
#define XN297_SCRAMBLED true
#define XN297_1M false
enum { SGF22_F22 = 0, SGF22_F22S = 1, SGF22_J20 = 2, SGF22_CX10 = 3, SGF22_T28 = 4, SGF22_F35 = 5 };
uint16_t Channel_data[16]; uint8_t Channel_AUX, phase, packet_count, packet_sent, crc8, crc8_polynomial, protocol_flags, sub_protocol;
uint16_t bind_counter; uint8_t rx_tx_addr[5], hopping_frequency[50], packet[50], packet_in[50], flags;
uint8_t v_lipo1, v_lipo2, RX_RSSI, telemetry_link, telemetry_lost; int8_t option;
static void XN297_Hopping(uint8_t i) { XN297_RFChannel(hopping_frequency[i]); }
static void crc8_update(uint8_t b)
{	crc8 ^= b; for(int i = 0; i < 8; i++) crc8 = (crc8 & 0x80) ? (uint8_t)((crc8 << 1) ^ crc8_polynomial) : (uint8_t)(crc8 << 1); }
static uint8_t convert_channel_8b(uint8_t num)
{	uint16_t val = Channel_data[num]; val = ((val << 2) + val) >> 5; if(val <= 32) return 0; if(val >= 288) return 255; return val - 32; }
static void __attribute__((unused)) telemetry_set_input_sync(uint16_t) {}
#include SGF22_SRC
extern "C" int t_load(int which, int bind)
{	static const uint8_t subs[3] = {SGF22_F35, SGF22_F22, SGF22_J20};
	sub_protocol = subs[which]; protocol_flags = bind ? 0 : 0x80;
	for(int i = 0; i < 16; i++) Channel_data[i] = 1024;
	rx_tx_addr[0] = 0; rx_tx_addr[1] = 0; rx_tx_addr[2] = 0x2F; rx_tx_addr[3] = 0x6A; rx_tx_addr[4] = 0x2A;
	SGF22_init(); return 0; }
extern "C" uint32_t t_cb(void) { return SGF22_callback(); }
extern "C" void Reset_Handler(void) { for(;;) {} }
__attribute__((section(".isr_vector"), used)) static const void *vectors[2] = { (void *)0x20005000, (void *)Reset_Handler };
