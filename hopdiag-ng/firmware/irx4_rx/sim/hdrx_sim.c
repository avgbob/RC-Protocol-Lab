/* Host simulation of the IRX4 receive-only firmware: the firmware core (hdrx.c) runs unmodified against register-level
 * models of the four radio chips and an air timeline.
 *
 *   hdrx_sim <air file>        stdin: host command lines; stdout: firmware lines
 *
 * air file, one frame per line:   <t_us> <channel> <bit rate> <dBm> <n bits> <hex, most significant bit first>
 *   CYRF6936 DSSS frames are modelled after despreading: the first 64 bits name the 64-chip data code the transmitter used
 *   (its 8 code bytes in transmission order), the rest are the data bits. The model receives such a frame only when the
 *   chip is armed (RX_CTRL RX_GO), tuned to its channel, in 64-chip SDR mode with that data code loaded. It is a model of
 *   the register interface, not of DSSS correlation.
 *
 * SAFETY ORACLE: the models abort (exit code 3, "!TX ..." on stderr) on any transmit strobe, transmit state, transmit
 * FIFO write or front-end PA setting. The tests assert the simulation never aborts and the guard counter stays 0.
 *
 * Virtual time advances with SPI traffic and delays and is paced against the wall clock (HDRX_SIM_SPEED, default 20x)
 * so that a host program can drive it like the real module. "#tick <us>" lines mark virtual time.
 * GPL-3.0-or-later. */
#define _POSIX_C_SOURCE 200809L
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <time.h>
#include <poll.h>
#include <unistd.h>
#include "../hdrx.h"

typedef struct { uint64_t t; int ch; uint32_t rate; int dbm; int nbits; uint8_t *bits; } frame_t;
static frame_t *fr; static int nfr;
static uint64_t now_us = 1000;
static double speed = 20.0;
static struct timespec t0;
static uint64_t next_tick;
static uint32_t rnd = 0x1234567;
static unsigned rnd8(void) { rnd = rnd * 1664525u + 1013904223u; return rnd >> 24; }

static void violation(const char *what) { fprintf(stderr, "!TX %s\n", what); fflush(stderr); exit(3); }

static uint64_t fend(const frame_t *f) { return f->t + (uint64_t)f->nbits * 1000000u / f->rate; }

/* level seen by a receiver tuned to mhz_x3 (in thirds of a MHz above 2400) */
static int air_level(int f3)
{
	int best = -99 + (int)(rnd8() % 5), i;
	for (i = 0; i < nfr; i++) {
		int d, l;
		if (fr[i].t > now_us) break;
		if (fend(&fr[i]) < now_us) continue;
		d = abs(fr[i].ch * 3 - f3);
		l = fr[i].dbm - d * 10;
		if (l > best) best = l;
	}
	return best;
}

static int find_bits(const frame_t *f, const uint8_t *pat, int n)
{
	int i, j;
	for (i = 0; i + n <= f->nbits; i++) { for (j = 0; j < n && f->bits[i + j] == pat[j]; j++) ; if (j == n) return i; }
	return -1;
}

static void take(const frame_t *f, int pos, uint8_t *out, int nbytes)
{
	int i, b;
	for (i = 0; i < nbytes; i++) {
		uint8_t v = 0;
		for (b = 0; b < 8; b++) { int p = pos + i * 8 + b; v = (uint8_t)((v << 1) | (p < f->nbits ? f->bits[p] : (rnd8() & 1))); }
		out[i] = v;
	}
}

/* ------------------------------------------------------------------ chip models */
static int cs_chip = -1, xn; static uint8_t xcmd;

