#include "mpm_stubs.h"

/* Architecture A: Existing MultiProtocol V13 SGF22_nrf24l01.ino layout */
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

enum { SGF22_DATA1, SGF22_DATA2, SGF22_DATA3, SGF22_RX };
enum { F35_ACQUIRE_SEND_A0, F35_ACQUIRE_WAIT_TX, F35_ACQUIRE_LISTEN, F35_CONFIRM_A1, F35_FLIGHT_SEND, F35_FLIGHT_WAIT_TX, F35_FLIGHT_LISTEN };

static uint8_t F35_state;
static bool F35_seq_high;
static uint16_t F35_elapsed;
static uint16_t F35_telem_age;
static uint8_t F35_telem_cooldown;
static uint8_t legacy_telem_count;

static void F35_telem_reset(void) {
    F35_telem_age = 252;
    F35_telem_cooldown = 0;
    telemetry_link &= ~1;
    telemetry_lost = 1;
}

static void F35_telem_tick(void) {
    if (F35_telem_cooldown) --F35_telem_cooldown;
    if (F35_telem_age < 252 && ++F35_telem_age == 252) {
        telemetry_link &= ~1;
        telemetry_lost = 1;
    }
}

static void F35_telem_decode(uint8_t status) {
    uint8_t warning = (status & 1) ? 0 : 255;
    bool urgent = telemetry_lost || v_lipo1 != warning;
    v_lipo1 = warning;
    v_lipo2 = (uint8_t)((status >> 4) * 17);
    F35_telem_age = 0;
    telemetry_lost = 0;
    if (urgent || !F35_telem_cooldown) {
        telemetry_link |= 1;
        F35_telem_cooldown = 26;
    }
}

static void SGF22_set_hops(uint8_t high, uint8_t low) {
    uint8_t val = (uint8_t)(high + low) % 5;
    static const uint8_t hop[5][4] = {
        { 0x0C, 0x2A, 0x1B, 0x39 },
        { 0x0F, 0x2D, 0x1E, 0x3D },
        { 0x12, 0x31, 0x21, 0x41 },
        { 0x15, 0x34, 0x24, 0x44 },
        { 0x18, 0x37, 0x27, 0x47 }
    };
    memcpy(hopping_frequency, hop[val], 4);
}

static void SGF22_RF_init(void) {
    static const uint8_t bind_addr[5] = { 0xC7, 0x95, 0x3C, 0xBB, 0xA5 };
    static const uint8_t bind_chan[6] = { 78, 10, 28, 48, 28, 28 };
    XN297_Configure(XN297_CRCEN, XN297_SCRAMBLED, XN297_1M);
    XN297_SetTXAddr(bind_addr, 5);
    XN297_SetRXAddr(bind_addr, SGF22_PAYLOAD_SIZE);
    XN297_RFChannel(bind_chan[sub_protocol]);
}

static void F35_start_flight(void) {
    BIND_DONE;
    XN297_SetTXAddr(rx_tx_addr, 5);
    XN297_SetRXAddr(rx_tx_addr, 1);
    packet_count = 0;
    F35_seq_high = true;
    F35_state = F35_FLIGHT_SEND;
    F35_elapsed = 0;
    RX_RSSI = 100;
    F35_telem_reset();
}

static void F35_send_bind(uint8_t type) {
    if (type == 0xA0) {
        packet[0] = 0xA0; packet[1] = 0x09; packet[2] = 0x0B; packet[3] = 0x81; packet[4] = 0x00;
    } else {
        packet[0] = 0xA1; packet[1] = 0; packet[2] = 0; packet[3] = 0; packet[4] = 0;
    }
    memcpy(packet + 5, rx_tx_addr + 1, 3);
    XN297_SetPower();
    XN297_SetTxRxMode(TX_EN);
    XN297_WriteEnhancedPayload(packet, 8, 0);
}

static void F35_send_control(void) {
    if (!(packet_count & 1))
        XN297_RFChannel(hopping_frequency[(packet_count >> 1) & 3]);
    if (CH6_SW) F35_seq_high = false;
    packet[0] = (uint8_t)(((packet_count >> 1) & 0x3C) | (packet_count & 1) | (F35_seq_high ? 0x80 : 0));
    packet[1] = convert_channel_8b(THROTTLE);
    packet[2] = convert_channel_8b(RUDDER);
    packet[3] = convert_channel_8b(ELEVATOR);
    packet[4] = convert_channel_8b(AILERON);
    if (Channel_data[CH5] > CHANNEL_MAX_COMMAND) packet[5] = 0x18;
    else if (Channel_data[CH5] > CHANNEL_MIN_COMMAND) packet[5] = 0x14;
    else packet[5] = 0x10;
    packet[6] = CH6_SW ? 0x20 : 0x00;
    packet[7] = 0x10;
    packet[8] = 0x42;
    XN297_SetPower();
    XN297_SetTxRxMode(TX_EN);
    XN297_WriteEnhancedPayload(packet, SGF22_F35_PAYLOAD_SIZE, 0);
    if (++packet_count == 120) packet_count = 0;
}

