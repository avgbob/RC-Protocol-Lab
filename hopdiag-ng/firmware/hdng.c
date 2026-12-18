/*
 HOPDIAG-NG engine (Phase 1). See hdng.h for the model and the real-time rules.
 GPL-3.0.
*/
#include "hdng.h"
#include <string.h>

/* MultiProtocol constants used by the stick and switch operations (Multiprotocol.h) */
#define MPM_CHANNEL_MIN_COMMAND 409
#define MPM_CHANNEL_SWITCH      1106
#define MPM_CHANNEL_MAX_COMMAND 1639
static const uint16_t thr_tab[3] = { MPM_CHANNEL_MIN_COMMAND, MPM_CHANNEL_SWITCH, MPM_CHANNEL_MAX_COMMAND };

/* ================================================================ CRC-32 (profile blob integrity) */
uint32_t hd_crc32(const uint8_t *d, uint16_t n)
{
	uint32_t c = 0xFFFFFFFFu;
	while(n--)
	{
		c ^= *d++;
		for(uint8_t k = 0; k < 8; k++)
			c = (c >> 1) ^ (0xEDB88320u & (0u - (c & 1u)));
	}
	return ~c;
}

/* ================================================================ profile decoding and validation
 Blob layout (format 1, little-endian), see docs/PROFILE_FORMAT.md:
   0  u32 magic "HDNP"   4 u8 format   5 u8 flags   6 u16 total length   8 u32 CRC-32 of bytes 12..end
  12  char id[16]
  28  u8 nhops, nstates, nprog, ntab, motor_lo, motor_hi, safe_value, init_prog, abort_prog, rsv  u16 abort_period
  40  u8 family  u32 required capabilities  u8 rsv[3]
  48  u8 reg_init[64]
 112  crc configs 4 x 4
 128  per table: u8 len, then len bytes                (ntab tables)
      per program: u8 ninstr, then 4*ninstr bytes      (nprog programs)
      per state: 20 bytes (kind flags prog prog2 next alt len spare d1 d2 d3 period)   (nstates states)
*/
static uint16_t rd16(const uint8_t *b) { return (uint16_t)(b[0] | (b[1] << 8)); }
static uint32_t rd32(const uint8_t *b) { return (uint32_t)b[0] | ((uint32_t)b[1] << 8) | ((uint32_t)b[2] << 16) | ((uint32_t)b[3] << 24); }