/* nRF24L01 */
static uint8_t nrf[0x20], nrf_addr[5], nrf_fifo[3][32], nrf_fn; static int nrf_cur; static uint64_t nrf_rx_since;
static int nrf_rx(void) { return (nrf[0] & 3) == 3; }
static void nrf_update(void)
{
	static const uint32_t R[] = { 1000000, 2000000, 250000 };
	uint32_t rate = (nrf[6] & 0x20) ? 250000 : (nrf[6] & 0x08) ? 2000000 : 1000000;
	int aw = nrf[3] + 2, i, b;
	(void)R;
	for (; nrf_cur < nfr; nrf_cur++) {
		const frame_t *f = &fr[nrf_cur];
		uint8_t pat[40]; int pos; uint64_t done;
		if (f->t > now_us) break;
		if (!nrf_rx() || !(nrf[2] & 1) || f->ch != nrf[5] || f->rate != rate || f->t < nrf_rx_since || f->dbm < -92) continue;
		for (i = 0; i < aw; i++) for (b = 0; b < 8; b++) pat[i * 8 + b] = (nrf_addr[aw - 1 - i] >> (7 - b)) & 1;
		pos = find_bits(f, pat, aw * 8);
		if (pos < 0) continue;
		done = f->t + (uint64_t)(pos + aw * 8 + nrf[0x11] * 8) * 1000000u / rate;
		if (done > now_us) break;                                   /* not complete yet */
		if (nrf_fn < 3) { take(f, pos + aw * 8, nrf_fifo[nrf_fn++], nrf[0x11]); nrf[7] |= 0x40; nrf[9] = f->dbm > -64; }
	}
}

/* CC2500 */
static uint8_t cc[0x40], cc_fifo[80]; static int cc_n, cc_state /*0 idle 1 rx 2 overflow*/, cc_cur, cc_sync_on; static uint64_t cc_rx_since;
static int cc_partial;
static uint32_t cc_rate(void) { return (uint32_t)(((uint64_t)(256 + cc[0x11]) << (cc[0x10] & 15)) * 26000000u >> 28); }
static void cc_reset(void) { memset(cc, 0, sizeof cc); cc[0x0D] = 0x5E; cc[0x0E] = 0xC4; cc[0x0F] = 0xEC; cc[0x17] = 0x30; cc[0x3E] = 0xC6; cc_state = 0; cc_n = 0; }
static void cc_update(void)
{
	uint32_t rate = cc_rate();
	int mode = cc[0x12] & 7, nb = mode == 3 ? 32 : 16, i, b;
	cc_sync_on = 0; cc_partial = 0;
	for (; cc_cur < nfr; cc_cur++) {
		const frame_t *f = &fr[cc_cur];
		uint8_t pat[32]; int pos, len = cc[0x06]; uint64_t ts, te; uint32_t d;
		if (f->t > now_us) break;
		if (cc_state != 1 || (mode != 2 && mode != 3 && mode != 4) || f->t < cc_rx_since || f->dbm < -95) continue;
		if (abs(f->ch * 3 - cc[0x0A]) > 0) continue;
		d = f->rate > rate ? f->rate - rate : rate - f->rate;
		if (d * 50 > f->rate) continue;
		for (i = 0; i < nb; i++) { b = i % 16; pat[i] = (uint8_t)(((b < 8 ? cc[0x04] : cc[0x05]) >> (7 - b % 8)) & 1); }
		if (mode == 4) {             /* carrier sense: the first bits of a burst are lost while the receiver settles (model: 2..5) */
			if (f->dbm < -82) continue;
			nb = 0; pos = 2 + (int)((f->t / 7u) % 4u);
		} else pos = find_bits(f, pat, nb);
		if (pos < 0) continue;
		ts = f->t + (uint64_t)(pos + nb) * 1000000u / f->rate;
		te = ts + (uint64_t)len * 8u * 1000000u / f->rate;
		if (ts > now_us) break;
		if (te > now_us) { cc_sync_on = 1; cc_partial = (int)((now_us - ts) * f->rate / 8000000u); break; }
		if (cc_n + len + 2 > 64) { cc_state = 2; continue; }
		take(f, pos + nb, cc_fifo + cc_n, len); cc_n += len;
		cc_fifo[cc_n++] = (uint8_t)(int8_t)((f->dbm + 72) * 2); cc_fifo[cc_n++] = 0x80 | 30;
		switch ((cc[0x17] >> 2) & 3) { case 0: cc_state = 0; break; case 3: break; default: violation("cc2500 RXOFF_MODE leads to transmit"); }
	}
}

