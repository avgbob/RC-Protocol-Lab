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
// Compatible with SGF22, ParkTen F22S, KF700 J20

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

// SAYZON/Park10-style F-35 reverse-engineering values.
// A0 acquisition, A1 confirmation and flight timing.
#define SGF22_F35_BIND_PERIOD			15910
#define SGF22_F35_DATA_PERIOD			3970
#define SGF22_F35_A1_COUNT				14		// ~222.7ms confirmation burst
#define SGF22_F35_PAYLOAD_SIZE			9

// F35 bind ACK probe.
// The stock XN297 appears to leave A0 only after receiver participation.
// Listen immediately after TX completion for a zero-payload enhanced ACK,
// while preserving the captured 15.91ms A0 cadence until acquisition or framework bind termination.
#define F35_FIRST_POLL_US 125 // 1 Mbps: start checking near the end of the encoded frame
#define F35_POLL_US			25
// Flight TX-completion poll. 125 + 5 x 95 = 600 us, the same completion budget as 25 us polling, with at most six
// polls. This keeps the callbacks per 3970 us slot below the main loop's forced-update threshold (count > 10), so
// radio input and telemetry are processed in the idle part of the slot instead of inside the radio exchange.
#define F35_FLIGHT_POLL_US			95
#define F35_TX_TIMEOUT_US	600
#define F35_RX_WINDOW_US			700

// F35 flight telemetry probe.
// Captures the observed one-byte enhanced response (E0/F0 in stock captures)
// without changing the 3.970ms application-packet cadence.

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

// ----- F35 subtype driver (same protocol ID/subtype, independent state machine) -----
// Control mapping follows the v7 baseline.
// Do not enable speculative modes, trim encoding or 0x51. Battery semantics below are experimental.
enum F35_State {
    F35_ACQUIRE_SEND_A0 = 0,
    F35_ACQUIRE_WAIT_TX,
    F35_ACQUIRE_LISTEN,
    F35_CONFIRM_A1,
    F35_FLIGHT_SEND,
    F35_FLIGHT_WAIT_TX,
    F35_FLIGHT_LISTEN
};

static F35_State F35_state;
// Framework packet_count is the slot in the 15-cycle, eight-slot flight schedule.
static bool F35_seq_high;        // stock session flag initially 0x80
static uint16_t F35_elapsed;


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

