/* HOPDIAG-NG IRX4 receive-only capture firmware: portable core. See hdrx.h. GPL-3.0-or-later. */
#include "hdrx.h"
#include <string.h>

#define NRF HDRX_NRF
#define CC  HDRX_CC2500
#define A71 HDRX_A7105
#define CYR HDRX_CYRF

enum { M_IDLE, M_RAW, M_SCAN, M_TRACE };

static uint8_t chip = NRF, ch, sync[5], sync_bits, mode, raw_len, chip_ok[HDRX_NCHIP];
static uint32_t rate = 1000000, dev_hz = 160000, bw_hz = 812000;
static int16_t thr_dbm = -75;
static uint32_t guard_trips, n_raw, n_drop, n_ovf;
static uint8_t scan_ch, scan_last;
static uint32_t scan_ms, t_end, trace_gap, burst_t0, burst_last, trace_t0;
static int16_t burst_max;
static uint8_t in_burst, cc_insync, cyr_bind;
static uint32_t cc_t;
static char line[80];
static uint8_t line_n;
static uint8_t pkt[66];

/* ------------------------------------------------------------------ output */
static char ob[224];
static unsigned on;
static void o_c(char c) { if (on < sizeof ob - 1) ob[on++] = c; }
static void o_s(const char *s) { while (*s) o_c(*s++); }
static void o_u(uint32_t v) { char t[11]; int i = 0; do { t[i++] = (char)('0' + v % 10); v /= 10; } while (v); while (i) o_c(t[--i]); }
static void o_i(int32_t v) { if (v < 0) { o_c('-'); v = -v; } o_u((uint32_t)v); }
static void o_h(const uint8_t *b, unsigned n) { static const char H[] = "0123456789abcdef"; while (n--) { o_c(H[*b >> 4]); o_c(H[*b & 15]); b++; } }
static void o_end(void) { o_c('\n'); hal_write(ob, on); on = 0; }
static void ok(const char *s) { o_s("@ok "); o_s(s); }
static void err(const char *s) { o_s("@err "); o_s(s); o_end(); }

/* ------------------------------------------------------------------ transmit guard
 * Returns 1 when the write cannot lead to a transmit state. Everything else is refused and counted. */
static uint8_t guard_reg(uint8_t c, uint8_t reg, uint8_t v)
{
	switch (c) {
	case NRF:   /* CONFIG: powered up without PRIM_RX would be a transmitter (CE is tied high on the module) */
		return !(reg == 0x00 && (v & 0x02) && !(v & 0x01));
	case CC:    /* MCSM1 RXOFF_MODE must be IDLE or RX; PATABLE only the lowest setting; no TX FIFO */
		if (reg == 0x17) return ((v >> 2) & 3) == 0 || ((v >> 2) & 3) == 3;
		if (reg == 0x3E) return v == 0x00;
		return reg < 0x2F;
	case A71:   /* no FIFO data write */
		return reg != 0x05 && reg <= 0x32;
	default:    /* CYRF: no TX length/control/buffer; XACT end state never TX (2) or TX synth (5) */
		if (reg == 0x01 || reg == 0x02 || reg == 0x20) return 0;
		if (reg == 0x0F) return ((v >> 2) & 7) != 2 && ((v >> 2) & 7) != 5;
		return reg <= 0x3F;
	}
}

static uint8_t guard_strobe(uint8_t c, uint8_t s)
{
	switch (c) {
	case NRF: return s == 0xE2 || s == 0xFF;                                   /* FLUSH_RX, NOP */
	case CC:  return s == 0x30 || s == 0x33 || s == 0x34 || s == 0x36 || s == 0x3A || s == 0x3D; /* SRES SCAL SRX SIDLE SFRX SNOP */
	case A71: return s == 0x80 || s == 0x90 || s == 0xA0 || s == 0xB0 || s == 0xC0 || s == 0xF0; /* never 0xD0 (TX), 0xE0 */
	default:  return 0;
	}
}

static void wr(uint8_t c, uint8_t reg, uint8_t v)
{
	if (!guard_reg(c, reg, v)) { guard_trips++; return; }
	hal_cs(c, 0);
	hal_spi(c == NRF ? (uint8_t)(0x20 | reg) : c == CYR ? (uint8_t)(0x80 | reg) : reg);
	hal_spi(v);
	hal_cs(c, 1);
}

static uint8_t rd(uint8_t c, uint8_t reg)
{
	uint8_t v;
	hal_cs(c, 0);
	if (c == A71) { hal_spi((uint8_t)(0x40 | reg)); v = hal_spi_read3w(); }
	else { hal_spi(c == CC ? (uint8_t)((reg >= 0x30 ? 0xC0 : 0x80) | reg) : reg); v = hal_spi(c == NRF ? 0xFF : 0x00); }
	hal_cs(c, 1);
	return v;
}