/* A7105 */
static uint8_t a7[0x40], a7_fifo[64], a7_id[4]; static int a7_rx, a7_cur, a7_rdp; static uint64_t a7_rx_since;
static void a7_update(void)
{
	uint32_t rate = 500000u / (a7[0x0E] + 1u);
	int i, b;
	for (; a7_cur < nfr; a7_cur++) {
		const frame_t *f = &fr[a7_cur];
		uint8_t pat[32]; int pos, len = a7[0x03] + 1; uint64_t te;
		if (f->t > now_us) break;
		if (!a7_rx || f->t < a7_rx_since || f->ch * 2 != a7[0x0F] || f->rate != rate || f->dbm < -92) continue;
		for (i = 0; i < 4; i++) for (b = 0; b < 8; b++) pat[i * 8 + b] = (a7_id[i] >> (7 - b)) & 1;
		pos = find_bits(f, pat, 32);
		if (pos < 0) continue;
		te = f->t + (uint64_t)(pos + 32 + len * 8) * 1000000u / rate;
		if (te > now_us) break;
		take(f, pos + 32, a7_fifo, len); a7_rx = 0; a7[0x1D] = (uint8_t)((-20 - f->dbm) * 2 < 8 ? 8 : (-20 - f->dbm) * 2);
	}
}

/* CYRF6936 */
static uint8_t cy[0x40], cy_code[16], cy_buf[64], cy_n, cy_rd, cy_st;
static int cy_rx; static uint64_t cy_since;
static void cy_update(void)
{
	int i, j;
	if (!cy_rx || (cy[0x03] & 0x38) != 0x38) return;              /* armed, 64-chip codes, SDR */
	for (i = 0; i < nfr; i++) {
		const frame_t *f = &fr[i]; uint8_t code[8];
		if (f->t < cy_since || f->ch != cy[0x00] || f->dbm < -95 || f->nbits < 64 + 8) continue;
		if (fend(f) > now_us) break;
		for (j = 0; j < 64; j++) code[j / 8] = (uint8_t)((code[j / 8] << 1) | f->bits[j]);
		if (memcmp(code, cy_code, 8)) continue;
		cy_n = (uint8_t)((f->nbits - 64) / 8 > 64 ? 64 : (f->nbits - 64) / 8);
		take(f, 64, cy_buf, cy_n); cy_rd = 0; cy_st = 0x02; cy_rx = 0;
		cy[0x13] = (uint8_t)((f->dbm + 100) / 2 < 0 ? 0 : (f->dbm + 100) / 2 > 31 ? 31 : (f->dbm + 100) / 2);
		return;
	}
}

static uint8_t a7_pending; static int a7_reading;

void hal_cs(uint8_t chip, uint8_t level) { if (!level) { cs_chip = chip; xn = 0; } else { if (cs_chip == chip) cs_chip = -1; a7_reading = 0; } }