static void SGF22_send_packet(void) {
    if (IS_BIND_IN_PROGRESS) {
        packet[0] = 0x5B; packet[8] = 0; packet[9] = 0; packet[10] = 0xAA; packet[11] = 0x55;
    } else {
        XN297_Hopping(packet_sent & 0x03);
        if ((packet_sent & 0x03) == 0x02) packet_count = packet_sent;
        packet_sent++;
        if (packet_sent > 0x7B) packet_sent = 0;
        packet[0] = 0x1B;
        if (sub_protocol != SGF22_CX10) {
            packet[8] = GET_FLAG(CH6_SW, 0x08) | GET_FLAG(CH7_SW, 0x04) | GET_FLAG(CH9_SW, 0x10)
                      | GET_FLAG(CH11_SW, 0x02) | GET_FLAG(CH12_SW, 0x01) | GET_FLAG(CH13_SW, 0x20);
            if (Channel_data[CH5] > CHANNEL_MAX_COMMAND)
                packet[8] |= (sub_protocol == SGF22_T28 ? 0x80 : 0xC0);
            else if (Channel_data[CH5] > CHANNEL_MIN_COMMAND)
                packet[8] |= (sub_protocol == SGF22_J20 ? 0x80 : 0x40);
        } else {
            uint8_t flags = CH6_SW ? 0x06 : (Channel_data[CH6] < CHANNEL_MIN_COMMAND ? 0x04 : 0x05);
            packet[8] = flags | GET_FLAG(CH5_SW, 0x08);
        }
        packet[9] = GET_FLAG(CH8_SW, 0x40) | GET_FLAG(CH10_SW, (sub_protocol == SGF22_J20 ? 0x80 : 0x04));
        packet[10] = 0x42;
        packet[11] = 0x10;
    }
    if (sub_protocol == SGF22_F22S || sub_protocol == SGF22_T28) packet[0] += 6;
    else if (sub_protocol == SGF22_J20) packet[0] += 3;
    else if (sub_protocol == SGF22_CX10) packet[0] += 0x6A;
    packet[1] = packet_count;
    packet[2] = rx_tx_addr[2];
    packet[3] = rx_tx_addr[3];
    packet[4] = convert_channel_8b(THROTTLE);
    packet[5] = convert_channel_8b(RUDDER);
    packet[6] = convert_channel_8b(ELEVATOR);
    packet[7] = convert_channel_8b(AILERON);
    XN297_SetPower();
    XN297_SetTxRxMode(TX_EN);
    if (sub_protocol != SGF22_CX10) XN297_WriteEnhancedPayload(packet, SGF22_PAYLOAD_SIZE, 0);
    else XN297_WritePayload(packet, SGF22_PAYLOAD_SIZE);
}

void archA_init(void) {
    if (sub_protocol == SGF22_F35) {
        static const uint8_t order[4][4] = { {0,1,2,3}, {0,3,1,2}, {0,2,1,3}, {0,3,2,1} };
        static const uint8_t bind_addr[5] = { 0xC7, 0x95, 0x3C, 0xBB, 0xA5 };
        rx_tx_addr[0] = 0x55;
        rx_tx_addr[1] = rx_tx_addr[2];
        rx_tx_addr[2] = 0;
        crc8 = 0; crc8_polynomial = 0x07;
        for (uint8_t i = 0; i < 4; ++i) crc8_update(rx_tx_addr[i]);
        rx_tx_addr[4] = crc8;
        uint8_t sum = (uint8_t)(rx_tx_addr[1] + rx_tx_addr[2] + rx_tx_addr[3]);
        SGF22_set_hops(sum, 0);
        uint8_t row[4];
        memcpy(row, hopping_frequency, 4);
        for (uint8_t i = 0; i < 4; ++i) hopping_frequency[i] = row[order[sum & 3][i]];
        SGF22_RF_init();
        if (!IS_BIND_IN_PROGRESS) { F35_start_flight(); return; }
        F35_state = F35_ACQUIRE_SEND_A0;
        bind_counter = 0xFFFF;
        XN297_SetRXAddr(bind_addr, 0);
        return;
    }
    BIND_IN_PROGRESS;
    SGF22_set_hops(rx_tx_addr[2], rx_tx_addr[3]);
    if (sub_protocol == SGF22_CX10) {
        if (rx_tx_addr[3] & 1) {
            rx_tx_addr[2] = 0x4C; rx_tx_addr[3] = 0xD7;
            static const uint8_t h1[4] = {0x37, 0x42, 0x47, 0x3C};
            memcpy(hopping_frequency, h1, 4);
        } else {
            rx_tx_addr[2] = 0x50; rx_tx_addr[3] = 0xE1;
            static const uint8_t h2[4] = {0x3B, 0x4B, 0x46, 0x41};
            memcpy(hopping_frequency, h2, 4);
        }
    }
    SGF22_RF_init();
    bind_counter = SGF22_BIND_COUNT;
    packet_sent = packet_count = 0x26;
    phase = SGF22_DATA1;
    legacy_telem_count = 0;
    RX_RSSI = 100;
    telemetry_lost = 1;
}

