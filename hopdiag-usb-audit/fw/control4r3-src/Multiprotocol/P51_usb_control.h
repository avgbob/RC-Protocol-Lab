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

static void init()
{	memset(&S, 0, sizeof S);
	S.requested = S.pending = S.override_ = S.staged = NOSEL; S.active = NOSEL; }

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

static uint16_t out_free() { return OUTQ - (S.out_len - S.out_pos); }

static uint8_t effective() { return S.override_ != NOSEL ? S.override_ : p51ctl_edgetx_preset(); }

// Called from F35_initialize_identity (protocol init). The transmitter always wins: a bind or a different
// EdgeTX receiver number than at ARM time cancels the override before it is used.
static uint8_t init_preset(uint8_t edgetx, bool binding)
{	uint8_t p = edgetx;
	if(S.override_ != NOSEL)
	{	if(binding || edgetx != S.armed_tx || !S.armed) { S.note = binding ? W_BIND : edgetx != S.armed_tx ? W_TX : W_DISARM;
			S.override_ = NOSEL; S.armed = false; S.requested = S.pending = S.staged = NOSEL; S.revokes++; }
		else p = S.override_; }
	S.active = p; S.restart_req = false;
	return p; }

static void put_preset(char *d, uint8_t p) { if(p == NOSEL) { d[0] = d[1] = '-'; } else { d[0] = '0' + p / 10; d[1] = '0' + p % 10; } d[2] = 0; }

// One output line: "Z,<seq>,OK|ERR,<code>,fw=..,exp=RXnn,cfg=xxxxxxxx,s=..,e=..*XX\n"
static void ack(uint16_t seq, bool ok, const char *code)
{	if(code != S.code) { copy_str(S.code, code, sizeof S.code); }
	S.code_ok = ok;
	const uint8_t a = S.active != NOSEL ? S.active : p51ctl_edgetx_preset();
	char rx[3]; put_preset(rx, a);
	char *const o = S.fmt;
	Out w = { o, 0, (int)sizeof S.fmt - 6 };              // room for "*XX\n"; longer text is cut, as before
	put(w, "Z,"); put_dec(w, seq); put(w, ok ? ",OK," : ",ERR,"); put(w, code); put(w, ",fw=" P51CTL_FW_ID ",exp=RX"); put(w, rx);
	put(w, ",cfg="); put_hex8(w, cfg_hash(a)); put(w, ",s="); put_dec(w, S.session); put(w, ",e="); put_dec(w, p51ctl_epoch());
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
	if(S.override_ != NOSEL) { S.override_ = NOSEL; S.restart_req = S.active != NOSEL && S.active != p51ctl_edgetx_preset(); }   // revert only if the computer preset is running
	if(had) { S.revokes++; if(w != W_STOP && w != W_DISARM && w != W_HELLO) S.note = w; } }

static bool num(const char *t, uint32_t lo, uint32_t hi, uint32_t &v)
{	if(!t || !*t) return false; v = 0;
	for(const char *p = t; *p; p++) { if(*p < '0' || *p > '9' || v > 100000) return false; v = v * 10 + (*p - '0'); }
	return v >= lo && v <= hi; }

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

static void execute(uint16_t seq, char **t, uint8_t nt, uint32_t now)
{	const char *v = t[0];
	#define V(s) (strcmp(v, s) == 0)
	char d[40];
	if(V("PING")) { ack(seq, true, "PING"); return; }
	if(V("CAPS")) { snprintf(d, sizeof d, "CAPS;p=%u;pr=0-%u;lm=%u;lk=%u", PROTO, NPRESET - 1, LEASE_MAX_S, LINK_MS); ack(seq, true, d); return; }
	if(V("VERBS")) { ack(seq, true, "VERBS;HELLO.PING.CAPS.VERBS.STATUS.STOP.ARM.RENEW.DISARM.SET.VALIDATE.APPLY"); return; }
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
		const uint8_t p = S.pending; S.pending = NOSEL; S.requested = NOSEL;
		// c4 (R-01): stage only. Released by release() once every byte present in the receive ring now has been read
		// and its line has ended; any revocation processed before then cancels it with no restart.
		S.staged = p; S.snap_end = S.bytes_in + p51ctl_rx_pending();
		S.snap_ended = S.snap_end == S.bytes_in;          // c4 r3: an empty snapshot ends with APPLY's own line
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
	{	if(S.armed || S.override_ != NOSEL || S.requested != NOSEL || S.pending != NOSEL) revoke(W_SCOPE);
		S.restart_req = false; return; }
	const bool held = S.armed || S.override_ != NOSEL || S.staged != NOSEL;
	if(held && p51ctl_autobind()) { revoke(W_AUTOBIND); return; }                // c4, R-04: the radio owns autobind models
	if(held && p51ctl_binding()) { revoke(W_BIND); return; }                     // c4: a bind at the radio always wins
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
	const uint8_t p = S.staged; S.staged = NOSEL; S.override_ = p; S.restart_req = S.active != p; S.releases++; }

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