static int check_prog(const hd_profile_t *p, uint8_t id)
{
	const uint16_t n = p->prog_len[id];
	const hd_ins_t *c = p->prog[id];
	for(uint16_t i = 0; i < n; i++)
	{
		const hd_ins_t *x = &c[i];
		if(x->op >= OP_COUNT) return HD_E_OPCODE;
		switch(x->op)
		{
			case OP_LDI: case OP_DEC: case OP_ISRX:
				if(x->a >= HD_NREG) return HD_E_REG;
				break;
			case OP_MOV: case OP_ADDI: case OP_ANDI: case OP_ORI: case OP_XORI: case OP_SHLI: case OP_SHRI:
			case OP_CMPEQI: case OP_CMPLTI: case OP_CMPGEI: case OP_MULI:
				if(x->a >= HD_NREG || x->b >= HD_NREG) return HD_E_REG;
				if((x->op == OP_SHLI || x->op == OP_SHRI) && x->c > 7) return HD_E_LIMIT;
				break;
			case OP_MODI:
				if(x->a >= HD_NREG || x->b >= HD_NREG) return HD_E_REG;
				if(x->c == 0) return HD_E_LIMIT;
				break;
			case OP_ADD: case OP_AND: case OP_OR: case OP_XOR: case OP_CMOV: case OP_CMPEQ: case OP_SUB:
				if(x->a >= HD_NREG || x->b >= HD_NREG || x->c >= HD_NREG) return HD_E_REG;
				break;
			case OP_LUT:
				if(x->a >= HD_NREG || x->b >= HD_NREG) return HD_E_REG;
				if(x->c >= p->ntab) return HD_E_TABLE;
				break;
			case OP_CH8: case OP_CHPOS: case OP_SWB:
				if(x->a >= HD_NREG || x->b > 15) return HD_E_LIMIT;
				break;
			case OP_CHGT:
				if(x->a >= HD_NREG || x->b > 15 || x->c > 2) return HD_E_LIMIT;
				break;
			case OP_STB:
				if(x->a >= HD_MAX_PAYLOAD || x->b >= HD_NREG) return HD_E_PAYLOAD;
				break;
			case OP_STBI:
				if(x->a >= HD_MAX_PAYLOAD) return HD_E_PAYLOAD;
				break;
			case OP_CRC8:
				if(x->a >= HD_NREG || x->b + (x->c & 15) > HD_NREG || (x->c >> 4) > 3) return HD_E_REG;
				break;
			case OP_SKIPZ: case OP_SKIPNZ:
				if(x->a >= HD_NREG) return HD_E_REG;
				/* forward only, inside the program */
				if(x->b == 0 || i + 1u + x->b > n) return HD_E_SKIP;
				break;
			case OP_HOPS:
				if(x->a >= HD_NREG || x->b >= HD_NREG) return HD_E_REG;
				if(x->c + 1u >= p->ntab) return HD_E_TABLE;
				break;
			case OP_RXB:
				if(x->a >= HD_NREG || x->b >= HD_MAX_PAYLOAD) return HD_E_PAYLOAD;
				break;
			case OP_RFSETUP:
				if(x->b == 0 || x->a + x->b > HD_NREG) return HD_E_REG;
				break;
			case OP_ADDRTX:
				if(x->b == 0 || x->b > 8 || x->a + x->b > HD_NREG) return HD_E_REG;
				break;
			case OP_ADDRRX:
				if(x->c == 0 || x->c > 8 || x->a + x->c > HD_NREG || x->b > HD_MAX_PAYLOAD) return HD_E_REG;
				break;
			case OP_RFCH:
				if(x->a >= HD_NREG) return HD_E_REG;
				break;
			case OP_MODE:
				if(x->a > 2) return HD_E_LIMIT;
				break;
			case OP_RXREAD:
				if(x->a > HD_MAX_PAYLOAD || x->b > 1) return HD_E_PAYLOAD;
				break;
			case OP_DECBC:
				if(x->a >= HD_NREG) return HD_E_REG;
				break;
			case OP_GOTO:
				if(x->a >= p->nstates) return HD_E_STATE;
				break;
			case OP_CALL:
				if(x->a >= p->nprog || x->a == id) return HD_E_PROGREF;
				{	const hd_ins_t *cc = p->prog[x->a];
					for(uint16_t j = 0; j < p->prog_len[x->a]; j++) if(cc[j].op == OP_CALL) return HD_E_PROGREF; }
				break;
			case OP_DELAY:
				{ const uint16_t d = (uint16_t)(x->b | (x->c << 8)); if(d < HD_DELAY_MIN || d > HD_DELAY_MAX) return HD_E_DELAY; } break;
			default: break;
		}
	}
	return HD_OK;
}

