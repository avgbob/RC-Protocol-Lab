#include "mpm_stubs.h"

/* Architecture C: Declarative profile-driven SGF22-family engine */
enum { ADDR_FIXED = 0, ADDR_CRC8_55 = 1 };
enum { BIND_TIMED_12B = 0, BIND_ACK_A0A1 = 1 };
enum { HOP_5X4_TABLE = 0, HOP_5X4_MOD4 = 1, HOP_CX10_FIXED = 2 };
enum { FLAGS_LEGACY = 0, FLAGS_CX10 = 1, FLAGS_F35 = 2 };
enum { TELEM_NONE = 0, TELEM_LEGACY_3B = 1, TELEM_F35_1B = 2 };

typedef struct {
    uint8_t  bind_ch;
    uint8_t  addr_mode;
    uint8_t  bind_mode;
    uint8_t  hop_mode;
    uint8_t  payload_len;
    uint8_t  enhanced;
    uint8_t  pkts_per_ch;
    uint8_t  hdr_offset;
    uint8_t  flags_mode;
    uint8_t  ch5_high_mask;
    uint8_t  ch5_mid_mask;
    uint8_t  ch10_mask;
    uint8_t  telem_mode;
    uint8_t  trailer0;
    uint8_t  trailer1;
    uint16_t slot_period_us;
    uint16_t intra_period_us;
    uint16_t bind_period_us;
} sgf22_profile_t;

static const sgf22_profile_t PROFILES[SGF22_NUM_SUBS] = {
    /* F22  */ { 78, ADDR_FIXED,   BIND_TIMED_12B, HOP_5X4_TABLE,  12, 1, 3, 0x00, FLAGS_LEGACY, 0xC0, 0x40, 0x04, TELEM_LEGACY_3B, 0x42, 0x10, 11950, 1550, 11950 },
    /* F22S */ { 10, ADDR_FIXED,   BIND_TIMED_12B, HOP_5X4_TABLE,  12, 1, 3, 0x06, FLAGS_LEGACY, 0xC0, 0x40, 0x04, TELEM_LEGACY_3B, 0x42, 0x10, 11950, 1550, 11950 },
    /* J20  */ { 28, ADDR_FIXED,   BIND_TIMED_12B, HOP_5X4_TABLE,  12, 1, 3, 0x03, FLAGS_LEGACY, 0xC0, 0x80, 0x80, TELEM_LEGACY_3B, 0x42, 0x10, 11950, 1550, 11950 },
    /* CX10 */ { 48, ADDR_FIXED,   BIND_TIMED_12B, HOP_CX10_FIXED, 12, 0, 3, 0x6A, FLAGS_CX10,   0x00, 0x00, 0x04, TELEM_NONE,      0x42, 0x10, 11950, 1550, 11950 },
    /* T28  */ { 28, ADDR_FIXED,   BIND_TIMED_12B, HOP_5X4_TABLE,  12, 1, 3, 0x06, FLAGS_LEGACY, 0x80, 0x40, 0x04, TELEM_LEGACY_3B, 0x42, 0x10, 11950, 1550, 11950 },
    /* F35  */ { 28, ADDR_CRC8_55, BIND_ACK_A0A1,  HOP_5X4_MOD4,    9, 1, 2, 0x00, FLAGS_F35,    0x18, 0x14, 0x00, TELEM_F35_1B,    0x10, 0x42,  3970, 3970, 15910 },
};

static const uint8_t C_BIND_ADDR[5] = { 0xC7, 0x95, 0x3C, 0xBB, 0xA5 };
static const uint8_t C_HOP_TBL[5][4] = {
    { 0x0C, 0x2A, 0x1B, 0x39 }, { 0x0F, 0x2D, 0x1E, 0x3D },
    { 0x12, 0x31, 0x21, 0x41 }, { 0x15, 0x34, 0x24, 0x44 }, { 0x18, 0x37, 0x27, 0x47 }
};
static const uint8_t C_MOD4_ORD[4][4] = {
    { 0, 1, 2, 3 }, { 0, 3, 1, 2 }, { 0, 2, 1, 3 }, { 0, 3, 2, 1 }
};

