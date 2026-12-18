/*
 Research-only Architecture B (Shared Helpers + Separate Legacy & F35 Transport Engines)
 for isolated MultiProtocol target-architecture compile-size benchmarking.
 Based on SGF22_nrf24l01.ino (V13). Do NOT merge without full hardware regression testing.
*/
#if defined(SGF22_NRF24L01_INO)

#include "iface_xn297.h"

#define FORCE_SGF22_CX10_ORIGINAL_ID

#define SGF22_PACKET_PERIOD       11950
#define SGF22_PAYLOAD_SIZE        12
#define SGF22_BIND_COUNT          50
#define SGF22_RF_NUM_CHANNELS     4
#define SGF22_F35_BIND_PERIOD     15910
#define SGF22_F35_DATA_PERIOD     3970
#define SGF22_F35_A1_COUNT        14
#define SGF22_F35_PAYLOAD_SIZE    9
#define F35_FIRST_POLL_US         125
#define F35_POLL_US               25
#define F35_FLIGHT_FIRST_POLL_US  520
#define F35_FLIGHT_POLL_US        95
#define F35_TX_TIMEOUT_US         600
#define F35_RX_WINDOW_US          700

#define SGF22_FLAG_3D                 0x00
#define SGF22_FLAG_LIGHT              0x04
#define SGF22_FLAG_ROLL               0x08
#define SGF22_FLAG_VIDEO              0x10
#define SGF22_FLAG_6G                 0x40
#define SGF22_FLAG_VERTICAL           0xC0
#define SGF22_J20_FLAG_HORIZONTAL     0x80
#define SGF22_FX922_FLAG_BALANCEHIGH  0x01
#define SGF22_FX922_FLAG_BALANCE      0x02
#define SGF22_T28_RTH_SET             0x20
#define SGF22_T28_FLAG_OPTIMIZED      0x80
#define SGF22_FLAG_TRIMRESET          0x04
#define SGF22_FLAG_PHOTO              0x40
#define SGF22_J20_FLAG_FIXHEIGHT      0x80

enum { SGF22_DATA1, SGF22_DATA2, SGF22_DATA3, SGF22_RX };
enum F35_State {
	F35_ACQUIRE_SEND_A0 = 0, F35_ACQUIRE_WAIT_TX, F35_ACQUIRE_LISTEN,
	F35_CONFIRM_A1, F35_FLIGHT_SEND, F35_FLIGHT_WAIT_TX, F35_FLIGHT_LISTEN
};

static F35_State F35_state;
static bool F35_seq_high;
static uint16_t F35_elapsed;

static const uint8_t SGF22_BIND_ADDR[5] = { 0xC7, 0x95, 0x3C, 0xBB, 0xA5 };
static const uint8_t SGF22_BIND_CH[6]   = { 78, 10, 28, 48, 28, 28 };
static const uint8_t SGF22_HOP_TBL[5][4] = {
	{ 0x0C, 0x2A, 0x1B, 0x39 }, { 0x0F, 0x2D, 0x1E, 0x3D },
	{ 0x12, 0x31, 0x21, 0x41 }, { 0x15, 0x34, 0x24, 0x44 },
	{ 0x18, 0x37, 0x27, 0x47 }
};
static const uint8_t SGF22_MOD4_ORD[4][4] = {
	{ 0, 1, 2, 3 }, { 0, 3, 1, 2 }, { 0, 2, 1, 3 }, { 0, 3, 2, 1 }
};

/* Shared Helper 1: 5x4 hop row + optional mod-4 traversal */
static void sgf22_compute_hops(uint8_t sum, bool apply_mod4)
{
	const uint8_t *row = SGF22_HOP_TBL[sum % 5];
	const uint8_t *ord = apply_mod4 ? SGF22_MOD4_ORD[sum & 3] : SGF22_MOD4_ORD[0];
	for(uint8_t i = 0; i < SGF22_RF_NUM_CHANNELS; ++i)
		hopping_frequency[i] = row[ord[i]];
}

/* Shared Helper 2: TREA 8-bit stick packing */
static void sgf22_pack_trea(uint8_t *dst)
{
	dst[0] = convert_channel_8b(THROTTLE);
	dst[1] = convert_channel_8b(RUDDER);
	dst[2] = convert_channel_8b(ELEVATOR);
	dst[3] = convert_channel_8b(AILERON);
}