int hd_profile_decode(hd_profile_t *p, const uint8_t *b, uint16_t len, const hd_rf_t *rf)
{
	const uint32_t caps = rf->caps;
	if(len < 128 || len > HD_PROFILE_MAX) return HD_E_LENGTH;
	if(rd32(b) != HD_PROFILE_MAGIC) return HD_E_MAGIC;
	if(b[4] != HD_PROFILE_FORMAT) return HD_E_FORMAT;
	if(rd16(b + 6) != len) return HD_E_LENGTH;
	if(hd_crc32(b + 12, (uint16_t)(len - 12)) != rd32(b + 8)) return HD_E_CRC;
	memset(p, 0, sizeof *p);
	p->blob_crc = rd32(b + 8);
	memcpy(p->id, b + 12, 16); p->id[15] = 0;
	p->nhops = b[28]; p->nstates = b[29]; p->nprog = b[30]; p->ntab = b[31];
	p->motor_mask_lo = (uint8_t)(b[32] | 0x04); p->motor_mask_hi = b[33];    /* throttle is always a motor control */
	p->safe_value = b[34]; p->init_prog = b[35]; p->abort_prog = b[36];
	p->abort_period = rd16(b + 38);
	p->family = b[40]; p->req_caps = rd32(b + 41);
	if(p->family != rf->family) return HD_E_FAMILY;
	if(p->req_caps & ~caps) return HD_E_CAPS;
	if(p->nhops == 0 || p->nhops > HD_MAX_HOPS || p->nstates == 0 || p->nstates > HD_NSTATE || p->nprog > HD_NPROG || p->ntab > HD_NTAB)
		return HD_E_LIMIT;
	if(p->init_prog >= p->nprog) return HD_E_PROGREF;
	if(p->abort_prog != 0xFF && p->abort_prog >= p->nprog) return HD_E_PROGREF;
	if(p->abort_period && (p->abort_period < HD_DELAY_MIN || p->abort_period > HD_DELAY_MAX)) return HD_E_DELAY;
	p->reg_init = b + 48;
	for(uint8_t i = 0; i < 4; i++)
	{	p->crc[i].poly = b[112 + 4 * i]; p->crc[i].init = b[113 + 4 * i]; p->crc[i].xorout = b[114 + 4 * i]; p->crc[i].flags = b[115 + 4 * i]; }
	uint16_t o = 128;
	for(uint8_t t = 0; t < p->ntab; t++)
	{
		if(o + 1 > len) return HD_E_LENGTH;
		const uint8_t n = b[o++];
		if(n == 0 || n > HD_TABLEN || o + n > len) return HD_E_TABLE;
		p->tablen[t] = n; p->tab[t] = b + o; o = (uint16_t)(o + n);
	}
	uint16_t pc = 0;
	for(uint8_t g = 0; g < p->nprog; g++)
	{
		if(o + 1 > len) return HD_E_LENGTH;
		const uint8_t n = b[o++];
		if(n > HD_MAX_PROG || pc + n > HD_MAX_CODE || o + 4u * n > len) return HD_E_LIMIT;
		p->prog[g] = (const hd_ins_t *)(const void *)(b + o); p->prog_len[g] = n;    /* 4-byte records, byte aligned */
		pc = (uint16_t)(pc + n); o = (uint16_t)(o + 4u * n);
	}
	for(uint8_t s = 0; s < p->nstates; s++, o = (uint16_t)(o + 20))
	{
		if(o + 20 > len) return HD_E_LENGTH;
		hd_state_t *t = &p->st[s];
		t->kind = b[o]; t->flags = b[o + 1]; t->prog = b[o + 2]; t->prog2 = b[o + 3];
		t->next = b[o + 4]; t->alt = b[o + 5]; t->len = b[o + 6]; t->spare = b[o + 7];
		t->d1 = rd16(b + o + 8); t->d2 = rd16(b + o + 10); t->d3 = rd16(b + o + 12); t->period = rd16(b + o + 14);
	}
	if(o != len) return HD_E_LENGTH;
	/* semantic validation */
	for(uint8_t g = 0; g < p->nprog; g++) { const int e = check_prog(p, g); if(e) return e; }
	for(uint8_t s = 0; s < p->nstates; s++)
	{
		const hd_state_t *t = &p->st[s];
		if(t->kind < K_SEND || t->kind > K_IDLE) return HD_E_STATE;
		if(t->next >= p->nstates) return HD_E_STATE;
		if(t->alt != 0xFF && t->alt >= p->nstates) return HD_E_STATE;
		if((t->prog != 0xFF && t->prog >= p->nprog) || (t->prog2 != 0xFF && t->prog2 >= p->nprog)) return HD_E_PROGREF;
		if(t->kind == K_SEND && (t->len == 0 || t->len > HD_MAX_PAYLOAD)) return HD_E_PAYLOAD;
		if(t->kind == K_LISTEN && t->len > HD_MAX_PAYLOAD) return HD_E_PAYLOAD;
		const uint16_t d1 = t->d1;
		if(d1 < HD_DELAY_MIN || d1 > HD_DELAY_MAX) return HD_E_DELAY;
		if(t->kind == K_WAIT_TX && (t->d2 < t->d1 || t->d3 < HD_DELAY_MIN || t->d3 > HD_DELAY_MAX || t->alt == 0xFF)) return HD_E_DELAY;
		if((t->kind == K_WAIT_TX || t->kind == K_LISTEN || (t->flags & SF_POLL)) && (t->period < HD_DELAY_MIN || t->period > HD_DELAY_MAX))
			return HD_E_DELAY;
		/* every capability a state uses must be declared by the profile (and so be present in the backend) */
		uint32_t need = 0;
		if(t->flags & SF_VARIANT) need |= CAP_VARIANT1;
		if(t->kind == K_SEND) need |= CAP_TX;
		if(t->kind == K_WAIT_TX) need |= CAP_TX_COMPLETE;
		if(t->kind == K_LISTEN || t->kind == K_RXWIN) need |= CAP_RX;
		if(t->kind == K_RESEND) need |= CAP_RESEND;
		if(need & ~p->req_caps) return HD_E_CAPS;
	}
	return HD_OK;
}