uint8_t hal_spi(uint8_t o)
{
	uint8_t r = 0; int k = xn++;
	now_us += 2;
	switch (cs_chip) {
	case HDRX_NRF:
		nrf_update();
		if (!k) { xcmd = o; if (o == 0xA0 || o == 0xB0 || o == 0xE1 || (o & 0xF8) == 0xA8) violation("nrf24 transmit command"); if (o == 0xE2) { nrf_fn = 0; } return nrf[7] | (nrf_fn ? 0 : 0x0E); }
		if ((xcmd & 0xE0) == 0x20) {
			int reg = xcmd & 0x1F;
			if (reg == 0x0A) { if (k <= 5) nrf_addr[k - 1] = o; }
			else if (reg == 0x07) nrf[7] &= (uint8_t)~(o & 0x70);
			else {
				if (reg == 0 && (o & 2) && !(o & 1)) violation("nrf24 CONFIG powered up without PRIM_RX");
				if (reg == 0 && (o & 3) == 3 && !nrf_rx()) nrf_rx_since = now_us + 1630;
				if (reg == 5 && nrf_rx()) nrf_rx_since = now_us + 130;
				nrf[reg] = o;
			}
		} else if ((xcmd & 0xE0) == 0x00) {
			int reg = xcmd & 0x1F;
			if (reg == 0x17) r = (uint8_t)(nrf_fn ? 0x10 : 0x11);
			else if (reg == 0x09) r = (nrf[2] & 1) ? nrf[9] : (uint8_t)(nrf_rx() && now_us > nrf_rx_since + 40 && air_level(nrf[5] * 3) > -64);
			else r = nrf[reg];
		} else if (xcmd == 0x61) {
			if (nrf_fn) { r = nrf_fifo[0][k - 1]; if (k == nrf[0x11]) { memmove(nrf_fifo[0], nrf_fifo[1], 64); nrf_fn--; } }
		}
		return r;
	case HDRX_CC2500: {
		uint8_t st;
		cc_update();
		st = (uint8_t)(cc_state == 1 ? 0x10 : cc_state == 2 ? 0x60 : 0x00);
		if (!k) {
			xcmd = o;
			if (o >= 0x30 && o <= 0x3D) {
				switch (o) {
				case 0x30: cc_reset(); break;
				case 0x34: if (cc_state == 0) { cc_state = 1; cc_rx_since = now_us + 800; } break;
				case 0x36: cc_state = 0; break;
				case 0x3A: cc_n = 0; if (cc_state == 2) cc_state = 0; break;
				case 0x33: case 0x3D: break;
				default: violation("cc2500 transmit or unexpected strobe");
				}
			}
			return st;
		}
		if (xcmd & 0x80) {
			int reg = xcmd & 0x3F;
			if ((xcmd & 0x40) && reg >= 0x30 && reg != 0x3F && reg != 0x3E) {
				if (reg == 0x34) r = (uint8_t)(int8_t)((air_level(cc[0x0A]) + 72) * 2);
				else if (reg == 0x38) r = (uint8_t)(cc_sync_on ? 0x08 : 0);
				else if (reg == 0x3B) r = (uint8_t)((cc_n ? cc_n : cc_partial) | (cc_state == 2 ? 0x80 : 0));
				else if (reg == 0x35) r = (uint8_t)(cc_state == 1 ? 0x0D : cc_state == 2 ? 0x11 : 0x01);
			} else if (reg == 0x3F) { if (cc_n) { r = cc_fifo[0]; memmove(cc_fifo, cc_fifo + 1, (size_t)--cc_n); } }
			else r = cc[(reg + ((xcmd & 0x40) ? k - 1 : 0)) & 0x3F];
		} else {
			int reg = (xcmd & 0x3F);
			if (reg == 0x3F) violation("cc2500 transmit FIFO write");
			if (reg == 0x3E && o != 0) violation("cc2500 PA table above the lowest setting");
			if (reg == 0x17 && ((o >> 2) & 3) != 0 && ((o >> 2) & 3) != 3) violation("cc2500 MCSM1 RXOFF to transmit");
			cc[reg] = o;
			if (reg == 0x00 || reg == 0x02) { if ((cc[0x02] & 0x7F) == 0x6F) violation("cc2500 front end set to transmit (PA enable)"); }
		}
		return r; }
	case HDRX_A7105:
		a7_update();
		if (!k) {
			xcmd = o;
			if (o & 0x80) {
				switch (o & 0xF0) {
				case 0xC0: a7_rx = 1; a7_rx_since = now_us + 200; break;
				case 0xA0: case 0x90: case 0x80: case 0xB0: a7_rx = 0; break;
				case 0xF0: a7_rdp = 0; break;
				default: violation("a7105 transmit strobe");
				}
			} else if (o & 0x40) { int reg = o & 0x3F;
				a7_reading = 1;
				if (reg == 0x00) a7_pending = (uint8_t)(a7_rx ? 1 : 0);
				else if (reg == 0x02) a7_pending = 0;
				else if (reg == 0x10) a7_pending = 0x9E;
				else if (reg == 0x1D) a7_pending = a7_rx ? (uint8_t)((-20 - air_level(a7[0x0F] * 3 / 2)) * 2 < 8 ? 8 : (-20 - air_level(a7[0x0F] * 3 / 2)) * 2 > 160 ? 160 : (-20 - air_level(a7[0x0F] * 3 / 2)) * 2) : a7[0x1D];
				else a7_pending = a7[reg];
			}
			return 0;
		}
		if (!(xcmd & 0xC0)) {
			int reg = xcmd & 0x3F;
			if (reg == 0x05) violation("a7105 FIFO write");
			if (reg == 0x06) { if (k <= 4) a7_id[k - 1] = o; }
			else if (reg == 0x00) { memset(a7, 0, sizeof a7); a7_rx = 0; }
			else { a7[reg] = o; if (reg == 0x0B && o == 0x33 && a7[0x0C] == 0x31) violation("a7105 front end set to transmit"); if (reg == 0x0C && o == 0x31 && a7[0x0B] == 0x33) violation("a7105 front end set to transmit"); }
		}
		return 0;
	case HDRX_CYRF:
		if (!k) { xcmd = o; return 0; }
		if (xcmd & 0x80) {
			int reg = xcmd & 0x3F;
			if (reg == 0x02 && (o & 0x80)) violation("cyrf6936 TX GO");
			if (reg == 0x01 || reg == 0x20) violation("cyrf6936 transmit length or buffer write");
			if (reg == 0x0F && (((o >> 2) & 7) == 2 || ((o >> 2) & 7) == 5)) violation("cyrf6936 end state transmit");
			if (reg == 0x0E && (o & 0x80)) violation("cyrf6936 front end set to transmit");
			if (reg == 0x03 && (o & 0x07)) violation("cyrf6936 PA setting above 0");
			if (reg == 0x1D && (o & 1)) { memset(cy, 0, sizeof cy); cy[0x10] = 0xA5; cy_rx = 0; }
			else if (reg == 0x23) { if (k <= 16) cy_code[k - 1] = o; }
			else if (reg == 0x05) { cy[reg] = o; if (o & 0x80) { cy_rx = 1; cy_since = now_us; cy_st = 0; cy_n = 0; } }
			else if (reg == 0x29) { cy[reg] = o; if (o & 0x20) cy_rx = 0; }
			else if (reg == 0x07) { if (o & 0x80) cy_st &= (uint8_t)~0x02; else cy_st = 0; }
			else cy[reg] = o;
		} else {
			int reg = xcmd & 0x3F;
			cy_update();
			if (reg == 0x07) r = cy_st;
			else if (reg == 0x09) r = cy_n;
			else if (reg == 0x21) { r = cy_rd < cy_n ? cy_buf[cy_rd] : 0; if (k >= 1) cy_rd++; }
			else if (reg == 0x13 && !cy_rx) r = cy[0x13];
			else if (reg == 0x13) { int v = (air_level(cy[0] * 3) + 100) / 2; r = (uint8_t)(v < 0 ? 0 : v > 31 ? 31 : v); }
			else r = cy[reg];
		}
		return r;
	default: return 0;
	}
}