enum { ST_BIND_TX, ST_WAIT_TX, ST_LISTEN, ST_CONFIRM, ST_DATA_TX, ST_DATA_REP };

static const sgf22_profile_t *cur_p;
static uint8_t eng_st;
static uint8_t rep_idx;
static bool eng_seq_hi;
static uint16_t eng_elap;
static uint16_t eng_telem_age;
static uint8_t eng_telem_cd;

static void eng_pack_trea(uint8_t *dst) {
    dst[0] = convert_channel_8b(THROTTLE);
    dst[1] = convert_channel_8b(RUDDER);
    dst[2] = convert_channel_8b(ELEVATOR);
    dst[3] = convert_channel_8b(AILERON);
}

static void eng_telem_reset(void) {
    eng_telem_age = 252; eng_telem_cd = 0; telemetry_link &= ~1; telemetry_lost = 1; RX_RSSI = 100;
}

static void eng_telem_push(bool low, uint8_t rel, bool has_rel) {
    uint8_t warn = low ? 0 : 255;
    bool urgent = telemetry_lost || (v_lipo1 != warn);
    v_lipo1 = warn;
    if (has_rel) v_lipo2 = rel;
    eng_telem_age = 0; telemetry_lost = 0;
    if (urgent || !eng_telem_cd) { telemetry_link |= 1; eng_telem_cd = 26; }
}

static void eng_start_flight(void) {
    BIND_DONE;
    if (cur_p->addr_mode == ADDR_CRC8_55) {
        XN297_SetTXAddr(rx_tx_addr, 5);
        XN297_SetRXAddr(rx_tx_addr, 1);
    }
    packet_count = (cur_p->bind_mode == BIND_ACK_A0A1) ? 0 : 0x26;
    packet_sent = packet_count;
    eng_seq_hi = true;
    eng_st = ST_DATA_TX;
    eng_elap = 0;
    eng_telem_reset();
}

static void eng_tx_a0a1(uint8_t type) {
    static const uint8_t a0[5] = { 0xA0, 0x09, 0x0B, 0x81, 0x00 };
    if (type == 0xA0) memcpy(packet, a0, 5);
    else { packet[0] = 0xA1; memset(packet + 1, 0, 4); }
    memcpy(packet + 5, rx_tx_addr + 1, 3);
    XN297_SetPower(); XN297_SetTxRxMode(TX_EN); XN297_WriteEnhancedPayload(packet, 8, 0);
}

static void eng_build_and_tx_data(void) {
    if (cur_p->flags_mode == FLAGS_F35) {
        if (!(packet_count & 1)) XN297_RFChannel(hopping_frequency[(packet_count >> 1) & 3]);
        if (CH6_SW) eng_seq_hi = false;
        packet[0] = (uint8_t)(((packet_count >> 1) & 0x3C) | (packet_count & 1) | (eng_seq_hi ? 0x80 : 0));
        eng_pack_trea(packet + 1);
        packet[5] = (Channel_data[CH5] > CHANNEL_MAX_COMMAND) ? cur_p->ch5_high_mask
                  : (Channel_data[CH5] > CHANNEL_MIN_COMMAND ? cur_p->ch5_mid_mask : 0x10);
        packet[6] = CH6_SW ? 0x20 : 0x00;
        packet[7] = cur_p->trailer0; packet[8] = cur_p->trailer1;
        if (++packet_count == 120) packet_count = 0;
    } else {
        if (IS_BIND_IN_PROGRESS) {
            packet[0] = 0x5B; packet[8] = 0; packet[9] = 0; packet[10] = 0xAA; packet[11] = 0x55;
        } else {
            XN297_Hopping(packet_sent & 3);
            if ((packet_sent & 3) == 2) packet_count = packet_sent;
            if (++packet_sent > 0x7B) packet_sent = 0;
            packet[0] = 0x1B;
            if (cur_p->flags_mode == FLAGS_LEGACY) {
                packet[8] = GET_FLAG(CH6_SW, 0x08) | GET_FLAG(CH7_SW, 0x04) | GET_FLAG(CH9_SW, 0x10)
                          | GET_FLAG(CH11_SW, 0x02) | GET_FLAG(CH12_SW, 0x01) | GET_FLAG(CH13_SW, 0x20);
                if (Channel_data[CH5] > CHANNEL_MAX_COMMAND) packet[8] |= cur_p->ch5_high_mask;
                else if (Channel_data[CH5] > CHANNEL_MIN_COMMAND) packet[8] |= cur_p->ch5_mid_mask;
            } else {
                packet[8] = (CH6_SW ? 0x06 : (Channel_data[CH6] < CHANNEL_MIN_COMMAND ? 0x04 : 0x05)) | GET_FLAG(CH5_SW, 0x08);
            }
            packet[9] = GET_FLAG(CH8_SW, 0x40) | GET_FLAG(CH10_SW, cur_p->ch10_mask);
            packet[10] = cur_p->trailer0; packet[11] = cur_p->trailer1;
        }
        packet[0] += cur_p->hdr_offset;
        packet[1] = packet_count; packet[2] = rx_tx_addr[2]; packet[3] = rx_tx_addr[3];
        eng_pack_trea(packet + 4);
    }
    XN297_SetPower(); XN297_SetTxRxMode(TX_EN);
    if (cur_p->enhanced) XN297_WriteEnhancedPayload(packet, cur_p->payload_len, 0);
    else XN297_WritePayload(packet, cur_p->payload_len);
}