/* ================================================================ safety */
static uint8_t motor_gate(hd_ctx_t *c, uint8_t value)
{
	hd_safety_t *s = &c->safe;
#ifdef HDNG_TRANSPARENT_TEST
	/* host regression only: lets the packet builders be compared byte for byte with the production driver.
	   Rejected by every firmware build (see the #error below). */
	(void)s; return value;
#else
	if(s->init_until_ms && (int32_t)(c->now_ms - s->init_until_ms) < 0)
	{	const uint8_t v = value < s->init_level ? value : s->init_level;
		return v > HD_INIT_CAP ? HD_INIT_CAP : v; }
	s->init_until_ms = 0;
	return c->p->safe_value;
#endif
}
#if defined(HDNG_TRANSPARENT_TEST) && !defined(HDNG_HOST)
#error "HDNG_TRANSPARENT_TEST is a host regression option and must never be built into firmware"
#endif

static uint8_t stick8(hd_ctx_t *c, uint8_t logical)
{
	uint16_t v = 1024;
	if(logical < c->in.nch) v = c->in.ch[c->in.map[logical]];
	v = (uint16_t)(((v << 2) + v) >> 5);                 /* MultiProtocol convert_channel_8b */
	uint8_t r = v <= 32 ? 0 : v >= 288 ? 255 : (uint8_t)(v - 32);
	const uint16_t mm = (uint16_t)(c->p->motor_mask_lo | (c->p->motor_mask_hi << 8));
	if(mm & (1u << logical))
	{	r = motor_gate(c, r);
		if(r != c->p->safe_value) c->safe.motor_nonsafe_sends++; }
	return r;
}

bool hd_motors_off(hd_ctx_t *c) { c->safe.motors_off_ms = c->now_ms ? c->now_ms : 1; return true; }

bool hd_init_window(hd_ctx_t *c, uint8_t level)
{
	hd_safety_t *s = &c->safe;
	const uint8_t thr_logical = 2;
	uint16_t thr = c->in.ch ? c->in.ch[c->in.map[thr_logical]] : 2047;
	const bool confirmed = s->motors_off_ms && (uint32_t)(c->now_ms - s->motors_off_ms) <= HD_ACK_MS;
	if(!confirmed || thr > MPM_CHANNEL_MIN_COMMAND || c->binding)      /* radio throttle must be at minimum, link idle */
	{	s->refused++; return false; }
	s->init_level = level > HD_INIT_CAP ? HD_INIT_CAP : level;
	s->init_until_ms = c->now_ms + HD_INIT_MS;
	if(!s->init_until_ms) s->init_until_ms = 1;
	s->motors_off_ms = 0;                                               /* one confirmation, one window */
	return true;
}

/* ================================================================ program interpreter */
static void set_hops(hd_ctx_t *c, uint8_t row, uint8_t sel, uint8_t t)
{
	const hd_profile_t *p = c->p;
	const uint8_t n = p->nhops;
	for(uint8_t i = 0; i < n; i++)
	{
		const uint16_t pi = (uint16_t)(sel * n + i);
		const uint8_t k = pi < p->tablen[t + 1] ? p->tab[t + 1][pi] : i;
		const uint16_t ci = (uint16_t)(row * n + k);
		c->hop[i] = ci < p->tablen[t] ? p->tab[t][ci] : 0;
	}
	/* frequency ranks (0 = lowest) for the experiment masks */
	for(uint8_t i = 0; i < n; i++)
	{	uint8_t r = 0;
		for(uint8_t j = 0; j < n; j++) if(c->hop[j] < c->hop[i] || (c->hop[j] == c->hop[i] && j < i)) r++;
		c->hop_rank[i] = r; }
	c->R[R_NHOPS] = n;
}

static uint8_t crc8(const hd_crc_t *k, const uint8_t *d, uint8_t n)
{
	uint8_t crc = k->init;
	while(n--)
	{	crc ^= *d++;
		for(uint8_t i = 0; i < 8; i++) crc = (crc & 0x80) ? (uint8_t)((crc << 1) ^ k->poly) : (uint8_t)(crc << 1); }
	return (uint8_t)(crc ^ k->xorout);
}