static uint8_t strobe(uint8_t c, uint8_t s)
{
	uint8_t v;
	if (!guard_strobe(c, s)) { guard_trips++; return 0; }
	hal_cs(c, 0); v = hal_spi(s); hal_cs(c, 1);
	return v;
}

uint32_t hdrx_guard_trips(void) { return guard_trips; }

/* ------------------------------------------------------------------ idle (non-transmitting) states */
static void idle_chip(uint8_t c)
{
	switch (c) {
	case NRF: wr(NRF, 0x00, 0x00); break;                         /* power down */
	case CC:  strobe(CC, 0x36); wr(CC, 0x02, 0x2F); wr(CC, 0x00, 0x2F); break;   /* SIDLE, PA and LNA off */
	case A71: strobe(A71, 0xA0); wr(A71, 0x0B, 0x33); wr(A71, 0x0C, 0x33); break; /* standby */
	default:  wr(CYR, 0x0F, 0x24); wr(CYR, 0x0E, 0x00); break;     /* forced idle, PA control lines low */
	}
}

static uint8_t probe(uint8_t c)
{
	uint32_t i;
	switch (c) {
	case NRF: wr(NRF, 0x00, 0x00); wr(NRF, 0x05, 0x2A); return rd(NRF, 0x05) == 0x2A;
	case CC:  strobe(CC, 0x30); hal_delay_us(1000); return rd(CC, 0x0E) == 0xC4;
	case A71: wr(A71, 0x00, 0x00); hal_delay_us(1000); wr(A71, 0x0B, 0x33); wr(A71, 0x0C, 0x33); return rd(A71, 0x10) == 0x9E;
	default:
		hal_cyrf_reset(1); hal_delay_us(100); hal_cyrf_reset(0); hal_delay_us(100);
		wr(CYR, 0x1D, 0x01); hal_delay_us(200);
		wr(CYR, 0x0C, 0xC0); wr(CYR, 0x0D, 0x04);
		for (i = 0; i < 3; i++) if (rd(CYR, 0x10) == 0xA5) return 1;
		return 0;
	}
}

/* ------------------------------------------------------------------ nRF24L01 */
static const char *nrf_cfg(uint8_t packets)
{
	uint8_t n = (uint8_t)(sync_bits / 8), i;
	if (rate != 250000 && rate != 1000000 && rate != 2000000) return "rate nrf24 250000|1000000|2000000";
	if (ch > 125) return "ch nrf24 0..125";
	wr(NRF, 0x00, 0x00);
	wr(NRF, 0x01, 0x00); wr(NRF, 0x02, packets ? 0x01 : 0x00);        /* energy modes: no pipe, so RPD is never latched by a packet */ wr(NRF, 0x04, 0x00); wr(NRF, 0x05, ch);
	wr(NRF, 0x06, rate == 250000 ? 0x21 : rate == 2000000 ? 0x09 : 0x01);       /* lowest RF_PWR; LNA gain on */
	wr(NRF, 0x1C, 0x00); wr(NRF, 0x1D, 0x00);
	if (packets) {
		/* 16 bits uses SETUP_AW=0, which the datasheet calls illegal: experimental, not hardware-validated */
		if (sync_bits % 8 || n < 2 || n > 5) return "sync nrf24 16(experimental)|24|32|40 bits";
		if (raw_len < 1 || raw_len > 32) return "len nrf24 1..32";
		wr(NRF, 0x03, (uint8_t)(n - 2));
		hal_cs(NRF, 0); hal_spi(0x2A);                             /* RX_ADDR_P0, least significant byte first */
		for (i = n; i; i--) hal_spi(sync[i - 1]);
		hal_cs(NRF, 1);
		wr(NRF, 0x11, raw_len);
	}
	wr(NRF, 0x07, 0x70); strobe(NRF, 0xE2);
	wr(NRF, 0x00, 0x03);                                            /* PWR_UP | PRIM_RX, no CRC */
	hal_delay_us(1700);
	return 0;
}

static void emit_raw(uint32_t t, const uint8_t *d, uint8_t n, int16_t dbm, uint8_t has_dbm, const char *extra)
{
	o_s("@raw "); o_u(t); o_c(' '); o_u(ch); o_c(' '); o_h(d, n);
	if (has_dbm) { o_s(" rssi="); o_i(dbm); }
	if (extra) o_s(extra);
	o_end(); n_raw++;
}

static void nrf_poll(void)
{
	uint8_t st, i, q = 0;
	uint32_t t;
	st = strobe(NRF, 0xFF);
	if (!(st & 0x40)) return;
	t = hal_micros() - (uint32_t)(((uint64_t)raw_len * 8u * 1000000u) / rate);
	do {
		uint8_t rpd = rd(NRF, 0x09) & 1;
		hal_cs(NRF, 0); hal_spi(0x61);
		for (i = 0; i < raw_len; i++) pkt[i] = hal_spi(0xFF);
		hal_cs(NRF, 1);
		/* no level measurement on this chip: RPD says above or below about -64 dBm */
		if (thr_dbm > -64 && !rpd) n_drop++;
		else emit_raw(t, pkt, raw_len, 0, 0, q ? (rpd ? " rpd=1 queued=1" : " rpd=0 queued=1") : (rpd ? " rpd=1" : " rpd=0"));
		q = 1;
	} while (!(rd(NRF, 0x17) & 1));
	wr(NRF, 0x07, 0x40);
}

