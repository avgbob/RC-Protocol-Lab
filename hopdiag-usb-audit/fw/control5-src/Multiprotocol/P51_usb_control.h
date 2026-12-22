/*
 P51 optional USB control, protocol 1 (bench only; NOT for flight).

 Dependency-free core: the SGF22 glue (P51_USB_CONTROL in SGF22_nrf24l01.ino) and the PC harness
 (hopdiag-usb-audit/harness) compile this same file. It never touches the radio, the channels or the scheduler.
 Its only effect on RF is to set S.restart_req, on which the glue raises the existing protocol restart (the path an EdgeTX receiver-number change
 takes) and to supply the preset index that F35_initialize_identity uses, which the transmitter always overrides.

 The includer defines, before including this file:
   uint32_t p51ctl_now_ms();                  milliseconds
   uint8_t  p51ctl_option();                  EdgeTX option value
   uint8_t  p51ctl_edgetx_preset();           RX_num
   bool     p51ctl_binding();                 a bind is in progress
   bool     p51ctl_bind_requested();          e2: ... only because control raised the flag; no restart has acted on it yet
   bool     p51ctl_host_present();            USB host attached
   int      p51ctl_discard_byte();            next USB byte even with no host attached, or -1 (stale input, c2)
   bool     p51ctl_in_scope();                the radio selected SGF22 subtype F35, the only protocol whose restart
                                              consults the presets (c2: IV-F002)
   int      p51ctl_read_byte();               next USB byte, or -1 when none
   bool     p51ctl_preset_row(uint8_t i, uint8_t row[7]);   R2 preset table row, false if out of range
   uint16_t p51ctl_epoch();                   logger epoch
   uint32_t p51ctl_usb_generation();          connection generation (c3x latch; c4: also every USB bus reset)
   uint32_t p51ctl_stale_left();              bytes of an earlier connection still to discard (c3x)
   void     p51ctl_note_absent();             the loop observed no host (c3x r3)
   uint32_t p51ctl_rx_pending();              bytes in the USB receive ring now (c4: APPLY input snapshot)
   bool     p51ctl_autobind();                the radio's model has autobind set (c4, R-04)
   P51CTL_FW_ID                               firmware identity string

 c4 (USBCTL3, CONTROL_PROTOCOL.md §3.2) changes the core in four places only:
   * APPLY STAGES the preset. The stage is released (restart_req) by release() at the end of the poll in which every
     byte that was in the receive ring when APPLY executed has been consumed and the line holding the last of them
     has ended (R-01 commit point; the commit point itself is the Update_All() that consumes the restart).
   * Replies go to a FIFO output queue (OUTQ bytes); input is read while earlier replies are still being sent, as long
     as the queue can hold one more reply. Cancellation is therefore independent of reply transmission progress.
   * Revocation clears a stage; tick() also revokes on a bind in progress and on autobind (R-04). ARM is refused with
     AUTOBIND while the radio's model has autobind set.
   * STATUS reports the stage (stg=).

 e1 (Milestone E, milestone-e/RUNTIME_CONFIGURATION_CONTRACT.md) adds, on top of c4 r2 and inside the same transaction:
   * a runtime CANDIDATE (configuration index CUSTOM): SET id/from/a0/crc/row/ord/hop/a1/grid/lis/cold/rc, validated by
     VALIDATE, staged and committed exactly like a preset;
   * a bounded COMPUTER-INITIATED BIND: APPLY <h> BIND <s>. The commit restart raised by control runs the bind path with
     the candidate; a restart that control did not raise (a radio bind) still revokes and runs the EdgeTX identity;
   * CFG: the effective configuration captured from the firmware variables at the last F35 restart, with a digest.
*/
#ifndef P51_USB_CONTROL_H
#define P51_USB_CONTROL_H
#include <stdint.h>
#include <string.h>
#include <stdio.h>

