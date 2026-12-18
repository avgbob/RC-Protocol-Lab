#ifndef MPM_STUBS_H
#define MPM_STUBS_H

#include <stdint.h>
#include <stdbool.h>
#include <string.h>

enum {
    SGF22_F22 = 0,
    SGF22_F22S = 1,
    SGF22_J20 = 2,
    SGF22_CX10 = 3,
    SGF22_T28 = 4,
    SGF22_F35 = 5,
    SGF22_NUM_SUBS = 6
};

enum { THROTTLE = 0, RUDDER = 1, ELEVATOR = 2, AILERON = 3, CH5 = 4, CH6 = 5, CH7 = 6, CH8 = 7, CH9 = 8, CH10 = 9, CH11 = 10, CH12 = 11, CH13 = 12 };
enum { TXRX_OFF = 0, TX_EN = 1, RX_EN = 2 };
enum { XN297_CRCEN = 1, XN297_SCRAMBLED = 1, XN297_1M = 1 };

#define CHANNEL_MIN_COMMAND 600
#define CHANNEL_MAX_COMMAND 1400
#define CH5_SW  (Channel_data[CH5] > CHANNEL_MAX_COMMAND)
#define CH6_SW  (Channel_data[CH6] > CHANNEL_MAX_COMMAND)
#define CH7_SW  (Channel_data[CH7] > CHANNEL_MAX_COMMAND)
#define CH8_SW  (Channel_data[CH8] > CHANNEL_MAX_COMMAND)
#define CH9_SW  (Channel_data[CH9] > CHANNEL_MAX_COMMAND)
#define CH10_SW (Channel_data[CH10] > CHANNEL_MAX_COMMAND)
#define CH11_SW (Channel_data[CH11] > CHANNEL_MAX_COMMAND)
#define CH12_SW (Channel_data[CH12] > CHANNEL_MAX_COMMAND)
#define CH13_SW (Channel_data[CH13] > CHANNEL_MAX_COMMAND)
#define GET_FLAG(ch, mask) ((ch) ? (mask) : 0)

#define IS_BIND_IN_PROGRESS (bind_in_progress)
#define BIND_IN_PROGRESS    (bind_in_progress = true)
#define BIND_DONE           (bind_in_progress = false)

/* Shared MPM globals (extern, excluded from per-protocol .bss) */
extern uint8_t packet[16];
extern uint8_t packet_in[16];
extern uint8_t rx_tx_addr[5];
extern uint8_t hopping_frequency[4];
extern uint16_t Channel_data[16];
extern uint8_t sub_protocol;
extern uint8_t phase;
extern uint8_t packet_count;
extern uint8_t packet_sent;
extern uint16_t bind_counter;
extern bool bind_in_progress;
extern uint8_t crc8;
extern uint8_t crc8_polynomial;
extern uint8_t v_lipo1;
extern uint8_t v_lipo2;
extern uint8_t telemetry_link;
extern uint8_t telemetry_lost;
extern uint8_t RX_RSSI;

/* Shared MPM RF / utility API (extern, identical across all 3 architectures) */
void XN297_Configure(uint8_t crc, uint8_t scramble, uint8_t rate);
void XN297_SetTXAddr(const uint8_t *addr, uint8_t len);
void XN297_SetRXAddr(const uint8_t *addr, uint8_t len);
void XN297_RFChannel(uint8_t ch);
void XN297_Hopping(uint8_t idx);
void XN297_SetPower(void);
void XN297_SetTxRxMode(uint8_t mode);
void XN297_WritePayload(const uint8_t *buf, uint8_t len);
void XN297_WriteEnhancedPayload(const uint8_t *buf, uint8_t len, uint8_t noack);
void XN297_ReSendPayload(void);
uint8_t XN297_ReadEnhancedPayload(uint8_t *buf, uint8_t len);
bool XN297_IsPacketSent(void);
bool XN297_IsRX(void);
uint8_t convert_channel_8b(uint8_t ch);
void crc8_update(uint8_t b);

#endif
