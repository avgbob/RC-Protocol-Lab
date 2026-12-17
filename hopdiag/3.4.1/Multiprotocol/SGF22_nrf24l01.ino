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

#ifdef F35_HOPDIAG
	// Bench-only hop-order diagnostic (F35_hopdiag_core.h). NOT for flight: the throttle byte is always zero.
	// Differences from V11 when no test runs: throttle forced to zero, acquisition polls every 50 us instead of
	// 25 us (no short callbacks), FrSky hub records for the radio script. Everything else is V11.
	#include "F35_hopdiag_core.h"
	#undef  F35_POLL_US
	#define F35_POLL_US						50
	extern bool xn297_crc;
	extern uint8_t xn297_addr_len;
	extern uint8_t xn297_rx_addr[5];
	static void __attribute__((unused)) SGF22_set_hops(uint8_t high, uint8_t low);
	static void __attribute__((unused)) XN297_scramble_init();
	static uint8_t __attribute__((unused)) XN297_unscramble_crc(uint8_t b);
	static uint8_t F35_hd_channel;					// RF channel of the current slot (written at dwell start, as V11)
	static uint16_t F35_hd_period = SGF22_F35_DATA_PERIOD;	// this slot's period (uniform or stock-like)
	static int8_t F35_hd_elev;						// servo-tag offset for this packet (mode T only)
	static bool F35_hd_bound;						// set when an A1 burst completed
	static uint8_t F35_hd_rx;						// listening channel of this slot (differs only for X/M probes)
	static uint8_t F35_hd_detour;					// mode X retune-path control: RF_CH written here before F35_hd_rx
	static bool F35_hd_supp;						// this packet is suppressed: built, counted, PID advanced, not keyed
	static uint8_t F35_hd_rfch = 0xFF;				// last value written to RF_CH (0xFF unknown)
	static bool F35_hd_mid;							// reply already present at the mid-window check
	static hd::SlotPlan F35_hd_pl;					// this slot's plan (payload override, throttle cap)
	extern uint8_t xn297_hd_pid;
	#ifndef F35_HOPDIAG_BUILD
		#define F35_HOPDIAG_BUILD "unspecified"
	#endif
	#define F35_RX_MID_US	350						// mid-window reply check: two latency bins of 350 us
	#ifdef F35_HOPDIAG_USB
		// passive log stream to the native USB port (calibration console output path: non-blocking ring, one 64-byte
		// packet per service call, after LISTEN with the radio powered down; dropped and counted when no host is attached)
		extern "C" uint32 usb_cdcacm_tx(const uint8* buf, uint32 len);
		extern "C" uint32 usb_cdcacm_rx(uint8* buf, uint32 len);
		extern "C" uint32 usb_cdcacm_data_available(void);
		// host commands (calibration console input path): at most 64 bytes read and one line executed per service call
		static char F35_hd_in[64]; static uint8_t F35_hd_inlen; static bool F35_hd_inover;
		static void F35_hd_host_input(bool throttle_low)
		{	uint8_t n = 0;
			while(Serial && n < 64 && usb_cdcacm_data_available())
			{	uint8_t ch; usb_cdcacm_rx(&ch, 1); n++;
				if(ch == '\r' || ch == '\n')
				{	if(!F35_hd_inlen) continue;
					if(F35_hd_inover) hd::logl('Z', "0,ERR,LINE_TOO_LONG");
					else { F35_hd_in[F35_hd_inlen] = 0; hd::host_line(F35_hd_in, throttle_low); }
					F35_hd_inlen = 0; F35_hd_inover = false;
					break; }
				if(F35_hd_inlen < sizeof(F35_hd_in) - 1) F35_hd_in[F35_hd_inlen++] = (char)ch; else F35_hd_inover = true; } }
		static char F35_hd_out[2048]; static uint16_t F35_hd_oh, F35_hd_ot; static uint32_t F35_hd_drops;
		static uint16_t F35_hd_free() { return (F35_hd_ot - F35_hd_oh - 1) & (sizeof(F35_hd_out) - 1); }
		static void F35_hd_put(const char *t)
		{	uint16_t n = strlen(t);
			if(!Serial || n > F35_hd_free()) { F35_hd_drops += n; return; }
			for(uint16_t i = 0; i < n; i++) { F35_hd_out[F35_hd_oh] = t[i]; F35_hd_oh = (F35_hd_oh + 1) & (sizeof(F35_hd_out) - 1); } }
		static uint32_t F35_hd_dropcount() { return F35_hd_drops; }
		static void F35_hd_flush()
		{	uint8_t tmp[64]; uint8_t n = 0; uint16_t t = F35_hd_ot;
			while(t != F35_hd_oh && n < sizeof(tmp)) { tmp[n++] = F35_hd_out[t]; t = (t + 1) & (sizeof(F35_hd_out) - 1); }
			if(!n) return;
			uint32_t sent = Serial ? usb_cdcacm_tx(tmp, n) : 0;
			F35_hd_ot = (F35_hd_ot + sent) & (sizeof(F35_hd_out) - 1); }
	#endif
	#define F35_SLOT_PERIOD F35_hd_period