/* Shared Helper 3: Common RF base init */
static void sgf22_rf_init_common(uint8_t rx_len)
{
	XN297_Configure(XN297_CRCEN, XN297_SCRAMBLED, XN297_1M);
	XN297_SetTXAddr((uint8_t*)SGF22_BIND_ADDR, 5);
	#ifdef SGF22_HUB_TELEMETRY
		XN297_SetRXAddr((uint8_t*)SGF22_BIND_ADDR, rx_len);
	#else
		if(sub_protocol == SGF22_F35)
			XN297_SetRXAddr((uint8_t*)SGF22_BIND_ADDR, rx_len);
	#endif
	XN297_RFChannel(SGF22_BIND_CH[sub_protocol]);
}

#ifdef SGF22_HUB_TELEMETRY
static uint16_t sgf22_telem_age;
static uint8_t sgf22_telem_cd;
static void sgf22_telem_reset()
{
	sgf22_telem_age = 252;
	sgf22_telem_cd = 0;
	telemetry_link &= ~1;
	telemetry_lost = 1;
	RX_RSSI = 100;
}
static void sgf22_telem_update(bool low_batt, uint8_t rel_lvl, bool has_rel)
{
	const uint8_t warning = low_batt ? 0 : 255;
	const bool urgent = telemetry_lost || v_lipo1 != warning;
	v_lipo1 = warning;
	if(has_rel)
		v_lipo2 = rel_lvl;
	sgf22_telem_age = 0;
	telemetry_lost = 0;
	if(urgent || !sgf22_telem_cd)
	{
		telemetry_link |= 1;
		sgf22_telem_cd = 26;
	}
}
static void sgf22_telem_tick(uint8_t keepalive_mask)
{
	if(sgf22_telem_cd)
		--sgf22_telem_cd;
	if(sgf22_telem_age < 252)
	{
		if(++sgf22_telem_age == 252)
		{
			telemetry_link &= ~1;
			telemetry_lost = 1;
		}
		else if(keepalive_mask && !telemetry_lost && (sgf22_telem_age & keepalive_mask) == 0)
			telemetry_link |= 1;
	}
}
#endif

static void F35_start_flight()
{
	BIND_DONE;
	XN297_SetTXAddr(rx_tx_addr, 5);
	XN297_SetRXAddr(rx_tx_addr, 1);
	packet_count = 0;
	F35_seq_high = true;
	F35_state = F35_FLIGHT_SEND;
	F35_elapsed = 0;
	#ifdef SGF22_HUB_TELEMETRY
		sgf22_telem_reset();
	#endif
}

static void F35_send_bind(uint8_t type)
{
	static const uint8_t a0_hdr[5] = { 0xA0, 0x09, 0x0B, 0x81, 0x00 };
	if(type == 0xA0)
		memcpy(packet, a0_hdr, 5);
	else
	{
		packet[0] = 0xA1;
		memset(packet + 1, 0, 4);
	}
	memcpy(packet + 5, rx_tx_addr + 1, 3);
	XN297_SetPower();
	XN297_SetTxRxMode(TX_EN);
	XN297_WriteEnhancedPayload(packet, 8, 0);
}