uint16_t archA_callback(void) {
    if (sub_protocol == SGF22_F35) {
        if (F35_state <= F35_ACQUIRE_LISTEN && bind_counter != 0xFFFF) {
            XN297_SetTxRxMode(TXRX_OFF);
            if (bind_counter <= 1) { bind_counter = 0; F35_start_flight(); }
            else --bind_counter;
            return SGF22_F35_BIND_PERIOD;
        }
        switch (F35_state) {
            case F35_ACQUIRE_SEND_A0:
                F35_send_bind(0xA0); F35_elapsed = F35_FIRST_POLL_US; F35_state = F35_ACQUIRE_WAIT_TX;
                return F35_FIRST_POLL_US;
            case F35_ACQUIRE_WAIT_TX:
            case F35_FLIGHT_WAIT_TX: {
                bool acq = (F35_state == F35_ACQUIRE_WAIT_TX);
                if (!XN297_IsPacketSent()) {
                    if (F35_elapsed < F35_TX_TIMEOUT_US) {
                        uint16_t poll = acq ? F35_POLL_US : F35_FLIGHT_POLL_US;
                        if (!acq && poll > F35_TX_TIMEOUT_US - F35_elapsed) poll = F35_TX_TIMEOUT_US - F35_elapsed;
                        F35_elapsed += poll;
                        return poll;
                    }
                    F35_state = acq ? F35_ACQUIRE_SEND_A0 : F35_FLIGHT_SEND;
                    return (acq ? SGF22_F35_BIND_PERIOD : SGF22_F35_DATA_PERIOD) - F35_elapsed;
                }
                XN297_SetTxRxMode(RX_EN);
                F35_elapsed += F35_RX_WINDOW_US;
                F35_state = acq ? F35_ACQUIRE_LISTEN : F35_FLIGHT_LISTEN;
                return F35_RX_WINDOW_US;
            }
            case F35_ACQUIRE_LISTEN: {
                bool ack = XN297_IsRX() && (XN297_ReadEnhancedPayload(packet_in, 0) == 0);
                XN297_SetTxRxMode(TXRX_OFF);
                if (ack) { F35_state = F35_CONFIRM_A1; bind_counter = SGF22_F35_A1_COUNT; return 100; }
                F35_state = F35_ACQUIRE_SEND_A0;
                return (F35_elapsed >= SGF22_F35_BIND_PERIOD) ? F35_POLL_US : (SGF22_F35_BIND_PERIOD - F35_elapsed);
            }
            case F35_CONFIRM_A1:
                F35_send_bind(0xA1);
                if (--bind_counter == 0) F35_start_flight();
                return SGF22_F35_BIND_PERIOD;
            case F35_FLIGHT_SEND:
                F35_send_control(); F35_elapsed = F35_FLIGHT_FIRST_POLL_US; F35_state = F35_FLIGHT_WAIT_TX;
                return F35_FLIGHT_FIRST_POLL_US;
            default:
                if (XN297_IsRX() && XN297_ReadEnhancedPayload(packet_in, 1) == 1) F35_telem_decode(packet_in[0]);
                XN297_SetTxRxMode(TXRX_OFF);
                F35_telem_tick();
                F35_state = F35_FLIGHT_SEND;
                return SGF22_F35_DATA_PERIOD - F35_elapsed;
        }
    }
    bool rx = false;
    switch (phase) {
        case SGF22_DATA1:
            rx = XN297_IsRX();
            XN297_SetTxRxMode(TXRX_OFF);
            SGF22_send_packet();
            if (IS_BIND_IN_PROGRESS && --bind_counter == 0) BIND_DONE;
            if (rx && XN297_ReadEnhancedPayload(packet_in, SGF22_PAYLOAD_SIZE) == 3
                && packet_in[0] == rx_tx_addr[2] && packet_in[1] == rx_tx_addr[3]) {
                telemetry_link = 1; v_lipo1 = packet_in[2] ? 0 : 255; telemetry_lost = 0; legacy_telem_count = 0;
            }
            if (legacy_telem_count > 252) telemetry_lost = 1;
            else if (++legacy_telem_count && !telemetry_lost && (legacy_telem_count & 0x3F) == 0) telemetry_link = 1;
            phase++;
            break;
        case SGF22_DATA2:
        case SGF22_DATA3:
            XN297_ReSendPayload();
            phase++;
            break;
        default:
            XN297_SetTxRxMode(TXRX_OFF);
            XN297_SetTxRxMode(RX_EN);
            phase = SGF22_DATA1;
            return SGF22_PACKET_PERIOD - 3 * 1550;
    }
    return 1550;
}
