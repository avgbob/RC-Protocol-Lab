#include "mpm_stubs.h"
#include <stdio.h>
#include <stdlib.h>

uint8_t packet[16], packet_in[16], rx_tx_addr[5], hopping_frequency[4];
uint16_t Channel_data[16];
uint8_t sub_protocol, phase, packet_count, packet_sent, crc8, crc8_polynomial;
uint16_t bind_counter;
bool bind_in_progress;
uint8_t v_lipo1, v_lipo2, telemetry_link, telemetry_lost, RX_RSSI;

static uint8_t last_tx_buf[16];
static uint8_t last_tx_len;
static uint8_t last_ch;
static uint8_t last_tx_addr[5];

void XN297_Configure(uint8_t c, uint8_t s, uint8_t r) { (void)c; (void)s; (void)r; }
void XN297_SetTXAddr(const uint8_t *a, uint8_t l) { memcpy(last_tx_addr, a, l); }
void XN297_SetRXAddr(const uint8_t *a, uint8_t l) { (void)a; (void)l; }
void XN297_RFChannel(uint8_t ch) { last_ch = ch; }
void XN297_Hopping(uint8_t idx) { last_ch = hopping_frequency[idx & 3]; }
void XN297_SetPower(void) {}
void XN297_SetTxRxMode(uint8_t m) { (void)m; }
void XN297_WritePayload(const uint8_t *b, uint8_t l) { memcpy(last_tx_buf, b, l); last_tx_len = l; }
void XN297_WriteEnhancedPayload(const uint8_t *b, uint8_t l, uint8_t n) { (void)n; memcpy(last_tx_buf, b, l); last_tx_len = l; }
void XN297_ReSendPayload(void) {}
uint8_t XN297_ReadEnhancedPayload(uint8_t *b, uint8_t l) { (void)b; return l; }
bool XN297_IsPacketSent(void) { return true; }
bool XN297_IsRX(void) { return false; }
uint8_t convert_channel_8b(uint8_t ch) { return (uint8_t)(Channel_data[ch] >> 3); }
void crc8_update(uint8_t b) {
    crc8 ^= b;
    for (int i = 0; i < 8; i++) crc8 = (crc8 & 0x80) ? (uint8_t)((crc8 << 1) ^ crc8_polynomial) : (uint8_t)(crc8 << 1);
}

void archA_init(void); uint16_t archA_callback(void);
void archB_init(void); uint16_t archB_callback(void);
void archC_init(void); uint16_t archC_callback(void);

typedef struct { uint8_t hop[4]; uint8_t addr[5]; uint8_t pkt[16]; uint8_t len; uint16_t ret; uint8_t ch; } snap_t;

static void run_one(void (*init_fn)(void), uint16_t (*cb_fn)(void), uint8_t sub, bool do_bind, snap_t *out) {
    memset(packet, 0, sizeof(packet));
    memset(last_tx_buf, 0, sizeof(last_tx_buf));
    rx_tx_addr[0]=0x11; rx_tx_addr[1]=0x22; rx_tx_addr[2]=0x08; rx_tx_addr[3]=0x92; rx_tx_addr[4]=0x00;
    for (int i = 0; i < 16; i++) Channel_data[i] = 1024;
    Channel_data[THROTTLE] = 400; Channel_data[CH5] = 1500;
    sub_protocol = sub;
    bind_in_progress = do_bind;
    init_fn();
    uint16_t r = cb_fn();
    if (!do_bind && sub != SGF22_F35) {
        for (int k = 0; k < 200; k++) r = cb_fn(); /* finish bind, enter flight */
    }
    memcpy(out->hop, hopping_frequency, 4);
    memcpy(out->addr, last_tx_addr, 5);
    memcpy(out->pkt, last_tx_buf, 16);
    out->len = last_tx_len;
    out->ret = r;
    out->ch = last_ch;
}

int main(void) {
    int fails = 0;
    for (uint8_t s = 0; s < SGF22_NUM_SUBS; s++) {
        for (int b = 0; b <= 1; b++) {
            snap_t a, bb, c;
            run_one(archA_init, archA_callback, s, b != 0, &a);
            run_one(archB_init, archB_callback, s, b != 0, &bb);
            run_one(archC_init, archC_callback, s, b != 0, &c);
            if (memcmp(&a, &bb, sizeof(snap_t)) != 0) { printf("FAIL A vs B sub=%u bind=%d\n", s, b); fails++; }
            if (memcmp(&a, &c, sizeof(snap_t)) != 0) { printf("FAIL A vs C sub=%u bind=%d\n", s, b); fails++; }
        }
    }
    if (fails == 0) printf("EQUIVALENCE PASS: 12/12 subprotocol x bind states byte-identical across Arch A, B, C\n");
    return fails ? 1 : 0;
}