#else
	#define F35_SLOT_PERIOD SGF22_F35_DATA_PERIOD
#endif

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
	F35_FLIGHT_SEND,
	F35_FLIGHT_WAIT_TX,
	F35_FLIGHT_LISTEN
	#ifdef F35_HOPDIAG
	, F35_FLIGHT_LISTEN_MID
	#endif
};

static F35_State F35_state;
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
	#ifdef F35_HOPDIAG
	{	// bench diagnostic. Throttle byte forced to zero, except inside an operator-requested INIT window (motors physically
		// disconnected, confirmed on the radio), where the radio throttle is passed but never above the cap.
		const uint8_t raw_rud = packet[2], raw_ele = packet[3], raw_ail = packet[4];
		packet[1] = F35_hd_pl.thr_force ? F35_hd_pl.thr_force : F35_hd_pl.thr_cap ? (packet[1] < F35_hd_pl.thr_cap ? packet[1] : F35_hd_pl.thr_cap) : 0;
		if(F35_hd_pl.pay)							// automated modes: deterministic control payload instead of the sticks
		{	packet[2] = F35_hd_pl.rud; packet[3] = F35_hd_pl.ele; packet[4] = F35_hd_pl.ail; }
		if(F35_hd_elev)
		{	int16_t e = (int16_t)packet[3] + F35_hd_elev;
			packet[3] = e < 0 ? 0 : (e > 255 ? 255 : (uint8_t)e); }
		hd::slot_payload(packet + 1, raw_ail, raw_ele, raw_rud);
	}
	#endif
}

#ifdef F35_HOPDIAG
// 3.4.1: radio wake for the end of a frozen gap. XN297 on this protocol runs on the nRF24L01 (1 Mbit/s). Status flags
// cleared, TX FIFO flushed, CONFIG = PWR_UP with PRIM_RX = 0: power-down -> standby. With CE held active and the TX FIFO
// empty the chip stays in standby-II and transmits nothing; no payload is written here.
static void __attribute__((unused)) F35_hd_radio_wake()
{
	if(xn297_rf != XN297_NRF)
		return;
	XN297_SetTxRxMode(TX_EN);			// flags cleared, TX FIFO flushed, PWR_UP (TX), no payload
	F35_hd_rfch = 0xFF;					// rewrite RF_CH before the next packet as usual
}
#endif