/* ------------------------------------------------------------------ CC2500 */
static const char *cc_cfg(uint8_t packets)
{
	uint8_t e, drate_e = 0, drate_m = 0, bw_bits = 0, dv = 0, i;
	uint32_t best = 0xFFFFFFFFu;
	if (rate < 1200 || rate > 500000) return "rate cc2500 1200..500000";
	if (ch > 85) return "ch cc2500 0..85";
	if (packets) {
		if (sync_bits != 0 && sync_bits != 16 && sync_bits != 32) return "sync cc2500 none|16|32 bits";
		if (raw_len < 1 || raw_len > 61) return "len cc2500 1..61";
	}
	for (e = 0; e < 16; e++) {
		uint64_t v = ((((uint64_t)rate) << (28 - e)) + 13000000u) / 26000000u;
		if (v >= 256 && v <= 511) { drate_e = e; drate_m = (uint8_t)(v - 256); }
	}
	for (i = 0; i < 16; i++) {                                     /* channel filter: nearest available */
		uint32_t b = 26000000u / (8u * (4u + (i & 3u)) * (1u << (i >> 2)));
		uint32_t d = b > bw_hz ? b - bw_hz : bw_hz - b;
		if (d < best) { best = d; bw_bits = i; }
	}
	best = 0xFFFFFFFFu;
	for (i = 0; i < 0x80; i++) {
		uint32_t f, d;
		if (i & 0x08) continue;
		f = (uint32_t)(((uint64_t)26000000u * (8u + (i & 7u)) * (1u << (i >> 4))) >> 17);
		d = f > dev_hz ? f - dev_hz : dev_hz - f;
		if (d < best) { best = d; dv = i; }
	}
	strobe(CC, 0x36);
	wr(CC, 0x00, 0x6F); wr(CC, 0x02, 0x2F);                        /* LNA enabled, PA disabled */
	wr(CC, 0x03, 0x07);
	/* 16-bit word; of a 32-bit word the last 16 bits are enforced (all 32 when both halves are equal).
	   Energy modes use a fixed word so that the receiver stays armed without filling its buffer. */
	wr(CC, 0x04, !packets || !sync_bits ? 0xD3 : sync_bits == 32 ? sync[2] : sync[0]);
	wr(CC, 0x05, !packets || !sync_bits ? 0x91 : sync_bits == 32 ? sync[3] : sync[1]);
	wr(CC, 0x06, packets ? raw_len : 61);
	wr(CC, 0x07, 0x04); wr(CC, 0x08, 0x00);                        /* append RSSI/LQI, no address check, fixed length, no CRC */
	wr(CC, 0x0A, (uint8_t)(ch * 3));
	wr(CC, 0x0B, 0x0A); wr(CC, 0x0C, 0x00);
	wr(CC, 0x0D, 0x5C); wr(CC, 0x0E, 0x4E); wr(CC, 0x0F, 0xC5);    /* base 2400 MHz, 333.25 kHz channel spacing */
	wr(CC, 0x10, (uint8_t)(((bw_bits >> 2) << 6) | ((bw_bits & 3) << 4) | drate_e));
	wr(CC, 0x11, drate_m);
	/* sync none: no preamble/sync, capture starts when the carrier-sense threshold is passed (raw bits of the burst) */
	wr(CC, 0x12, (uint8_t)(0x10 | (packets && !sync_bits ? 4 : (!packets || (sync_bits == 32 && sync[0] == sync[2] && sync[1] == sync[3])) ? 3 : 2)));
	wr(CC, 0x13, 0x03); wr(CC, 0x14, 0xA4);
	wr(CC, 0x15, dv);
	wr(CC, 0x17, 0x3C);                                            /* after a packet: stay in RX. Never TX. */
	wr(CC, 0x18, 0x18);
	wr(CC, 0x19, 0x1D); wr(CC, 0x1A, 0x1C);
	wr(CC, 0x1B, 0xC7); wr(CC, 0x1C, 0x00); wr(CC, 0x1D, 0xB0);
	wr(CC, 0x21, 0xB6); wr(CC, 0x23, 0xEA); wr(CC, 0x25, 0x00); wr(CC, 0x26, 0x11);
	wr(CC, 0x3E, 0x00);                                            /* PA table: lowest setting */
	strobe(CC, 0x3A); strobe(CC, 0x34);
	hal_delay_us(900);
	cc_insync = 0;
	return 0;
}

static int16_t cc_dbm(uint8_t raw) { return (int16_t)((int8_t)raw / 2 - 72); }

