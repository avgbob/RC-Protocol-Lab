// HOPDIAG-NG decoder/interpreter robustness: random byte mutations of valid profiles, CRC recomputed so that the
// semantic validator (not the CRC) is what is tested. Every accepted blob is run for 300 callbacks on a silent
// backend; every returned delay must lie in [20, 30000] us and the sanitizers must stay quiet.
//   fuzz_host SEED ITERATIONS FAMILY CAPS PROFILE...
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../firmware/hdng.h"
static void n_setup(const uint8_t *, uint8_t) {}
static void n_addr(uint8_t, const uint8_t *, uint8_t, uint8_t) {}
static void n_ch(uint8_t) {}
static void n_v(void) {}
static void n_mode(uint8_t) {}
static void n_send(const uint8_t *, uint8_t, uint8_t) {}
static uint32_t ctr;
static bool n_done(void) { return (++ctr % 7) != 0; }
static bool n_ready(void) { return (++ctr % 5) == 0; }
static uint8_t n_read(uint8_t *b, uint8_t m, uint8_t) { for(uint8_t i = 0; i < m; i++) b[i] = (uint8_t)(ctr * 31 + i); return (uint8_t)(ctr % 3 ? m : 0xFF); }
static hd_rf_t RF = { 0, 0, n_setup, n_addr, n_ch, n_v, n_mode, n_send, n_v, n_done, n_ready, n_read, n_v };
static uint32_t rs;
static uint32_t rnd() { rs ^= rs << 13; rs ^= rs >> 17; rs ^= rs << 5; return rs; }
static void put32(uint8_t *b, uint32_t v) { b[0] = v; b[1] = v >> 8; b[2] = v >> 16; b[3] = v >> 24; }
int main(int argc, char **argv)
{	rs = (uint32_t)strtoul(argv[1], 0, 0) | 1; const long it = atol(argv[2]);
	RF.family = (uint8_t)atoi(argv[3]); RF.caps = (uint32_t)strtoul(argv[4], 0, 0);
	static uint8_t base[8][HD_PROFILE_MAX]; uint16_t bl[8]; int nb = 0;
	for(int a = 5; a < argc && nb < 8; a++) { FILE *f = fopen(argv[a], "rb"); bl[nb] = (uint16_t)fread(base[nb], 1, HD_PROFILE_MAX, f); fclose(f); nb++; }
	static hd_profile_t p; static hd_ctx_t c; static uint16_t ch[16]; static const uint8_t map[16] = {0};
	long acc = 0, bad_delay = 0, codes[16] = {0};
	for(long i = 0; i < it; i++)
	{	static uint8_t b[HD_PROFILE_MAX]; const int w = (int)(rnd() % nb); memcpy(b, base[w], bl[w]);
		const int m = 1 + (int)(rnd() % 4);
		for(int j = 0; j < m; j++) { const uint16_t pos = (uint16_t)(12 + rnd() % (bl[w] - 12)); b[pos] = (uint8_t)(rnd() & 0xFF); }
		put32(b + 8, hd_crc32(b + 12, (uint16_t)(bl[w] - 12)));
		const int e = hd_profile_decode(&p, b, bl[w], &RF); codes[e & 15]++;
		if(e) continue;
		acc++;
		memset(&c, 0, sizeof c); c.in.ch = ch; c.in.map = map; c.in.nch = 16;
		hd_init(&c, &p, &RF, (rnd() & 1) != 0, 0);
		for(int k = 0; k < 300; k++)
		{	if(k == 50) hd_gap(&c, rnd() % 200000);
			if(k == 80) hd_mask(&c, (uint8_t)(rnd() % 6), (uint8_t)rnd(), (uint16_t)(rnd() % 50));
			if(k == 120) hd_bind_end(&c);
			const uint16_t d = hd_callback(&c);
			if(d < HD_DELAY_MIN || d > HD_DELAY_MAX) bad_delay++; } }
	printf("iterations %ld accepted %ld bad_delays %ld codes", it, acc, bad_delay);
	for(int k = 0; k < 16; k++) printf(" %d:%ld", k, codes[k]);
	printf("\n");
	return bad_delay ? 1 : 0; }
