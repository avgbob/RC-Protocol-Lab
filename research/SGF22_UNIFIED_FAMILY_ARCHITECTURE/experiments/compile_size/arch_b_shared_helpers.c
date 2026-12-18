#include "mpm_stubs.h"

/* Architecture B: Shared init/math helpers + separate compact legacy & F35 transport engines */
enum { LEG_DATA1, LEG_DATA2, LEG_DATA3, LEG_RX };
enum { F35_A0, F35_A0_WAIT, F35_A0_RX, F35_A1, F35_TX, F35_TX_WAIT, F35_TX_RX };

static uint8_t f35_st;
static bool f35_seq_hi;
static uint16_t f35_elap;
static uint16_t telem_age;
static uint8_t telem_cd;

static const uint8_t BIND_ADDR[5] = { 0xC7, 0x95, 0x3C, 0xBB, 0xA5 };
static const uint8_t BIND_CH[6]   = { 78, 10, 28, 48, 28, 28 };
static const uint8_t HOP_TBL[5][4] = {
    { 0x0C, 0x2A, 0x1B, 0x39 },
    { 0x0F, 0x2D, 0x1E, 0x3D },
    { 0x12, 0x31, 0x21, 0x41 },
    { 0x15, 0x34, 0x24, 0x44 },
    { 0x18, 0x37, 0x27, 0x47 }
};
static const uint8_t MOD4_ORD[4][4] = {
    { 0, 1, 2, 3 }, { 0, 3, 1, 2 }, { 0, 2, 1, 3 }, { 0, 3, 2, 1 }
};

/* Shared helper 1: compute 4-ch hop table with optional mod-4 traversal */
static void sgf22_compute_hops(uint8_t sum, bool apply_mod4) {
    const uint8_t *row = HOP_TBL[sum % 5];
    const uint8_t *ord = apply_mod4 ? MOD4_ORD[sum & 3] : MOD4_ORD[0];
    for (uint8_t i = 0; i < 4; ++i) hopping_frequency[i] = row[ord[i]];
}

/* Shared helper 2: pack 4 TREA 8-bit sticks */
static void sgf22_pack_trea(uint8_t *dst) {
    dst[0] = convert_channel_8b(THROTTLE);
    dst[1] = convert_channel_8b(RUDDER);
    dst[2] = convert_channel_8b(ELEVATOR);
    dst[3] = convert_channel_8b(AILERON);
}

/* Shared helper 3: RF init on bind address & subprotocol bind channel */
static void sgf22_rf_init_common(uint8_t rx_len) {
    XN297_Configure(XN297_CRCEN, XN297_SCRAMBLED, XN297_1M);
    XN297_SetTXAddr(BIND_ADDR, 5);
    XN297_SetRXAddr(BIND_ADDR, rx_len);
    XN297_RFChannel(BIND_CH[sub_protocol]);
}

/* Shared helper 4: unified low-battery + keepalive telemetry tracker */
static void sgf22_telem_reset(void) {
    telem_age = 252; telem_cd = 0; telemetry_link &= ~1; telemetry_lost = 1; RX_RSSI = 100;
}

static void sgf22_telem_update(bool low_batt, uint8_t rel_level, bool has_rel) {
    uint8_t warn = low_batt ? 0 : 255;
    bool urgent = telemetry_lost || (v_lipo1 != warn);
    v_lipo1 = warn;
    if (has_rel) v_lipo2 = rel_level;
    telem_age = 0;
    telemetry_lost = 0;
    if (urgent || !telem_cd) { telemetry_link |= 1; telem_cd = 26; }
}

static void sgf22_telem_tick(uint8_t keepalive_mask) {
    if (telem_cd) --telem_cd;
    if (telem_age < 252) {
        ++telem_age;
        if (telem_age == 252) { telemetry_link &= ~1; telemetry_lost = 1; }
        else if (keepalive_mask && !telemetry_lost && (telem_age & keepalive_mask) == 0) telemetry_link |= 1;
    }
}

static void f35_enter_flight(void) {
    BIND_DONE;
    XN297_SetTXAddr(rx_tx_addr, 5);
    XN297_SetRXAddr(rx_tx_addr, 1);
    packet_count = 0; f35_seq_hi = true; f35_st = F35_TX; f35_elap = 0;
    sgf22_telem_reset();
}