static void cc_rearm(void) { strobe(CC, 0x36); strobe(CC, 0x3A); strobe(CC, 0x34); cc_insync = 0; }

static void cc_poll(void)
{
	uint8_t n, i;
	if (!cc_insync) {
		if (sync_bits) { if (rd(CC, 0x38) & 0x08) { cc_t = hal_micros(); cc_insync = 1; } }
		else if ((n = rd(CC, 0x3B) & 0x7F) != 0) { cc_t = hal_micros() - (uint32_t)(((uint64_t)n * 8u * 1000000u) / rate); cc_insync = 1; }
		return;
	}
	n = rd(CC, 0x3B);
	if (n & 0x80) { n_ovf++; cc_rearm(); return; }
	if (n >= raw_len + 2) {
		int16_t dbm;
		hal_cs(CC, 0); hal_spi(0xFF);
		for (i = 0; i < raw_len + 2; i++) pkt[i] = hal_spi(0);
		hal_cs(CC, 1);
		dbm = cc_dbm(pkt[raw_len]);
		if (dbm < thr_dbm) n_drop++;
		else emit_raw(cc_t, pkt, raw_len, dbm, 1, 0);
		cc_insync = 0;
		if ((strobe(CC, 0x3D) & 0x70) != 0x10) cc_rearm();          /* not in RX any more */
	} else if (hal_micros() - cc_t > (uint32_t)(((uint64_t)(raw_len + 3) * 8u * 1000000u) / rate) + 3000u) {
		n_drop++; cc_rearm();
	}
}

/* ------------------------------------------------------------------ A7105 */
static const uint8_t a7105_regs[] = {   /* register set of the FLYSKY driver in DIY-Multiprotocol-TX-Module; 0xff = skip */
	0xff, 0x42, 0x00, 0x14, 0x00, 0xff, 0xff, 0x00, 0x00, 0x00, 0x00, 0x01, 0x21, 0x05, 0x00, 0x50,
	0x9e, 0x4b, 0x00, 0x02, 0x16, 0x2b, 0x12, 0x00, 0x62, 0x80, 0x80, 0x00, 0x0a, 0x32, 0xc3, 0x0f,
	0x13, 0xc3, 0x00, 0xff, 0x00, 0x00, 0x3b, 0x00, 0x17, 0x47, 0x80, 0x03, 0x01, 0x45, 0x18, 0x00,
	0x01, 0x0f
};

static uint8_t a71_wait_cal(void)
{
	uint32_t t0 = hal_micros();
	while (rd(A71, 0x02)) if (hal_micros() - t0 > 20000u) return 0;
	return 1;
}

static const char *a71_cfg(uint8_t packets)
{
	uint8_t i;
	if (rate == 0 || 500000u % rate || 500000u / rate > 256) return "rate a7105 500000/n";
	if (ch > 84) return "ch a7105 0..84";
	if (packets) {
		if (sync_bits != 32) return "sync a7105 32 bits";
		if (raw_len < 1 || raw_len > 64) return "len a7105 1..64";
	}
	wr(A71, 0x00, 0x00); hal_delay_us(1000);
	for (i = 0; i < sizeof a7105_regs; i++) if (a7105_regs[i] != 0xff) wr(A71, i, a7105_regs[i]);
	if (packets) {
		hal_cs(A71, 0); hal_spi(0x06); for (i = 0; i < 4; i++) hal_spi(sync[i]); hal_cs(A71, 1);
		wr(A71, 0x03, (uint8_t)(raw_len - 1));
	}
	wr(A71, 0x0E, (uint8_t)(500000u / rate - 1));
	strobe(A71, 0xA0);
	wr(A71, 0x02, 0x01); if (!a71_wait_cal()) return "chip a7105 calibration timeout";
	wr(A71, 0x24, 0x13); wr(A71, 0x26, 0x3b);
	wr(A71, 0x0F, 0x00); wr(A71, 0x02, 0x02); if (!a71_wait_cal()) return "chip a7105 calibration timeout";
	wr(A71, 0x0F, 0xA0); wr(A71, 0x02, 0x02); if (!a71_wait_cal()) return "chip a7105 calibration timeout";
	wr(A71, 0x25, 0x0A);
	wr(A71, 0x0B, 0x31); wr(A71, 0x0C, 0x33);                      /* front end to receive */
	wr(A71, 0x0F, (uint8_t)(ch * 2));
	strobe(A71, 0xC0);
	hal_delay_us(300);
	return 0;
}

static void a71_poll(void)
{
	uint8_t i, lvl;
	uint32_t t;
	if (rd(A71, 0x00) & 0x01) return;                               /* still waiting for a packet */
	t = hal_micros() - (uint32_t)(((uint64_t)raw_len * 8u * 1000000u) / rate);
	lvl = rd(A71, 0x1D);
	strobe(A71, 0xF0);
	hal_cs(A71, 0); hal_spi(0x45);
	for (i = 0; i < raw_len; i++) pkt[i] = hal_spi_read3w();
	hal_cs(A71, 1);
	o_s("@raw "); o_u(t); o_c(' '); o_u(ch); o_c(' '); o_h(pkt, raw_len); o_s(" lvl="); o_u(lvl); o_end(); n_raw++;
	strobe(A71, 0xC0);
}