int hd_run(hd_ctx_t *c, uint8_t g)
{
	const hd_profile_t *p = c->p;
	if(g == 0xFF) return 0;
	const hd_ins_t *x = p->prog[g];
	const hd_ins_t *end = x + p->prog_len[g];
	uint8_t *R = c->R;
	const hd_rf_t *rf = c->rf;
	R[R_BINDING] = c->binding;
	R[R_ZERO] = 0;
	for(; x < end; x++)
	{
		const uint8_t a = x->a, b = x->b, k = x->c;
		if(x->op <= OP_SUB ? (x->op != OP_STB && x->op != OP_STBI && x->op != OP_SKIPZ && x->op != OP_SKIPNZ && x->op != OP_HOPS)
		                   : (x->op == OP_ISRX || x->op == OP_DECBC))
			if(a >= R_V1 && a <= R_RSSI) c->tdirty |= (uint8_t)(1u << (a - R_V1));
		switch(x->op)
		{
			case OP_END: return 0;
			case OP_LDI: R[a] = b; break;
			case OP_MOV: R[a] = R[b]; break;
			case OP_ADD: R[a] = (uint8_t)(R[b] + R[k]); break;
			case OP_ADDI: R[a] = (uint8_t)(R[b] + k); break;
			case OP_SUB: R[a] = (uint8_t)(R[b] - R[k]); break;
			case OP_AND: R[a] = (uint8_t)(R[b] & R[k]); break;
			case OP_ANDI: R[a] = (uint8_t)(R[b] & k); break;
			case OP_OR: R[a] = (uint8_t)(R[b] | R[k]); break;
			case OP_ORI: R[a] = (uint8_t)(R[b] | k); break;
			case OP_XOR: R[a] = (uint8_t)(R[b] ^ R[k]); break;
			case OP_XORI: R[a] = (uint8_t)(R[b] ^ k); break;
			case OP_SHLI: R[a] = (uint8_t)(R[b] << k); break;
			case OP_SHRI: R[a] = (uint8_t)(R[b] >> k); break;
			case OP_MODI: R[a] = (uint8_t)(R[b] % k); break;
			case OP_MULI: R[a] = (uint8_t)(R[b] * k); break;
			case OP_DEC: R[a] = (uint8_t)(R[a] - 1); break;
			case OP_LUT: R[a] = R[b] < p->tablen[k] ? p->tab[k][R[b]] : 0; break;
			case OP_CH8: R[a] = stick8(c, b); break;
			case OP_CHPOS:
			{	const uint16_t v = b < c->in.nch ? c->in.ch[c->in.map[b]] : 1024;
				R[a] = v > MPM_CHANNEL_MAX_COMMAND ? 2 : v > MPM_CHANNEL_MIN_COMMAND ? 1 : 0; break; }
			case OP_SWB: R[a] = (uint8_t)((c->in.aux >> b) & 1); break;
			case OP_CHGT:
			{	const uint16_t v = b < c->in.nch ? c->in.ch[c->in.map[b]] : 1024;
				R[a] = v > thr_tab[k]; break; }
			case OP_CMOV: if(R[b]) R[a] = R[k]; break;
			case OP_STB: c->tx[a] = R[b]; break;
			case OP_STBI: c->tx[a] = b; break;
			case OP_CRC8: R[a] = crc8(&p->crc[k >> 4], &R[b], (uint8_t)(k & 15)); break;
			case OP_SKIPZ: if(!R[a]) x += b; break;
			case OP_SKIPNZ: if(R[a]) x += b; break;
			case OP_CMPEQ: R[a] = R[b] == R[k]; break;
			case OP_CMPEQI: R[a] = R[b] == k; break;
			case OP_CMPLTI: R[a] = R[b] < k; break;
			case OP_CMPGEI: R[a] = R[b] >= k; break;
			case OP_HOPS: set_hops(c, R[a], R[b], k); break;
			case OP_RXB: R[a] = c->rx[b]; break;
			case OP_RFSETUP: rf->setup(&R[a], b); break;
			case OP_ADDRTX: rf->address(0, &R[a], b, 0); break;
			case OP_ADDRRX: rf->address(1, &R[a], k, b); break;
			case OP_RFCH: R[R_RFCH] = R[a]; rf->channel(R[a]); break;
			case OP_MODE: rf->mode(a); break;
			case OP_ISRX: R[a] = rf->rx_ready() ? 1 : 0; break;
			case OP_RXREAD: { const uint8_t n = rf->rx_read(c->rx, a, b); R[R_RXLEN] = n; } break;
			case OP_BINDDONE: c->binding = false; R[R_BINDING] = 0; break;
			case OP_SETBC: c->bind_counter = (uint16_t)(b | (k << 8)); break;
			case OP_DECBC: c->bind_counter--; R[a] = c->bind_counter == 0; break;
			case OP_GOTO: c->next_override = a; break;
			case OP_DELAY: c->delay_override = (uint16_t)(b | (k << 8)); break;
			case OP_ELAPSED: c->elapsed = (uint16_t)(b | (k << 8)); break;
			case OP_CALL: hd_run(c, a); break;                       /* validated: depth 1 */
			case OP_BINDSTART: c->binding = true; R[R_BINDING] = 1; break;
			default: c->stats.prog_faults++; c->fault = x->op; return -1;  /* unreachable after validation */
		}
	}
	return 0;
}