// No RF operations here: can be compared byte-for-byte with stock v7.
static void __attribute__((unused)) F35_build_control_packet()
{
    if(CH6_SW)
        F35_seq_high = false; // never raises again during this session

    packet[0] = ((packet_count >> 1) & 0x3C) | (packet_count & 1) | (F35_seq_high ? 0x80 : 0);
    packet[1] = convert_channel_8b(THROTTLE);
    packet[2] = convert_channel_8b(RUDDER);
    packet[3] = convert_channel_8b(ELEVATOR);
    packet[4] = convert_channel_8b(AILERON);

    // Stock three-position X-PILOT selection, exactly as v7.
    if(Channel_data[CH5] > CHANNEL_MAX_COMMAND)
        packet[5] = 0x18;
    else if(Channel_data[CH5] > CHANNEL_MIN_COMMAND)
        packet[5] = 0x14;
    else
        packet[5] = 0x10;

    packet[6] = CH6_SW ? 0x20 : 0x00;
    packet[7] = 0x10; // baseline neutral; full fine-tune packing unverified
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

// Experimental F35 battery status; neither A1 nor A2 is calibrated voltage.
// Count application slots, including TX timeouts; no RF timing changes.
#ifdef SGF22_HUB_TELEMETRY
static uint16_t F35_telem_age;
static uint8_t F35_telem_cooldown;
// Experimental return-link quality, after Pascal's LOLI: valid responses per 100 flight packets sent -> TX_LQI.
// Valid = CRC-checked empty or 1-byte response. Packets that time out count as sent. Freshness is the window
// itself (a window without valid responses publishes 0); it is independent of the battery status age above, and
// neither resets the other except at flight start. TX_LQI rides in the existing link frames: no extra UART frames,
// SPI transactions or callbacks.
#define F35_LQ_WINDOW 100
static uint8_t F35_lq_sent;
static uint8_t F35_lq_valid;
#ifdef F35_LQ_DIAG_COUNTERS
// Diagnostic only (not reported): per hop channel and per slot position (0 = first packet after a hop).
static uint8_t F35_lq_index;
static uint16_t F35_lq_diag_sent[4][2], F35_lq_diag_valid[4][2];
#endif
static void F35_telem_reset()
{
    F35_telem_age = 252;
    F35_telem_cooldown = 0;
    telemetry_link &= ~1;
    telemetry_lost = 1;
    F35_lq_sent = 0;
    F35_lq_valid = 0;
    TX_LQI = 0;
}
static void F35_telem_tick()
{
    // Called once per flight SEND, before the packet goes out: closes the previous 100-packet window.
    if(F35_lq_sent >= F35_LQ_WINDOW)
    {
        TX_LQI = F35_lq_valid;
        F35_lq_sent = 0;
        F35_lq_valid = 0;
    }
    F35_lq_sent++;
    #ifdef F35_LQ_DIAG_COUNTERS
        F35_lq_index = ((packet_count >> 1) & 3) << 1 | (packet_count & 1);
        F35_lq_diag_sent[F35_lq_index >> 1][F35_lq_index & 1]++;
    #endif
    if(F35_telem_cooldown)
        --F35_telem_cooldown;
    if(F35_telem_age < 252 && ++F35_telem_age == 252)
    {
        telemetry_link &= ~1; // do not keep publishing stale status
        telemetry_lost = 1;
    }
}
static void F35_telem_decode(uint8_t status)
{
    // Provisional: bit 0 = warning, upper nibble = relative level.
    // Bits 3:1 are unknown. A1 follows the existing SGF22 convention.
    const uint8_t warning = (status & 1) ? 0 : 255;
    const bool urgent = telemetry_lost || v_lipo1 != warning;
    v_lipo1 = warning;
    v_lipo2 = (status >> 4) * 17;
    F35_telem_age = 0;
    telemetry_lost = 0;
    if(urgent || !F35_telem_cooldown)
    {
        telemetry_link |= 1;
        F35_telem_cooldown = 26; // ~9.7 Hz, warning changes bypass cooldown
    }
}
#endif

static void __attribute__((unused)) F35_start_flight()
{
    BIND_DONE;
    XN297_SetTXAddr(rx_tx_addr, 5);
    XN297_SetRXAddr(rx_tx_addr, 1); // v7 flight receive width
    packet_count = 0;
    F35_seq_high = true;
    F35_state = F35_FLIGHT_SEND;
    F35_elapsed = 0;
    #ifdef SGF22_HUB_TELEMETRY
        RX_RSSI = 100; // existing dummy link value, not measured RSSI
        F35_telem_reset();
    #endif
}

#ifdef F35_CAL_CONSOLE
static void F35_cal_on_reply(uint8_t len);
#endif
static void __attribute__((unused)) F35_process_status()
{
    if(!XN297_IsRX())
        return;
    uint8_t len = XN297_ReadEnhancedPayload(packet_in, 1);
    #ifdef F35_CAL_CONSOLE
        F35_cal_on_reply(len);
    #endif
    #ifdef SGF22_HUB_TELEMETRY
        if(len <= 1)                 // CRC-valid empty or 1-byte response (255 = CRC error)
        {
            F35_lq_valid++;          // at most one per packet sent, so <= F35_LQ_WINDOW
            #ifdef F35_LQ_DIAG_COUNTERS
                F35_lq_diag_valid[F35_lq_index >> 1][F35_lq_index & 1]++;
            #endif
        }
    #endif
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
	// Equivalent to the original carry-corrected packed ID modulo five:
	// 256 == 1 (mod 5), so use the wrapped eight-bit sum.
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

// Framework model ID low word, in the same byte order as SGF22.
static void F35_initialize_identity()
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
    SGF22_RF_init();  // keep upstream SGF22 PHY + subtype bind channel
    if(!IS_BIND_IN_PROGRESS)
    {
        F35_start_flight();
        return;
    }
    F35_state = F35_ACQUIRE_SEND_A0;
    bind_counter = 0xFFFF;
    XN297_SetRXAddr((uint8_t*)"\xC7\x95\x3C\xBB\xA5", 0);
}


#ifdef F35_CAL_CONSOLE
// =====================================================================================================================
// F35 RF timing calibration console: BENCH-ONLY DIAGNOSTIC FIRMWARE (not flight firmware; keep the EDF disconnected).
// Native USB debugging build only (SERIAL_USB + ARDUINO_MULTI_DEBUG). Pascal's #1145 method made interactive: the first
// TX-completion check happens after a scheduled wait W; extra checks are counted and the extra wait is timed (micros).
// Measurements are only accumulated during the RF exchange. All USB input/output happens in the idle part of a slot
// (after LISTEN power-down or after a TX timeout), through the non-blocking libmaple CDC calls, with a time budget.
// The flight period stays 3,970 us (absolute deadlines); parameters are validated and applied at the next SEND.
// =====================================================================================================================
#ifndef SERIAL_USB
	#error "F35_CAL_CONSOLE needs the Native USB Debugging build (SERIAL_USB)"
#endif
extern "C" uint32 usb_cdcacm_tx(const uint8* buf, uint32 len);
extern "C" uint32 usb_cdcacm_rx(uint8* buf, uint32 len);
extern "C" uint32 usb_cdcacm_data_available(void);
#include <stdarg.h>

#define F35_CAL_VERSION        "f35cal 3"
#ifndef F35_CAL_DRIVER
	#define F35_CAL_DRIVER     "unknown"   // set by the build script: current | legacy
#endif
#ifndef F35_CAL_SRC
	#define F35_CAL_SRC        "unknown"   // set by the build script: source commit
#endif
#ifndef F35_CAL_EMU
	#define F35_CAL_EMU        "unknown"   // set by the build script: XN297_EMU.ino commit
#endif
#define F35_CAL_CAPS           "cal3"      // capability set advertised to the host bridge
#define F35_CAL_DISC_SLOTS     250         // ~1 s without a host (DTR low): stop the run and restore defaults
#define F35_CAL_HB_SLOTS       756         // ~3 s without any command line (heartbeat "B") while experimental: same
#define F35_CAL_MAX_RUN        60000
#define F35_CAL_DEF_W          125     // = validated baseline: first check 125 us after SEND
#define F35_CAL_DEF_P          95      //   then every 95 us
#define F35_CAL_DEF_D          600     //   up to 600 us
#define F35_CAL_DEF_R          700     //   RX window 700 us after detection
#define F35_CAL_GUARD_US       700     // D + R + guard <= 3970: LISTEN, power-down and console time before the next SEND
#define F35_CAL_IDLE_MIN_US    1200    // console only runs if at least this much time remains before the next SEND deadline
#define F35_CAL_HBIN_US        8       // completion histogram: 128 bins of 8 us = 0..1023 us after SEND
#define F35_CAL_HBINS          128
#define F35_CAL_LINE           112     // longest formatted line (all 32-bit fields at their maximum) + CRLF + NUL

// All event counters and sums are 32-bit and saturating: a run is at most 60,000 slots, and the largest per-slot count
// (spin checks or poll callbacks) is bounded by D/P or D/(SPI read time), so 32 bits never wrap within a run. A sum that
// would wrap (only possible with pathological lateness) saturates and sets "sat", and the host rejects that run.
struct F35_cal_class_t { uint32_t n, ok1, to, sum; uint16_t min, max; };
struct F35_cal_stats_t {
	uint32_t slots, sent_ok, first_ok, to, late;            // late = TX_DS found set at the next SEND after a timeout
	uint32_t extra_checks, extra_wait_sum; uint16_t max_extra_checks, max_extra_wait;
	F35_cal_class_t cls[2];                                  // 0 = cold (after LISTEN power-down), 1 = warm (after TX timeout)
	uint32_t hist[2][F35_CAL_HBINS];
	uint32_t sched[8], win[8], rx_e[8], rx_s[8], rx_bad[8];  // per cycle position: hop index * 2 + slot (0 = hop packet)
	uint16_t per_min, per_max; uint32_t per_late;            // SEND-to-SEND intervals (us), count off by > 50 us
	uint16_t con_max_us; uint32_t con_sum_us, drops;         // console overhead and dropped output bytes
	uint32_t acq_n, acq_ok, acq_to, acq_ack; uint16_t acq_min, acq_max, acq_checks_max;
	uint16_t late_max[3]; uint32_t late_n[3], late20[3], late_sum[3];   // callback lateness: SEND, POLL, LISTEN
	uint16_t slack_min; uint32_t slack_n, slack_bad;         // time left before the absolute next-SEND deadline after console work
	uint32_t disc, hbto;                                     // host-loss and heartbeat-timeout safety events
	uint16_t run_id; uint8_t sat;                            // run these counters belong to; saturation/format flag
};
static F35_cal_stats_t F35_cal, F35_cal_snap;       // live counters / frozen copy being reported
static uint16_t F35_cal_W = F35_CAL_DEF_W, F35_cal_P = F35_CAL_DEF_P, F35_cal_D = F35_CAL_DEF_D, F35_cal_R = F35_CAL_DEF_R;
static uint16_t F35_cal_nW, F35_cal_nP, F35_cal_nD, F35_cal_nR;   // staged, applied at the next SEND
static bool F35_cal_stage;
static uint16_t F35_cal_run_left;                        // > 0: measurement run in progress (slots to complete)
static uint16_t F35_cal_run_id;
static uint32_t F35_cal_t_send, F35_cal_t_prev_send, F35_cal_t_acq;
static uint16_t F35_cal_send_dl;                         // this slot's SEND deadline (scheduler ticks, 0.5 us)
static uint8_t F35_cal_pos, F35_cal_prev_warm, F35_cal_prev_timeout, F35_cal_acq_checks;
static uint32_t F35_cal_checks;
static char F35_cal_out[512]; static uint16_t F35_cal_oh, F35_cal_ot;   // output ring
static char F35_cal_in[48]; static uint8_t F35_cal_inlen; static bool F35_cal_in_over;
static int8_t F35_cal_rep = -1;                          // report line index being emitted (-1 none)
static int8_t F35_cal_hist_line = -1;
static uint16_t F35_cal_disc_slots, F35_cal_hb_slots;

static void F35_cal_add(uint32_t &a, uint32_t v) { if(a > 0xFFFFFFFFUL - v) { a = 0xFFFFFFFFUL; F35_cal.sat |= 1; } else a += v; }
#define F35_cal_inc(a) F35_cal_add(a, 1)

static void F35_cal_lateness(uint8_t kind)
{	// how late this callback runs relative to the deadline the scheduler programmed (OCR1A, 0.5 us ticks)
	const uint16_t late = (uint16_t)(TCNT1 - OCR1A) >> 1;
	if(late & 0x4000) return;                            // "negative" (early): not a lateness sample
	F35_cal_inc(F35_cal.late_n[kind]); F35_cal_add(F35_cal.late_sum[kind], late);
	if(late > F35_cal.late_max[kind]) F35_cal.late_max[kind] = late;
	if(late > 20) F35_cal_inc(F35_cal.late20[kind]);
}

static void F35_cal_reset()
{
	memset(&F35_cal, 0, sizeof(F35_cal));
	F35_cal.cls[0].min = F35_cal.cls[1].min = 0xFFFF; F35_cal.acq_min = 0xFFFF; F35_cal.per_min = 0xFFFF; F35_cal.slack_min = 0xFFFF;
	F35_cal.run_id = F35_cal_run_id;
	F35_cal_prev_timeout = 0;                            // a timeout before the run is not this run's late completion
	F35_cal_t_prev_send = 0;
}
static uint16_t F35_cal_free() { return (F35_cal_ot - F35_cal_oh - 1) & (sizeof(F35_cal_out) - 1); }
static void F35_cal_put(const char *t)
{	// queue a line into the output ring (dropped, and counted, when the host is absent or the ring is full)
	uint16_t n = strlen(t);
	if(!Serial || n > F35_cal_free()) { F35_cal_add(F35_cal.drops, n); return; }
	for(uint16_t i = 0; i < n; i++) { F35_cal_out[F35_cal_oh] = t[i]; F35_cal_oh = (F35_cal_oh + 1) & (sizeof(F35_cal_out) - 1); }
}
static void F35_cal_putf(const char *fmt, ...)
{	// formatted line; a line that would not fit is never sent truncated
	char b[F35_CAL_LINE]; va_list ap; va_start(ap, fmt);
	const int n = vsnprintf(b, sizeof(b), fmt, ap); va_end(ap);
	if(n < 0 || n >= (int)sizeof(b)) { F35_cal.sat |= 2; F35_cal_put("@ERR line\r\n"); return; }
	F35_cal_put(b);
}
static void F35_cal_flush()
{	// hand at most one USB packet (64 bytes) to the non-blocking CDC buffer
	uint8_t tmp[64]; uint8_t n = 0;
	uint16_t t = F35_cal_ot;
	while(t != F35_cal_oh && n < sizeof(tmp)) { tmp[n++] = F35_cal_out[t]; t = (t + 1) & (sizeof(F35_cal_out) - 1); }
	if(!n) return;
	uint32_t sent = Serial ? usb_cdcacm_tx(tmp, n) : 0;
	F35_cal_ot = (F35_cal_ot + sent) & (sizeof(F35_cal_out) - 1);
}
static void F35_cal_apply_defaults()
{	// immediately (safety paths): cancel the run and output, defaults in effect from the next SEND on
	F35_cal_run_left = 0; F35_cal_rep = -1; F35_cal_hist_line = -1; F35_cal_inlen = 0;
	F35_cal_W = F35_CAL_DEF_W; F35_cal_P = F35_CAL_DEF_P; F35_cal_D = F35_CAL_DEF_D; F35_cal_R = F35_CAL_DEF_R; F35_cal_stage = false;
}
static void F35_cal_stop(const char *msg)
{	// bounded stop: cancel the run and any pending report, restore the validated defaults at the next SEND
	F35_cal_run_left = 0; F35_cal_rep = -1; F35_cal_hist_line = -1; F35_cal_inlen = 0;
	F35_cal_nW = F35_CAL_DEF_W; F35_cal_nP = F35_CAL_DEF_P; F35_cal_nD = F35_CAL_DEF_D; F35_cal_nR = F35_CAL_DEF_R;
	F35_cal_stage = true;
	if(msg) F35_cal_put(msg);
}
static bool F35_cal_experimental()
{
	return F35_cal_run_left || F35_cal_W != F35_CAL_DEF_W || F35_cal_P != F35_CAL_DEF_P || F35_cal_D != F35_CAL_DEF_D || F35_cal_R != F35_CAL_DEF_R || F35_cal_stage;
}
static bool F35_cal_valid(uint32_t W, uint32_t P, uint32_t D, uint32_t R)
{	// validated bounds on the full parsed value (never narrowed before this check); the 3,970 us period is never changed
	if(W < 100 || W > 900) return false;
	if(P != 0 && (P < 20 || P > 200)) return false;          // P = 0: Pascal spin (continuous counted wait)
	if(D < W || D > 1200) return false;
	if(R < 200 || R > 1500) return false;
	if(D + R + F35_CAL_GUARD_US > SGF22_F35_DATA_PERIOD) return false;
	return true;
}
static bool F35_cal_digits(char *&q, uint32_t &v)
{	// 1..5 decimal digits, value kept in 32 bits (max 99,999), followed by end or a space
	uint8_t nd = 0; v = 0;
	while(*q >= '0' && *q <= '9') { if(++nd > 5) return false; v = v * 10 + (uint32_t)(*q - '0'); q++; }
	return nd && (*q == 0 || *q == ' ');
}
static void F35_cal_command(char *c)
{
	switch(c[0])
	{
		case 'B': case 'b': if(c[1]) F35_cal_put("@ERR syntax B\r\n"); break;   // heartbeat: silent
		case 'H': case 'h': case '?':
			F35_cal_put("@HELP V C G S(W= P= D= R=) D Z M(n) Q X K B\r\n"); break;
		case 'V': case 'v':
			F35_cal_put("@VER " F35_CAL_VERSION " drv=" F35_CAL_DRIVER " src=" F35_CAL_SRC " emu=" F35_CAL_EMU "\r\n");
			F35_cal_put("@BUILD " __DATE__ " " __TIME__ "\r\n"); break;
		case 'C': case 'c':
			F35_cal_put("@CAP " F35_CAL_CAPS " stop=K hb=B hb_slots=756 bounds=W100-900,P0|20-200,D-1200,R200-1500\r\n"); break;
		case 'K': case 'k':
			F35_cal_stop("@OK stopped\r\n"); break;
		case 'G': case 'g':
			F35_cal_putf("@PAR W=%u P=%u D=%u R=%u T=3970 stg=%u run=%u\r\n", F35_cal_W, F35_cal_P, F35_cal_D, F35_cal_R, F35_cal_stage ? 1 : 0, F35_cal_run_left ? 1 : 0); break;
		case 'S': case 's':
		{	uint32_t W = F35_cal_W, P = F35_cal_P, D = F35_cal_D, R = F35_cal_R;
			// strict syntax: S {KEY=DIGITS}..., KEY in W P D R, 1..5 digits, separated by spaces; anything else is rejected
			char *q = c + 1; uint8_t nkeys = 0; bool ok = *q == ' ';
			while(*q && ok)
			{	if(*q == ' ') { q++; continue; }
				const char k = *q & ~0x20; uint32_t v;
				if((k != 'W' && k != 'P' && k != 'D' && k != 'R') || q[1] != '=') { ok = false; break; }
				q += 2;
				if(!F35_cal_digits(q, v)) { ok = false; break; }
				if(k == 'W') W = v; else if(k == 'P') P = v; else if(k == 'D') D = v; else R = v;
				nkeys++;
			}
			if(!ok || !nkeys) { F35_cal_put("@ERR syntax S W=n P=n D=n R=n\r\n"); break; }
			if(!F35_cal_valid(W, P, D, R)) { F35_cal_putf("@ERR bounds W=%lu P=%lu D=%lu R=%lu\r\n", (unsigned long)W, (unsigned long)P, (unsigned long)D, (unsigned long)R); break; }
			F35_cal_nW = W; F35_cal_nP = P; F35_cal_nD = D; F35_cal_nR = R; F35_cal_stage = true;
			F35_cal_putf("@OK staged W=%lu P=%lu D=%lu R=%lu\r\n", (unsigned long)W, (unsigned long)P, (unsigned long)D, (unsigned long)R); break; }
		case 'D': case 'd':
			if(c[1]) { F35_cal_put("@ERR syntax D\r\n"); break; }
			F35_cal_nW = F35_CAL_DEF_W; F35_cal_nP = F35_CAL_DEF_P; F35_cal_nD = F35_CAL_DEF_D; F35_cal_nR = F35_CAL_DEF_R;
			F35_cal_stage = true; F35_cal_put("@OK defaults staged\r\n"); break;
		case 'Z': case 'z':
			F35_cal_reset(); F35_cal_put("@OK zeroed\r\n"); break;
		case 'M': case 'm':
		{	char *q = c + 1; uint32_t n;
			if(*q != ' ') { F35_cal_put("@ERR M 1..60000\r\n"); break; }
			while(*q == ' ') q++;
			if(!F35_cal_digits(q, n) || *q || n < 1 || n > F35_CAL_MAX_RUN) { F35_cal_put("@ERR M 1..60000\r\n"); break; }
			F35_cal_run_id++; F35_cal_reset(); F35_cal_run_left = (uint16_t)n;
			F35_cal_putf("@RUN id=%u slots=%lu\r\n", F35_cal_run_id, (unsigned long)n);
			F35_cal_putf("@PAR W=%u P=%u D=%u R=%u T=3970 stg=%u run=1\r\n", F35_cal_W, F35_cal_P, F35_cal_D, F35_cal_R, F35_cal_stage ? 1 : 0); break; }
		case 'Q': case 'q': memcpy(&F35_cal_snap, &F35_cal, sizeof(F35_cal)); F35_cal_rep = 0; break;
		case 'X': case 'x': F35_cal_hist_line = -2; break;     // histogram of the frozen snapshot (last run end or Q)
		default: F35_cal_put("@ERR unknown (H for help)\r\n");
	}
}
static unsigned long F35_cal_mean(uint32_t sum, uint32_t n) { return n ? (unsigned long)(sum / n) : 0; }
#define UL(x) ((unsigned long)(x))
static bool F35_cal_report_line()
{	// format one report line per idle period; returns false when the report is complete
	const F35_cal_stats_t &t = F35_cal_snap; const uint8_t L = F35_cal_rep;
	if(L == 0) F35_cal_putf("@R0 id=%u slots=%lu run=%u W=%u P=%u D=%u R=%u\r\n", t.run_id, UL(t.slots), F35_cal_run_left, F35_cal_W, F35_cal_P, F35_cal_D, F35_cal_R);
	else if(L == 1) F35_cal_putf("@R1 ok=%lu first=%lu to=%lu late=%lu xchk=%lu xmax=%u\r\n", UL(t.sent_ok), UL(t.first_ok), UL(t.to), UL(t.late), UL(t.extra_checks), t.max_extra_checks);
	else if(L == 2) F35_cal_putf("@R2 xwait_sum=%lu xwait_max=%u\r\n", UL(t.extra_wait_sum), t.max_extra_wait);
	else if(L <= 4) { const F35_cal_class_t &k = t.cls[L - 3];
		F35_cal_putf("@R%u %s n=%lu ok1=%lu to=%lu min=%u max=%u mean=%lu\r\n", L, L == 3 ? "cold" : "warm", UL(k.n), UL(k.ok1), UL(k.to), k.min == 0xFFFF ? 0 : k.min, k.max, F35_cal_mean(k.sum, k.n - k.to)); }
	else if(L == 5) { uint32_t w = 0, e = 0, o = 0, sc = 0; for(uint8_t i = 0; i < 8; i++) { w += t.win[i]; e += t.rx_e[i]; o += t.rx_s[i]; sc += t.sched[i]; }
		F35_cal_putf("@R5 sched=%lu win=%lu E=%lu S=%lu tq100=%lu lqi=%u\r\n", UL(sc), UL(w), UL(e), UL(o), sc ? UL((uint64_t)(e + o) * 100 / sc) : 0UL, TX_LQI); }
	else if(L <= 13) { uint8_t i = L - 6;
		F35_cal_putf("@P%u ch=%u sch=%lu win=%lu E=%lu S=%lu bad=%lu\r\n", i, hopping_frequency[i >> 1], UL(t.sched[i]), UL(t.win[i]), UL(t.rx_e[i]), UL(t.rx_s[i]), UL(t.rx_bad[i])); }
	else if(L == 14) F35_cal_putf("@R14 per_min=%u per_max=%u per_off50=%lu\r\n", t.per_min == 0xFFFF ? 0 : t.per_min, t.per_max, UL(t.per_late));
	else if(L == 15) F35_cal_putf("@R15 con_max=%u con_sum=%lu drops=%lu\r\n", t.con_max_us, UL(t.con_sum_us), UL(t.drops));
	else if(L == 16) F35_cal_putf("@R16 acq n=%lu ok=%lu to=%lu ack=%lu min=%u max=%u cmax=%u\r\n", UL(t.acq_n), UL(t.acq_ok), UL(t.acq_to), UL(t.acq_ack), t.acq_min == 0xFFFF ? 0 : t.acq_min, t.acq_max, t.acq_checks_max);
	else if(L <= 19) { const uint8_t k = L - 17; static const char *nm[3] = { "send", "poll", "listen" };
		F35_cal_putf("@R%u late %s n=%lu max=%u n20=%lu mean=%lu\r\n", L, nm[k], UL(t.late_n[k]), t.late_max[k], UL(t.late20[k]), F35_cal_mean(t.late_sum[k], t.late_n[k])); }
	else if(L == 20) F35_cal_putf("@R20 slack_min=%u slack_n=%lu slack_bad=%lu disc=%lu hbto=%lu sat=%u\r\n", t.slack_n ? t.slack_min : 0, UL(t.slack_n), UL(t.slack_bad), UL(t.disc), UL(t.hbto), t.sat);
	else { F35_cal_putf("@END id=%u\r\n", t.run_id); return false; }
	return true;
}
static bool F35_cal_hist_out()
{	// 2 classes x 16 lines x 8 bins; bin b covers [b*8, b*8+8) us after SEND (last bin: >= 1016); frozen snapshot only
	if(F35_cal_hist_line == -2)
	{	F35_cal_putf("@HB id=%u slots=%lu\r\n", F35_cal_snap.run_id, UL(F35_cal_snap.slots));
		F35_cal_hist_line = -1; return true; }
	if(F35_cal_hist_line >= 32) { F35_cal_putf("@HEND id=%u\r\n", F35_cal_snap.run_id); return false; }
	const uint8_t c = F35_cal_hist_line >> 4, l = F35_cal_hist_line & 15; const uint32_t *h = &F35_cal_snap.hist[c][l * 8];
	F35_cal_putf("@H%c%u %lu %lu %lu %lu %lu %lu %lu %lu\r\n", c ? 'w' : 'c', l * 8, UL(h[0]), UL(h[1]), UL(h[2]), UL(h[3]), UL(h[4]), UL(h[5]), UL(h[6]), UL(h[7]));
	return true;
}
static int16_t F35_cal_remaining_us()
{	// time left before the absolute deadline of the next SEND (this slot's SEND deadline + 3,970 us); negative = past it
	return (int16_t)(uint16_t)(F35_cal_send_dl + 2 * SGF22_F35_DATA_PERIOD - TCNT1) / 2;
}
static void F35_cal_service()
{	// idle-time console: input, at most one formatted line, at most one USB packet; timed (diagnostic overhead).
	// Runs only if at least F35_CAL_IDLE_MIN_US remain before the absolute next-SEND deadline (SEND lateness included).
	if(F35_cal_remaining_us() < F35_CAL_IDLE_MIN_US) return;
	const uint32_t t0 = micros();
	while(Serial && usb_cdcacm_data_available())
	{	uint8_t ch; usb_cdcacm_rx(&ch, 1);
		if(ch == '\r' || ch == '\n')
		{	if(F35_cal_inlen)
			{	F35_cal_hb_slots = 0;                    // any complete line from the host is a heartbeat
				if(F35_cal_in_over) F35_cal_put("@ERR long\r\n");
				else { F35_cal_in[F35_cal_inlen] = 0; F35_cal_command(F35_cal_in); }
				F35_cal_inlen = 0; F35_cal_in_over = false; }
			break; }
		if(F35_cal_inlen < sizeof(F35_cal_in) - 1) F35_cal_in[F35_cal_inlen++] = ch; else F35_cal_in_over = true;
	}
	if(F35_cal_free() >= F35_CAL_LINE)                   // a whole line must fit: reports are never dropped by the console
	{	if(F35_cal_rep >= 0) { if(!F35_cal_report_line()) F35_cal_rep = -1; else F35_cal_rep++; }
		else if(F35_cal_hist_line != -1) { if(!F35_cal_hist_out()) F35_cal_hist_line = -1; else F35_cal_hist_line++; }
	}
	F35_cal_flush();
	const uint16_t dt = (uint16_t)(micros() - t0);
	const int16_t slack = F35_cal_remaining_us();
	F35_cal_inc(F35_cal.slack_n);
	if(slack <= 0) { F35_cal_inc(F35_cal.slack_bad); F35_cal.slack_min = 0; }
	else if((uint16_t)slack < F35_cal.slack_min) F35_cal.slack_min = slack;
	if(dt > F35_cal.con_max_us) F35_cal.con_max_us = dt;
	F35_cal_add(F35_cal.con_sum_us, dt);
}
static void F35_cal_on_send()
{	// at SEND entry: period check, late completion of a timed-out packet, run end, safety, staged parameters, slot bookkeeping
	F35_cal_send_dl = OCR1A;                             // this SEND's scheduled deadline
	F35_cal_t_send = micros();
	if(F35_cal_t_prev_send)
	{	const uint32_t d = F35_cal_t_send - F35_cal_t_prev_send;
		const uint16_t per = d > 0xFFFF ? 0xFFFF : (uint16_t)d;
		if(per < F35_cal.per_min) F35_cal.per_min = per;
		if(per > F35_cal.per_max) F35_cal.per_max = per;
		if(per > SGF22_F35_DATA_PERIOD + 50 || per + 50 < SGF22_F35_DATA_PERIOD) F35_cal_inc(F35_cal.per_late);
	}
	F35_cal_t_prev_send = F35_cal_t_send;
	if(F35_cal_prev_timeout && XN297_IsPacketSent())
		F35_cal_inc(F35_cal.late);                       // the timed-out packet did go out after the deadline
	if(F35_cal_run_left && F35_cal.slots >= F35_cal_run_left)
	{	// end of a run: n slots have completed (including their LISTEN); freeze before this new slot and report
		memcpy(&F35_cal_snap, &F35_cal, sizeof(F35_cal)); F35_cal_rep = 0; F35_cal_run_left = 0;
	}
	if(F35_cal_stage) { F35_cal_W = F35_cal_nW; F35_cal_P = F35_cal_nP; F35_cal_D = F35_cal_nD; F35_cal_R = F35_cal_nR; F35_cal_stage = false; }
	// never leave experimental parameters running unattended: host gone (DTR) for ~1 s, or no command line for ~3 s
	if(Serial) F35_cal_disc_slots = 0;
	else if(F35_cal_disc_slots < F35_CAL_DISC_SLOTS) F35_cal_disc_slots++;
	if(F35_cal_hb_slots < F35_CAL_HB_SLOTS) F35_cal_hb_slots++;
	if(F35_cal_experimental())
	{	if(F35_cal_disc_slots >= F35_CAL_DISC_SLOTS) { F35_cal_apply_defaults(); F35_cal_inc(F35_cal.disc); }
		else if(F35_cal_hb_slots >= F35_CAL_HB_SLOTS) { F35_cal_apply_defaults(); F35_cal_inc(F35_cal.hbto); F35_cal_put("@WARN heartbeat timeout: defaults restored\r\n"); }
	}
	F35_cal_pos = packet_count & 7;                      // this slot's packet index before F35_send_control increments it
	F35_cal_inc(F35_cal.sched[F35_cal_pos]);
	F35_cal_checks = 0;
	F35_cal_inc(F35_cal.slots);
}
static void F35_cal_on_detect(uint16_t det_us)
{
	F35_cal_class_t &k = F35_cal.cls[F35_cal_prev_warm];
	F35_cal_inc(k.n); if(F35_cal_checks == 1) { F35_cal_inc(k.ok1); F35_cal_inc(F35_cal.first_ok); }
	if(det_us < k.min) k.min = det_us;
	if(det_us > k.max) k.max = det_us;
	F35_cal_add(k.sum, det_us);
	uint16_t bin = det_us / F35_CAL_HBIN_US; if(bin >= F35_CAL_HBINS) bin = F35_CAL_HBINS - 1;
	F35_cal_inc(F35_cal.hist[F35_cal_prev_warm][bin]);
	F35_cal_inc(F35_cal.sent_ok);
	if(F35_cal_checks > 1)
	{	const uint32_t x = F35_cal_checks - 1; F35_cal_add(F35_cal.extra_checks, x);
		if(x > F35_cal.max_extra_checks) F35_cal.max_extra_checks = x > 0xFFFF ? 0xFFFF : (uint16_t)x; }
	F35_cal_inc(F35_cal.win[F35_cal_pos]);
	F35_cal_prev_warm = 0; F35_cal_prev_timeout = 0;     // LISTEN powers the radio down: next slot is cold
}
static void F35_cal_on_timeout()
{
	F35_cal_class_t &k = F35_cal.cls[F35_cal_prev_warm];
	F35_cal_inc(k.n); F35_cal_inc(k.to); F35_cal_inc(F35_cal.to);
	if(F35_cal_checks) F35_cal_add(F35_cal.extra_checks, F35_cal_checks - 1);
	F35_cal_prev_warm = 1; F35_cal_prev_timeout = 1;     // timeout path does not power down: next slot is warm
}
static void F35_cal_on_reply(uint8_t len)
{
	if(len == 0) F35_cal_inc(F35_cal.rx_e[F35_cal_pos]);
	else if(len == 1) F35_cal_inc(F35_cal.rx_s[F35_cal_pos]);
	else F35_cal_inc(F35_cal.rx_bad[F35_cal_pos]);       // RX_DR with CRC error (255) or unexpected length
}
#endif // F35_CAL_CONSOLE

static uint16_t __attribute__((unused)) F35_callback()
{
    // End_Bind shortens bind_counter to two. Before acquisition, finish
    // locally without manufacturing an ACK or sending an unearned A1.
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

    #ifdef F35_CAL_CONSOLE
        if(F35_state == F35_FLIGHT_SEND) F35_cal_lateness(0);
        else if(F35_state == F35_FLIGHT_WAIT_TX) F35_cal_lateness(1);
        else if(F35_state == F35_FLIGHT_LISTEN) F35_cal_lateness(2);
    #endif
    switch(F35_state)
    {
        case F35_ACQUIRE_SEND_A0:
            #ifdef F35_CAL_CONSOLE
                F35_cal_t_acq = micros(); F35_cal_acq_checks = 0;
            #endif
            F35_send_bind(0xA0);
            F35_elapsed = F35_FIRST_POLL_US;
            F35_state = F35_ACQUIRE_WAIT_TX;
            return F35_FIRST_POLL_US;

        case F35_ACQUIRE_WAIT_TX:
        case F35_FLIGHT_WAIT_TX:
        {
            const bool acquiring = F35_state == F35_ACQUIRE_WAIT_TX;
            #ifdef F35_CAL_CONSOLE
                if(!acquiring)
                {   // calibration flight path: first check after W, then callback polls every P, or a counted spin (P = 0)
                    const uint32_t t_cb = micros();
                    F35_cal_checks++;
                    bool sent = XN297_IsPacketSent();
                    uint32_t now = t_cb;
                    if(!sent && F35_cal_P == 0)
                        do { F35_cal_checks++; sent = XN297_IsPacketSent(); now = micros(); }
                        while(!sent && (uint32_t)(now - F35_cal_t_send) < F35_cal_D);
                    if(!sent)
                    {
                        if(F35_cal_P && F35_elapsed < F35_cal_D)
                        {   // next check at min(now + P, D): never check after the deadline
                            const uint16_t step = F35_cal_D - F35_elapsed < F35_cal_P ? F35_cal_D - F35_elapsed : F35_cal_P;
                            F35_elapsed += step;
                            return step;
                        }
                        F35_cal_on_timeout();
                        F35_state = F35_FLIGHT_SEND;
                        F35_cal_service();                  // radio idle (still powered) until the next SEND
                        return SGF22_F35_DATA_PERIOD - F35_elapsed;
                    }
                    const uint32_t t_det = micros();
                    XN297_SetTxRxMode(RX_EN);                // receiver first, bookkeeping while it settles
                    const uint16_t spent = F35_cal_P == 0 ? (uint16_t)(now - t_cb) : 0;
                    F35_cal_on_detect((uint16_t)(t_det - F35_cal_t_send));
                    if(F35_cal_checks > 1)
                    {   // extra wait after the first check: measured for the spin, scheduled for callback polls
                        const uint16_t xw = F35_cal_P == 0 ? spent : F35_elapsed - F35_cal_W;
                        F35_cal_add(F35_cal.extra_wait_sum, xw); if(xw > F35_cal.max_extra_wait) F35_cal.max_extra_wait = xw;
                    }
                    F35_elapsed += spent + F35_cal_R;
                    F35_state = F35_FLIGHT_LISTEN;
                    return spent + F35_cal_R;
                }
                F35_cal_acq_checks++;
            #endif
            if(!XN297_IsPacketSent())
            {
                if(F35_elapsed < F35_TX_TIMEOUT_US)
                {
                    const uint16_t poll_us = acquiring ? F35_POLL_US : F35_FLIGHT_POLL_US;
                    F35_elapsed += poll_us;
                    return poll_us;
                }
                #ifdef F35_CAL_CONSOLE
                    F35_cal_inc(F35_cal.acq_n); F35_cal_inc(F35_cal.acq_to);
                #endif
                F35_state = acquiring ? F35_ACQUIRE_SEND_A0 : F35_FLIGHT_SEND;
                return (acquiring ? SGF22_F35_BIND_PERIOD : SGF22_F35_DATA_PERIOD) - F35_elapsed;
            }
            XN297_SetTxRxMode(RX_EN);
            #ifdef F35_CAL_CONSOLE
            {   const uint16_t det = (uint16_t)(micros() - F35_cal_t_acq);
                F35_cal_inc(F35_cal.acq_n); F35_cal_inc(F35_cal.acq_ok);
                if(det < F35_cal.acq_min) F35_cal.acq_min = det;
                if(det > F35_cal.acq_max) F35_cal.acq_max = det;
                if(F35_cal_acq_checks > F35_cal.acq_checks_max) F35_cal.acq_checks_max = F35_cal_acq_checks; }
            #endif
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
                #ifdef F35_CAL_CONSOLE
                    F35_cal_inc(F35_cal.acq_ack);                   // no USB output inside the acquisition exchange
                #else
                    debugln("F35 bind ACK detected");
                #endif
                F35_state = F35_CONFIRM_A1;
                bind_counter = SGF22_F35_A1_COUNT;
                return 100; // exact v7 immediate confirmation scheduling
            }
            F35_state = F35_ACQUIRE_SEND_A0;
            if(F35_elapsed >= SGF22_F35_BIND_PERIOD)
                return F35_POLL_US;
            return SGF22_F35_BIND_PERIOD - F35_elapsed;
        }

        case F35_CONFIRM_A1:
            F35_send_bind(0xA1);
            if(--bind_counter == 0)
                F35_start_flight();

            return SGF22_F35_BIND_PERIOD;

        case F35_FLIGHT_SEND:
            #ifdef F35_CAL_CONSOLE
                F35_cal_on_send();
            #endif
            #ifdef SGF22_HUB_TELEMETRY
                F35_telem_tick();
            #endif
            F35_send_control();
            #ifdef F35_CAL_CONSOLE
                F35_elapsed = F35_cal_W;
                F35_state = F35_FLIGHT_WAIT_TX;
                return F35_cal_W;
            #endif
            F35_elapsed = F35_FIRST_POLL_US;
            F35_state = F35_FLIGHT_WAIT_TX;
            return F35_FIRST_POLL_US;

        case F35_FLIGHT_LISTEN:
            F35_process_status();
            XN297_SetTxRxMode(TXRX_OFF);
            #ifdef F35_CAL_CONSOLE
                F35_cal_service();                      // radio powered down until the next SEND
            #endif
            F35_state = F35_FLIGHT_SEND;
            if(F35_elapsed >= SGF22_F35_DATA_PERIOD)
                return F35_POLL_US;
            return SGF22_F35_DATA_PERIOD - F35_elapsed;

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