/* ------------------------------------------------------------------ CYRF6936
 * Energy survey on any channel. Packet capture only for DSM bind frames, the one CYRF6936 transmission that uses a fixed,
 * public DSSS code (no transmitter-specific SOP / data codes): "preset dsmbind". The receive register values and the
 * bind code (PN row 0, column 8) are those of DSM.ino in DIY-Multiprotocol-TX-Module (GPL-3.0), as loaded by Raphael
 * Coeffic's mpm-bench "preset dsmbind" (commit cca9d64). Of upstream's DSM_init_vals only the receive-relevant writes
 * are used: TX_CTRL, TX_LENGTH, TX_OVERRIDE and the preamble are not written, and TX_CFG keeps the code length and data
 * mode with the PA setting 0. Frames are emitted raw; the bind checksums and the repeated ID are checked on the host. */
static const uint8_t dsm_bind_code[8] = { 0xD7, 0xA1, 0x54, 0xB1, 0x5E, 0x89, 0xAE, 0x86 };
static const uint8_t dsm_rx_regs[][2] = {
	{ 0x05, 0x00 },    /* RX_CTRL: interrupts off until armed */
	{ 0x28, 0x02 },    /* CLK_EN: force receive clock */
	{ 0x32, 0x3C },    /* AUTO_CAL_TIME */
	{ 0x35, 0x14 },    /* AUTOCAL_OFFSET */
	{ 0x26, 0x08 },    /* XTAL_CFG: start delay */
	{ 0x06, 0x4A },    /* RX_CFG: LNA on, RX override, fast turn, RX 1 MHz below TX */
	{ 0x39, 0x01 },    /* ANALOG_CTRL */
	{ 0x14, 0x02 },    /* EOP_CTRL: 2 EOP symbols */
	{ 0x12, 0x0A },    /* DATA64_THOLD */
	{ 0x03, 0x38 },    /* TX_CFG: 64-chip codes, SDR; PA bits 0 (upstream sets the bind power here) */
	{ 0x10, 0x4A },    /* FRAMING_CFG: SOP off, no length field */
	{ 0x1E, 0x14 },    /* RX_OVERRIDE: no RX CRC, forced receive data rate, RX synthesiser */
};

/* the only multi-byte CYRF6936 write: the DATA_CODE register (0x23), which holds the receive correlator's code */
static void cyr_data_code(const uint8_t *code)
{
	uint8_t i;
	hal_cs(CYR, 0); hal_spi(0x80 | 0x23);
	for (i = 0; i < 16; i++) hal_spi(code[i & 7]);              /* SDR uses the first 8 bytes; 16 are written, as upstream */
	hal_cs(CYR, 1);
}

static void cyr_arm(void) { wr(CYR, 0x29, 0x20); wr(CYR, 0x0F, 0x2C); wr(CYR, 0x29, 0x00); wr(CYR, 0x05, 0x83); }

static const char *cyr_cfg(uint8_t packets)
{
	uint8_t i;
	if (packets && !cyr_bind) return "unsupported cyrf6936 capture needs the transmitter's DSSS codes (only preset dsmbind is receivable blind)";
	if (packets && raw_len > 16) return "len cyrf6936 dsmbind 1..16";
	if (ch > 98) return "ch cyrf6936 0..98";
	if (!probe(CYR)) return "chip cyrf6936 not responding";
	wr(CYR, 0x0E, 0x20);                                            /* front end to receive */
	if (packets) {
		for (i = 0; i < sizeof dsm_rx_regs / 2; i++) wr(CYR, dsm_rx_regs[i][0], dsm_rx_regs[i][1]);
		cyr_data_code(dsm_bind_code);
		wr(CYR, 0x00, ch);
		cyr_arm();
	} else {
		wr(CYR, 0x06, 0x4A);
		wr(CYR, 0x0F, 0x2C);                                        /* end state RX */
	}
	hal_delay_us(1000);
	return 0;
}

static void cyr_poll(void)
{
	uint8_t st, n, i, r;
	uint32_t t;
	st = rd(CYR, 0x07);
	if ((st & 0x03) == 0x02) st |= rd(CYR, 0x07);                   /* RXC without RXE: read again (upstream debouncing) */
	if (!(st & 0x03)) return;
	t = hal_micros();
	if ((st & 0x07) != 0x02) { n_drop++; cyr_arm(); return; }       /* receive error: nothing emitted */
	wr(CYR, 0x07, 0x80);                                            /* RXOW before the buffer read */
	n = rd(CYR, 0x09);
	r = rd(CYR, 0x13);
	if (n > 16) { n_ovf++; n = 16; }
	hal_cs(CYR, 0); hal_spi(0x21);
	for (i = 0; i < n; i++) pkt[i] = hal_spi(0x00);
	hal_cs(CYR, 1);
	if (n) emit_raw(t, pkt, n, (int16_t)(-100 + 2 * (r & 0x1F)), 1, " code=dsmbind t=end uncal=1");
	cyr_arm();
}

