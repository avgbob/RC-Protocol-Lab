// SIMULATED RF WORLD for the live-instrument demonstration (not a regression harness): the production SGF22/F35
// driver (unmodified, -DSGF22_SRC) transmits; operator stick/switch actions come from a script file; aircraft
// replies are logged as RXR events (payload) at the callback where the driver reads them.
//   world_host SUB ID_HEX BIND N PLANE ACK_AFTER BIND_END_AT TXFAIL CONSUME_EVERY SCRIPT
// SCRIPT lines: "k0 k1 CH v0 v1" (logical channel CH 0..15 ramps v0 -> v1 over callbacks k0..k1, MULTI scale)
//               "k0 k1 aux HEX" (switch bits CH5..CH12)
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define MODEL_LOG_REPLIES
#include "xn297_model.h"

#define SGF22_NRF24L01_INO
#define SGF22_HUB_TELEMETRY
#define NUM_CHN 16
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

uint16_t Channel_data[NUM_CHN]; uint8_t Channel_AUX, phase, packet_count, packet_sent, crc8, crc8_polynomial, protocol_flags, sub_protocol;
uint16_t bind_counter; uint8_t rx_tx_addr[5], hopping_frequency[50], packet[50], packet_in[50], flags;
uint8_t v_lipo1, v_lipo2, RX_RSSI, telemetry_link, telemetry_lost; int8_t option;

static void XN297_Hopping(uint8_t i) { XN297_RFChannel(hopping_frequency[i]); }
static void crc8_update(uint8_t b)
{	crc8 ^= b; for(int i = 0; i < 8; i++) crc8 = (crc8 & 0x80) ? (uint8_t)((crc8 << 1) ^ crc8_polynomial) : (uint8_t)(crc8 << 1); }
static uint8_t convert_channel_8b(uint8_t num)
{	uint16_t val = Channel_data[num]; val = ((val << 2) + val) >> 5; if(val <= 32) return 0; if(val >= 288) return 255; return val - 32; }
static void __attribute__((unused)) telemetry_set_input_sync(uint16_t) {}

#include SGF22_SRC

struct Seg { int k0, k1, ch; int v0, v1; };
static Seg SEG[256]; static int NSEG;
static void sticks(uint32_t k)
{	for(int c = 0; c < 16; c++) Channel_data[c] = 1024;
	Channel_data[2] = 204;                                  // throttle low unless scripted
	for(int i = 0; i < NSEG; i++)
	{	const Seg &s = SEG[i];
		if((int)k < s.k0 || (int)k > s.k1) continue;
		if(s.ch == 99) Channel_AUX = (uint8_t)s.v0;
		else Channel_data[s.ch] = (uint16_t)(s.v0 + (int64_t)(s.v1 - s.v0) * ((int)k - s.k0) / (s.k1 > s.k0 ? s.k1 - s.k0 : 1)); } }

static void set_rx_tx_addr(uint32_t id)      // Multiprotocol.ino behaviour before every protocol Init()
{	rx_tx_addr[0] = id >> 24; rx_tx_addr[1] = id >> 16; rx_tx_addr[2] = id >> 8; rx_tx_addr[3] = id;
	rx_tx_addr[4] = (rx_tx_addr[2] & 0xF0) | (rx_tx_addr[3] & 0x0F); }

int main(int argc, char **argv)
{	if(argc < 11) { fprintf(stderr, "usage: world_host SUB ID BIND N PLANE ACK_AFTER BIND_END_AT TXFAIL CONSUME SCRIPT\n"); return 2; }
	FILE *sf = fopen(argv[10], "r");
	char line[128];
	while(sf && NSEG < 256 && fgets(line, sizeof line, sf))
	{	Seg s; char a[16];
		if(sscanf(line, "%d %d aux %x", &s.k0, &s.k1, &s.v0) == 3) { s.ch = 99; s.v1 = s.v0; SEG[NSEG++] = s; }
		else if(sscanf(line, "%d %d %d %d %d", &s.k0, &s.k1, &s.ch, &s.v0, &s.v1) == 5) SEG[NSEG++] = s;
		(void)a; }
	if(sf) fclose(sf);
	TR = stdout;
	SC.sub = atoi(argv[1]); const uint32_t id = strtoul(argv[2], 0, 16); const int bind = atoi(argv[3]); const int n = atoi(argv[4]);
	SC.plane = atoi(argv[5]); SC.ack_after = atoi(argv[6]); SC.bind_end_at = atoi(argv[7]); SC.txfail = atoi(argv[8]); SC.consume_every = atoi(argv[9]);
	sub_protocol = SC.sub; protocol_flags = bind ? 0 : 0x80; crc8_polynomial = 0x31; option = 0;
	telemetry_lost = 1; telemetry_link = 0; v_lipo1 = v_lipo2 = 0; RX_RSSI = 0;      // TelemetryInit-like start
	set_rx_tx_addr(id); sticks(0);
	m_binding = IS_BIND_IN_PROGRESS;
	SGF22_init();
	m_id2 = rx_tx_addr[2]; m_id3 = rx_tx_addr[3];
	fprintf(TR, "%u INIT\n", T_US);
	for(int k = 0; k < n; k++)
	{	sticks(k);
		if(k == SC.bind_end_at && bind_counter > 2) bind_counter = 2;           // End_Bind()
		if(SC.consume_every && k % SC.consume_every == 0) telemetry_link &= ~1;  // telemetry frame sent
		m_binding = IS_BIND_IN_PROGRESS;
		const uint16_t d = SGF22_callback();
		ev("RET", 0, 0, d);
		fprintf(TR, "%u TEL %u %u %u %u %u\n", T_US, v_lipo1, v_lipo2, telemetry_link, telemetry_lost, RX_RSSI);
		T_US += d; }
	return 0; }