static uint16_t F35_callback()
{
	if(F35_state <= F35_ACQUIRE_LISTEN && bind_counter != 0xFFFF)
	{
		XN297_SetTxRxMode(TXRX_OFF);
		if(bind_counter <= 1) { bind_counter = 0; F35_start_flight(); }
		else --bind_counter;
		return SGF22_F35_BIND_PERIOD;
	}
	switch(F35_state)
	{
		case F35_ACQUIRE_SEND_A0:
			F35_send_bind(0xA0);
			F35_elapsed = F35_FIRST_POLL_US;
			F35_state = F35_ACQUIRE_WAIT_TX;
			return F35_FIRST_POLL_US;
		case F35_ACQUIRE_WAIT_TX:
		case F35_FLIGHT_WAIT_TX:
		{
			const bool acquiring = (F35_state == F35_ACQUIRE_WAIT_TX);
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
				return (acquiring ? SGF22_F35_BIND_PERIOD : SGF22_F35_DATA_PERIOD) - F35_elapsed;
			}
			XN297_SetTxRxMode(RX_EN);
			F35_elapsed += F35_RX_WINDOW_US;
			F35_state = acquiring ? F35_ACQUIRE_LISTEN : F35_FLIGHT_LISTEN;
			return F35_RX_WINDOW_US;
		}
		case F35_ACQUIRE_LISTEN:
		{
			bool ack = XN297_IsRX() && (XN297_ReadEnhancedPayload(packet_in, 0) == 0);
			XN297_SetTxRxMode(TXRX_OFF);
			if(ack) { F35_state = F35_CONFIRM_A1; bind_counter = SGF22_F35_A1_COUNT; return 100; }
			F35_state = F35_ACQUIRE_SEND_A0;
			return (F35_elapsed >= SGF22_F35_BIND_PERIOD) ? F35_POLL_US : (SGF22_F35_BIND_PERIOD - F35_elapsed);
		}
		case F35_CONFIRM_A1:
			F35_send_bind(0xA1);
			if(--bind_counter == 0) F35_start_flight();
			return SGF22_F35_BIND_PERIOD;
		case F35_FLIGHT_SEND:
			#ifdef MULTI_SYNC
				telemetry_set_input_sync(SGF22_F35_DATA_PERIOD);
			#endif
			if(!(packet_count & 1))
				XN297_RFChannel(hopping_frequency[(packet_count >> 1) & 3]);
			if(CH6_SW) F35_seq_high = false;
			packet[0] = ((packet_count >> 1) & 0x3C) | (packet_count & 1) | (F35_seq_high ? 0x80 : 0);
			sgf22_pack_trea(packet + 1);
			packet[5] = (Channel_data[CH5] > CHANNEL_MAX_COMMAND) ? 0x18 : (Channel_data[CH5] > CHANNEL_MIN_COMMAND ? 0x14 : 0x10);
			packet[6] = CH6_SW ? 0x20 : 0x00;
			packet[7] = 0x10;
			packet[8] = 0x42;
			XN297_SetPower();
			XN297_SetTxRxMode(TX_EN);
			XN297_WriteEnhancedPayload(packet, SGF22_F35_PAYLOAD_SIZE, 0);
			if(++packet_count == 120) packet_count = 0;
			F35_elapsed = F35_FLIGHT_FIRST_POLL_US;
			F35_state = F35_FLIGHT_WAIT_TX;
			return F35_FLIGHT_FIRST_POLL_US;
		default:
			if(XN297_IsRX() && XN297_ReadEnhancedPayload(packet_in, 1) == 1)
			{
				#ifdef SGF22_HUB_TELEMETRY
					sgf22_telem_update((packet_in[0] & 1) != 0, (packet_in[0] >> 4) * 17, true);
				#endif
			}
			XN297_SetTxRxMode(TXRX_OFF);
			#ifdef SGF22_HUB_TELEMETRY
				sgf22_telem_tick(0);
			#endif
			F35_state = F35_FLIGHT_SEND;
			return SGF22_F35_DATA_PERIOD - F35_elapsed;
	}
}