/* ================================================================ instrumentation */
static void record(hd_ctx_t *c, uint8_t flags, uint8_t ch, uint8_t rxlen, uint8_t rx0)
{
	hd_rec_t *r = &c->ring[c->ring_n % HD_RING];
	r->slot = c->slot; r->state = c->state; r->ch = ch; r->flags = flags; r->rxlen = rxlen; r->rx0 = rx0; r->polls = c->polls;
	c->ring_n++;
}

/* ================================================================ experiments */
void hd_mask(hd_ctx_t *c, uint8_t mode, uint8_t ranks, uint16_t slots)
{	c->exp.mask_mode = mode; c->exp.ranks = ranks; c->exp.mask_slots = slots; c->exp.mask_anchor = c->exp.anchor_rank; }
/* gaps are whole milliseconds, as in 3.4.1 (SR gap in ms): the chunking then never produces a callback below
   HD_DELAY_MIN and matches 3.4.1 exactly; a request is rounded down to a whole ms, 0 = none */
void hd_gap(hd_ctx_t *c, uint32_t us) { c->exp.gap_us = us / 1000u * 1000u; }

static bool suppressed(hd_ctx_t *c, uint8_t hop_index)
{
	hd_exp_t *e = &c->exp;
	if(e->mask_mode == MASK_NONE || hop_index >= c->p->nhops) return false;
	const uint8_t r = c->hop_rank[hop_index];
	bool s;
	switch(e->mask_mode)
	{
		case MASK_SUPPRESS_RANKS:  s = (e->ranks >> r) & 1; break;
		case MASK_KEEP_RANKS:      s = !((e->ranks >> r) & 1); break;
		case MASK_SUPPRESS_ANCHOR: s = e->mask_anchor != 0xFF && r == e->mask_anchor; break;   /* single-channel loss */
		case MASK_KEEP_ANCHOR:     s = e->mask_anchor != 0xFF && r != e->mask_anchor; break;   /* retain-one */
		default:                   s = true; break;                                            /* blackout */
	}
	if(e->mask_slots && --e->mask_slots == 0) e->mask_mode = MASK_NONE;
	return s;
}

static void track_reply(hd_ctx_t *c)
{
	/* anchor tracker: rank of the channel of the last send that got a reply, counted over a window of 64 sends */
	hd_exp_t *e = &c->exp;
	uint8_t idx = 0xFF;
	for(uint8_t i = 0; i < c->p->nhops; i++) if(c->hop[i] == c->R[R_RFCH]) { idx = i; break; }
	if(idx == 0xFF) return;
	e->rank_hits[c->hop_rank[idx]]++;
	uint8_t best = 0xFF; uint16_t bn = 0;
	for(uint8_t r = 0; r < c->p->nhops; r++) if(e->rank_hits[r] > bn) { bn = e->rank_hits[r]; best = r; }
	e->anchor_rank = best;
}