/* ------------------------------------------------------------------ energy sampling (per chip) */
static void tune(uint8_t c)
{
	switch (chip) {
	case NRF: wr(NRF, 0x05, c); hal_delay_us(200); break;
	case CC:  strobe(CC, 0x36); wr(CC, 0x0A, (uint8_t)(c * 3)); strobe(CC, 0x3A); strobe(CC, 0x34); hal_delay_us(900); break;
	case A71: strobe(A71, 0xA0); wr(A71, 0x0F, (uint8_t)(c * 2)); strobe(A71, 0xC0); hal_delay_us(300); break;
	default:  wr(CYR, 0x00, c); hal_delay_us(300); wr(CYR, 0x05, 0x80); hal_delay_us(50); rd(CYR, 0x13); break;
	}
}

/* level in dBm; for chips without a calibrated reading the value is a monotonic estimate (flagged uncal in the output) */
static int16_t level(void)
{
	switch (chip) {
	case NRF: return (rd(NRF, 0x09) & 1) ? -64 : -100;
	case CC:  return cc_dbm(rd(CC, 0x34));
	case A71: { uint8_t v = rd(A71, 0x1D); return (int16_t)(-20 - (v > 160 ? 160 : v) / 2); }
	default:  return (int16_t)(-100 + 2 * (rd(CYR, 0x13) & 0x1F));
	}
}

static const char *chip_name(uint8_t c) { return c == NRF ? "nrf24" : c == CC ? "cc2500" : c == A71 ? "a7105" : "cyrf6936"; }
static const char *level_flag(void) { return chip == NRF ? " rpd=1" : chip == CC ? "" : " uncal=1"; }

static const char *cfg(uint8_t packets)
{
	if (!chip_ok[chip]) return chip == NRF ? "chip nrf24 not responding" : chip == CC ? "chip cc2500 not responding"
	                         : chip == A71 ? "chip a7105 not responding" : "chip cyrf6936 not responding";
	hal_antenna(chip);
	switch (chip) {
	case NRF: return nrf_cfg(packets);
	case CC:  return cc_cfg(packets);
	case A71: return a71_cfg(packets);
	default:  return cyr_cfg(packets);
	}
}

static void stop_all(void)
{
	uint8_t c;
	for (c = 0; c < HDRX_NCHIP; c++) if (chip_ok[c]) idle_chip(c);
	mode = M_IDLE; in_burst = 0;
}

/* ------------------------------------------------------------------ commands */
static uint32_t num(const char *s, uint8_t *okp)
{
	uint32_t v = 0; uint8_t neg = 0;
	if (!s || !*s) { *okp = 0; return 0; }
	if (*s == '-') { neg = 1; s++; }
	for (; *s; s++) { if (*s < '0' || *s > '9') { *okp = 0; return 0; } v = v * 10 + (uint32_t)(*s - '0'); }
	(void)neg;
	return v;
}

static uint8_t hexv(char c) { return c >= '0' && c <= '9' ? (uint8_t)(c - '0') : c >= 'a' && c <= 'f' ? (uint8_t)(c - 'a' + 10) : c >= 'A' && c <= 'F' ? (uint8_t)(c - 'A' + 10) : 0xFF; }

static void info(void)
{
	uint8_t c;
	ok("hdng-rx=1 fw=" HDRX_VERSION " dev=irx4 tx=never chip="); o_s(chip_name(chip));
	o_s(" rate="); o_u(rate); o_s(" dev="); o_u(dev_hz); o_s(" bw="); o_u(bw_hz);
	o_s(" ch="); o_u(ch); o_s(" sync="); o_h(sync, (unsigned)(sync_bits / 8)); o_s(" bits="); o_u(sync_bits);
	o_s(" mode="); o_u(mode); o_s(" guard="); o_u(guard_trips); o_s(" raw="); o_u(n_raw); o_s(" drop="); o_u(n_drop);
	o_s(" ovf="); o_u(n_ovf); o_s(" usbdrop="); o_u(hal_out_drops()); o_s(" chips=");
	for (c = 0; c < HDRX_NCHIP; c++) { if (c) o_c(','); o_s(chip_name(c)); o_c(':'); o_u(chip_ok[c]); }
	o_end();
}