void archC_init(void) {
    cur_p = &PROFILES[sub_protocol < SGF22_NUM_SUBS ? sub_protocol : 0];
    if (cur_p->addr_mode == ADDR_CRC8_55) {
        rx_tx_addr[0] = 0x55; rx_tx_addr[1] = rx_tx_addr[2]; rx_tx_addr[2] = 0;
        crc8 = 0; crc8_polynomial = 0x07;
        for (uint8_t i = 0; i < 4; ++i) crc8_update(rx_tx_addr[i]);
        rx_tx_addr[4] = crc8;
    } else {
        BIND_IN_PROGRESS;
    }
    if (cur_p->hop_mode == HOP_CX10_FIXED) {
        static const uint8_t id[2][2]  = { {0x50, 0xE1}, {0x4C, 0xD7} };
        static const uint8_t hp[2][4] = { {0x3B,0x4B,0x46,0x41}, {0x37,0x42,0x47,0x3C} };
        uint8_t k = rx_tx_addr[3] & 1;
        rx_tx_addr[2] = id[k][0]; rx_tx_addr[3] = id[k][1];
        memcpy(hopping_frequency, hp[k], 4);
    } else {
        uint8_t sum = (cur_p->addr_mode == ADDR_CRC8_55)
                    ? (uint8_t)(rx_tx_addr[1] + rx_tx_addr[2] + rx_tx_addr[3])
                    : (uint8_t)(rx_tx_addr[2] + rx_tx_addr[3]);
        const uint8_t *row = C_HOP_TBL[sum % 5];
        const uint8_t *ord = (cur_p->hop_mode == HOP_5X4_MOD4) ? C_MOD4_ORD[sum & 3] : C_MOD4_ORD[0];
        for (uint8_t i = 0; i < 4; ++i) hopping_frequency[i] = row[ord[i]];
    }
    XN297_Configure(XN297_CRCEN, XN297_SCRAMBLED, XN297_1M);
    XN297_SetTXAddr(C_BIND_ADDR, 5);
    XN297_SetRXAddr(C_BIND_ADDR, (cur_p->bind_mode == BIND_ACK_A0A1) ? 0 : cur_p->payload_len);
    XN297_RFChannel(cur_p->bind_ch);
    if (cur_p->bind_mode == BIND_ACK_A0A1) {
        if (!IS_BIND_IN_PROGRESS) { eng_start_flight(); return; }
        eng_st = ST_BIND_TX; bind_counter = 0xFFFF;
    } else {
        bind_counter = 50; packet_sent = packet_count = 0x26;
        eng_st = ST_DATA_TX; rep_idx = 0; eng_telem_reset();
    }
}