static void f35_tx_bind(uint8_t type) {
    static const uint8_t a0_hdr[5] = { 0xA0, 0x09, 0x0B, 0x81, 0x00 };
    if (type == 0xA0) memcpy(packet, a0_hdr, 5);
    else { packet[0] = 0xA1; memset(packet + 1, 0, 4); }
    memcpy(packet + 5, rx_tx_addr + 1, 3);
    XN297_SetPower(); XN297_SetTxRxMode(TX_EN); XN297_WriteEnhancedPayload(packet, 8, 0);
}

void archB_init(void) {
    if (sub_protocol == SGF22_F35) {
        rx_tx_addr[0] = 0x55; rx_tx_addr[1] = rx_tx_addr[2]; rx_tx_addr[2] = 0;
        crc8 = 0; crc8_polynomial = 0x07;
        for (uint8_t i = 0; i < 4; ++i) crc8_update(rx_tx_addr[i]);
        rx_tx_addr[4] = crc8;
        sgf22_compute_hops((uint8_t)(rx_tx_addr[1] + rx_tx_addr[2] + rx_tx_addr[3]), true);
        sgf22_rf_init_common(0);
        if (!IS_BIND_IN_PROGRESS) { f35_enter_flight(); return; }
        f35_st = F35_A0; bind_counter = 0xFFFF;
        return;
    }
    BIND_IN_PROGRESS;
    if (sub_protocol == SGF22_CX10) {
        static const uint8_t cx_id[2][2]  = { {0x50, 0xE1}, {0x4C, 0xD7} };
        static const uint8_t cx_hop[2][4] = { {0x3B,0x4B,0x46,0x41}, {0x37,0x42,0x47,0x3C} };
        uint8_t k = rx_tx_addr[3] & 1;
        rx_tx_addr[2] = cx_id[k][0]; rx_tx_addr[3] = cx_id[k][1];
        memcpy(hopping_frequency, cx_hop[k], 4);
    } else {
        sgf22_compute_hops((uint8_t)(rx_tx_addr[2] + rx_tx_addr[3]), false);
    }
    sgf22_rf_init_common(12);
    bind_counter = 50; packet_sent = packet_count = 0x26; phase = LEG_DATA1;
    sgf22_telem_reset();
}

static uint16_t archB_f35_cb(void) {
    if (f35_st <= F35_A0_RX && bind_counter != 0xFFFF) {
        XN297_SetTxRxMode(TXRX_OFF);
        if (bind_counter <= 1) { bind_counter = 0; f35_enter_flight(); }
        else --bind_counter;
        return 15910;
    }
    switch (f35_st) {
        case F35_A0:
            f35_tx_bind(0xA0); f35_elap = 125; f35_st = F35_A0_WAIT; return 125;
        case F35_A0_WAIT:
        case F35_TX_WAIT: {
            bool acq = (f35_st == F35_A0_WAIT);
            if (!XN297_IsPacketSent()) {
                if (f35_elap < 600) {
                    uint16_t p = acq ? 25 : 95;
                    if (!acq && p > 600 - f35_elap) p = 600 - f35_elap;
                    f35_elap += p; return p;
                }
                f35_st = acq ? F35_A0 : F35_TX;
                return (acq ? 15910 : 3970) - f35_elap;
            }
            XN297_SetTxRxMode(RX_EN); f35_elap += 700; f35_st = acq ? F35_A0_RX : F35_TX_RX; return 700;
        }
        case F35_A0_RX: {
            bool ack = XN297_IsRX() && (XN297_ReadEnhancedPayload(packet_in, 0) == 0);
            XN297_SetTxRxMode(TXRX_OFF);
            if (ack) { f35_st = F35_A1; bind_counter = 14; return 100; }
            f35_st = F35_A0;
            return (f35_elap >= 15910) ? 25 : (15910 - f35_elap);
        }
        case F35_A1:
            f35_tx_bind(0xA1); if (--bind_counter == 0) f35_enter_flight(); return 15910;
        case F35_TX:
            if (!(packet_count & 1)) XN297_RFChannel(hopping_frequency[(packet_count >> 1) & 3]);
            if (CH6_SW) f35_seq_hi = false;
            packet[0] = (uint8_t)(((packet_count >> 1) & 0x3C) | (packet_count & 1) | (f35_seq_hi ? 0x80 : 0));
            sgf22_pack_trea(packet + 1);
            packet[5] = (Channel_data[CH5] > CHANNEL_MAX_COMMAND) ? 0x18 : (Channel_data[CH5] > CHANNEL_MIN_COMMAND ? 0x14 : 0x10);
            packet[6] = CH6_SW ? 0x20 : 0x00;
            packet[7] = 0x10; packet[8] = 0x42;
            XN297_SetPower(); XN297_SetTxRxMode(TX_EN); XN297_WriteEnhancedPayload(packet, 9, 0);
            if (++packet_count == 120) packet_count = 0;
            f35_elap = 520; f35_st = F35_TX_WAIT; return 520;
        default:
            if (XN297_IsRX() && XN297_ReadEnhancedPayload(packet_in, 1) == 1)
                sgf22_telem_update((packet_in[0] & 1) != 0, (uint8_t)((packet_in[0] >> 4) * 17), true);
            XN297_SetTxRxMode(TXRX_OFF);
            sgf22_telem_tick(0);
            f35_st = F35_TX;
            return 3970 - f35_elap;
    }
}