static void command(char *l)
{
	char *w[6]; uint8_t n = 0, good = 1; const char *e;
	while (*l && n < 6) { while (*l == ' ') *l++ = 0; if (!*l) break; w[n++] = l; while (*l && *l != ' ') l++; }
	if (!n) return;
	if (!strcmp(w[0], "stop")) { stop_all(); ok("stop raw="); o_u(n_raw); o_s(" drop="); o_u(n_drop); o_s(" ovf="); o_u(n_ovf); o_end(); return; }
	if (!strcmp(w[0], "info")) { info(); return; }
	if (mode != M_IDLE) { err("busy: stop first"); return; }
	if (!strcmp(w[0], "chip") && n == 2) {
		uint8_t c;
		for (c = 0; c < HDRX_NCHIP; c++) if (!strcmp(w[1], chip_name(c))) { stop_all(); chip = c; cyr_bind = 0; ok("chip="); o_s(chip_name(c)); o_s(" present="); o_u(chip_ok[c]); o_end(); return; }
		err("chip nrf24|cc2500|a7105|cyrf6936"); return;
	}
	if (!strcmp(w[0], "preset") && n == 2) {
		if (!strcmp(w[1], "nrf250k")) { rate = 250000; dev_hz = 127000; bw_hz = 464000; }
		else if (!strcmp(w[1], "nrf1m")) { rate = 1000000; dev_hz = 160000; bw_hz = 812000; }
		else if (!strcmp(w[1], "nrf2m")) { rate = 2000000; dev_hz = 320000; bw_hz = 812000; }
		else if (!strcmp(w[1], "dsmbind")) {
			if (chip != CYR) { err("preset dsmbind is cyrf6936 only"); return; }
			cyr_bind = 1; ok("preset=dsmbind code=d7a154b15e89ae86 sdr=1 crc=none len=none"); o_end(); return;
		}
		else { err("preset nrf250k|nrf1m|nrf2m|dsmbind"); return; }
		cyr_bind = 0;
		ok("preset="); o_s(w[1]); o_s(" rate="); o_u(rate); o_end(); return;
	}
	if (!strcmp(w[0], "phy") && n >= 2) {
		uint32_t r = num(w[1], &good), d = n > 2 ? num(w[2], &good) : 0, b = n > 3 ? num(w[3], &good) : 0;
		if (!good || !r) { err("phy <bit/s> [deviation Hz] [bandwidth Hz]"); return; }
		rate = r; dev_hz = d ? d : r / 2; bw_hz = b > 1000 ? b : (r >= 300000 ? 812000u : r >= 150000 ? 464000u : r >= 60000 ? 232000u : 102000u);
		ok("rate="); o_u(rate); o_s(" dev="); o_u(dev_hz); o_s(" bw="); o_u(bw_hz); o_end(); return;
	}
	if (!strcmp(w[0], "ch") && n == 2) {
		uint32_t v = num(w[1], &good);
		if (!good || v > 125) { err("ch 0..125"); return; }
		ch = (uint8_t)v; ok("ch="); o_u(ch); o_s(" freq="); o_u(2400u + ch); o_end(); return;
	}
	if (!strcmp(w[0], "chplan") && n == 3) {
		if (strcmp(w[1], "2400000000") || strcmp(w[2], "1000000")) { err("chplan fixed 2400000000 1000000"); return; }
		ok("chplan base=2400000000 step=1000000"); o_end(); return;
	}
	if (!strcmp(w[0], "sync") && n >= 2) {
		uint8_t i, k = (uint8_t)strlen(w[1]);
		if (n > 2) { err("sync alt unsupported: one correlator"); return; }
		if (!strcmp(w[1], "none")) { sync_bits = 0; memset(sync, 0, sizeof sync); ok("sync=none bits=0"); o_end(); return; }
		if (k % 2 || k < 4 || k > 10) { err("sync 16..40 bits hex"); return; }
		for (i = 0; i < k; i++) if (hexv(w[1][i]) == 0xFF) { err("sync hex"); return; }
		memset(sync, 0, sizeof sync);
		for (i = 0; i < k / 2; i++) sync[i] = (uint8_t)((hexv(w[1][2 * i]) << 4) | hexv(w[1][2 * i + 1]));
		sync_bits = (uint8_t)(k * 4);
		ok("sync="); o_h(sync, (unsigned)(k / 2)); o_s(" bits="); o_u(sync_bits); o_end(); return;
	}
	if (!strcmp(w[0], "rxraw") && n == 3) {
		uint32_t len = num(w[1], &good), t = num(w[2], &good);
		if (!good || !len || len > 64 || t > 120) { err("rxraw <bytes> <-dBm threshold>"); return; }
		if (!sync_bits && chip != CC && !(chip == CYR && cyr_bind)) { err("sync not set (sync none is cc2500 only; cyrf6936 needs preset dsmbind)"); return; }
		raw_len = (uint8_t)len; thr_dbm = (int16_t)(-(int16_t)t);
		e = cfg(1);
		if (e) { stop_all(); err(e); return; }
		mode = M_RAW;
		ok("rxraw len="); o_u(raw_len); o_s(" syncbits="); o_u(chip == CC && sync_bits == 32 && !(sync[0] == sync[2] && sync[1] == sync[3]) ? 16u : sync_bits); o_s(" chip="); o_s(chip_name(chip)); o_s(" ch="); o_u(ch); o_s(" rate="); o_u(rate); o_end(); return;
	}
	if (!strcmp(w[0], "rssiscan") && n == 5) {
		uint32_t a = num(w[1], &good), b = num(w[2], &good), ms = num(w[3], &good), t = num(w[4], &good);
		uint8_t keep = ch;
		if (!good || a > b || b > 125 || !ms || ms > 5000 || t > 120) { err("rssiscan <first> <last> <ms> <-dBm>"); return; }
		ch = (uint8_t)a; e = cfg(0);
		if (!e) { ch = (uint8_t)b; if (chip == CC && b > 85) e = "ch cc2500 0..85"; else if (chip == A71 && b > 84) e = "ch a7105 0..84"; else if (chip == CYR && b > 98) e = "ch cyrf6936 0..98"; }
		ch = keep;
		if (e) { stop_all(); err(e); return; }
		scan_ch = (uint8_t)a; scan_last = (uint8_t)b; scan_ms = ms; thr_dbm = (int16_t)(-(int16_t)t); mode = M_SCAN;
		ok("rssiscan chip="); o_s(chip_name(chip)); o_end(); return;
	}
	if (!strcmp(w[0], "rssitrace") && n >= 3) {
		uint32_t ms = num(w[1], &good), t = num(w[2], &good), g = n > 3 ? num(w[3], &good) : 30;
		if (!good || !ms || ms > 60000 || t > 120) { err("rssitrace <ms> <-dBm> [gap us]"); return; }
		e = cfg(0);
		if (e) { stop_all(); err(e); return; }
		tune(ch);
		thr_dbm = (int16_t)(-(int16_t)t); trace_gap = g < 30 ? 30 : g; in_burst = 0;
		trace_t0 = hal_micros(); t_end = trace_t0 + ms * 1000u; mode = M_TRACE;
		ok("rssitrace chip="); o_s(chip_name(chip)); o_s(" ch="); o_u(ch); o_s(" t0="); o_u(trace_t0); o_end(); return;
	}
	err("unknown or not a receive command");
}

