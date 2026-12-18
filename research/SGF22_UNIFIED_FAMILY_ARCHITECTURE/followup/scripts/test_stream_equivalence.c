#include "mpm_stubs.h"
#include <stdio.h>
#include <stdlib.h>

uint8_t packet[16], packet_in[16], rx_tx_addr[5], hopping_frequency[4];
uint16_t Channel_data[16];
uint8_t sub_protocol, phase, packet_count, packet_sent, crc8, crc8_polynomial;
uint16_t bind_counter;
bool bind_in_progress;
uint8_t v_lipo1, v_lipo2, telemetry_link, telemetry_lost, RX_RSSI;

typedef struct {
    uint8_t kind; /* 1=TX, 2=RESEND, 3=CH, 4=TXADDR */
    uint8_t len;
    uint8_t ch;
    uint16_t ret;
    uint8_t data[16];
    uint8_t v1, v2, tlink, tlost;
} ev_t;

#define MAX_EV 2500
static ev_t log_a[MAX_EV], log_b[MAX_EV], log_c[MAX_EV];
static ev_t *cur_log;
static int cur_n;
static uint8_t cur_ch;
static int sim_step;
static uint8_t sim_rx_mode; /* 0=none, 1=bind_ack, 2=f35_status, 3=leg_telem */

static void push_ev(uint8_t kind, const uint8_t *buf, uint8_t len, uint16_t ret) {
    if (cur_n >= MAX_EV) return;
    ev_t *e = &cur_log[cur_n++];
    memset(e, 0, sizeof(*e));
    e->kind = kind; e->len = len; e->ch = cur_ch; e->ret = ret;
    if (buf && len) memcpy(e->data, buf, len > 16 ? 16 : len);
    e->v1 = v_lipo1; e->v2 = v_lipo2; e->tlink = telemetry_link; e->tlost = telemetry_lost;
}

void XN297_Configure(uint8_t c, uint8_t s, uint8_t r) { (void)c; (void)s; (void)r; }
void XN297_SetTXAddr(const uint8_t *a, uint8_t l) { push_ev(4, a, l, 0); }
void XN297_SetRXAddr(const uint8_t *a, uint8_t l) { (void)a; (void)l; }
void XN297_RFChannel(uint8_t ch) { cur_ch = ch; push_ev(3, NULL, 0, ch); }
void XN297_Hopping(uint8_t idx) { cur_ch = hopping_frequency[idx & 3]; push_ev(3, NULL, 0, cur_ch); }
void XN297_SetPower(void) {}
void XN297_SetTxRxMode(uint8_t m) { (void)m; }
void XN297_WritePayload(const uint8_t *b, uint8_t l) { push_ev(1, b, l, 0); }
void XN297_WriteEnhancedPayload(const uint8_t *b, uint8_t l, uint8_t n) { (void)n; push_ev(1, b, l, 1); }
void XN297_ReSendPayload(void) { push_ev(2, NULL, 0, 0); }
bool XN297_IsPacketSent(void) { return true; }
bool XN297_IsRX(void) {
    if (sim_rx_mode == 1 && sim_step == 5) return true;
    if (sim_rx_mode == 2 && (sim_step % 16 == 2)) return true;
    if (sim_rx_mode == 3 && (sim_step % 20 == 0)) return true;
    return false;
}
uint8_t XN297_ReadEnhancedPayload(uint8_t *b, uint8_t l) {
    if (sim_rx_mode == 1 && l == 0) return 0;
    if (sim_rx_mode == 2 && l == 1) { b[0] = (sim_step > 120) ? 0x31 : 0xA0; return 1; }
    if (sim_rx_mode == 3 && l == 12) { b[0] = rx_tx_addr[2]; b[1] = rx_tx_addr[3]; b[2] = (sim_step > 200) ? 1 : 0; return 3; }
    return 0xFF;
}
uint8_t convert_channel_8b(uint8_t ch) { return (uint8_t)(Channel_data[ch] >> 3); }
void crc8_update(uint8_t b) {
    crc8 ^= b;
    for (int i = 0; i < 8; i++) crc8 = (crc8 & 0x80) ? (uint8_t)((crc8 << 1) ^ crc8_polynomial) : (uint8_t)(crc8 << 1);
}

void archA_init(void); uint16_t archA_callback(void);
void archB_init(void); uint16_t archB_callback(void);
void archC_init(void); uint16_t archC_callback(void);

static int run_trace(void (*init_fn)(void), uint16_t (*cb_fn)(void), uint8_t sub, ev_t *buf) {
    cur_log = buf; cur_n = 0; cur_ch = 0;
    memset(packet, 0, sizeof(packet));
    v_lipo1 = v_lipo2 = telemetry_link = telemetry_lost = RX_RSSI = 0;
    rx_tx_addr[0]=0x11; rx_tx_addr[1]=0x22; rx_tx_addr[2]=0x08; rx_tx_addr[3]=0x92; rx_tx_addr[4]=0x00;
    sub_protocol = sub;
    bind_in_progress = true;
    sim_rx_mode = (sub == SGF22_F35) ? 1 : 3;
    init_fn();
    int total_steps = (sub == SGF22_F35) ? 450 : 600;
    for (sim_step = 0; sim_step < total_steps; sim_step++) {
        if (sub == SGF22_F35 && sim_step > 30) sim_rx_mode = 2;
        /* Vary sticks & switches dynamically across bind, flight, wrap, CH5/CH6/CH10 */
        Channel_data[THROTTLE] = (uint16_t)((sim_step * 17) & 0x7FF);
        Channel_data[RUDDER]   = (uint16_t)(1024 + ((sim_step % 7) - 3) * 80);
        Channel_data[ELEVATOR] = (uint16_t)(1024 - ((sim_step % 5) - 2) * 90);
        Channel_data[AILERON]  = (uint16_t)(500 + (sim_step % 11) * 100);
        Channel_data[CH5]      = (sim_step % 3 == 0) ? 300 : ((sim_step % 3 == 1) ? 1000 : 1700);
        Channel_data[CH6]      = (sim_step > 150 && sim_step < 170) ? 1700 : 300;
        Channel_data[CH7]      = (sim_step & 8) ? 1700 : 300;
        Channel_data[CH8]      = (sim_step & 16) ? 1700 : 300;
        Channel_data[CH10]     = (sim_step & 32) ? 1700 : 300;
        uint16_t dt = cb_fn();
        push_ev(5, NULL, 0, dt);
    }
    return cur_n;
}

int main(void) {
    int total_events = 0, fails = 0;
    for (uint8_t s = 0; s < SGF22_NUM_SUBS; s++) {
        int na = run_trace(archA_init, archA_callback, s, log_a);
        int nb = run_trace(archB_init, archB_callback, s, log_b);
        int nc = run_trace(archC_init, archC_callback, s, log_c);
        int ab_ok = (na == nb && memcmp(log_a, log_b, (size_t)na * sizeof(ev_t)) == 0);
        int ac_ok = (na == nc && memcmp(log_a, log_c, (size_t)na * sizeof(ev_t)) == 0);
        printf("sub=%u events=%d A==B:%s A==C:%s\n", s, na, ab_ok ? "PASS" : "DIFF", ac_ok ? "PASS" : "DIFF");
        if (!ab_ok || !ac_ok) fails++;
        total_events += na;
    }
    printf("TOTAL_EVENTS_VERIFIED=%d FAILS=%d\n", total_events, fails);
    return fails ? 1 : 0;
}