static void __attribute__((unused)) F35_send_control()
{
	#ifdef F35_HOPDIAG
		// traversal chosen by the diagnostic (default: table order). Written at every dwell start as V11, and on a
		// dwell's second packet only when RF_CH was changed since (probe or listening retune)
		if(!(packet_count & 1) || F35_hd_rfch != F35_hd_channel)
		{	XN297_RFChannel(F35_hd_channel); F35_hd_rfch = F35_hd_channel; }
	#else
	if(!(packet_count & 1))
		XN297_RFChannel(hopping_frequency[(packet_count >> 1) & 3]);
	#endif
	F35_build_control_packet();
	XN297_SetPower();
	XN297_SetTxRxMode(TX_EN);
	#ifdef F35_HOPDIAG
		if(F35_hd_supp)
			xn297_hd_pid = (xn297_hd_pid + 1) & 0x03;	// suppressed: TX powered with an empty FIFO (nothing keyed), PID advances
		else
	#endif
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

#ifdef F35_HOPDIAG
static void __attribute__((unused)) F35_hd_set_identity(uint8_t id0, uint8_t id1, uint8_t id2)
{	// 3.4: id1 (middle byte) host-settable for the custom identity; 00 otherwise. Hop row as the module computes it: (id0 + id2) % 5
	rx_tx_addr[0] = 0x55;
	rx_tx_addr[1] = id0;
	rx_tx_addr[2] = id1;
	rx_tx_addr[3] = id2;
	crc8 = 0;
	crc8_polynomial = 0x07;
	for(uint8_t i = 0; i < 4; ++i)
		crc8_update(rx_tx_addr[i]);
	rx_tx_addr[4] = crc8;
	SGF22_set_hops(id0, id2);
}
// XN297_ReadEnhancedPayload(packet_in, 1) plus the received packet ID (PCF bits), which the driver does not return
static uint8_t __attribute__((unused)) F35_hd_read(uint8_t *pid)
{
	uint8_t buffer[32];
	XN297_ReceivePayload(buffer, 1 + 2);
	crc = 0xFFFF;
	XN297_scramble_init();
	for(uint8_t i = 0; i < xn297_addr_len; ++i)
		XN297_unscramble_crc(xn297_rx_addr[xn297_addr_len - i - 1]);
	const uint8_t pcf = XN297_unscramble_crc(buffer[0]);
	const uint8_t pcf_size = pcf >> 1;
	*pid = (uint8_t)(((pcf & 1) << 1) | (((buffer[1] ^ (xn297_lfsr >> 24)) >> 7) & 1));
	if(pcf_size > 1)
		return 255;									// only 0- and 1-byte replies fit the flight receive width
	for(uint8_t i = 0; i < pcf_size; i++)
	{
		packet_in[i] = bit_reverse(((buffer[i + 1] << 2) | (buffer[i + 2] >> 6)) ^ (xn297_lfsr >> 22));
		XN297_unscramble_crc(buffer[i + 1]);
	}
	crc16_update((buffer[pcf_size + 1] ^ (xn297_lfsr >> 24)) & 0xc0, 2);
	if(!xn297_crc)
		return pcf_size;
	crc = ~crc ^ (xn297_lfsr >> 14);
	const uint16_t crcxored = (buffer[pcf_size + 1] << 10) | (buffer[pcf_size + 2] << 2) | (buffer[pcf_size + 3] >> 6);
	return crc == crcxored ? pcf_size : 255;
}
#if defined(HUB_TELEMETRY)
	static void __attribute__((unused)) frsky_send_user_frame(uint8_t ID, uint8_t low, uint8_t high);
#endif
// After every LISTEN and acquisition window: commands, test progression, at most one hub word to the radio
static void __attribute__((unused)) F35_hd_service()
{
	const uint32_t ms = millis();
	const bool thr_low = Channel_data[THROTTLE] < CHANNEL_MIN_100 + 82;
	#ifdef F35_HOPDIAG_USB
		F35_hd_host_input(thr_low);
	#endif
	hd::service(ms, Channel_data[CH14], Channel_data[CH15], Channel_data[CH16], thr_low);
	#ifdef F35_HOPDIAG_USB
		F35_hd_flush();
	#endif
	#if defined(HUB_TELEMETRY)
		static uint16_t w[4];
		static uint8_t wn = 4;
		if(wn >= 4 && hd::pop(ms, w))
			wn = 0;
		if(wn < 4 && !(telemetry_link & 2))		// one frame at a time: never use the user-frame queue
		{
			static const uint8_t id[4] = { 0x24, 0x25, 0x26, 0x28 };		// AccX, AccY, AccZ, Curr (tag last)
			frsky_send_user_frame(id[wn], w[wn] & 0xFF, w[wn] >> 8);
			hd::on_hub_frame();
			wn++;
		}
	#endif
}
#endif

static void __attribute__((unused)) F35_start_flight()
{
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
	#ifdef F35_HOPDIAG
		F35_hd_rfch = 0xFF;							// bind used another channel: rewrite before the first flight packet
		F35_hd_supp = false; F35_hd_detour = 0;
		hd::on_flight_start(F35_hd_bound);
		F35_hd_bound = false;
	#endif
}

static void __attribute__((unused)) F35_process_status()
{
	#ifdef F35_HOPDIAG
		if(!XN297_IsRX())
		{
			hd::slot_listen(-1, 0);
			return;
		}
		uint8_t pid = 0;
		const uint8_t n = F35_hd_read(&pid);
		hd::slot_listen(n == 0 ? 0 : (n == 1 ? 1 : 2), pid, F35_hd_mid ? 'a' : 'b', n == 1 ? packet_in[0] : 0);
		if(n != 1)
			return;
		#ifdef SGF22_HUB_TELEMETRY
			F35_telem_decode(packet_in[0]);
		#endif
		return;
	#endif
	if(!XN297_IsRX())
		return;
	uint8_t len = XN297_ReadEnhancedPayload(packet_in, 1);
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

static void __attribute__((unused)) F35_initialize_identity()
{
	rx_tx_addr[0] = 0x55;
	rx_tx_addr[1] = rx_tx_addr[2];
	rx_tx_addr[2] = 0;
	crc8 = 0;
	crc8_polynomial = 0x07;
	for(uint8_t i = 0; i < 4; ++i)
		crc8_update(rx_tx_addr[i]);
	rx_tx_addr[4] = crc8;
	SGF22_set_hops(rx_tx_addr[1], rx_tx_addr[3]);
}

static void __attribute__((unused)) F35_init()
{
	F35_initialize_identity();
	#ifdef F35_HOPDIAG
		hd::init(rx_tx_addr[1], rx_tx_addr[3], !IS_BIND_IN_PROGRESS);
		#ifdef F35_HOPDIAG_USB
			hd::set_log(F35_hd_put, F35_hd_dropcount, F35_HOPDIAG_BUILD);
		#endif
		F35_hd_rfch = 0xFF; F35_hd_supp = false; F35_hd_detour = 0;
		F35_hd_pl = hd::SlotPlan();					// throttle cap 0, no payload override until the first plan
		F35_hd_period = SGF22_F35_DATA_PERIOD;
		F35_hd_elev = 0;
		F35_hd_bound = IS_BIND_IN_PROGRESS;
	#endif
	SGF22_RF_init();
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
			#ifdef F35_HOPDIAG
				if(hd::bind_cancel())
				{	// operator stopped a diagnostic bind: back to the identity the aircraft accepted last
					uint8_t id0, id1, id2;
					hd::current_identity(id0, id1, id2);
					F35_hd_set_identity(id0, id1, id2);
					F35_hd_bound = false;
					F35_start_flight();
					return SGF22_F35_DATA_PERIOD;
				}
				hd::on_acq_cycle();
			#endif
			F35_send_bind(0xA0);
			F35_elapsed = F35_FIRST_POLL_US;
			F35_state = F35_ACQUIRE_WAIT_TX;
			return F35_FIRST_POLL_US;

		case F35_ACQUIRE_WAIT_TX:
		case F35_FLIGHT_WAIT_TX:
		{
			const bool acquiring = F35_state == F35_ACQUIRE_WAIT_TX;
			#ifdef F35_HOPDIAG
			if(!(!acquiring && F35_hd_supp) && !XN297_IsPacketSent())		// a suppressed packet has nothing to wait for
			#else
			if(!XN297_IsPacketSent())
			#endif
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
				#ifdef F35_HOPDIAG
					if(!acquiring)
						hd::slot_tx(false);
				#endif
				return (acquiring ? SGF22_F35_BIND_PERIOD : F35_SLOT_PERIOD) - F35_elapsed;
			}
			#ifdef F35_HOPDIAG
				if(!acquiring)
				{
					if(!F35_hd_supp)
					{	hd::slot_txdone(F35_elapsed);		// 3.4.1: TX-complete time (poll resolution), recorded after a gap
						hd::slot_tx(true);
					}
					if(F35_hd_detour)
						XN297_RFChannel(F35_hd_detour);		// retune-path control: away and back before the RX switch
					if(F35_hd_detour || F35_hd_rx != F35_hd_rfch)
					{	XN297_RFChannel(F35_hd_rx); F35_hd_rfch = F35_hd_rx; }
					XN297_SetTxRxMode(RX_EN);
					F35_hd_mid = false;
					F35_elapsed += F35_RX_MID_US;
					F35_state = F35_FLIGHT_LISTEN_MID;
					return F35_RX_MID_US;
				}
			#endif
			XN297_SetTxRxMode(RX_EN);
			F35_elapsed += F35_RX_WINDOW_US;
			F35_state = acquiring ? F35_ACQUIRE_LISTEN : F35_FLIGHT_LISTEN;
			return F35_RX_WINDOW_US;
		}

		case F35_ACQUIRE_LISTEN:
		{
			bool ack = false;
			if(XN297_IsRX())
				ack = (XN297_ReadEnhancedPayload(packet_in, 0) == 0);
			XN297_SetTxRxMode(TXRX_OFF);
			if(ack)
			{
				debugln("F35 bind ACK detected");
				F35_state = F35_CONFIRM_A1;
				bind_counter = SGF22_F35_A1_COUNT;
				return 100;
			}
			F35_state = F35_ACQUIRE_SEND_A0;
			#ifdef F35_HOPDIAG
				F35_hd_service();
			#endif
			if(F35_elapsed >= SGF22_F35_BIND_PERIOD)
				return F35_POLL_US;
			return SGF22_F35_BIND_PERIOD - F35_elapsed;
		}

		case F35_CONFIRM_A1:
			F35_send_bind(0xA1);
			if(--bind_counter == 0)
			{
				#ifdef F35_HOPDIAG
					F35_hd_bound = true;
				#endif
				F35_start_flight();
			}

			return SGF22_F35_BIND_PERIOD;

		case F35_FLIGHT_SEND:
			#ifdef F35_HOPDIAG
			{
				uint8_t id0, id1, id2;
				if(hd::take_bind_request(id0, id1, id2))
				{	// fresh bind with a diagnostic identity: same acquisition path as a radio bind request
					F35_hd_set_identity(id0, id1, id2);
					SGF22_RF_init();
					XN297_SetRXAddr((uint8_t*)"\xC7\x95\x3C\xBB\xA5", 0);
					F35_state = F35_ACQUIRE_SEND_A0;
					bind_counter = 0xFFFF;
					return SGF22_F35_BIND_PERIOD;
				}
				const hd::SlotPlan pl = hd::slot_begin(packet_count & 7, micros(), xn297_hd_pid, packet_count);
				if(!pl.send)
				{	// controlled gap: schedule frozen, <= 30 ms per callback. 3.4.1: on the wake chunk (the gap's last 5 ms)
					// power the nRF24 up into standby so its crystal runs before the resumed SEND. On this module CE is not
					// under firmware control (NRF_CE_on/off are empty: CE is held active), so the radio must not be left
					// in PTX with data queued: the TX FIFO is flushed first and nothing is written to it, which keeps it in
					// standby-II (no RF output) until F35_send_control writes the next payload at the scheduled instant.
					if(pl.wake)
						F35_hd_radio_wake();
					return pl.gap;
				}
				F35_hd_channel = pl.channel;
				F35_hd_rx = pl.rx;
				F35_hd_detour = pl.detour;
				F35_hd_supp = pl.suppress;
				F35_hd_period = pl.period;
				F35_hd_elev = pl.elev;
				F35_hd_pl = pl;
			}
			#endif
			#ifdef SGF22_HUB_TELEMETRY
				F35_telem_tick();
			#endif
			F35_send_control();
			F35_elapsed = F35_FLIGHT_FIRST_POLL_US;
			F35_state = F35_FLIGHT_WAIT_TX;
			return F35_FLIGHT_FIRST_POLL_US;

		#ifdef F35_HOPDIAG
		case F35_FLIGHT_LISTEN_MID:						// reply latency bin: present at 350 us of the 700 us window?
			F35_hd_mid = XN297_IsRX();
			F35_elapsed += F35_RX_WINDOW_US - F35_RX_MID_US;
			F35_state = F35_FLIGHT_LISTEN;
			return F35_RX_WINDOW_US - F35_RX_MID_US;
		#endif
		case F35_FLIGHT_LISTEN:
			F35_process_status();
			XN297_SetTxRxMode(TXRX_OFF);
			#ifdef F35_HOPDIAG
				F35_hd_service();
			#endif
			F35_state = F35_FLIGHT_SEND;
			if(F35_elapsed >= F35_SLOT_PERIOD)
				return F35_POLL_US;
			return F35_SLOT_PERIOD - F35_elapsed;

	}
	return SGF22_F35_DATA_PERIOD;

}

uint16_t SGF22_callback()
{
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