/* ================================================================ scheduler */
void hd_init(hd_ctx_t *c, const hd_profile_t *p, const hd_rf_t *rf, bool bind, const uint8_t *id5)
{
	const hd_inputs_t in = c->in; const uint32_t now = c->now_ms; const hd_safety_t safe = c->safe;
	memset(c, 0, sizeof *c);
	c->in = in; c->now_ms = now; c->safe = safe;
	c->p = p; c->rf = rf;
	memcpy(c->R, p->reg_init, HD_NREG);
	if(id5) memcpy(c->R, id5, 5);
	c->R[R_HOPIDX] = 0xFF; c->R[R_RXLEN] = 0xFF; c->cur_hop = 0xFF;
	c->exp.anchor_rank = 0xFF;
	c->binding = bind;
	c->next_override = 0xFF;
	c->running = true;
	hd_run(c, p->init_prog);
	c->state = c->next_override != 0xFF ? c->next_override : 0;
	c->next_override = 0xFF;
}

/* MultiProtocol End_Bind() for protocols that do not end bind themselves: bind_counter is limited to 2. The profile decides
   what that means (autobind: two more bind packets; F35: SF_ABORT states leave acquisition two periods later). */
void hd_bind_end(hd_ctx_t *c) { if(c->bind_counter > 2) c->bind_counter = 2; }

void hd_sync_telemetry(hd_ctx_t *c, uint8_t v1, uint8_t v2, uint8_t lost, uint8_t rssi)
{	c->R[R_V1] = v1; c->R[R_V2] = v2; c->R[R_TLOST] = lost; c->R[R_RSSI] = rssi; }

void hd_take_telemetry(hd_ctx_t *c, hd_telem_t *t)
{
	t->changed = c->tdirty & 0x1B; c->tdirty = 0;
	t->v1 = c->R[R_V1]; t->v2 = c->R[R_V2]; t->lost = c->R[R_TLOST]; t->rssi = c->R[R_RSSI];
	t->link_clr = c->R[R_TCLR]; t->link_set = c->R[R_TSET];
	c->R[R_TCLR] = 0; c->R[R_TSET] = 0;
}

static uint16_t clamp_delay(hd_ctx_t *c, uint32_t d)
{
	if(d < HD_DELAY_MIN) { c->stats.delay_clamps++; return HD_DELAY_MIN; }
	if(d > HD_DELAY_MAX) { c->stats.delay_clamps++; return HD_DELAY_MAX; }
	return (uint16_t)d;
}

static uint16_t remain(uint16_t period, uint16_t elapsed, uint16_t min)
{	return elapsed >= period ? min : (uint16_t)(period - elapsed); }

/* frozen gap (3.4.1 rule): see the call site */
static uint16_t gap_step(hd_ctx_t *c)
{
	const hd_rf_t *rf = c->rf;
	uint32_t ch; bool wake = false;
	if(c->gap_pending)
	{	const uint32_t g = c->gap_pending;
		ch = g > HD_GAP_CHUNK ? (g - HD_GAP_CHUNK < HD_GAP_LAST_MIN ? g - HD_GAP_LAST_MIN : HD_GAP_CHUNK) : g;
		c->gap_pending -= ch;
		if(!c->gap_pending)
		{	if(ch > HD_WAKE_LEAD) { c->gap_wake = HD_WAKE_LEAD; ch -= HD_WAKE_LEAD; }
			else wake = true; } }
	else { ch = c->gap_wake; c->gap_wake = 0; wake = true; }
	if(wake && rf->wake && (rf->caps & CAP_WAKE)) rf->wake();
	return clamp_delay(c, ch);
}