uint8_t hal_spi_read3w(void)
{
	now_us += 2;
	if (cs_chip != HDRX_A7105) return 0;
	if (xcmd == 0x45) { uint8_t v = a7_fifo[a7_rdp & 63]; a7_rdp++; return v; }
	return a7_pending;
}

static void pace(void)
{
	struct timespec n; double wall;
	if (now_us >= next_tick) { printf("#tick %llu\n", (unsigned long long)now_us); fflush(stdout); next_tick = now_us + 100000; }
	clock_gettime(CLOCK_MONOTONIC, &n);
	wall = (double)(n.tv_sec - t0.tv_sec) * 1e6 + (double)(n.tv_nsec - t0.tv_nsec) / 1e3;
	if ((double)now_us > wall * speed + 20000.0) { struct timespec s = { 0, 1000000 }; nanosleep(&s, 0); }
}

uint32_t hal_micros(void) { now_us += 1; return (uint32_t)now_us; }
void hal_delay_us(uint32_t us) { now_us += us; }
void hal_antenna(uint8_t chip) { (void)chip; }
void hal_cyrf_reset(uint8_t level) { if (level) { memset(cy, 0, sizeof cy); cy[0x10] = 0xA5; } }

static int eof_seen;
int hal_getc(void)
{
	struct pollfd p = { 0, POLLIN, 0 };
	unsigned char c;
	now_us += 3;
	pace();
	if (eof_seen) return -1;
	if (poll(&p, 1, 0) <= 0) return -1;
	if (read(0, &c, 1) != 1) { eof_seen = 1; return -1; }
	return c;
}

