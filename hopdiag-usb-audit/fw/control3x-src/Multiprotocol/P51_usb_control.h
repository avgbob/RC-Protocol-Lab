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
   bool     p51ctl_host_present();            USB host attached
   int      p51ctl_discard_byte();            next USB byte even with no host attached, or -1 (stale input, c2)
   bool     p51ctl_in_scope();                the radio selected SGF22 subtype F35, the only protocol whose restart
                                              consults the presets (c2: IV-F002)
   int      p51ctl_read_byte();               next USB byte, or -1 when none
   bool     p51ctl_preset_row(uint8_t i, uint8_t row[7]);   R2 preset table row, false if out of range
   uint16_t p51ctl_epoch();                   logger epoch
   P51CTL_FW_ID                               firmware identity string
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

enum Why : uint8_t { W_NONE = 0, W_STOP, W_DISARM, W_HELLO, W_LEASE, W_LINK, W_OPTION, W_USB, W_TX, W_BIND, W_SCOPE, W_NWHY };
static const char *const WHY[] = { "NONE", "STOP", "DISARM", "HELLO", "LEASE", "LINK", "OPTION", "USB", "TX", "BIND", "SCOPE" };

struct State {
	// authorisation
	bool armed; uint32_t lease_end, last_rx; char nonce[9]; uint8_t armed_tx;
	// configuration
	uint8_t requested, pending, override_, active;      // NOSEL = not set
	uint32_t pending_hash;
	bool restart_req;
	// identity
	uint16_t session;
	// duplicate memory (c2, IV-F003): the code and verdict of the last state-changing command; a retransmission is
	// answered with that code plus ";rep=1" and the CURRENT exp/cfg/s/e fields. Read-only verbs are re-executed.
	bool have_last; uint16_t last_seq; uint32_t last_hash; bool last_ok; char last_code[48];
	char code[48]; bool code_ok;                        // code and verdict of the reply formatted most recently
	// reconnect (c2, IV-F012): input left in the CDC ring while no host is attached is discarded, never executed
	uint32_t flushed;
	// c3x: USB connection latch (p51ctl_usb_generation, p51ctl_stale_left): new connection => stale input discarded
	// exactly, ownership revoked, and every command except HELLO/PING/CAPS/VERBS/STATUS/STOP refused until HELLO
	uint32_t usb_gen, reconnects; bool need_hello;
	// intake
	char in[LINE_MAX + 1]; uint8_t in_len; bool in_over;
	// output (one line at a time, independent of the logger ring and of epoch changes)
	char out[176]; uint8_t out_len, out_pos;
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

static void init()
{	memset(&S, 0, sizeof S);
	S.requested = S.pending = S.override_ = NOSEL; S.active = NOSEL; }

static uint8_t effective() { return S.override_ != NOSEL ? S.override_ : p51ctl_edgetx_preset(); }

// Called from F35_initialize_identity (protocol init). The transmitter always wins: a bind or a different
// EdgeTX receiver number than at ARM time cancels the override before it is used.
static uint8_t init_preset(uint8_t edgetx, bool binding)
{	uint8_t p = edgetx;
	if(S.override_ != NOSEL)
	{	if(binding || edgetx != S.armed_tx || !S.armed) { S.note = binding ? W_BIND : edgetx != S.armed_tx ? W_TX : W_DISARM;
			S.override_ = NOSEL; S.armed = false; S.requested = S.pending = NOSEL; S.revokes++; }
		else p = S.override_; }
	S.active = p; S.restart_req = false;
	return p; }

static void put_preset(char *d, uint8_t p) { if(p == NOSEL) { d[0] = d[1] = '-'; } else { d[0] = '0' + p / 10; d[1] = '0' + p % 10; } d[2] = 0; }

// One output line: "Z,<seq>,OK|ERR,<code>,fw=..,exp=RXnn,cfg=xxxxxxxx,s=..,e=..*XX\n"
static void ack(uint16_t seq, bool ok, const char *code)
{	if(code != S.code) { strncpy(S.code, code, sizeof S.code - 1); S.code[sizeof S.code - 1] = 0; }
	S.code_ok = ok;
	const uint8_t a = S.active != NOSEL ? S.active : p51ctl_edgetx_preset();
	char rx[3]; put_preset(rx, a);
	int n = snprintf(S.out, sizeof S.out - 5, "Z,%u,%s,%s,fw=%s,exp=RX%s,cfg=%08lx,s=%u,e=%u", (unsigned)seq, ok ? "OK" : "ERR", code,
		P51CTL_FW_ID, rx, (unsigned long)cfg_hash(a), (unsigned)S.session, (unsigned)p51ctl_epoch());
	if(n < 0 || n > (int)sizeof S.out - 6) n = sizeof S.out - 6;
	uint8_t x = 0; for(int i = 0; i < n; i++) x ^= (uint8_t)S.out[i];
	static const char hx[] = "0123456789ABCDEF";
	S.out[n++] = '*'; S.out[n++] = hx[x >> 4]; S.out[n++] = hx[x & 15]; S.out[n++] = '\n';
	S.out_len = (uint8_t)n; S.out_pos = 0;
	if(!ok) S.rejects++; }

static void revoke(Why w)
{	const bool had = S.armed || S.requested != NOSEL || S.pending != NOSEL || S.override_ != NOSEL;
	S.armed = false; S.requested = S.pending = NOSEL; S.nonce[0] = 0;
	if(S.override_ != NOSEL) { S.override_ = NOSEL; S.restart_req = S.active != NOSEL && S.active != p51ctl_edgetx_preset(); }   // revert only if the computer preset is running
	if(had) { S.revokes++; if(w != W_STOP && w != W_DISARM && w != W_HELLO) S.note = w; } }

static bool num(const char *t, uint32_t lo, uint32_t hi, uint32_t &v)
{	if(!t || !*t) return false; v = 0;
	for(const char *p = t; *p; p++) { if(*p < '0' || *p > '9' || v > 100000) return false; v = v * 10 + (*p - '0'); }
	return v >= lo && v <= hi; }

static bool parse_preset(const char *t, uint8_t &p)
{	uint32_t v; if(t[0] == 'R' && t[1] == 'X') t += 2; if(!num(t, 0, NPRESET - 1, v)) return false; p = (uint8_t)v; return true; }

static void status(uint16_t seq)
{	char tx[3], rq[3], pd[3], ac[3], ef[3];
	put_preset(tx, p51ctl_edgetx_preset()); put_preset(rq, S.requested); put_preset(pd, S.pending); put_preset(ac, S.active); put_preset(ef, effective());
	const uint32_t now = p51ctl_now_ms();
	const uint32_t left = S.armed && S.lease_end > now ? (S.lease_end - now + 999) / 1000 : 0;
	char d[96];
	snprintf(d, sizeof d, "STATUS;tx=RX%s;req=RX%s;pend=RX%s;act=RX%s;eff=RX%s;arm=%u;lease=%lu;opt=%u;rst=%u",
		tx, rq, pd, ac, ef, S.armed ? 1 : 0, (unsigned long)left, (unsigned)p51ctl_option(), S.restart_req ? 1 : 0);
	ack(seq, true, d); }

static void execute(uint16_t seq, char **t, uint8_t nt, uint32_t now)
{	const char *v = t[0];
	#define V(s) (strcmp(v, s) == 0)
	char d[40];
	if(V("PING")) { ack(seq, true, "PING"); return; }
	if(V("CAPS")) { snprintf(d, sizeof d, "CAPS;p=%u;pr=0-%u;lm=%u;lk=%u", PROTO, NPRESET - 1, LEASE_MAX_S, LINK_MS); ack(seq, true, d); return; }
	if(V("VERBS")) { ack(seq, true, "VERBS;HELLO.PING.CAPS.VERBS.STATUS.STOP.ARM.RENEW.DISARM.SET.VALIDATE.APPLY"); return; }
	if(V("STATUS")) { status(seq); return; }
	if(V("STOP")) { revoke(W_STOP); ack(seq, true, "STOPPED"); return; }
	if(V("HELLO")) { revoke(W_HELLO); S.session++; S.need_hello = false; ack(seq, true, "SESSION"); return; }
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
		if(nt != 3 || strcmp(t[1], "preset")) { ack(seq, false, "SYNTAX"); return; }
		if(!parse_preset(t[2], p)) { ack(seq, false, "PRESET_RANGE"); return; }
		S.requested = p; S.pending = NOSEL; snprintf(d, sizeof d, "REQUESTED_RX%02u", p); ack(seq, true, d); return; }
	if(V("VALIDATE"))
	{	if(S.requested == NOSEL) { ack(seq, false, "NOTHING_TO_VALIDATE"); return; }
		S.pending = S.requested; S.pending_hash = cfg_hash(S.pending);
		snprintf(d, sizeof d, "PENDING_RX%02u_%08lx", S.pending, (unsigned long)S.pending_hash); ack(seq, true, d); return; }
	if(V("APPLY"))
	{	if(S.pending == NOSEL || nt != 2 || strlen(t[1]) != 8) { ack(seq, false, "APPLY_REFUSED"); return; }
		char h[9]; snprintf(h, sizeof h, "%08lx", (unsigned long)S.pending_hash);
		if(strcmp(h, t[1])) { ack(seq, false, "APPLY_REFUSED"); return; }
		if(p51ctl_binding()) { ack(seq, false, "BIND_ACTIVE"); return; }
		const uint8_t p = S.pending; S.pending = NOSEL; S.requested = NOSEL; S.override_ = p;
		S.restart_req = S.active != p;
		snprintf(d, sizeof d, "APPLIED_RX%02u", p); ack(seq, true, d); return; }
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
	const bool readonly = !strcmp(t[1], "PING") || !strcmp(t[1], "STATUS") || !strcmp(t[1], "CAPS") || !strcmp(t[1], "VERBS");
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
	strncpy(S.last_code, S.code, sizeof S.last_code - 1); S.last_code[sizeof S.last_code - 1] = 0;
	if(!strcmp(t[1], "HELLO")) S.have_last = false;     // new session: the host may restart its sequence numbers
}