/* ------------------------------------------------------------------ main loop */
static void scan_step(void)
{
	uint32_t t0, n = 0, busy = 0;
	int16_t mx = -128, v;
	tune(scan_ch);
	t0 = hal_micros();
	while (hal_micros() - t0 < scan_ms * 1000u) {
		v = level(); n++;
		if (v > mx) mx = v;
		if (v >= thr_dbm) busy++;
		hal_delay_us(80);
	}
	o_s("@rssi "); o_u(scan_ch); o_c(' '); o_u(2400u + scan_ch); o_s(" busy="); o_u(n ? busy * 1000u / n : 0); o_s("/1000 max="); o_i(mx);
	o_s(level_flag()); o_end();
	if (scan_ch++ >= scan_last) { stop_all(); o_s("@end rssiscan"); o_end(); }
}

static void trace_step(void)
{
	static uint8_t k;
	uint32_t now = hal_micros();
	int16_t v = level();
	if (chip == CC && !++k && (strobe(CC, 0x3D) & 0x70) != 0x10) { strobe(CC, 0x36); strobe(CC, 0x3A); strobe(CC, 0x34); }
	if (v >= thr_dbm) {
		if (!in_burst) { in_burst = 1; burst_t0 = now; burst_max = v; }
		if (v > burst_max) burst_max = v;
		burst_last = now;
	} else if (in_burst && now - burst_last > trace_gap) {
		o_s("@burst "); o_u(burst_t0 - trace_t0); o_c(' '); o_u(burst_last - burst_t0); o_s(" max="); o_i(burst_max); o_s(level_flag()); o_end();
		in_burst = 0;
	}
	if ((int32_t)(now - t_end) >= 0) { stop_all(); o_s("@end rssitrace"); o_end(); }
}

void hdrx_init(void)
{
	uint8_t c;
	hal_cyrf_reset(0);
	for (c = 0; c < HDRX_NCHIP; c++) hal_cs(c, 1);
	hal_delay_us(50000);
	for (c = 0; c < HDRX_NCHIP; c++) { chip_ok[c] = probe(c); if (chip_ok[c]) idle_chip(c); }
	mode = M_IDLE;
	o_s("# hdng-rx ready fw=" HDRX_VERSION " tx=never"); o_end();
}

void hdrx_poll(void)
{
	int c;
	while ((c = hal_getc()) >= 0) {
		if (c == '\r') continue;
		if (c == '\n') { line[line_n] = 0; line_n = 0; command(line); }
		else if (line_n < sizeof line - 1) line[line_n++] = (char)c;
		else { line_n = 0; err("line too long"); }
	}
	switch (mode) {
	case M_RAW:   if (chip == NRF) nrf_poll(); else if (chip == CC) cc_poll(); else if (chip == A71) a71_poll(); else cyr_poll(); break;
	case M_SCAN:  scan_step(); break;
	case M_TRACE: trace_step(); break;
	default: break;
	}
}
