// HOPDIAG-NG side of the regression: the engine (firmware/hdng.c) + a binary profile loaded AT RUN TIME from a file
// + the XN297 backend adapter (firmware/hd_rf_xn297_mpm.h) over the shared XN297 model. Same arguments and output
// as oracle_host, plus the profile path:
//   engine_host PROFILE.hdp SUB ID_HEX BIND N PLANE ACK_AFTER BIND_END_AT TXFAIL CONSUME_EVERY
// Built twice: with HDNG_TRANSPARENT_TEST (motor gate open, for byte comparison with the driver) and without
// (the gate as in firmware).
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "xn297_model.h"
#include "../firmware/hdng.h"
#include "../firmware/hd_rf_xn297_mpm.h"

uint16_t Channel_data[16]; uint8_t Channel_AUX;
uint8_t v_lipo1, v_lipo2, RX_RSSI, telemetry_link, telemetry_lost;
#include "sticks.h"

// MULTI-Module adapter rule (firmware glue does the same): telemetry_link bits cleared then set as reported,
// values written only when the profile wrote them
static void apply_telemetry(hd_ctx_t *c)
{	hd_telem_t t; hd_take_telemetry(c, &t);
	telemetry_link = (uint8_t)((telemetry_link & ~t.link_clr) | t.link_set);
	if(t.changed & 1) v_lipo1 = t.v1;
	if(t.changed & 2) v_lipo2 = t.v2;
	if(t.changed & 8) telemetry_lost = t.lost;
	if(t.changed & 16) RX_RSSI = t.rssi; }

static const uint8_t MAP_AETR[16] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15};

int main(int argc, char **argv)
{	if(argc < 11) { fprintf(stderr, "usage: engine_host PROFILE SUB ID BIND N PLANE ACK_AFTER BIND_END_AT TXFAIL CONSUME\n"); return 2; }
	TR = stdout;
	static uint8_t blob[HD_PROFILE_MAX + 1];
	FILE *f = fopen(argv[1], "rb"); if(!f) { perror(argv[1]); return 2; }
	const size_t bl = fread(blob, 1, sizeof blob, f); fclose(f);
	static hd_profile_t prof;
	const int e = hd_profile_decode(&prof, blob, (uint16_t)bl, &hd_rf_xn297_mpm);
	if(e) { fprintf(stderr, "profile rejected: error %d\n", e); return 3; }
	SC.sub = atoi(argv[2]); const uint32_t id = strtoul(argv[3], 0, 16); const int bind = atoi(argv[4]); const int n = atoi(argv[5]);
	SC.plane = atoi(argv[6]); SC.ack_after = atoi(argv[7]); SC.bind_end_at = atoi(argv[8]); SC.txfail = atoi(argv[9]); SC.consume_every = atoi(argv[10]);
	telemetry_lost = 1; telemetry_link = 0; v_lipo1 = v_lipo2 = 0; RX_RSSI = 0;
	uint8_t id5[5] = { (uint8_t)(id >> 24), (uint8_t)(id >> 16), (uint8_t)(id >> 8), (uint8_t)id, 0 };
	id5[4] = (id5[2] & 0xF0) | (id5[3] & 0x0F);                     // MULTI-Module set_rx_tx_addr()
	static hd_ctx_t c;
	memset(&c, 0, sizeof c);
	sticks(0);
	c.in.ch = Channel_data; c.in.map = MAP_AETR; c.in.nch = 16; c.in.aux = Channel_AUX;
	m_binding = bind;
	hd_sync_telemetry(&c, v_lipo1, v_lipo2, telemetry_lost, RX_RSSI);
	hd_init(&c, &prof, &hd_rf_xn297_mpm, bind != 0, id5);
	apply_telemetry(&c);
	m_id2 = c.R[2]; m_id3 = c.R[3];
	fprintf(TR, "%u INIT\n", T_US);
	for(int k = 0; k < n; k++)
	{	sticks(k); c.in.aux = Channel_AUX; c.now_ms = T_US / 1000;
		if(k == SC.bind_end_at) hd_bind_end(&c);
		if(SC.consume_every && k % SC.consume_every == 0) telemetry_link &= ~1;
		m_binding = c.binding;
		hd_sync_telemetry(&c, v_lipo1, v_lipo2, telemetry_lost, RX_RSSI);
		const uint16_t d = hd_callback(&c);
		apply_telemetry(&c);
		ev("RET", 0, 0, d);
		fprintf(TR, "%u TEL %u %u %u %u %u\n", T_US, v_lipo1, v_lipo2, telemetry_link, telemetry_lost, RX_RSSI);
		T_US += d; }
	fprintf(stderr, "stats sends=%u suppressed=%u tx_timeouts=%u replies=%u acks=%u gaps=%u clamps=%u faults=%u aborts=%u motor_nonsafe=%u\n",
		c.stats.sends, c.stats.suppressed, c.stats.tx_timeouts, c.stats.replies, c.stats.acks, c.stats.gaps,
		c.stats.delay_clamps, c.stats.prog_faults, c.stats.aborts, c.safe.motor_nonsafe_sends);
	return 0; }