uint16_t hd_callback(hd_ctx_t *c)
{
	const hd_profile_t *p = c->p;
	const hd_rf_t *rf = c->rf;
	const hd_state_t *s = &p->st[c->state];
	uint8_t next = s->next;
	uint32_t delay = s->d1;
	c->next_override = 0xFF;
	c->delay_override = 0;

	/* frozen gap (3.4.1 rule): schedule frozen, radio off, returned in chunks of at most 30 ms, no chunk but the wake
	   chunk below HD_GAP_LAST_MIN; the last HD_WAKE_LEAD us are a separate chunk in which the radio is powered up
	   without transmitting (CAP_WAKE), so the first resumed packet is not late. A gap shorter than the lead is one
	   wake chunk. */
	if(c->gap_pending || c->gap_wake) return gap_step(c);

	/* acquisition stopped by the radio (hd_bind_end changed the 0xFFFF bind counter): same rule as the F35 driver */
	if((s->flags & SF_ABORT) && c->bind_counter != 0xFFFF)
	{
		rf->mode(0);
		if(c->bind_counter <= 1)
		{	c->bind_counter = 0; c->stats.aborts++;
			hd_run(c, p->abort_prog);
			if(c->next_override != 0xFF) c->state = c->next_override; }
		else c->bind_counter--;
		return clamp_delay(c, p->abort_period);
	}

	switch(s->kind)
	{
		case K_SEND:
		{
			c->R[R_HOPIDX] = 0xFF;
			if((s->flags & SF_MASKABLE) && c->exp.gap_us && c->R[R_TOURPOS] == 0 && !c->binding)
			{	/* frozen gap starts here, before this tour's first send; the send runs when the gap is over */
				c->gap_pending = c->exp.gap_us < HD_DELAY_MIN ? HD_DELAY_MIN : c->exp.gap_us; c->exp.gap_us = 0;
				c->stats.gaps++;
				rf->mode(0); record(c, RF_GAP, c->R[R_RFCH], 0xFF, 0);
				return gap_step(c);
			}
			hd_run(c, s->prog);
			uint8_t flags = c->binding ? RF_BIND : 0;
			const uint8_t hi = c->R[R_HOPIDX];
			if(hi != 0xFF && hi < p->nhops)
			{	c->cur_hop = hi; c->R[R_RFCH] = c->hop[hi]; rf->channel(c->hop[hi]); }
			const bool sup = (s->flags & SF_MASKABLE) && !c->binding && suppressed(c, c->cur_hop);
			c->slot++;
			c->stats.sends++;
			if(sup)
			{	c->stats.suppressed++; flags |= RF_SUPPRESSED;
				hd_run(c, s->prog2);
				record(c, flags, c->R[R_RFCH], 0xFF, 0);
				c->elapsed = 0;
				next = s->alt != 0xFF ? s->alt : s->next;
				delay = s->period ? s->period : s->d1;
				break; }
			rf->power();
			rf->mode(1);
			rf->send(c->tx, s->len, (uint8_t)(s->flags & SF_VARIANT));
			flags |= RF_TX;
			hd_run(c, s->prog2);
			c->polls = 0;
			record(c, flags, c->R[R_RFCH], 0xFF, 0);
			if(s->flags & SF_POLL) c->elapsed = s->d1;
			break;
		}
		case K_WAIT_TX:
		{
			if(!rf->tx_done())
			{
				if(c->elapsed < s->d2)
				{	uint16_t poll = s->d1;
					if((s->flags & SF_CLAMP) && poll > s->d2 - c->elapsed) poll = (uint16_t)(s->d2 - c->elapsed);
					c->elapsed = (uint16_t)(c->elapsed + poll); c->polls++;
					return clamp_delay(c, poll); }
				c->stats.tx_timeouts++;
				if(c->ring_n) c->ring[(c->ring_n - 1) % HD_RING].flags |= RF_TXTO;
				next = s->alt;
				delay = remain(s->period, c->elapsed, HD_DELAY_MIN);
				break;
			}
			rf->mode(2);
			c->elapsed = (uint16_t)(c->elapsed + s->d3);
			delay = s->d3;
			break;
		}
		case K_LISTEN:
		{
			c->R[R_RXLEN] = 0xFF; c->R[R_TEVENT] = 0;
			if(rf->rx_ready())
			{	c->R[R_RXLEN] = rf->rx_read(c->rx, s->len, (uint8_t)(s->flags & SF_VARIANT)); }
			hd_run(c, s->prog);
			rf->mode(0);
			if(c->R[R_RXLEN] != 0xFF)
			{	c->stats.replies++;
				if(c->ring_n) { hd_rec_t *r = &c->ring[(c->ring_n - 1) % HD_RING]; r->flags |= RF_REPLY; r->rxlen = c->R[R_RXLEN]; r->rx0 = c->rx[0]; }
				if(!c->binding) track_reply(c); }
			if((c->R[R_TEVENT] & 1) && s->alt != 0xFF)
			{	c->stats.acks++; next = s->alt; delay = s->d2; break; }
			delay = remain(s->period, c->elapsed, s->d1);
			break;
		}
		case K_RESEND: rf->resend(); hd_run(c, s->prog); break;
		case K_RXWIN:
			hd_run(c, s->prog);
			rf->mode(0);
			if(s->flags & SF_RXON) rf->mode(2);
			break;
		default: hd_run(c, s->prog); break;
	}
	if(c->next_override != 0xFF) next = c->next_override;
	if(c->delay_override) delay = c->delay_override;
	c->state = next;
	return clamp_delay(c, delay);
}