static uint16_t archB_legacy_cb(void) {
    static const uint8_t hdr_off[5] = { 0, 6, 3, 0x6A, 6 };
    switch (phase) {
        case LEG_DATA1: {
            bool rx = XN297_IsRX();
            XN297_SetTxRxMode(TXRX_OFF);
            if (IS_BIND_IN_PROGRESS) {
                packet[0] = 0x5B; packet[8] = 0; packet[9] = 0; packet[10] = 0xAA; packet[11] = 0x55;
            } else {
                XN297_Hopping(packet_sent & 3);
                if ((packet_sent & 3) == 2) packet_count = packet_sent;
                if (++packet_sent > 0x7B) packet_sent = 0;
                packet[0] = 0x1B;
                if (sub_protocol != SGF22_CX10) {
                    packet[8] = GET_FLAG(CH6_SW, 0x08) | GET_FLAG(CH7_SW, 0x04) | GET_FLAG(CH9_SW, 0x10)
                              | GET_FLAG(CH11_SW, 0x02) | GET_FLAG(CH12_SW, 0x01) | GET_FLAG(CH13_SW, 0x20);
                    if (Channel_data[CH5] > CHANNEL_MAX_COMMAND) packet[8] |= (sub_protocol == SGF22_T28 ? 0x80 : 0xC0);
                    else if (Channel_data[CH5] > CHANNEL_MIN_COMMAND) packet[8] |= (sub_protocol == SGF22_J20 ? 0x80 : 0x40);
                } else {
                    packet[8] = (CH6_SW ? 0x06 : (Channel_data[CH6] < CHANNEL_MIN_COMMAND ? 0x04 : 0x05)) | GET_FLAG(CH5_SW, 0x08);
                }
                packet[9] = GET_FLAG(CH8_SW, 0x40) | GET_FLAG(CH10_SW, (sub_protocol == SGF22_J20 ? 0x80 : 0x04));
                packet[10] = 0x42; packet[11] = 0x10;
            }
            packet[0] += hdr_off[sub_protocol];
            packet[1] = packet_count; packet[2] = rx_tx_addr[2]; packet[3] = rx_tx_addr[3];
            sgf22_pack_trea(packet + 4);
            XN297_SetPower(); XN297_SetTxRxMode(TX_EN);
            if (sub_protocol != SGF22_CX10) XN297_WriteEnhancedPayload(packet, 12, 0);
            else XN297_WritePayload(packet, 12);
            if (IS_BIND_IN_PROGRESS && --bind_counter == 0) BIND_DONE;
            if (rx && XN297_ReadEnhancedPayload(packet_in, 12) == 3
                && packet_in[0] == rx_tx_addr[2] && packet_in[1] == rx_tx_addr[3]) {
                sgf22_telem_update(packet_in[2] != 0, 0, false);
            }
            sgf22_telem_tick(0x3F);
            phase++;
            break;
        }
        case LEG_DATA2:
        case LEG_DATA3:
            XN297_ReSendPayload(); phase++; break;
        default:
            XN297_SetTxRxMode(TXRX_OFF); XN297_SetTxRxMode(RX_EN); phase = LEG_DATA1;
            return 11950 - 3 * 1550;
    }
    return 1550;
}

uint16_t archB_callback(void) {
    return (sub_protocol == SGF22_F35) ? archB_f35_cb() : archB_legacy_cb();
}