/* USB output bytes dropped by the module's ring (hardware: no host / DTR low, or a full ring). The simulator writes
 * every line, so this is a test injection: HDRX_SIM_OUT_DROPS sets the counter (SIM-02, Grok d497ed3). */
static uint32_t sim_out_drops;
uint32_t hal_out_drops(void) { return sim_out_drops; }
void hal_write(const char *s, unsigned n) { fwrite(s, 1, n, stdout); fflush(stdout); now_us += n * 2u; }

int main(int argc, char **argv)
{
	FILE *f; char *buf; size_t cap = 1 << 16; int quiet = 0;
	if (getenv("HDRX_SIM_OUT_DROPS")) sim_out_drops = (uint32_t)strtoul(getenv("HDRX_SIM_OUT_DROPS"), 0, 10);
	if (argc < 2) { fprintf(stderr, "usage: hdrx_sim <air file>\n"); return 2; }
	if (getenv("HDRX_SIM_SPEED")) speed = atof(getenv("HDRX_SIM_SPEED"));
	f = fopen(argv[1], "r");
	if (!f) { perror(argv[1]); return 2; }
	buf = malloc(cap);
	while (fgets(buf, (int)cap, f)) {
		unsigned long long t; int chn, dbm, nb, i; unsigned long rate; char *hex = malloc(cap);
		if (sscanf(buf, "%llu %d %lu %d %d %s", &t, &chn, &rate, &dbm, &nb, hex) == 6) {
			fr = realloc(fr, sizeof *fr * (size_t)(nfr + 1));
			fr[nfr].t = t; fr[nfr].ch = chn; fr[nfr].rate = (uint32_t)rate; fr[nfr].dbm = dbm; fr[nfr].nbits = nb; fr[nfr].bits = malloc((size_t)nb);
			for (i = 0; i < nb; i++) { char c = hex[i / 4]; int v = c <= '9' ? c - '0' : (c | 32) - 'a' + 10; fr[nfr].bits[i] = (uint8_t)((v >> (3 - i % 4)) & 1); }
			nfr++;
		}
		free(hex);
	}
	fclose(f);
	clock_gettime(CLOCK_MONOTONIC, &t0);
	cc_reset(); cy[0x10] = 0xA5; a7[0x10] = 0x9E;
	hdrx_init();
	while (!eof_seen || quiet < 2000) { hdrx_poll(); if (eof_seen) quiet++; }
	fprintf(stderr, "guard=%lu\n", (unsigned long)hdrx_guard_trips());
	return hdrx_guard_trips() ? 4 : 0;
}