uint16_t archC_callback(void) {
    if (cur_p->bind_mode == BIND_ACK_A0A1) {
        if ((eng_st == ST_BIND_TX || eng_st == ST_WAIT_TX || eng_st == ST_LISTEN) && IS_BIND_IN_PROGRESS && bind_counter != 0xFFFF) {
            XN297_SetTxRxMode(TXRX_OFF);
            if (bind_counter <= 1) { bind_counter = 0; eng_start_flight(); }
            else --bind_counter;
            return cur_p->bind_period_us;
        }
        switch (eng_st) {
            case ST_BIND_TX:
                eng_tx_a0a1(0xA0); eng_elap = 125; eng_st = ST_WAIT_TX; return 125;
            case ST_DATA_TX:
                eng_build_and_tx_data(); eng_elap = 520; eng_st = ST_WAIT_TX; return 520;
            case ST_WAIT_TX: {
                bool acq = IS_BIND_IN_PROGRESS;
                if (!XN297_IsPacketSent()) {
                    if (eng_elap < 600) {
                        uint16_t p = acq ? 25 : 95;
                        if (!acq && p > 600 - eng_elap) p = 600 - eng_elap;
                        eng_elap += p; return p;
                    }
                    eng_st = acq ? ST_BIND_TX : ST_DATA_TX;
                    return (acq ? cur_p->bind_period_us : cur_p->slot_period_us) - eng_elap;
                }
                XN297_SetTxRxMode(RX_EN); eng_elap += 700; eng_st = ST_LISTEN; return 700;
            }
            case ST_LISTEN:
                if (IS_BIND_IN_PROGRESS) {
                    bool ack = XN297_IsRX() && (XN297_ReadEnhancedPayload(packet_in, 0) == 0);
                    XN297_SetTxRxMode(TXRX_OFF);
                    if (ack) { eng_st = ST_CONFIRM; bind_counter = 14; return 100; }
                    eng_st = ST_BIND_TX;
                    return (eng_elap >= cur_p->bind_period_us) ? 25 : (cur_p->bind_period_us - eng_elap);
                }
                if (XN297_IsRX() && XN297_ReadEnhancedPayload(packet_in, 1) == 1)
                    eng_telem_push((packet_in[0] & 1) != 0, (uint8_t)((packet_in[0] >> 4) * 17), true);
                XN297_SetTxRxMode(TXRX_OFF);
                if (eng_telem_cd) --eng_telem_cd;
                if (eng_telem_age < 252 && ++eng_telem_age == 252) { telemetry_link &= ~1; telemetry_lost = 1; }
                eng_st = ST_DATA_TX;
                return cur_p->slot_period_us - eng_elap;
            default: /* ST_CONFIRM */
                eng_tx_a0a1(0xA1);
                if (--bind_counter == 0) eng_start_flight();
                return cur_p->bind_period_us;
        }
    }
    /* Legacy timed-burst engine driven by cur_p */
    if (eng_st == ST_DATA_TX) {
        bool rx = (cur_p->telem_mode == TELEM_LEGACY_3B) && XN297_IsRX();
        XN297_SetTxRxMode(TXRX_OFF);
        eng_build_and_tx_data();
        if (IS_BIND_IN_PROGRESS && --bind_counter == 0) BIND_DONE;
        if (rx && XN297_ReadEnhancedPayload(packet_in, cur_p->payload_len) == 3
            && packet_in[0] == rx_tx_addr[2] && packet_in[1] == rx_tx_addr[3]) {
            eng_telem_push(packet_in[2] != 0, 0, false);
        }
        if (eng_telem_cd) --eng_telem_cd;
        if (eng_telem_age < 252) {
            if (++eng_telem_age == 252) { telemetry_link &= ~1; telemetry_lost = 1; }
            else if (!telemetry_lost && (eng_telem_age & 0x3F) == 0) telemetry_link |= 1;
        }
        rep_idx = 1; eng_st = ST_DATA_REP;
        return cur_p->intra_period_us;
    }
    if (rep_idx < cur_p->pkts_per_ch) {
        XN297_ReSendPayload();
        rep_idx++;
        return cur_p->intra_period_us;
    }
    XN297_SetTxRxMode(TXRX_OFF); XN297_SetTxRxMode(RX_EN);
    eng_st = ST_DATA_TX;
    return cur_p->slot_period_us - (uint16_t)(cur_p->pkts_per_ch * cur_p->intra_period_us);
}