static uint16_t SGF22_legacy_callback()
{
	static const uint8_t hdr_off[5] = { 0, 6, 3, 0x6A, 6 };
	switch(phase)
	{
		case SGF22_DATA1:
		{
			#ifdef MULTI_SYNC
				telemetry_set_input_sync(SGF22_PACKET_PERIOD);
			#endif
			#ifdef SGF22_HUB_TELEMETRY
				bool rx = XN297_IsRX();
				XN297_SetTxRxMode(TXRX_OFF);
			#endif
			if(IS_BIND_IN_PROGRESS)
			{
				packet[0] = 0x5B; packet[8] = 0; packet[9] = 0; packet[10] = 0xAA; packet[11] = 0x55;
			}
			else
			{
				XN297_Hopping(packet_sent & 0x03);
				if((packet_sent & 0x03) == 0x02) packet_count = packet_sent;
				if(++packet_sent > 0x7B) packet_sent = 0;
				packet[0] = 0x1B;
				if(sub_protocol != SGF22_CX10)
				{
					packet[8] = SGF22_FLAG_3D
						| GET_FLAG(CH6_SW, SGF22_FLAG_ROLL)
						| GET_FLAG(CH7_SW, SGF22_FLAG_LIGHT)
						| GET_FLAG(CH9_SW, SGF22_FLAG_VIDEO)
						| GET_FLAG(CH11_SW, SGF22_FX922_FLAG_BALANCE)
						| GET_FLAG(CH12_SW, SGF22_FX922_FLAG_BALANCEHIGH)
						| GET_FLAG(CH13_SW, SGF22_T28_RTH_SET);
					if(Channel_data[CH5] > CHANNEL_MAX_COMMAND)
						packet[8] |= (sub_protocol == SGF22_T28 ? SGF22_T28_FLAG_OPTIMIZED : SGF22_FLAG_VERTICAL);
					else if(Channel_data[CH5] > CHANNEL_MIN_COMMAND)
						packet[8] |= (sub_protocol == SGF22_J20 ? SGF22_J20_FLAG_HORIZONTAL : SGF22_FLAG_6G);
				}
				else
				{
					flags = CH6_SW ? 0x06 : (Channel_data[CH6] < CHANNEL_MIN_COMMAND ? 0x04 : 0x05);
					packet[8] = flags | GET_FLAG(CH5_SW, 0x08);
				}
				packet[9] = GET_FLAG(CH8_SW, SGF22_FLAG_PHOTO)
					| GET_FLAG(CH10_SW, (sub_protocol == SGF22_J20 ? SGF22_J20_FLAG_FIXHEIGHT : SGF22_FLAG_TRIMRESET));
				packet[10] = 0x42;
				packet[11] = 0x10;
			}
			packet[0] += hdr_off[sub_protocol];
			packet[1] = packet_count;
			packet[2] = rx_tx_addr[2];
			packet[3] = rx_tx_addr[3];
			sgf22_pack_trea(packet + 4);
			XN297_SetPower();
			XN297_SetTxRxMode(TX_EN);
			if(sub_protocol != SGF22_CX10) XN297_WriteEnhancedPayload(packet, SGF22_PAYLOAD_SIZE, 0);
			else XN297_WritePayload(packet, SGF22_PAYLOAD_SIZE);
			if(IS_BIND_IN_PROGRESS && --bind_counter == 0) BIND_DONE;
			#ifdef SGF22_HUB_TELEMETRY
				if(rx && XN297_ReadEnhancedPayload(packet_in, SGF22_PAYLOAD_SIZE) == 3
					&& packet_in[0] == rx_tx_addr[2] && packet_in[1] == rx_tx_addr[3])
					sgf22_telem_update(packet_in[2] != 0, 0, false);
				sgf22_telem_tick(0x3F);
			#endif
			phase++;
			break;
		}
		case SGF22_DATA2:
		case SGF22_DATA3:
			XN297_ReSendPayload();
			phase++;
			break;
		default:
			#ifdef SGF22_HUB_TELEMETRY
				XN297_SetTxRxMode(TXRX_OFF);
				XN297_SetTxRxMode(RX_EN);
			#endif
			phase = SGF22_DATA1;
			return SGF22_PACKET_PERIOD - 3 * 1550;
	}
	return 1550;
}

uint16_t SGF22_callback()
{
	return (sub_protocol == SGF22_F35) ? F35_callback() : SGF22_legacy_callback();
}

void SGF22_init()
{
	if(sub_protocol == SGF22_F35)
	{
		rx_tx_addr[0] = 0x55;
		rx_tx_addr[1] = rx_tx_addr[2];
		rx_tx_addr[2] = 0;
		crc8 = 0;
		crc8_polynomial = 0x07;
		for(uint8_t i = 0; i < 4; ++i) crc8_update(rx_tx_addr[i]);
		rx_tx_addr[4] = crc8;
		sgf22_compute_hops(uint8_t(rx_tx_addr[1] + rx_tx_addr[2] + rx_tx_addr[3]), true);
		sgf22_rf_init_common(0);
		if(!IS_BIND_IN_PROGRESS) { F35_start_flight(); return; }
		F35_state = F35_ACQUIRE_SEND_A0;
		bind_counter = 0xFFFF;
		return;
	}
	BIND_IN_PROGRESS;
	#ifdef FORCE_SGF22_CX10_ORIGINAL_ID
	if(sub_protocol == SGF22_CX10)
	{
		static const uint8_t cx_id[2][2]  = { {0x50, 0xE1}, {0x4C, 0xD7} };
		static const uint8_t cx_hop[2][4] = { {0x3B,0x4B,0x46,0x41}, {0x37,0x42,0x47,0x3C} };
		uint8_t k = rx_tx_addr[3] & 1;
		rx_tx_addr[2] = cx_id[k][0];
		rx_tx_addr[3] = cx_id[k][1];
		memcpy(hopping_frequency, cx_hop[k], SGF22_RF_NUM_CHANNELS);
	}
	else
	#endif
		sgf22_compute_hops(uint8_t(rx_tx_addr[2] + rx_tx_addr[3]), false);
	sgf22_rf_init_common(SGF22_PAYLOAD_SIZE);
	bind_counter = SGF22_BIND_COUNT;
	packet_sent = packet_count = 0x26;
	phase = SGF22_DATA1;
	#ifdef SGF22_HUB_TELEMETRY
		sgf22_telem_reset();
	#endif
}

#endif