namespace p51ctl {

static const uint8_t  PROTO = 1;
static const uint8_t  OPTION_PERMIT = 2;      // EdgeTX option value that permits control (0 log, 1 no log: unchanged)
static const uint16_t LEASE_MAX_S = 120;
static const uint16_t LINK_MS = 2000;         // no valid line for this long while armed: revoke
static const uint8_t  NPRESET = 10;           // RX00..RX09
static const uint8_t  NOSEL = 0xFF;
static const uint8_t  LINE_MAX = 63;          // characters per command line
static const uint8_t  READ_MAX = 64;          // bytes read per poll
static const uint16_t OUTQ = 384;             // c4: output queue (whole replies, FIFO)
static const uint8_t  OUT_LINE = 176;         // c4: largest reply; a line is read only when this much queue is free
static const uint8_t  CUSTOM = 0xFE;          // e1: configuration index of the runtime candidate
static const uint8_t  BIND_S_MAX = 30;        // e1: longest computer-initiated bind window (s)
static const uint8_t  HOP_MAX = 83;           // e1: highest channel (2483 MHz)
enum Ov : uint8_t { OV_CRC = 1, OV_ROW = 2, OV_ORD = 4, OV_HOP = 8, OV_A0 = 16 };
enum Fl : uint8_t { FL_GRID = 1, FL_LIS = 2, FL_COLD = 4, FL_RC = 8 };
// e1 runtime candidate. Bytes id..fl are hashed in this order (contract §2); unused override fields are kept 0.
struct Cand { uint8_t id[3], a0, ov, crc, row, ord, hop[4], a1, fl; bool has_id; };
// e1 effective configuration, captured by the glue from the variables F35_initialize_identity set
struct Eff { bool valid; uint8_t src, ad[5], hop[4], a1, fl, ov, bd, row, ord; uint16_t epoch; uint32_t dg; };

enum Why : uint8_t { W_NONE = 0, W_STOP, W_DISARM, W_HELLO, W_LEASE, W_LINK, W_OPTION, W_USB, W_TX, W_BIND, W_SCOPE, W_AUTOBIND, W_NWHY };
static const char *const WHY[] = { "NONE", "STOP", "DISARM", "HELLO", "LEASE", "LINK", "OPTION", "USB", "TX", "BIND", "SCOPE", "AUTOBIND" };

struct State {
	// authorisation
	bool armed; uint32_t lease_end, last_rx; char nonce[9]; uint8_t armed_tx;
	// configuration
	uint8_t requested, pending, override_, active;      // NOSEL = not set
	uint32_t pending_hash;
	bool restart_req;
	// c4 commit point: staged preset and the input position that must be reached before it is released
	uint8_t staged; uint32_t snap_end; uint32_t releases;
	// e1: candidates at each stage of the transaction (used when the matching index is CUSTOM)
	Cand req_c, pend_c, stg_c, ovr_c, act_c;
	// e1: computer-initiated bind: requested with APPLY, carried to the override, consumed by the bind restart
	bool stg_bind, ovr_bind, ctl_binding, end_bind_req; uint8_t stg_bind_s, ovr_bind_s; uint32_t bind_until;
	Eff eff;
	bool snap_ended;   // c4 r3 (RA-02): the line holding the snapshot's last byte has ended (or was rejected as overlong)
	// identity
	uint16_t session;
	// duplicate memory (c2, IV-F003): the code and verdict of the last state-changing command; a retransmission is
	// answered with that code plus ";rep=1" and the CURRENT exp/cfg/s/e fields. Read-only verbs are re-executed.
	bool have_last; uint16_t last_seq; uint32_t last_hash; bool last_ok; char last_code[48];
	char code[48]; bool code_ok;                        // code and verdict of the reply formatted most recently
	char fmt[OUT_LINE];                                 // c4: one reply is formatted here, then queued
	// reconnect (c2, IV-F012): input left in the CDC ring while no host is attached is discarded, never executed
	uint32_t flushed;
	// c3x: USB connection latch (p51ctl_usb_generation, p51ctl_stale_left): new connection => stale input discarded
	// exactly, ownership revoked, and every command except HELLO/PING/CAPS/VERBS/STATUS/STOP refused until HELLO
	uint32_t usb_gen, reconnects; bool need_hello;
	// intake
	char in[LINE_MAX + 1]; uint8_t in_len; bool in_over;
	// output: c4 FIFO queue of whole replies, independent of the logger ring and of epoch changes. Bytes
	// [out_pos, out_len) are still to be sent; a reply is appended only when OUT_LINE bytes are free.
	char out[OUTQ]; uint16_t out_len, out_pos; uint32_t formatted, out_full;
	uint8_t note;                                       // unsolicited revocation still to report
	// counters (readable by the harness and in STATUS)
	uint32_t lines, rejects, revokes, polls, bytes_in, max_bytes_poll;
};
static State S;

static uint32_t fnv(const uint8_t *p, uint8_t n, uint32_t h = 2166136261u)
{	for(uint8_t i = 0; i < n; i++) { h ^= p[i]; h *= 16777619u; } return h; }

// Configuration hash: FNV-1a 32 over PROTO, preset index and the 7-byte preset row, as 8 lowercase hex digits.
static uint32_t cfg_hash(uint8_t idx)
{	uint8_t b[9] = { PROTO, idx, 0, 0, 0, 0, 0, 0, 0 };
	if(idx >= NPRESET || !p51ctl_preset_row(idx, b + 2)) return 0;
	return fnv(b, 9); }

static uint32_t cand_hash(const Cand &c)
{	uint8_t b[16] = { PROTO, CUSTOM, c.id[0], c.id[1], c.id[2], c.a0, c.ov, c.crc, c.row, c.ord, c.hop[0], c.hop[1], c.hop[2], c.hop[3], c.a1, c.fl };
	return fnv(b, 16); }
static uint32_t any_hash(uint8_t idx) { return idx == CUSTOM ? cand_hash(S.act_c) : cfg_hash(idx); }

static void init()
{	memset(&S, 0, sizeof S);
	S.requested = S.pending = S.override_ = S.staged = NOSEL; S.active = NOSEL; }

static const Cand &active_cand() { return S.act_c; }

// c4 r3 (RA-04, cost). Formatting the reply frame with newlib's snprintf() took about 6,500 instructions per reply, and
// strncpy() pads to the full size. These write the same characters directly. Out appends up to cap characters.
static void copy_str(char *d, const char *s, uint8_t cap)
{	while(--cap && *s) *d++ = *s++;
	*d = 0; }
struct Out { char *o; int n, cap; };
static void put(Out &w, const char *s) { while(*s && w.n < w.cap) w.o[w.n++] = *s++; }
static void put_dec(Out &w, uint32_t v)
{	char b[11]; uint8_t i = 10; b[10] = 0;
	do { const uint32_t q = v / 10; b[--i] = (char)('0' + (v - q * 10)); v = q; } while(v);
	put(w, b + i); }
static void put_hex8(Out &w, uint32_t v)
{	char b[9]; b[8] = 0;
	for(uint8_t i = 8; i--; v >>= 4) b[i] = "0123456789abcdef"[v & 15];
	put(w, b); }
static const char UHEX[] = "0123456789ABCDEF";
static void put_hex2(Out &w, uint8_t v) { const char b[3] = { UHEX[v >> 4], UHEX[v & 15], 0 }; put(w, b); }   // e2: CFG

static uint16_t out_free() { return OUTQ - (S.out_len - S.out_pos); }

static uint8_t effective() { return S.override_ != NOSEL ? S.override_ : p51ctl_edgetx_preset(); }

// Called from F35_initialize_identity (protocol init). The transmitter always wins: a bind or a different
// EdgeTX receiver number than at ARM time cancels the override before it is used.
// e1: ctl_bind = this restart was raised by control for a computer-initiated bind of the override. Any other bind is
// the radio's: it cancels the override exactly as in c4, and the EdgeTX identity runs.
static uint8_t init_preset(uint8_t edgetx, bool binding, bool ctl_bind = false, uint32_t now = 0)
{	uint8_t p = edgetx; bool ours = false;
	if(S.override_ != NOSEL)
	{	if((binding && !(ctl_bind && S.ovr_bind)) || edgetx != S.armed_tx || !S.armed) { S.note = binding ? W_BIND : edgetx != S.armed_tx ? W_TX : W_DISARM;
			S.override_ = NOSEL; S.armed = false; S.requested = S.pending = S.staged = NOSEL; S.ovr_bind = S.stg_bind = false; S.revokes++; }
		else
		{	p = S.override_; if(p == CUSTOM) S.act_c = S.ovr_c;
			if(binding) { ours = true; S.ctl_binding = true; S.bind_until = now + S.ovr_bind_s * 1000u; S.ovr_bind = false; } } }
	if(!ours) S.ctl_binding = false;
	S.eff.bd = binding ? (ours ? 1 : 2) : 0;
	S.active = p; S.restart_req = false;
	return p; }

static void put_preset(char *d, uint8_t p) { if(p == NOSEL) { d[0] = d[1] = '-'; } else if(p == CUSTOM) { d[0] = 'C'; d[1] = 'U'; } else { d[0] = '0' + p / 10; d[1] = '0' + p % 10; } d[2] = 0; }

// One output line: "Z,<seq>,OK|ERR,<code>,fw=..,exp=RXnn,cfg=xxxxxxxx,s=..,e=..*XX\n"
static void ack(uint16_t seq, bool ok, const char *code)
{	if(code != S.code) { copy_str(S.code, code, sizeof S.code); }
	S.code_ok = ok;
	const uint8_t a = S.active != NOSEL ? S.active : p51ctl_edgetx_preset();
	char rx[3]; put_preset(rx, a);
	char *const o = S.fmt;
	Out w = { o, 0, (int)sizeof S.fmt - 6 };              // room for "*XX\n"; longer text is cut, as before
	put(w, "Z,"); put_dec(w, seq); put(w, ok ? ",OK," : ",ERR,"); put(w, code); put(w, ",fw=" P51CTL_FW_ID ",exp=RX"); put(w, rx);
	put(w, ",cfg="); put_hex8(w, any_hash(a)); put(w, ",s="); put_dec(w, S.session); put(w, ",e="); put_dec(w, p51ctl_epoch());
	int n = w.n;
	uint8_t x = 0; for(int i = 0; i < n; i++) x ^= (uint8_t)o[i];
	static const char hx[] = "0123456789ABCDEF";
	o[n++] = '*'; o[n++] = hx[x >> 4]; o[n++] = hx[x & 15]; o[n++] = '\n';
	if(S.out_pos) { memmove(S.out, S.out + S.out_pos, S.out_len - S.out_pos); S.out_len -= S.out_pos; S.out_pos = 0; }
	if(S.out_len + n <= OUTQ) { memcpy(S.out + S.out_len, o, n); S.out_len += n; S.formatted++; }
	else S.out_full++;                                   // unreachable: every caller checks out_free() >= OUT_LINE first
	if(!ok) S.rejects++; }

static void revoke(Why w)
{	const bool had = S.armed || S.requested != NOSEL || S.pending != NOSEL || S.override_ != NOSEL || S.staged != NOSEL;
	S.armed = false; S.requested = S.pending = S.staged = NOSEL; S.nonce[0] = 0;   // c4: a stage is cancelled, never released
	S.stg_bind = S.ovr_bind = false;
	if(S.ctl_binding) S.end_bind_req = true;            // e1: our own bind ends (the glue stops acquisition), then the revert follows
	if(S.override_ != NOSEL) { S.override_ = NOSEL; S.restart_req = S.active != NOSEL && S.active != p51ctl_edgetx_preset(); }   // revert only if the computer preset is running
	if(had) { S.revokes++; if(w != W_STOP && w != W_DISARM && w != W_HELLO) S.note = w; } }

static bool num(const char *t, uint32_t lo, uint32_t hi, uint32_t &v)
{	if(!t || !*t) return false; v = 0;
	for(const char *p = t; *p; p++) { if(*p < '0' || *p > '9' || v > 100000) return false; v = v * 10 + (*p - '0'); }
	return v >= lo && v <= hi; }

static int hexv(char c) { return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1; }
static bool hexn(const char *t, uint8_t n, uint8_t *out)
{	if(!t || strlen(t) != (size_t)(2 * n)) return false;
	for(uint8_t i = 0; i < n; i++) { const int h = hexv(t[2 * i]), l = hexv(t[2 * i + 1]); if(h < 0 || l < 0) return false; out[i] = (uint8_t)(h << 4 | l); }
	return true; }
static void cand_defaults(Cand &c) { memset(&c, 0, sizeof c); c.a0 = 0x55; c.a1 = 14; }

static bool parse_preset(const char *t, uint8_t &p)
{	uint32_t v; if(t[0] == 'R' && t[1] == 'X') t += 2; if(!num(t, 0, NPRESET - 1, v)) return false; p = (uint8_t)v; return true; }

static void status(uint16_t seq)
{	char tx[3], rq[3], pd[3], ac[3], ef[3], sg[3];
	put_preset(tx, p51ctl_edgetx_preset()); put_preset(rq, S.requested); put_preset(pd, S.pending); put_preset(ac, S.active); put_preset(ef, effective());
	put_preset(sg, S.staged);
	const uint32_t now = p51ctl_now_ms();
	const uint32_t left = S.armed && S.lease_end > now ? (S.lease_end - now + 999) / 1000 : 0;
	char d[104];
	snprintf(d, sizeof d, "STATUS;tx=RX%s;req=RX%s;pend=RX%s;act=RX%s;eff=RX%s;arm=%u;lease=%lu;opt=%u;rst=%u;stg=RX%s",
		tx, rq, pd, ac, ef, S.armed ? 1 : 0, (unsigned long)left, (unsigned)p51ctl_option(), S.restart_req ? 1 : 0, sg);
	ack(seq, true, d); }

static bool num(const char *t, uint32_t lo, uint32_t hi, uint32_t &v);
// e1: one candidate field. A field on a requested preset (or nothing) starts a new default candidate.
static void set_field(uint16_t seq, const char *k, const char *v)
{	uint8_t b[4]; uint32_t n;
	const bool fresh = S.requested != CUSTOM;
	Cand c = S.req_c; if(fresh) cand_defaults(c);
	#define K(s) (!strcmp(k, s))
	const bool aut = !strcmp(v, "auto");
	if(K("from"))
	{	uint8_t p, row[7]; if(!parse_preset(v, p) || !p51ctl_preset_row(p, row)) { ack(seq, false, "PRESET_RANGE"); return; }
		cand_defaults(c); c.id[0] = row[0]; c.id[1] = 0; c.id[2] = row[1]; c.has_id = true; c.a1 = row[2];
		c.fl = (row[3] ? FL_LIS : 0) | (row[4] ? FL_GRID : 0) | (row[5] ? FL_RC : 0) | (row[6] ? FL_COLD : 0); }
	else if(K("id")) { if(!hexn(v, 3, b)) { ack(seq, false, "SYNTAX"); return; } memcpy(c.id, b, 3); c.has_id = true; }
	else if(K("a0")) { if(!hexn(v, 1, b)) { ack(seq, false, "SYNTAX"); return; } c.a0 = b[0]; if(b[0] != 0x55) c.ov |= OV_A0; else c.ov &= ~OV_A0; }
	else if(K("crc")) { if(aut) { c.ov &= ~OV_CRC; c.crc = 0; } else { if(!hexn(v, 1, b)) { ack(seq, false, "SYNTAX"); return; } c.crc = b[0]; c.ov |= OV_CRC; } }
	else if(K("row")) { if(aut) { c.ov &= ~OV_ROW; c.row = 0; } else { if(!num(v, 0, 4, n)) { ack(seq, false, "PARAM_RANGE"); return; } c.row = n; c.ov |= OV_ROW; } }
	else if(K("ord")) { if(aut) { c.ov &= ~OV_ORD; c.ord = 0; } else { if(!num(v, 0, 3, n)) { ack(seq, false, "PARAM_RANGE"); return; } c.ord = n; c.ov |= OV_ORD; } }
	else if(K("hop")) { if(aut) { c.ov &= ~OV_HOP; memset(c.hop, 0, 4); }
		else { if(!hexn(v, 4, b)) { ack(seq, false, "SYNTAX"); return; }
			for(uint8_t i = 0; i < 4; i++) if(b[i] > HOP_MAX) { ack(seq, false, "PARAM_RANGE"); return; }
			memcpy(c.hop, b, 4); c.ov |= OV_HOP; } }
	else if(K("a1")) { if(!num(v, 0, 40, n)) { ack(seq, false, "PARAM_RANGE"); return; } c.a1 = n; }
	else if(K("grid") || K("lis") || K("cold") || K("rc"))
	{	if(!num(v, 0, 1, n)) { ack(seq, false, "PARAM_RANGE"); return; }
		const uint8_t f = K("grid") ? FL_GRID : K("lis") ? FL_LIS : K("cold") ? FL_COLD : FL_RC;
		if(n) c.fl |= f; else c.fl &= ~f; }
	else { ack(seq, false, "UNKNOWN_PARAM"); return; }
	#undef K
	S.req_c = c; S.requested = CUSTOM; S.pending = NOSEL;
	ack(seq, true, "REQUESTED_CU"); }

// e1: whole-candidate rules (contract §2): the same codes as the host's validation
static const char *cand_error(const Cand &c)
{	if(!c.has_id) return "INVALID_NOID";
	const bool rc = c.fl & FL_RC;
	if(rc ? c.a1 != 0 : c.a1 == 0) return "INVALID_A1";
	if(((c.fl & FL_LIS) && (c.fl & FL_COLD)) || (rc && (c.fl & (FL_GRID | FL_LIS | FL_COLD)))) return "INVALID_COMBO";
	if(c.ov & OV_HOP)
		for(uint8_t i = 0; i < 4; i++) { if(c.hop[i] > HOP_MAX) return "INVALID_HOPS"; for(uint8_t j = 0; j < i; j++) if(c.hop[i] == c.hop[j]) return "INVALID_HOPS"; }
	return 0; }

// e1: effective configuration, from the variables F35_initialize_identity set (called by the glue at every F35 restart)
static void note_effective(uint8_t src, const uint8_t ad[5], const uint8_t hop[4], uint8_t row, uint8_t ord, uint8_t a1, uint8_t fl, uint8_t ov, uint16_t epoch)
{	Eff &e = S.eff; e.valid = true; e.src = src; memcpy(e.ad, ad, 5); memcpy(e.hop, hop, 4); e.row = row; e.ord = ord; e.a1 = a1; e.fl = fl; e.ov = ov; e.epoch = epoch;
	uint8_t b[12] = { src, ad[0], ad[1], ad[2], ad[3], ad[4], hop[0], hop[1], hop[2], hop[3], a1, fl };
	e.dg = fnv(b, 12); }

static void cfg(uint16_t seq)
{	const Eff &e = S.eff; char d[112];
	if(!e.valid) { ack(seq, true, "CFG;src=--"); return; }
	char sp[3]; put_preset(sp, e.src);
	// e2 (RA-04, cost): written directly like the reply frame; snprintf() with 17 conversions is several times slower
	Out w = { d, 0, (int)sizeof d - 1 };
	put(w, e.src == CUSTOM ? "CFG;src=" : "CFG;src=RX"); put(w, sp);
	put(w, ";ad="); for(uint8_t i = 0; i < 5; i++) put_hex2(w, e.ad[i]);
	put(w, ";row="); put_dec(w, e.row); put(w, ";ord="); put_dec(w, e.ord);
	put(w, ";hop="); for(uint8_t i = 0; i < 4; i++) put_hex2(w, e.hop[i]);
	put(w, ";a1="); put_dec(w, e.a1); put(w, ";fl="); { const char x[2] = { UHEX[e.fl & 15], 0 }; put(w, x); }
	put(w, ";ov="); put_hex2(w, e.ov); put(w, ";bd="); put_dec(w, e.bd);
	put(w, ";dg="); for(uint8_t i = 4; i--; ) put_hex2(w, (uint8_t)(e.dg >> (8 * i)));
	d[w.n] = 0;
	ack(seq, true, d); }

static void execute(uint16_t seq, char **t, uint8_t nt, uint32_t now)
{	const char *v = t[0];
	#define V(s) (strcmp(v, s) == 0)
	char d[56];                                          // e2: CAPS with bw= has 41 characters
	if(V("PING")) { ack(seq, true, "PING"); return; }
	if(V("CAPS")) { snprintf(d, sizeof d, "CAPS;p=%u;pr=0-%u;lm=%u;lk=%u;cv=1;bw=%u", PROTO, NPRESET - 1, LEASE_MAX_S, LINK_MS, BIND_S_MAX); ack(seq, true, d); return; }
	if(V("VERBS")) { ack(seq, true, "VERBS;HELLO.PING.CAPS.VERBS.STATUS.CFG.STOP.ARM.RENEW.DISARM.SET.VALIDATE.APPLY"); return; }
	if(V("CFG")) { cfg(seq); return; }
	if(V("STATUS")) { status(seq); return; }
	if(V("STOP")) { revoke(W_STOP); ack(seq, true, "STOPPED"); return; }
	if(V("HELLO"))
	{	// c4 r3 (RA-01): optional host nonce, 1-8 characters 0-9 A-Z a-z (ARM's length; letters and digits only because
		// it is echoed inside the reply), so a host can tell its own SESSION reply from a reply formatted for an earlier
		// connection (§3.2.4). A malformed nonce is SYNTAX and HELLO is not executed.
		if(nt > 2) { ack(seq, false, "SYNTAX"); return; }
		if(nt == 2)
		{	const size_t k = strlen(t[1]); bool hex = k >= 1 && k <= 8;
			for(size_t i = 0; hex && i < k; i++) { const char h = t[1][i]; hex = (h >= '0' && h <= '9') || (h >= 'a' && h <= 'z') || (h >= 'A' && h <= 'Z'); }
			if(!hex) { ack(seq, false, "SYNTAX"); return; } }
		revoke(W_HELLO); S.session++; S.need_hello = false;
		if(nt == 2) { snprintf(d, sizeof d, "SESSION;hn=%s", t[1]); ack(seq, true, d); } else ack(seq, true, "SESSION");
		return; }
	if(S.need_hello) { ack(seq, false, "NEED_HELLO"); return; }                          // c3x: new USB connection
	if(V("BIND") || V("LOG") || V("EXP") || V("PARAM")) { ack(seq, false, "UNSUPPORTED"); return; }   // reserved for later protocol versions
	if(p51ctl_option() != OPTION_PERMIT) { ack(seq, false, "OPTION_NOT_PERMIT"); return; }
	if(!p51ctl_in_scope()) { ack(seq, false, "NOT_P51"); return; }                       // c2, IV-F002
	if(V("ARM"))
	{	uint32_t lease;
		if(nt != 4 || strlen(t[1]) < 1 || strlen(t[1]) > 8 || !num(t[2], 0, 100000, lease)) { ack(seq, false, "SYNTAX"); return; }
		if(lease < 1 || lease > LEASE_MAX_S) { ack(seq, false, "LEASE_RANGE"); return; }
		if(!strchr(t[3], 'P') || !strchr(t[3], 'M') || !strchr(t[3], 'R') || !strchr(t[3], 'F')) { ack(seq, false, "PREREQ_MISSING"); return; }
		if(S.armed) { ack(seq, false, "ALREADY_ARMED"); return; }
		if(p51ctl_autobind()) { ack(seq, false, "AUTOBIND"); return; }               // c4, R-04: never arm an autobind model
		if(p51ctl_binding()) { ack(seq, false, "BIND_ACTIVE"); return; }
		S.armed = true; strcpy(S.nonce, t[1]); S.lease_end = now + lease * 1000u; S.armed_tx = p51ctl_edgetx_preset();
		snprintf(d, sizeof d, "ARMED_%lu", (unsigned long)lease); ack(seq, true, d); return; }
	if(V("RENEW"))
	{	uint32_t lease;
		if(!S.armed || nt != 3 || strcmp(t[1], S.nonce) || !num(t[2], 1, LEASE_MAX_S, lease)) { ack(seq, false, "RENEW_REFUSED"); return; }
		S.lease_end = now + lease * 1000u; ack(seq, true, "RENEWED"); return; }
	if(V("DISARM")) { revoke(W_DISARM); ack(seq, true, "DISARMED"); return; }
	if(!S.armed) { ack(seq, false, "NOT_ARMED"); return; }
	if(V("SET"))
	{	uint8_t p;
		if(nt != 3) { ack(seq, false, "SYNTAX"); return; }
		if(!strcmp(t[1], "preset"))
		{	if(!parse_preset(t[2], p)) { ack(seq, false, "PRESET_RANGE"); return; }
			S.requested = p; S.pending = NOSEL; snprintf(d, sizeof d, "REQUESTED_RX%02u", p); ack(seq, true, d); return; }
		set_field(seq, t[1], t[2]); return; }
	if(V("VALIDATE"))
	{	if(S.requested == NOSEL) { ack(seq, false, "NOTHING_TO_VALIDATE"); return; }
		if(S.requested == CUSTOM)
		{	const char *e = cand_error(S.req_c); if(e) { ack(seq, false, e); return; }
			S.pend_c = S.req_c; S.pending = CUSTOM; S.pending_hash = cand_hash(S.pend_c);
			snprintf(d, sizeof d, "PENDING_CU_%08lx", (unsigned long)S.pending_hash); ack(seq, true, d); return; }
		S.pending = S.requested; S.pending_hash = cfg_hash(S.pending);
		snprintf(d, sizeof d, "PENDING_RX%02u_%08lx", S.pending, (unsigned long)S.pending_hash); ack(seq, true, d); return; }
	if(V("APPLY"))
	{	// e1: APPLY <h> [BIND <s>]: BIND asks for a bounded computer-initiated bind of this configuration at its restart
		uint32_t bs = 0;
		if(nt == 4) { if(strcmp(t[2], "BIND") || !num(t[3], 1, BIND_S_MAX, bs)) { ack(seq, false, "SYNTAX"); return; }
			const uint32_t left = S.lease_end > now ? (S.lease_end - now) / 1000 : 0;
			if(bs > left) { ack(seq, false, "BIND_EXCEEDS_LEASE"); return; } }
		if(S.pending == NOSEL || (nt != 2 && nt != 4) || strlen(t[1]) != 8) { ack(seq, false, "APPLY_REFUSED"); return; }
		char h[9]; snprintf(h, sizeof h, "%08lx", (unsigned long)S.pending_hash);
		if(strcmp(h, t[1])) { ack(seq, false, "APPLY_REFUSED"); return; }
		if(p51ctl_binding()) { ack(seq, false, "BIND_ACTIVE"); return; }
		const uint8_t p = S.pending;
		if(nt == 4 && p != CUSTOM) { ack(seq, false, "SYNTAX"); return; }           // e2 (CF-02): only a candidate can be bound by the computer
		S.pending = NOSEL; S.requested = NOSEL;
		// c4 (R-01): stage only. Released by release() once every byte present in the receive ring now has been read
		// and its line has ended; any revocation processed before then cancels it with no restart.
		S.staged = p; S.snap_end = S.bytes_in + p51ctl_rx_pending();
		S.snap_ended = S.snap_end == S.bytes_in;          // c4 r3: an empty snapshot ends with APPLY's own line
		if(p == CUSTOM) S.stg_c = S.pend_c;
		S.stg_bind = bs > 0; S.stg_bind_s = (uint8_t)bs;
		if(p == CUSTOM) { if(bs) snprintf(d, sizeof d, "APPLIED_CU;bind=%lu", (unsigned long)bs); else strcpy(d, "APPLIED_CU"); }
		else { if(bs) snprintf(d, sizeof d, "APPLIED_RX%02u;bind=%lu", p, (unsigned long)bs); else snprintf(d, sizeof d, "APPLIED_RX%02u", p); }
		ack(seq, true, d); return; }
	ack(seq, false, "UNKNOWN_VERB");
	#undef V
}

static void line(uint32_t now)
{	S.lines++;
	char *l = S.in;
	// sequence number first, so every reply can carry it
	uint32_t sq = 0; uint8_t i = 0;
	while(l[i] >= '0' && l[i] <= '9' && i < 6) { sq = sq * 10 + (l[i] - '0'); i++; }
	const uint16_t seq = (i && l[i] == ' ' && sq >= 1 && sq <= 65535) ? (uint16_t)sq : 0;
	char *star = strrchr(l, '*');
	if(!star || strlen(star) != 3) { ack(seq, false, "NO_CHECKSUM"); return; }
	uint8_t x = 0; for(char *p = l; p < star; p++) x ^= (uint8_t)*p;
	static const char hx[] = "0123456789ABCDEF";
	if(star[1] != hx[x >> 4] || star[2] != hx[x & 15]) { ack(seq, false, "BAD_CHECKSUM"); return; }
	*star = 0;
	const uint32_t h = fnv((const uint8_t *)l, (uint8_t)(star - l));
	char *t[6]; uint8_t nt = 0;
	for(char *p = strtok(l, " "); p && nt < 6; p = strtok(0, " ")) t[nt++] = p;
	if(!seq || nt < 2 || nt > 5) { ack(seq, false, "SYNTAX"); return; }
	const bool idem = !strcmp(t[1], "STOP") || !strcmp(t[1], "HELLO");
	const bool readonly = !strcmp(t[1], "PING") || !strcmp(t[1], "STATUS") || !strcmp(t[1], "CAPS") || !strcmp(t[1], "VERBS") || !strcmp(t[1], "CFG");
	if(!idem && S.have_last && seq == S.last_seq)
	{	if(h != S.last_hash) { ack(seq, false, "SEQ_REUSED"); return; }
		if(!readonly)
		{	// retransmission of a state-changing command: not executed again (c2, IV-F003)
			char c[56]; snprintf(c, sizeof c, "%s;rep=1", S.last_code); ack(seq, S.last_ok, c); S.last_rx = now; return; }
		// read-only retransmission: executed again below, so its content is current
	}
	S.last_rx = now;
	execute(seq, t + 1, nt - 1, now);
	S.have_last = true; S.last_seq = seq; S.last_hash = h; S.last_ok = S.code_ok;
	copy_str(S.last_code, S.code, sizeof S.last_code);
	if(!strcmp(t[1], "HELLO")) S.have_last = false;     // new session: the host may restart its sequence numbers
}

// Periodic checks. Loop context only.
static void tick(uint32_t now)
{	const uint32_t g = p51ctl_usb_generation();
	if(g != S.usb_gen)
	{	S.usb_gen = g; S.reconnects++;
		if(S.armed || S.override_ != NOSEL) revoke(W_USB);
		S.in_len = 0; S.in_over = false; S.have_last = false; S.need_hello = true;
		S.out_len = S.out_pos = 0;      // c3x r2: a reply formatted for the earlier connection is never sent to this one
		S.out[S.out_len++] = '\n'; }    // c4 r3 (RA-01): this connection's output starts with LF, so a packet of an
		                                // earlier connection still in the endpoint can never join this one's first line
	if(!p51ctl_host_present())
	{	if(S.armed || S.override_ != NOSEL) revoke(W_USB);
		p51ctl_note_absent(); S.need_hello = true; S.have_last = false;    // c3x r3: an observed absence is a boundary too
		S.in_len = 0; S.in_over = false;
		// c2, IV-F012: bytes in the CDC ring while no host is attached belong to a host that has gone (libmaple clears
		// the ring only on a USB bus reset, not on DTR). Drain them now, at most READ_MAX per call, so a later host's
		// first line arrives into an empty ring and is never discarded.
		for(uint8_t n = 0; n < READ_MAX && p51ctl_discard_byte() >= 0; n++) S.flushed++;
		return; }
	if(p51ctl_option() != OPTION_PERMIT) { if(S.armed || S.override_ != NOSEL || S.requested != NOSEL) revoke(W_OPTION); return; }
	if(!p51ctl_in_scope())                                          // c2, IV-F002: nothing is held or restarted out of scope
	{	S.eff.valid = false;                                            // e1: no effective F35 configuration out of scope
		if(S.armed || S.override_ != NOSEL || S.requested != NOSEL || S.pending != NOSEL) revoke(W_SCOPE);
		S.restart_req = false; return; }
	const bool held = S.armed || S.override_ != NOSEL || S.staged != NOSEL;
	if(held && p51ctl_autobind()) { revoke(W_AUTOBIND); return; }                // c4, R-04: the radio owns autobind models
	if(S.ctl_binding && !p51ctl_binding()) S.ctl_binding = false;              // e1: our bind has ended (flight started)
	if(S.ctl_binding && (int32_t)(now - S.bind_until) >= 0) S.end_bind_req = true;   // e1: bounded window
	// c4: a bind at the radio always wins. e2: the bind flag that control itself has raised for the coming restart is not
	// one (a second service call can run before Update_All acts on it: the bind then revoked itself)
	if(held && p51ctl_binding() && !S.ctl_binding && !p51ctl_bind_requested()) { revoke(W_BIND); return; }
	if(S.armed && p51ctl_edgetx_preset() != S.armed_tx) { revoke(W_TX); return; }
	if(S.armed && (int32_t)(now - S.lease_end) >= 0) { revoke(W_LEASE); return; }
	if(S.armed && now - S.last_rx > LINK_MS) { revoke(W_LINK); return; } }

// c4 (R-01): release a stage once the input snapshot taken at APPLY has been consumed and its last line has ended
// (an overlong line is already rejected, so it counts as ended). Runs at the end of every poll, after tick() and the
// line step, so a revocation processed in the same poll always comes first.
static void release()
{	// c4 r3 (RA-02): only the snapshot's own last line counts. A partial line that arrived after APPLY never holds
	// release back (c4 r2 tested the current line, so with CRLF a later partial line postponed release).
	if(S.staged == NOSEL || (int32_t)(S.bytes_in - S.snap_end) < 0 || !S.snap_ended) return;
	if(p51ctl_usb_generation() != S.usb_gen || !p51ctl_host_present()) return;   // a boundary is revoked by the next tick()
	const uint8_t p = S.staged; S.staged = NOSEL; S.override_ = p;
	if(p == CUSTOM) S.ovr_c = S.stg_c;
	S.ovr_bind = S.stg_bind; S.ovr_bind_s = S.stg_bind_s; S.stg_bind = false;
	// e1: a different candidate or a requested bind always restarts, even when the index is unchanged
	S.restart_req = S.active != p || (p == CUSTOM && memcmp(&S.act_c, &S.ovr_c, sizeof(Cand))) || S.ovr_bind;
	S.releases++; }

static bool poll_io(uint32_t now);
// One poll: periodic checks, at most READ_MAX bytes read, at most one line executed, at most one reply formatted,
// then the commit-point release check. Returns true when it did any work. c4: a line is read only when the output
// queue can hold its reply; earlier replies may still be in the queue.
static bool poll()
{	const uint32_t now = p51ctl_now_ms();
	const bool w = poll_io(now);
	release();
	return w; }

static bool poll_io(uint32_t now)
{
	S.polls++;
	tick(now);
	if(!p51ctl_host_present()) return false;                 // nothing is formatted for an absent host
	// c3x: input that was in the ring when this connection's DTR rose belongs to an earlier connection: discard it
	// (at most READ_MAX per call) and read nothing newer until it is gone, so it can never execute
	// c4 r3 (RA-04, cost): the count is taken once; it can only change with a new connection generation, which is
	// checked before every byte, so a byte of a newer connection is never discarded
	{	uint8_t k = 0; const uint32_t g = p51ctl_usb_generation(), owed = p51ctl_stale_left();
		if(owed)
		{	while(k < READ_MAX && k < owed && p51ctl_usb_generation() == g && p51ctl_discard_byte() >= 0) { k++; S.flushed++; }
			if(p51ctl_stale_left()) return k > 0; } }
	if(out_free() < OUT_LINE) return false;              // c4: queue full: leave input in the USB buffer
	if(S.note) { char d[24]; snprintf(d, sizeof d, "REVOKED_%s", WHY[S.note < W_NWHY ? S.note : 0]); S.note = 0; ack(0, true, d); return true; }
	uint8_t n = 0; bool worked = false;
	while(n < READ_MAX)
	{	if(p51ctl_usb_generation() != S.usb_gen) break;     // c3x r4: a new connection began during this poll: stop here
		const int c = p51ctl_read_byte();
		if(c < 0) break;
		n++; S.bytes_in++; worked = true;
		const bool delim = c == '\r' || c == '\n';
		// c4 r3 (RA-02): the snapshot's last line ends at the first delimiter at or after its last byte, or when that
		// line is rejected as overlong. Bytes after that line are newer input and cannot change it.
		if(S.staged != NOSEL && !S.snap_ended && (int32_t)(S.bytes_in - S.snap_end) >= 0 && (delim || S.in_over)) S.snap_ended = true;
		if(delim)
		{	if(!S.in_len) continue;
			if(S.in_over) { S.in[0] = 0; ack(0, false, "LINE_TOO_LONG"); }
			else { S.in[S.in_len] = 0; line(now); }
			S.in_len = 0; S.in_over = false;
			break; }
		if(S.in_len < LINE_MAX) S.in[S.in_len++] = (char)c;
		else
		{	S.in_over = true;
			if(S.staged != NOSEL && !S.snap_ended && (int32_t)(S.bytes_in - S.snap_end) >= 0) S.snap_ended = true; } }
	if(n > S.max_bytes_poll) S.max_bytes_poll = n;
	return worked; }

// Output: the next chunk of the pending reply (bytes are consumed by the caller).
static uint16_t out_avail(const char *&p) { p = S.out + S.out_pos; return S.out_len - S.out_pos; }
static void out_consume(uint16_t n) { S.out_pos += n; if(S.out_pos >= S.out_len) S.out_len = S.out_pos = 0; }
static void out_drop() { S.out_len = S.out_pos = 0; }

}  // namespace p51ctl
#endif