// Periodic checks. Loop context only.
static void tick(uint32_t now)
{	const uint32_t g = p51ctl_usb_generation();
	if(g != S.usb_gen)
	{	S.usb_gen = g; S.reconnects++;
		if(S.armed || S.override_ != NOSEL) revoke(W_USB);
		S.in_len = 0; S.in_over = false; S.have_last = false; S.need_hello = true;
		S.out_len = S.out_pos = 0; }    // c3x r2: a reply formatted for the earlier connection is never sent to this one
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
	{	if(S.armed || S.override_ != NOSEL || S.requested != NOSEL || S.pending != NOSEL) revoke(W_SCOPE);
		S.restart_req = false; return; }
	if(S.armed && p51ctl_edgetx_preset() != S.armed_tx) { revoke(W_TX); return; }
	if(S.armed && (int32_t)(now - S.lease_end) >= 0) { revoke(W_LEASE); return; }
	if(S.armed && now - S.last_rx > LINK_MS) { revoke(W_LINK); return; } }

// One poll: periodic checks, at most READ_MAX bytes read, at most one line executed, at most one reply formatted.
// Returns true when it did any work. A reply is formatted only when the previous one has been sent.
static bool poll()
{	const uint32_t now = p51ctl_now_ms();
	S.polls++;
	tick(now);
	if(!p51ctl_host_present()) return false;                 // nothing is formatted for an absent host
	// c3x: input that was in the ring when this connection's DTR rose belongs to an earlier connection: discard it
	// (at most READ_MAX per call) and read nothing newer until it is gone, so it can never execute
	{	uint8_t k = 0; while(k < READ_MAX && p51ctl_stale_left() && p51ctl_discard_byte() >= 0) { k++; S.flushed++; }
		if(p51ctl_stale_left()) return k > 0; }
	if(S.out_len) return false;                          // previous reply not sent yet: leave input in the USB buffer
	if(S.note) { char d[24]; snprintf(d, sizeof d, "REVOKED_%s", WHY[S.note < W_NWHY ? S.note : 0]); S.note = 0; ack(0, true, d); return true; }
	uint8_t n = 0; bool worked = false;
	while(n < READ_MAX)
	{	if(p51ctl_usb_generation() != S.usb_gen) break;     // c3x r4: a new connection began during this poll: stop here
		const int c = p51ctl_read_byte();
		if(c < 0) break;
		n++; S.bytes_in++; worked = true;
		if(c == '\r' || c == '\n')
		{	if(!S.in_len) continue;
			if(S.in_over) { S.in[0] = 0; ack(0, false, "LINE_TOO_LONG"); }
			else { S.in[S.in_len] = 0; line(now); }
			S.in_len = 0; S.in_over = false;
			break; }
		if(S.in_len < LINE_MAX) S.in[S.in_len++] = (char)c; else S.in_over = true; }
	if(n > S.max_bytes_poll) S.max_bytes_poll = n;
	return worked; }

// Output: the next chunk of the pending reply (bytes are consumed by the caller).
static uint8_t out_avail(const char *&p) { p = S.out + S.out_pos; return S.out_len - S.out_pos; }
static void out_consume(uint8_t n) { S.out_pos += n; if(S.out_pos >= S.out_len) S.out_len = S.out_pos = 0; }
static void out_drop() { S.out_len = S.out_pos = 0; }

}  // namespace p51ctl
#endif
