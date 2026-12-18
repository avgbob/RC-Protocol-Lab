// HOPDIAG-NG engine unit harness: a recording backend (family and capabilities chosen on the command line), a
// profile from a file, a scripted run. Used by host/tests/test_engine.py.
//   unit_host PROFILE FAMILY CAPS N [k:command[:arg[:arg..]] ...]
//     commands at callback k: thr:V (throttle raw value), motors_off, init:LEVEL, gap:US, mask:MODE:RANKS:SLOTS,
//                             bindend, ms:STEP (clock advance per callback in ms, default from delays), aux:HEX
//   output: one line per backend call and per callback (D delay), then R <64 registers hex>, S stats, X safety
//   FAMILY/CAPS: decode-time backend identity (test of family and capability refusal); decode error -> "E code", exit 3
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../firmware/hdng.h"

static uint32_t T;   // us
static void p(const char *k, const uint8_t *b, int n, int v)
{	printf("%u %s", T, k); if(v >= 0) printf(" %d", v); for(int i = 0; i < n; i++) printf(" %02X", b[i]); putchar('\n'); }
static void r_setup(const uint8_t *c, uint8_t l) { p("SETUP", c, l, -1); }
static void r_addr(uint8_t rx, const uint8_t *a, uint8_t l, uint8_t pl) { p(rx ? "ADDRRX" : "ADDRTX", a, l, rx ? pl : -1); }
static void r_ch(uint8_t c) { p("CH", 0, 0, c); }
static void r_pwr(void) { p("PWR", 0, 0, -1); }
static void r_mode(uint8_t m) { p("MODE", 0, 0, m); }
static void r_send(const uint8_t *b, uint8_t l, uint8_t v) { p("SEND", b, l, v); }
static void r_resend(void) { p("RESEND", 0, 0, -1); }
static bool r_done(void) { return true; }
static uint32_t rxn;
static bool r_ready(void) { return (++rxn % 3) == 0; }
static uint8_t r_read(uint8_t *b, uint8_t m, uint8_t v) { (void)v; if(m) b[0] = (uint8_t)rxn; return m ? 1 : 0; }
static void r_wake(void) { p("WAKE", 0, 0, -1); }
static hd_rf_t RF = { 0, 0, r_setup, r_addr, r_ch, r_pwr, r_mode, r_send, r_resend, r_done, r_ready, r_read, r_wake };

int main(int argc, char **argv)
{	if(argc < 5) return 2;
	static uint8_t blob[HD_PROFILE_MAX + 64]; FILE *f = fopen(argv[1], "rb"); if(!f) return 2;
	const size_t bl = fread(blob, 1, sizeof blob, f); fclose(f);
	RF.family = (uint8_t)atoi(argv[2]); RF.caps = (uint32_t)strtoul(argv[3], 0, 0);
	static hd_profile_t prof;
	const int e = hd_profile_decode(&prof, blob, (uint16_t)(bl > 0xFFFF ? 0xFFFF : bl), &RF);
	if(e) { printf("E %d\n", e); return 3; }
	const int n = atoi(argv[4]);
	static uint16_t ch[16]; static const uint8_t map[16] = {0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15};
	for(int i = 0; i < 16; i++) ch[i] = 1024;
	ch[2] = 2000;                                         // throttle high unless the script says otherwise
	static hd_ctx_t c; memset(&c, 0, sizeof c);
	c.in.ch = ch; c.in.map = map; c.in.nch = 16;
	int ms_step = -1;
	uint8_t id5[5] = {0x12, 0x34, 0x56, 0x78, 0x9A};
	hd_init(&c, &prof, &RF, false, id5);
	printf("D0 state %u\n", c.state);
	uint32_t t_ms = 1000;
	for(int k = 0; k < n; k++)
	{	for(int a = 5; a < argc; a++)
		{	char buf[64]; strncpy(buf, argv[a], 63); buf[63] = 0;
			char *s = strtok(buf, ":"); if(!s || atoi(s) != k) continue;
			char *cmd = strtok(0, ":"); char *x = strtok(0, ":"); char *y = strtok(0, ":"); char *z = strtok(0, ":");
			if(!strcmp(cmd, "thr")) ch[2] = (uint16_t)atoi(x);
			else if(!strcmp(cmd, "motors_off")) printf("MOTORS_OFF %d\n", hd_motors_off(&c));
			else if(!strcmp(cmd, "init")) printf("INIT %d\n", hd_init_window(&c, (uint8_t)atoi(x)));
			else if(!strcmp(cmd, "gap")) hd_gap(&c, (uint32_t)atol(x));
			else if(!strcmp(cmd, "mask")) { hd_mask(&c, (uint8_t)atoi(x), (uint8_t)strtoul(y, 0, 0), (uint16_t)atoi(z)); printf("M %u\n", c.exp.mask_anchor); }
			else if(!strcmp(cmd, "bindend")) hd_bind_end(&c);
			else if(!strcmp(cmd, "ms")) ms_step = atoi(x);
			else if(!strcmp(cmd, "aux")) c.in.aux = (uint8_t)strtoul(x, 0, 16); }
		c.now_ms = t_ms;
		const uint16_t d = hd_callback(&c);
		printf("%u D %u\n", T, d);
		T += d; t_ms += ms_step >= 0 ? (uint32_t)ms_step : 0; if(ms_step < 0) t_ms = 1000 + T / 1000; }
	printf("R"); for(int i = 0; i < HD_NREG; i++) printf(" %02X", c.R[i]); putchar('\n');
	printf("S sends=%u suppressed=%u tx_timeouts=%u gaps=%u clamps=%u faults=%u anchor=%u\n", c.stats.sends,
		c.stats.suppressed, c.stats.tx_timeouts, c.stats.gaps, c.stats.delay_clamps, c.stats.prog_faults, c.exp.anchor_rank);
	printf("X refused=%u motor_nonsafe=%u\n", c.safe.refused, c.safe.motor_nonsafe_sends);
	return 0; }
