/*
 F35 hop-order diagnostic core, version 2 (bench only, NOT for flight or release).

 Hardware-free: sequencing, per-slot measurement, statistics, scoring, radio command decoding, telemetry records
 for the radio, and an optional machine-readable log stream (LOG_FORMAT.md). The SGF22 F35 glue (F35_HOPDIAG in
 SGF22_nrf24l01.ino) calls it once per slot; the host simulator (tools/hopdiag_sim) compiles the same file.
 Per-slot work in the SEND path is O(1) with no formatting; log lines, scoring and records are produced in
 service(), which runs after LISTEN with the radio powered down, in bounded chunks.

 What it measures is the RECEIVER's response to traversal order, timing and identity. It says nothing directly
 about the factory transmitter's traversal.
*/
#ifndef F35_HOPDIAG_CORE_H
#define F35_HOPDIAG_CORE_H
#include <stdint.h>
#include <string.h>
#include <math.h>
#include <stdio.h>
#include <stdarg.h>
#include <stdlib.h>

namespace hd {

#define HD_VERSION "hopdiag 3.4.1-usb"
static const uint16_t RING = 128;  // stored trial records (3.4: 128, was 160, for stack headroom; scoring needs one identity at a time; the PC log keeps all)

// ------------------------------------------------------------------------------------------------ constants
static const uint16_t PERIOD_U      = 3970;       // reference uniform slot period (V11)
static const uint16_t PERIOD_S_IN   = 3968;       // stock-like: after the first packet of a dwell
static const uint16_t PERIOD_S_OUT  = 3988;       // stock-like: after the second packet (tour 31,824 us)
static const uint16_t SETTLE_SLOTS  = 256;        // 32 tours after every condition change (excluded)
static const uint16_t MEAS_SLOTS    = 1008;       // 126 tours measured per steady-state trial (~4.0 s)
static const uint16_t ACQ_SLOTS     = 512;        // anchor check after a bind / before an identity block
static const uint16_t RQ_MEAS_SLOTS = 256;        // post-gap window of a reacquisition trial
static const uint16_t SR_CUT        = 504;        // default cut length (3.4: host-settable, SR verb)
static const uint16_t SR_CUT_MAX    = 2000;       // 3.4 upper bounds: cut length (slots), frozen gap at the cut (ms)
static const uint16_t SR_GAPMS_MAX  = 5000;        // 3.3 mode S retain-one (Compl 1): suppression length from the first measured slot (~2.0 s); resume = the rest of MEAS
static const uint16_t RQ_MAX_SLOTS  = 1024;       // reacquisition latency cap
static const uint8_t  RQ_REPS       = 2;          // reacquisition probes per order and identity (mode F)
static const uint8_t  MAX_ATTEMPTS  = 3;          // a trial found invalid is repeated up to twice in its round
static const uint16_t GAP_WAKE_US   = 5000;       // 3.4.1: radio wake lead before a frozen gap ends (nRF24 crystal start-up <= 1.5 ms typ., margin for slow crystals)
static const uint16_t GAP_LAST_MIN  = 6000;       // 3.4.1: smallest last chunk of a gap longer than 30 ms (keeps the full wake lead)
static const uint16_t OVR_US        = 50;         // SEND-to-SEND deviation counted as a scheduler overrun
static const uint16_t REC_SPACING_MS = 250;       // at most 4 radio records per second
static const uint16_t MIN_ANCHOR_REPLIES = 50;    // per steady trial, else "insufficient observations"
static const uint16_t SHARE_MIN_PM  = 900;        // anchor share of all replies, per mille
static const uint8_t  MIN_PAIRS     = 6;          // valid paired rounds needed for any contrast (exact sign-flip p >= 2/2^n)
static const int16_t  DELTA_PM      = 30;         // equivalence margin: 3 percentage points of anchor success
static const uint8_t  MAX_ROUNDS    = 16;
static const uint8_t  TAG_MAG       = 30;         // elevator counts for the optional servo-tag mode (<= 38)
// receiver interrogation (modes X, S, M)
static const uint16_t X_SETTLE      = 64;         // mode X changes only the module's listening channel: short settle
static const uint16_t X_MEAS        = 504;        // 63 tours = 63 probe windows per trial
static const uint8_t  X_NC          = 32;         // 16 (tx rank, rx rank) cells + 16 matched controls (same slot, same rx channel, tx suppressed)
static const uint16_t M_REC_MIN     = 128;        // baseline re-establishment between probes (16 tours minimum)
static const uint16_t M_REC_MAX     = 1024;       // ... after which the anchor is re-acquired
static const uint16_t M_POST        = 64;         // post-probe observation (8 tours)
static const uint16_t M_ARM_MAX     = 256;        // no anchor reply within 32 tours: probe abandoned, repeated later
static const uint8_t  M_K           = 8;          // probe offsets: 1..8 slots after a confirmed anchor reply
static const uint8_t  M_NCELL       = 64;         // 2 contexts x 8 offsets x 4 ranks
// control payload (3.2): automated modes send deterministic neutral controls; LIVE / T pass the radio sticks
static const uint8_t  NEUTRAL       = 128;        // convert_channel_8b(CHANNEL_MID)
static const uint8_t  PAY_DELTA     = 40;         // elevator offset of the non-neutral / changing payloads (mode P)
static const uint8_t  STICK_JITTER  = 2;          // raw radio stick change counted as stick activity above this
// gated throttle initialisation (3.2): bench only, motors physically disconnected (operator-confirmed per INIT)
static const uint8_t  INIT_CAP      = 51;         // largest throttle byte ever sent (20 % of 255)
static const uint16_t INIT_MS       = 15000;      // window length
static const uint8_t  INIT_AUTO_THR = 30;         // 3.3 INIT AUTO: throttle byte the module itself sends (~12 %), never above INIT_CAP
static const uint16_t INIT_AUTO_MS  = 600;        // 3.3 INIT AUTO: pulse length; then zero, and the window closes
static_assert(INIT_AUTO_THR <= INIT_CAP, "INIT AUTO throttle above the INIT cap");
static const uint16_t INIT_ACK_MS   = 30000;      // motors-disconnected confirmation valid for this long

// identities: id0, id2 (id1 = 00). Index 0 = the module's own (RxNum-derived) identity.
enum { NID = 14, ID_OWN = 0, ID_92 = 1, ID_B1 = 2, ID_REFS = 12, ID_CUST = 13 };   // 3.4: ID_CUST = host-set id0 id1 id2; 12 stays REFS (index 12 unused)   // ID_REFS: plan = both stock identities
static const uint8_t ID_TAB[NID][2] = {
	{0x00,0x00}, {0x08,0x92}, {0x08,0xB1},                           // own, stock TX1 (row 4), stock TX2 (row 0)
	{0x08,0x8E}, {0x08,0x94}, {0x08,0x95}, {0x08,0x91}, {0x08,0x97},   // discriminators, rows 0..4
	{0x08,0x93}, {0x08,0x8F}, {0x08,0x90}, {0x08,0x96},
	{0x00,0x00},                                                      // index 12 = ID_REFS (a plan, not an identity): unused
	{0x00,0x00} };                                                    // ID_CUST placeholder (C.cust0/1/2 used instead)             // complementary parity (both rules agree)
static const uint8_t HOP[5][4] = {
	{0x0C,0x2A,0x1B,0x39}, {0x0F,0x2D,0x1E,0x3D}, {0x12,0x31,0x21,0x41}, {0x15,0x34,0x24,0x44}, {0x18,0x37,0x27,0x47} };
// the six cyclic orders of frequency ranks with rank 0 first. 0 = ascending, 2 = SGF22 table, 5 = descending
static const uint8_t ORD[6][4] = { {0,1,2,3}, {0,1,3,2}, {0,2,1,3}, {0,2,3,1}, {0,3,1,2}, {0,3,2,1} };
enum { O_ASC = 0, O_TABLE = 2, O_DESC = 5 };

enum Mode  { MD_LIVE = 0, MD_A = 1, MD_B = 2, MD_C = 3, MD_D = 4, MD_E = 5, MD_T = 6, MD_F = 7, MD_X = 8, MD_S = 9, MD_M = 10, MD_P = 11, MD_COUNT = 12 };
// activation state per identity (operator-confirmed; never inferred): 0 unknown, 1 not activated, 2 activated, 3 INIT done, unconfirmed
enum Act { A_UNKNOWN = 0, A_NOT = 1, A_YES = 2, A_INIT = 3 };
enum State { S_IDLE = 0, S_BIND, S_ACQ, S_SETTLE, S_MEAS, S_GAP, S_SCORE, S_PAUSE, S_DONE, S_LIVE, S_TAG, S_RQSET, S_RQMEAS, S_MREC, S_MARM, S_MPOST };
enum Reason { R_OK = 0, R_OVR, R_TXTO, R_OBS, R_SHARE, R_ABORT, R_MIGR };
enum Kind { K_STEADY = 0, K_REACQ = 1 };
enum Err { E_NONE = 0, E_THROTTLE, E_BIND_WAIT, E_NO_REPLY, E_CAP, E_BAD_CFG, E_INIT };
enum Verdict {
	V_NONE = 0,
	V_A_VALIDATED, V_A_GENERIC, V_A_NOTVAL_EQUIV, V_A_NOTVAL_INCONCL, V_A_INVALID,       // stock-reference part
	V_B_FAV_PARITY, V_B_FAV_ROW, V_B_NEITHER, V_B_INCONCL, V_B_INVALID,                  // discriminator part
	V_DIFF, V_EQUIV, V_INCONCL, V_INVALID,                                                // modes C, D, E
	V_X_RESP, V_X_NONE, V_X_INCONCL, V_X_INVALID,                                         // 15-18 TX/RX matrix
	V_M_FACTORY, V_M_CONTRA, V_M_GENERIC, V_M_NOSIG, V_M_INCONCL, V_M_INVALID,            // 19-24 time map, both refs
	V_M_DIR_ASC, V_M_DIR_DESC,                                                            // 25-26 time map, one identity
	V_S_IDDEP, V_S_GENERIC, V_S_EQUIV, V_S_INCONCL, V_S_INVALID, V_SR_HOST };                        // 27-31 suppression
enum CVerdict { C_INVALID = 0, C_SIG_POS, C_SIG_NEG, C_EQUIV, C_INCONCL };
// radio record types (tag bits 14..11)
enum Rec { T_STATUS = 0, T_STATUS2, T_TRIAL_A, T_TRIAL_B, T_TRIAL_C, T_RES_A, T_RES_B, T_VERDICT,
           T_ORD_A, T_ORD_B, T_TAGBLK, T_LIVE, T_VERDICT2, T_ACQ, T_CELL, T_MAGIC = 15 };
// radio commands (CH14 level)
enum Cmd { C_NOP = 0, C_MODE, C_IDENT, C_ORDER, C_TIMING, C_ROUNDS, C_COMP, C_PASSES, C_GAP,
           C_START, C_STOP, C_RESET, C_RETRY, C_RESEND, C_OWN, C_MAGIC, C_EXT };
// C_EXT arguments: 1 motors physically disconnected (confirmation), 2 INIT window, 3 mark activated, 4 mark not activated
enum ExtArg { X_MOTORS_OFF = 1, X_INIT = 2, X_ACT_YES = 3, X_ACT_NO = 4, X_INIT_AUTO = 5 };

// ------------------------------------------------------------------------------------------------ helpers
static inline uint8_t crc8_07(uint8_t a, uint8_t b, uint8_t c, uint8_t d)
{	uint8_t in[4] = { a, b, c, d }, crc = 0;
	for(uint8_t i = 0; i < 4; i++) { crc ^= in[i]; for(uint8_t j = 0; j < 8; j++) crc = (crc & 0x80) ? (uint8_t)((crc << 1) ^ 0x07) : (uint8_t)(crc << 1); }
	return crc; }
static inline uint8_t row_of(uint8_t id0, uint8_t id2) { return (uint8_t)(id0 + id2) % 5; }   // derived row, as the module computes it
// hypotheses: true = the hypothesis predicts DESCENDING for this identity
static inline bool predA_desc(uint8_t id0, uint8_t id2) { return ((uint8_t)(id0 + id2)) & 1; }
static inline bool predB_desc(uint8_t id0, uint8_t id2) { return row_of(id0, id2) < 2; }
static inline void sort4(const uint8_t *tab, uint8_t *sorted)
{	memcpy(sorted, tab, 4);
	for(uint8_t i = 0; i < 4; i++) for(uint8_t j = i + 1; j < 4; j++) if(sorted[j] < sorted[i]) { uint8_t t = sorted[i]; sorted[i] = sorted[j]; sorted[j] = t; } }
static inline uint32_t xorshift(uint32_t &s) { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return s; }
static const uint16_t T975[30] = {12706,4303,3182,2776,2571,2447,2365,2306,2262,2228,2201,2179,2160,2145,2131,2120,2110,2101,2093,2086,2080,2074,2069,2064,2060,2056,2052,2048,2045,2042};
static const uint16_t T950[30] = {6314,2920,2353,2132,2015,1943,1895,1860,1833,1812,1796,1782,1771,1761,1753,1746,1740,1734,1729,1725,1721,1717,1714,1711,1708,1706,1703,1701,1699,1697};
static inline float tq(const uint16_t *tab, uint8_t df, float inf) { return df == 0 ? 1e9f : (df <= 30 ? tab[df - 1] / 1000.0f : inf); }
// Williams squares (first-order carry-over balanced) for modes A-E; mode F draws a random permutation per round
static const uint8_t W2[2][2] = { {0,1}, {1,0} };
static const uint8_t W3[6][3] = { {0,1,2}, {1,2,0}, {2,0,1}, {0,2,1}, {2,1,0}, {1,0,2} };
static const uint8_t W4[4][4] = { {0,1,3,2}, {1,2,0,3}, {2,3,1,0}, {3,0,2,1} };
static inline uint8_t design_rows(uint8_t K) { return K == 2 ? 2 : K == 3 ? 6 : K == 4 ? 4 : 6; }
static inline uint8_t design_sym(uint8_t K, uint8_t row, uint8_t k)
{	switch(K) { case 2: return W2[row % 2][k]; case 3: return W3[row % 6][k]; case 4: return W4[row % 4][k]; }
	static const uint8_t B6[6] = {0,1,5,2,4,3}; return (uint8_t)((B6[k] + row) % 6); }

// ------------------------------------------------------------------------------------------------ records
struct TrialRec {               // 18 bytes, one per completed trial
	uint8_t ident, cond, rp, anchor;        // rp: round (bits 0..4) | pass (bit 5)
	uint16_t succ;                          // anchor-normalised reply success, per mille
	int8_t lock;                            // S share after 1st minus after 2nd dwell packet on the anchor, percent
	uint8_t phchg;                          // SE<->ES pattern changes on the anchor (cap 255)
	uint8_t outage;                         // longest run of anchor windows without a reply (cap 255)
	uint8_t gaps4;                          // runs of >= 4 anchor windows without a reply (response gaps, cap 255)
	uint8_t pidx;                           // reply-PID steps implying more replies than resident opportunities (cap)
	uint8_t lat;                            // slots to the first reply: after the condition change (steady), after the gap (reacq)
	uint8_t chg;                            // reply-channel changes (cap 255)
	uint8_t ovr, txto;                      // scheduler overruns, TX-complete timeouts (cap 255)
	uint8_t resid;                          // largest |SEND-to-SEND deviation| in us (cap 255)
	uint8_t flags;                          // reason (bits 0..2) | migration (3) | timing S (4) | kind reacq (5) | attempt-1 (6..7)
	uint8_t act;                            // activation state at trial start (bits 0..1) and end (bits 4..5)
};
struct Contrast { uint8_t a, b, n, verdict; int16_t mean, ci95, ci90; uint16_t p10k; };
struct Cfg { uint8_t mode, ident, order, timing, rounds, comp, passes, gap; };

// ------------------------------------------------------------------------------------------------ state
struct Core {
	Cfg cfg;
	uint8_t state, err, session;
	uint32_t seed, rng;                                // per-session seed (logged) and the trial-order generator
	uint8_t plan_ids[NID * 2], plan_n, plan_i;         // identity sequence (passes expanded)
	uint8_t K, round, row_off;                         // design size, current round, Williams offset
	uint8_t rq_cond[40], rq_att[40], rq_n, rq_i;       // queue of the current round (repeats appended) / reacq block
	bool in_reacq;
	uint16_t trials_done, trials_total;
	// radio link (RF) state
	uint8_t own0, own2, cur_ident, bound_ident;
	uint8_t id0, id2, sorted[4];
	uint8_t id1, cust0, cust1, cust2;
	uint16_t sr_cutlen, sr_gapms; uint8_t sr_phase, sr_probe, tmap[4];   // 3.4 retain-one parameters (SR / TMAP verbs)
	uint8_t s_kept, s_arank; bool sr_gap_done;          // staged kept rank (0..3, 8 none, 0xFF no cut), anchor rank at staging                  // 3.4: middle identity byte (00 except ID_CUST) and the custom identity
	uint8_t order, rot, timing;
	uint8_t s_order, s_rot, s_timing; bool staged;
	uint8_t supp, s_supp;                              // suppressed ranks (bit mask), mode S
	uint8_t xt, xr, s_xt, s_xr;                        // mode X probe: tx rank (0xFF none), rx rank (absolute ranks)
	bool xsup, s_xsup;                                 // mode X: matched control (tx suppressed in that slot, same rx channel)
	bool bind_req, bind_cancel_req; uint16_t bind_cycles;
	// per-slot timing and position
	uint32_t t_prev_send; bool have_prev; uint16_t exp_us; uint32_t gap_pending, gap_done;
	// 3.4.1: radio wake before the end of a frozen gap; post-gap record (logged outside the RF path)
	uint16_t gap_wake; uint32_t lw_gap; uint16_t lw_lead, lw_txus; int16_t lw_dev; bool lw_wait, lw_slot, lw_sent, lw_log; uint8_t lw_ch; uint32_t lw_tour;
	// 3.4.1: hop-row override for the custom identity (0xFF = derived row), pending re-sort at a tour boundary, F record due
	uint8_t row_ovr; bool row_pending, row_log;
	uint8_t pos, rank_now;
	uint16_t slot_in_state;
	uint32_t ovr_total, txto_total, slot_abs, tour_abs;
	// trial accumulators
	uint16_t win[8], nE[8], nS[8], nbad[8];
	uint16_t wc[4], run[4], omax[4], g4[4];
	uint8_t tp[4][2], tpat_last[4]; uint16_t ph[4];
	uint16_t lat_slots; bool lat_open;
	uint8_t last_rank; uint8_t last_pid; uint16_t last_wc; bool have_last;
	uint16_t pidx, pideval, chg, ovr, txto, resid; uint32_t resid_sum;
	uint8_t skips;
	// payload and activation (3.2)
	uint8_t s_pay, pay;                                // mode P condition (0..4), staged / applied; 0xFF none
	uint16_t pay_k;                                    // packets of the changing class so far (alternation counter)
	uint8_t wpay[8][6];                                // bytes 1..6 actually built for each slot of the tour
	uint8_t raw_prev[3]; bool raw_have; uint8_t raw_last[3];
	uint16_t stick_chg, ele_chg, hubf; uint8_t thr_max, ele_prev; bool ele_have;
	uint8_t act[NID], act_start;
	bool init_open, init_raised, init_auto; uint32_t auto_until; uint32_t init_until, ack_ms, now_ms; uint8_t init_max; uint32_t init_t0;
	// host (USB) command interface
	uint16_t h_last_seq; bool h_have; char h_last_ack[112]; bool tours_off; int16_t dump_i; bool status_req; bool h_throttle_low;
	uint8_t ref_anchor; uint8_t acq_tries; uint16_t acq_lat; bool acq_open; uint16_t ref_pm;
	// mode X: per trial (probe windows, controls) and per plan index x cell
	uint16_t xw, xrep, xbad, xoa_w, xoa_rep, sw, srep;   // ... sw/srep: suppressed windows and replies heard in them           // trial: probe windows/replies/bad; anchor odd windows normal path
	uint16_t xc_n[2][X_NC], xc_hit[2][X_NC], xc_bad[2][X_NC]; uint32_t xo_w[2], xo_rep[2]; uint8_t xc_arank[2];
	// mode M
	uint8_t m_q[96], m_qa[96], m_qn, m_qi;             // probe cells of the round (+ repeats), attempts
	bool m_armed, m_probe_done, m_gap_need; uint32_t m_target; uint8_t m_arank, m_rpos, m_ppos, m_sched;
	int8_t m_len; uint8_t m_pid, m_cont; char m_lat; uint16_t m_pre_pm, m_ovr0;
	uint16_t mc_n[2][M_NCELL], mc_hit[2][M_NCELL]; uint8_t mc_bad[2][M_NCELL], mc_mig[2][M_NCELL]; int32_t mc_drop[2][M_NCELL];
	uint8_t mc_arank[2];
	// per-tour log data (written in the slot path, formatted in service)
	char wcode[8]; char wpid[8]; uint16_t tdev;
	uint8_t wtx[8], wrx[8], wcont[8], wcpid[8]; char wlat[8], wint[8]; int16_t wdev[8]; uint8_t wseq0; uint32_t wt0;
	uint8_t probe_pos;                                 // window index of a mode X/M probe in this slot (0xFF none)
	uint32_t ovq_slot[4]; int16_t ovq_dev[4]; uint8_t ovq_n;
	// stored results
	TrialRec tr[RING]; uint16_t tr_n;
	int16_t dv[NID][MAX_ROUNDS * 2]; uint8_t dn[NID];   // per identity: primary asc-desc paired diffs
	Contrast res[NID][3]; uint8_t res_n[NID];           // per identity: asc-desc, asc-table, desc-table
	Contrast pairs[15]; uint8_t pairs_n;                // all pairs of the identity scored last (modes C/D/E/F)
	int16_t ordmean[NID][6]; uint8_t ordn[NID][6];
	int8_t ordlock[NID][6]; uint8_t ordout[NID][6], ordmig[NID][6];
	uint8_t verdictX, vflagsX, verdictM, vflagsM, verdictS, vflagsS; int16_t vmeanM, vmeanS, vciS; uint16_t vpM, vpS;
	uint8_t verdict, verdictA, verdictB, vflags, vflagsA, vflagsB; int16_t vmean, vmeanA, vmeanB; uint16_t vp10k, vpA, vpB;
	int16_t vciA, vciB, vgmA, vgmB; uint16_t vgpA, vgpB;
	uint8_t modeA_status;                               // 0 not run, 1 validated, 2 not validated (this power session)
	struct Job { int16_t v[MAX_ROUNDS * 2 * 5]; uint8_t n; bool one_sided; uint32_t done, total, count; int32_t obs; uint32_t rng; bool active; } job;
	uint8_t score_step;
	// tag mode
	uint8_t tag_block, tag_cycle; int8_t tag_offset; uint8_t tag_target; uint16_t tag_slots;
	// commands
	uint8_t cmd_seq, cmd_last[3], cmd_stable, cmd_echo, cmd_result;
	// radio telemetry
	uint16_t q[24][4]; uint8_t qh, qt; uint8_t rec_seq; uint32_t last_rec_ms, last_status_ms, last_hdr_ms;
	uint16_t resend_i; bool magic;
};
static Core C;

// ------------------------------------------------------------------------------------------------ log stream
// Optional machine-readable lines for a passive PC logger (native-USB build). Never called from the SEND path.
typedef void (*LogFn)(const char *line);
typedef uint32_t (*DropFn)();
static LogFn logfn = 0; static DropFn dropfn = 0; static const char *build_id = "";
static uint16_t lseq; static char lbuf[400];
static void logl(char type, const char *fmt, ...) __attribute__((format(printf, 2, 3)));
static void logl(char type, const char *fmt, ...)
{	if(!logfn) return;
	int n = snprintf(lbuf, sizeof lbuf, "%c,%u,", type, (unsigned)lseq++);
	va_list ap; va_start(ap, fmt); int m = vsnprintf(lbuf + n, sizeof lbuf - n, fmt, ap); va_end(ap);
	if(m < 0 || n + m > (int)sizeof lbuf - 6) { n = snprintf(lbuf, sizeof lbuf, "X,%u,overlong %c", (unsigned)(lseq - 1), type); }
	else n += m;
	uint8_t x = 0; for(int i = 0; i < n; i++) x ^= (uint8_t)lbuf[i];
	snprintf(lbuf + n, sizeof lbuf - n, "*%02X\n", x);
	logfn(lbuf); }

// ------------------------------------------------------------------------------------------------ radio records
static inline bool q_full() { return (uint8_t)((C.qh + 1) % 24) == C.qt; }
static void push_rec(uint8_t type, int16_t w1, int16_t w2, int16_t w3)
{	if(q_full()) return;
	uint8_t seq = (uint8_t)(++C.rec_seq & 127);
	uint16_t u[3] = { (uint16_t)w1, (uint16_t)w2, (uint16_t)w3 };
	uint16_t sum = type + seq;
	for(uint8_t i = 0; i < 3; i++) for(uint8_t s = 0; s < 16; s += 4) sum += (u[i] >> s) & 0xF;
	uint16_t tag = (uint16_t)((type & 0xF) << 11) | (uint16_t)((sum & 15) << 7) | seq;     // type 4 | check 4 | seq 7
	C.q[C.qh][0] = u[0]; C.q[C.qh][1] = u[1]; C.q[C.qh][2] = u[2]; C.q[C.qh][3] = tag;
	C.qh = (C.qh + 1) % 24; }
static bool pop_rec(uint32_t now_ms, uint16_t *w)
{	if(C.qh == C.qt || (uint32_t)(now_ms - C.last_rec_ms) < REC_SPACING_MS) return false;
	memcpy(w, C.q[C.qt], 8); C.qt = (C.qt + 1) % 24; C.last_rec_ms = now_ms; return true; }
static void rec_status()
{	push_rec(T_STATUS, (int16_t)((C.state & 15) | ((C.cfg.mode & 15) << 4) | ((C.cur_ident & 15) << 8) | ((C.order & 7) << 12) | ((C.timing & 1) << 15)),
		(int16_t)C.trials_done, (int16_t)C.trials_total);
	uint16_t aux = C.state == S_BIND ? (uint16_t)(C.bind_cycles * 159UL / 10000) : (uint16_t)C.ref_anchor;
	const uint8_t a = C.act[C.cur_ident] & 3;
	push_rec(T_STATUS2, (int16_t)((C.cmd_echo & 31) | (C.err << 5) | ((C.cfg.rounds & 31) << 9) | ((C.init_open ? 1 : 0) << 14) | ((a & 1) << 15)),
		(int16_t)aux, (int16_t)(C.cmd_result | (C.modeA_status << 4) | (C.cfg.comp << 6) | ((C.cfg.passes - 1) << 7) | (C.cfg.gap << 8) | ((C.session & 31) << 10) | ((a >> 1) << 15))); }
static void rec_trial(uint16_t idx)
{	const TrialRec &t = C.tr[idx % RING];
	push_rec(T_TRIAL_A, (int16_t)idx, (int16_t)(t.ident | ((t.cond & 7) << 4) | ((t.rp & 31) << 7) | ((t.rp >> 5) << 12) | (((t.flags & 7) == 0) << 13) | (((t.flags >> 5) & 1) << 14)),
		(int16_t)(t.succ | ((t.flags & 7) << 10) | (((t.flags >> 3) & 1) << 13) | (((t.flags >> 4) & 1) << 14)));
	push_rec(T_TRIAL_B, (int16_t)idx, (int16_t)((uint8_t)t.lock | ((t.phchg > 127 ? 127 : t.phchg) << 8)), (int16_t)(t.outage | ((t.lat > 127 ? 127 : t.lat) << 8)));
	push_rec(T_TRIAL_C, (int16_t)idx, (int16_t)(t.pidx | ((t.chg > 127 ? 127 : t.chg) << 8)),
		(int16_t)((t.anchor & 127) | ((t.ovr > 15 ? 15 : t.ovr) << 7) | ((t.txto > 15 ? 15 : t.txto) << 11))); }
static void rec_contrast(uint8_t ident, uint8_t cid, const Contrast &c)
{	push_rec(T_RES_A, (int16_t)(ident | (cid << 4) | (c.verdict << 8) | ((c.n > 31 ? 31 : c.n) << 11)), c.mean, (int16_t)c.p10k);
	push_rec(T_RES_B, (int16_t)(ident | (cid << 4) | (c.a << 8) | (c.b << 11)), c.ci95, c.ci90); }
static void rec_order(uint8_t ident, uint8_t cond)
{	push_rec(T_ORD_A, (int16_t)(ident | (cond << 4) | (C.ordn[ident][cond] << 7)), C.ordmean[ident][cond], (int16_t)C.ordlock[ident][cond]);
	push_rec(T_ORD_B, (int16_t)(ident | (cond << 4)), (int16_t)C.ordout[ident][cond], (int16_t)C.ordmig[ident][cond]); }
// part: 1 = stock-reference (A), 2 = discriminator (B), 3/4/5 = modes C/D/E, 8 = X, 9 = S, 10 = M
static void rec_verdict_part(uint8_t part)
{	uint8_t v = part == 1 ? C.verdictA : part == 2 ? C.verdictB : part == 8 ? C.verdictX : part == 9 ? C.verdictS : part == 10 ? C.verdictM : C.verdict;
	uint8_t f = part == 1 ? C.vflagsA : part == 2 ? C.vflagsB : part == 8 ? C.vflagsX : part == 9 ? C.vflagsS : part == 10 ? C.vflagsM : C.vflags;
	int16_t m = part == 1 ? C.vmeanA : part == 2 ? C.vmeanB : part == 9 ? C.vmeanS : part == 10 ? C.vmeanM : C.vmean;
	uint16_t p = part == 1 ? C.vpA : part == 2 ? C.vpB : part == 9 ? C.vpS : part == 10 ? C.vpM : C.vp10k;
	push_rec(T_VERDICT, (int16_t)(part | (v << 4) | (f << 9)), m, (int16_t)p);
	if(part == 1 || part == 2) push_rec(T_VERDICT2, part == 1 ? C.vgmA : C.vgmB, part == 1 ? C.vciA : C.vciB, (int16_t)(part == 1 ? C.vgpA : C.vgpB)); }
static void rec_verdicts()
{	const uint8_t m = C.cfg.mode;
	if(m == MD_A || m == MD_F) rec_verdict_part(1);
	if(m == MD_B || m == MD_F) rec_verdict_part(2);
	if(m == MD_C || m == MD_D || m == MD_E || m == MD_P) rec_verdict_part(m);
	if(m == MD_X) rec_verdict_part(8);
	if(m == MD_S) rec_verdict_part(9);
	if(m == MD_M) rec_verdict_part(10); }
// cell summary (modes X, M): kind 0 = X (a = tx rank, b = rx rank or 4 = control), 1/2 = M context (a = offset-1, b = rank);
// ranks are relative to the anchor (0 anchor, 1 ascending neighbour, 2 opposite, 3 descending neighbour)
static void rec_cell(uint8_t ident, uint8_t kind, uint8_t a, uint8_t b, uint16_t n, uint16_t hit)
{	push_rec(T_CELL, (int16_t)((ident & 15) | (kind << 4) | (a << 6) | (b << 9)), (int16_t)n, (int16_t)hit); }

// ------------------------------------------------------------------------------------------------ plan
static inline bool s_retain() { return C.cfg.mode == MD_S && C.cfg.comp; }   // 3.3: Pascal retain-one test (no settle discard, host-scored)
static uint8_t mode_K(uint8_t m) { return (m == MD_S && C.cfg.comp == 2) ? 2 : (m == MD_S && C.cfg.comp) ? 5 : (m == MD_C || m == MD_F) ? 6 : m == MD_D ? 2 : (m == MD_E || m == MD_S) ? 4 : m == MD_X ? X_NC : m == MD_M ? 1 : m == MD_P ? 5 : 3; }
static inline bool is_XSM(uint8_t m) { return m == MD_X || m == MD_S || m == MD_M; }
static inline uint16_t settle_slots() { return C.cfg.mode == MD_X ? X_SETTLE : SETTLE_SLOTS; }
static inline uint16_t meas_slots()
{	if(C.cfg.mode == MD_S && C.cfg.comp) { uint16_t need = (uint16_t)(C.sr_phase + C.sr_cutlen + 256); return need > MEAS_SLOTS ? need : MEAS_SLOTS; }
	return C.cfg.mode == MD_X ? X_MEAS : MEAS_SLOTS; }
static inline uint8_t pslot(uint8_t id) { return id == C.plan_ids[0] ? 0 : 1; }      // cell storage of an identity (X, M)
static bool is_AB(uint8_t m) { return m == MD_A || m == MD_B; }
// primary / secondary contrasts as condition pairs: asc-desc, asc-table, desc-table
static void main_pairs(uint8_t m, uint8_t *a, uint8_t *b)
{	if(m == MD_F) { a[0] = O_ASC; b[0] = O_DESC; a[1] = O_ASC; b[1] = O_TABLE; a[2] = O_DESC; b[2] = O_TABLE; }
	else { a[0] = 0; b[0] = 1; a[1] = 0; b[1] = 2; a[2] = 1; b[2] = 2; } }
static void cond_apply(uint8_t cond, uint8_t &o, uint8_t &t, uint8_t &r)
{	o = C.cfg.order; t = C.cfg.timing; r = 0;
	switch(C.cfg.mode)
	{	case MD_A: case MD_B: { static const uint8_t m3[3] = { O_ASC, O_DESC, O_TABLE }; o = m3[cond % 3]; break; }
		case MD_C: case MD_F: o = cond % 6; break;
		case MD_X: case MD_S: case MD_M: case MD_P: break;    // traversal = cfg.order; interventions staged in stage_cond
		case MD_D: t = cond & 1; break;
		case MD_E: r = cond & 3; break; } }
static uint8_t cond_of_order(uint8_t mode, uint8_t order)
{	if(is_AB(mode)) return order == O_ASC ? 0 : order == O_DESC ? 1 : order == O_TABLE ? 2 : 0xFF;
	if(mode == MD_C) return order;
	return 0xFF; }
static void shuffle(uint8_t *v, uint8_t n) { for(uint8_t i = n - 1; i > 0; i--) { uint8_t j = xorshift(C.rng) % (i + 1); uint8_t t = v[i]; v[i] = v[j]; v[j] = t; } }

static void make_plan()
{	uint8_t base[NID], nb = 0;
	switch(C.cfg.mode)
	{	case MD_A: base[nb++] = ID_92; base[nb++] = ID_B1; break;
		case MD_B: for(uint8_t i = 3; i <= 7; i++) base[nb++] = i; if(C.cfg.comp) for(uint8_t i = 8; i <= 11; i++) base[nb++] = i; shuffle(base, nb); break;
		case MD_F:   // baseline stock identities first, then the five discriminators (shuffled), then controls (shuffled)
		{	base[nb++] = ID_92; base[nb++] = ID_B1;
			uint8_t d[5] = {3,4,5,6,7}; shuffle(d, 5); for(uint8_t i = 0; i < 5; i++) base[nb++] = d[i];
			if(C.cfg.comp) { uint8_t c[4] = {8,9,10,11}; shuffle(c, 4); for(uint8_t i = 0; i < 4; i++) base[nb++] = c[i]; }
			break; }
		default:
			if(is_XSM(C.cfg.mode) && C.cfg.ident == ID_REFS) { base[nb++] = ID_92; base[nb++] = ID_B1; shuffle(base, nb); }
			else base[nb++] = C.cfg.ident;
			break; }
	C.plan_n = 0;
	for(uint8_t p = 0; p < C.cfg.passes; p++)
		for(uint8_t i = 0; i < nb; i++) C.plan_ids[C.plan_n++] = p ? base[nb - 1 - i] : base[i];   // pass 2 reversed
	C.K = mode_K(C.cfg.mode);
	C.trials_total = (C.cfg.mode == MD_LIVE || C.cfg.mode == MD_T) ? 0 :
		C.cfg.mode == MD_M ? (uint16_t)C.plan_n * C.cfg.rounds * M_NCELL :
		(uint16_t)C.plan_n * (C.cfg.rounds * C.K + (C.cfg.mode == MD_F ? 6 * RQ_REPS : (C.cfg.mode == MD_S && !C.cfg.comp) ? 4 * RQ_REPS : 0));
	uint8_t s0 = cond_of_order(C.cfg.mode, C.cfg.order); C.row_off = 0;
	if(s0 != 0xFF) for(uint8_t r = 0; r < design_rows(C.K); r++) if(design_sym(C.K, r, 0) == s0) { C.row_off = r; break; } }

// ------------------------------------------------------------------------------------------------ RF control
// 3.4.1: the row actually transmitted. The override applies to the custom identity only; identity bytes, bind payload,
// flight address and its checksum never depend on it (they come from id0 id1 id2 alone).
static uint8_t eff_row() { return (C.cur_ident == ID_CUST && C.row_ovr < 5) ? C.row_ovr : row_of(C.id0, C.id2); }
static void set_identity(uint8_t ident)
{	C.cur_ident = ident;
	C.id1 = 0;
	if(ident == ID_OWN) { C.id0 = C.own0; C.id2 = C.own2; }
	else if(ident == ID_CUST) { C.id0 = C.cust0; C.id1 = C.cust1; C.id2 = C.cust2; }   // hop row: (id0 + id2) % 5, as the module computes it
	else { C.id0 = ID_TAB[ident][0]; C.id2 = ID_TAB[ident][1]; }
	sort4(HOP[eff_row()], C.sorted); C.row_log = true; }
static void stage(uint8_t o, uint8_t t, uint8_t r) { C.s_order = o; C.s_timing = t; C.s_rot = r; C.s_supp = 0; C.s_xt = 0xFF; C.s_xr = 0; C.s_xsup = false; C.s_pay = 0xFF; C.staged = true; }
static uint8_t chan_of_rank(uint8_t rank) { return C.sorted[rank & 3]; }
static uint8_t rank_of_chan(uint8_t ch) { for(uint8_t r = 0; r < 4; r++) if(C.sorted[r] == ch) return r; return 0; }
static inline uint8_t anchor_r() { return rank_of_chan(C.ref_anchor); }
static uint8_t rank_at(uint8_t pos) { return ORD[C.order][((pos >> 1) + C.rot) & 3]; }
static void t_flush();
static void enter(uint8_t s)
{	if(s == S_SCORE || s == S_DONE || s == S_IDLE || s == S_PAUSE) t_flush();   // 3.4: pending T/D line out before scoring/stop
		if(s != C.state) logl('S', "%lu,%u,%u,%u,%u,%u", (unsigned long)C.tour_abs, s, C.cur_ident, C.s_order, C.s_rot, C.s_timing);
	C.state = s; C.slot_in_state = 0; }
// activation is recorded, never inferred: a fresh bind means "not activated"; link loss, re-acquisition or a controlled
// gap means "unknown" until the operator confirms again
static void act_set(uint8_t ident, uint8_t v, const char *why)
{	if(ident >= NID) return;
	if(C.act[ident] != v) logl('I', "%lu,act,%u,%u,%u,%s", (unsigned long)C.tour_abs, ident, C.act[ident], v, why);
	C.act[ident] = v; }
static void request_bind(uint8_t ident)
{	set_identity(ident); C.bind_req = true; C.bind_cycles = 0; enter(S_BIND);
	act_set(ident, A_NOT, "bind");
	logl('B', "%lu,%u,%02X,%02X,req,0,%02X", (unsigned long)C.tour_abs, ident, C.id0, C.id2, C.id1); }

// ------------------------------------------------------------------------------------------------ trials
static void acc_reset()
{	memset(C.win, 0, sizeof C.win); memset(C.nE, 0, sizeof C.nE); memset(C.nS, 0, sizeof C.nS); memset(C.nbad, 0, sizeof C.nbad);
	memset(C.wc, 0, sizeof C.wc); memset(C.run, 0, sizeof C.run); memset(C.omax, 0, sizeof C.omax); memset(C.g4, 0, sizeof C.g4);
	memset(C.tp, 0, sizeof C.tp); memset(C.tpat_last, 0, sizeof C.tpat_last); memset(C.ph, 0, sizeof C.ph);
	C.have_last = false; C.pidx = C.pideval = C.chg = C.ovr = C.txto = C.resid = 0; C.resid_sum = 0;
	C.xw = C.xrep = C.xbad = C.xoa_w = C.xoa_rep = C.sw = C.srep = 0;
	C.stick_chg = C.ele_chg = C.hubf = 0; C.thr_max = 0; C.ele_have = false; C.act_start = C.act[C.cur_ident]; }
static inline uint8_t cap8(uint16_t v) { return v > 255 ? 255 : (uint8_t)v; }
static uint8_t anchor_rank(uint16_t *rep_out, uint16_t *win_out, uint16_t *tot_out)
{	uint16_t rep[4] = {0,0,0,0}, w[4] = {0,0,0,0}, tot = 0;
	for(uint8_t p = 0; p < 8; p++) { uint8_t r = rank_at(p); rep[r] += C.nE[p] + C.nS[p]; w[r] += C.win[p]; tot += C.nE[p] + C.nS[p]; }
	uint8_t a = 0; for(uint8_t r = 1; r < 4; r++) if(rep[r] > rep[a]) a = r;
	if(rep_out) *rep_out = rep[a];
	if(win_out) *win_out = w[a];
	if(tot_out) *tot_out = tot;
	return a; }

// 3.4: the T line (and the retain-one D line) are formatted in steps, one step per service call, from a snapshot taken
// when the trial ends, so no single service call carries the whole formatting cost inside the RF schedule (3.2/3.3 showed
// one 100-400 us late SEND per trial). DUMP formats synchronously from the same snapshot code (idle only).
struct TSnap { uint16_t idx; TrialRec t; uint16_t w[4][8];
	unsigned order, rot, timing, s0, pideval, ref_anchor, supp, xt, xr, xw, xrep, xbad, xoa_w, xoa_rep, sw, srep, mode, xsup, pay,
		stick_chg, ele_chg, thr_max, hubf, comp, cond, arank, kept, cutlen, phase, probe, gapms, retain; };
static TSnap TS; static uint8_t ts_step; static char tbuf[400]; static int tn;
static void t_snap(uint16_t idx)
{	TS.idx = idx; TS.t = C.tr[idx % RING];
	uint16_t *src[4] = { C.win, C.nE, C.nS, C.nbad }; for(uint8_t k = 0; k < 4; k++) memcpy(TS.w[k], src[k], sizeof TS.w[k]);
	TS.order = C.order; TS.rot = C.rot; TS.timing = C.timing; TS.s0 = C.sorted[0]; TS.pideval = C.pideval; TS.ref_anchor = C.ref_anchor;
	TS.supp = C.supp; TS.xt = C.xt; TS.xr = C.xr; TS.xw = C.xw; TS.xrep = C.xrep; TS.xbad = C.xbad; TS.xoa_w = C.xoa_w; TS.xoa_rep = C.xoa_rep;
	TS.sw = C.sw; TS.srep = C.srep; TS.mode = C.cfg.mode; TS.xsup = C.xsup ? 1 : 0; TS.pay = C.pay;
	TS.stick_chg = C.stick_chg; TS.ele_chg = C.ele_chg; TS.thr_max = C.thr_max; TS.hubf = C.hubf;
	TS.retain = s_retain() ? 1 : 0; TS.comp = C.cfg.comp; TS.cond = TS.t.cond; TS.arank = C.s_arank; TS.kept = C.s_kept;
	TS.cutlen = C.sr_cutlen; TS.phase = C.sr_phase; TS.probe = C.sr_probe; TS.gapms = C.sr_gapms; }
static void t_wstr(uint8_t k)
{	for(uint8_t p = 0; p < 8; p++) tn += snprintf(tbuf + tn, sizeof tbuf - tn, p ? "/%u" : (k ? ",%u" : "%u"), TS.w[k][p]); }
static bool t_step()      // one formatting step; true when the lines have been written
{	const TrialRec &t = TS.t;
	switch(ts_step)
	{	case 1: tn = snprintf(tbuf, sizeof tbuf, "%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%d,", TS.idx, t.ident, (t.flags >> 5) & 1, t.cond,
				t.rp & 31, (t.rp >> 5) & 1, ((t.flags >> 6) & 3) + 1, TS.order, TS.rot, TS.timing, TS.s0, t.anchor, t.succ, t.lock); break;
		case 2: tn += snprintf(tbuf + tn, sizeof tbuf - tn, "%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,", t.phchg, t.outage, t.gaps4, t.pidx,
				TS.pideval, t.lat, t.chg, t.ovr, t.txto, t.resid, t.flags & 7, (t.flags >> 3) & 1, TS.ref_anchor); break;
		case 3: t_wstr(0); t_wstr(1); break;
		case 4: t_wstr(2); t_wstr(3); break;
		case 5: tn += snprintf(tbuf + tn, sizeof tbuf - tn, ",%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u", TS.supp, TS.xt, TS.xr,
				TS.xw, TS.xrep, TS.xbad, TS.xoa_w, TS.xoa_rep, TS.sw, TS.srep, TS.mode, TS.xsup, TS.pay, t.act & 3, (t.act >> 4) & 3,
				TS.stick_chg, TS.ele_chg, TS.thr_max, TS.hubf); break;
		case 6: logl('T', "%s", tbuf); break;
		case 7: if(TS.retain) logl('D', "%u,%u,%u,%u,%u,%u,%u,%u,%u", TS.idx, TS.comp, TS.cond, TS.arank, TS.kept, TS.cutlen, TS.phase, TS.probe, TS.gapms);
			ts_step = 0; return true; }
	ts_step++; return false; }
static void t_flush() { while(ts_step) t_step(); }
static void log_trial(uint16_t idx)          // synchronous (DUMP, idle); uses the current C values as before
{	if(!logfn) return;
	t_flush(); t_snap(idx); TS.retain = 0; ts_step = 1; t_flush(); }
static void log_trial_deferred(uint16_t idx) // end of a trial inside the RF path: snapshot now, format in later service calls
{	if(!logfn) return;
	t_flush(); t_snap(idx); ts_step = 1; }

static void finish_trial(uint8_t cond, uint8_t kind, uint8_t attempt)
{	uint16_t rep, w, tot; uint8_t a = anchor_rank(&rep, &w, &tot);
	TrialRec &t = C.tr[C.tr_n % RING];
	t.ident = C.cur_ident; t.cond = cond;
	t.rp = (uint8_t)((C.round & 31) | ((C.cfg.passes == 2 && C.plan_i >= C.plan_n / 2) ? 32 : 0));
	t.anchor = chan_of_rank(a);
	t.succ = w ? (uint16_t)(1000UL * rep / w) : 0;
	uint8_t p0 = 0; for(uint8_t p = 0; p < 8; p += 2) if(rank_at(p) == a) { p0 = p; break; }
	uint16_t n1 = C.nE[p0] + C.nS[p0], n2 = C.nE[p0 + 1] + C.nS[p0 + 1];
	int16_t s1 = n1 ? (int16_t)(100L * C.nS[p0] / n1) : 0, s2 = n2 ? (int16_t)(100L * C.nS[p0 + 1] / n2) : 0;
	t.lock = (int8_t)(s1 - s2);
	t.phchg = cap8(C.ph[a]); t.outage = cap8(C.omax[a]); t.gaps4 = cap8(C.g4[a]); t.pidx = cap8(C.pidx); t.lat = cap8(C.lat_slots);
	t.chg = cap8(C.chg); t.ovr = cap8(C.ovr); t.txto = cap8(C.txto); t.resid = cap8(C.resid);
	uint8_t reason = R_OK;
	const uint16_t min_rep = kind == K_REACQ ? 10 : C.cfg.mode == MD_X ? 25 : MIN_ANCHOR_REPLIES;
	if(C.ovr) reason = R_OVR; else if(C.txto) reason = R_TXTO;
	else if(s_retain()) reason = R_OK;     // 3.3 retain-one: dropouts and anchor changes are the outcome, never a reason to repeat
	else if(rep < min_rep) reason = R_OBS;
	else if(tot && 1000UL * rep / tot < (is_XSM(C.cfg.mode) ? 600u : SHARE_MIN_PM)) reason = R_SHARE;
	bool migr = C.ref_anchor && t.anchor != C.ref_anchor && reason == R_OK;
	if(migr)
	{	logl('M', "%lu,%u,%u,%u", (unsigned long)C.tour_abs, C.tr_n, C.ref_anchor, t.anchor);
		if(kind == K_STEADY && !s_retain()) reason = R_MIGR;   // steady comparisons need one anchor; a reacq migration is the outcome itself
		C.ref_anchor = t.anchor; }
	t.flags = (uint8_t)(reason | (migr ? 8 : 0) | (C.timing ? 16 : 0) | (kind == K_REACQ ? 32 : 0) | (((attempt - 1) & 3) << 6));
	t.act = (uint8_t)((C.act_start & 3) | ((C.act[C.cur_ident] & 3) << 4));
	log_trial_deferred(C.tr_n);
	if(C.cfg.mode == MD_X && kind == K_STEADY && reason == R_OK)
	{	const uint8_t ps = pslot(C.cur_ident);
		C.xc_n[ps][cond] += C.xw; C.xc_hit[ps][cond] += C.xrep; C.xc_bad[ps][cond] += C.xbad;
		C.xo_w[ps] += C.xoa_w; C.xo_rep[ps] += C.xoa_rep; }
	rec_trial(C.tr_n); C.tr_n++; C.trials_done++; }

// ------------------------------------------------------------------------------------------------ scoring
static float sd_of(const int16_t *v, uint8_t n, float m) { float s = 0; for(uint8_t i = 0; i < n; i++) { float d = v[i] - m; s += d * d; } return n > 1 ? sqrtf(s / (n - 1)) : 0; }
static void job_start(const int16_t *v, uint8_t n, bool one_sided)
{	if(n > sizeof(C.job.v) / 2) n = sizeof(C.job.v) / 2;
	memcpy(C.job.v, v, n * 2); C.job.n = n; C.job.one_sided = one_sided;
	int32_t s = 0; for(uint8_t i = 0; i < n; i++) s += v[i];
	C.job.obs = one_sided ? s : (s < 0 ? -s : s);
	C.job.total = n <= 14 ? (1UL << n) : 16384UL; C.job.done = 0; C.job.count = 0; C.job.rng = 0xC0FFEEu ^ n; C.job.active = n > 0; }
static const uint16_t JOB_ELEMS = 1536;  // sign-flip element operations per service call (~0.5 ms on the STM32)
static bool job_run()
{	if(!C.job.active) return true;
	uint16_t budget = C.job.n ? (uint16_t)(JOB_ELEMS / C.job.n) : 1; if(!budget) budget = 1;
	const bool exact = C.job.n <= 14;
	while(budget-- && C.job.done < C.job.total)
	{	int32_t s = 0; uint32_t word = exact ? C.job.done : 0;
		for(uint8_t i = 0; i < C.job.n; i++)
		{	if(!exact && (i & 31) == 0) word = xorshift(C.job.rng);
			s += ((word >> (i & 31)) & 1) ? -C.job.v[i] : C.job.v[i]; }
		int32_t stat = C.job.one_sided ? s : (s < 0 ? -s : s);
		if(stat >= C.job.obs) C.job.count++;
		C.job.done++; }
	if(C.job.done < C.job.total) return false;
	C.job.active = false; return true; }
static uint16_t job_p10k()
{	uint32_t c = C.job.count, t = C.job.total;
	if(C.job.n > 14) { c += 1; t += 1; }
	return t ? (uint16_t)(10000ULL * c / t) : 10000; }

// latest VALID steady trial per (round + 16*pass, condition) of one identity
static uint16_t mat[MAX_ROUNDS * 2][6];
static void build_matrix(uint8_t id)
{	memset(mat, 0, sizeof mat);
	uint16_t first = C.tr_n > RING ? C.tr_n - RING : 0;
	for(uint16_t i = first; i < C.tr_n; i++)
	{	const TrialRec &x = C.tr[i % RING];
		if(x.ident != id || x.cond > 5 || (x.flags & 32)) continue;
		uint8_t rp = (uint8_t)((x.rp & 15) + ((x.rp >> 5) & 1) * 16);
		uint16_t cur = mat[rp][x.cond];
		if(!cur || (C.tr[(cur - 1) % RING].flags & 7) || !(x.flags & 7)) mat[rp][x.cond] = (uint16_t)(i + 1); } }
static uint8_t paired(uint8_t a, uint8_t b, int16_t *d, uint8_t cap)
{	uint8_t n = 0;
	for(uint8_t rp = 0; rp < MAX_ROUNDS * 2 && n < cap; rp++)
	{	if(!mat[rp][a] || !mat[rp][b]) continue;
		const TrialRec &x = C.tr[(mat[rp][a] - 1) % RING], &y = C.tr[(mat[rp][b] - 1) % RING];
		if((x.flags & 7) || (y.flags & 7) || x.anchor != y.anchor) continue;
		d[n++] = (int16_t)x.succ - (int16_t)y.succ; }
	return n; }
static void contrast_finish(Contrast &c, const int16_t *d, uint8_t n, uint16_t p10k)
{	c.n = n; c.p10k = p10k;
	if(n < MIN_PAIRS) { c.verdict = C_INVALID; c.mean = 0; c.ci95 = c.ci90 = 0; return; }
	float m = 0; for(uint8_t i = 0; i < n; i++) m += d[i]; m /= n;
	float se = sd_of(d, n, m) / sqrtf((float)n);
	c.mean = (int16_t)lroundf(m); c.ci95 = (int16_t)lroundf(tq(T975, n - 1, 1.960f) * se); c.ci90 = (int16_t)lroundf(tq(T950, n - 1, 1.645f) * se);
	if(p10k < 500) c.verdict = m > 0 ? C_SIG_POS : C_SIG_NEG;
	else if(fabsf(m) + c.ci90 < DELTA_PM) c.verdict = C_EQUIV;
	else c.verdict = C_INCONCL; }
static void holm(Contrast *cs, uint8_t k)
{	uint8_t idx[15]; for(uint8_t i = 0; i < k; i++) idx[i] = i;
	for(uint8_t i = 0; i < k; i++) for(uint8_t j = i + 1; j < k; j++) if(cs[idx[j]].p10k < cs[idx[i]].p10k) { uint8_t t = idx[i]; idx[i] = idx[j]; idx[j] = t; }
	bool stop = false;
	for(uint8_t r = 0; r < k; r++)
	{	Contrast &c = cs[idx[r]]; if(c.verdict == C_INVALID) continue;
		bool sig = !stop && (uint32_t)c.p10k * (k - r) < 500;
		if(!sig) { stop = true; if(c.verdict == C_SIG_POS || c.verdict == C_SIG_NEG) c.verdict = C_INCONCL; } } }
static void order_means(uint8_t id)
{	for(uint8_t c = 0; c < 6; c++)
	{	int32_t s = 0, l = 0, o = 0; uint8_t n = 0, mg = 0;
		uint16_t first = C.tr_n > RING ? C.tr_n - RING : 0;
		for(uint16_t i = first; i < C.tr_n; i++)
		{	const TrialRec &x = C.tr[i % RING];
			if(x.ident != id || x.cond != c || (x.flags & 32)) continue;
			if(x.flags & 8) mg++;
			if(x.flags & 7) continue;
			s += x.succ; l += x.lock; o += x.outage; n++; }
		C.ordn[id][c] = n; C.ordmig[id][c] = mg;
		C.ordmean[id][c] = n ? (int16_t)(s / n) : 0; C.ordlock[id][c] = n ? (int8_t)(l / n) : 0; C.ordout[id][c] = n ? cap8((uint16_t)(o / n)) : 0; } }

static uint8_t sc_id, sc_k, sc_pair_a[18], sc_pair_b[18], sc_npairs; static int16_t sc_d[MAX_ROUNDS * 2];
static uint8_t n_main(uint8_t m) { return (is_AB(m) || m == MD_F) ? 3 : m == MD_S ? 1 : 0; }
// ---- mode X / M cell statistics (proportions; probes are single windows, so counts are binomial within a cell)
static float wilson_up(uint16_t k, uint16_t n, float z)
{	if(!n) return 1; float p = (float)k / n, z2 = z * z, d = 1 + z2 / n;
	return (p + z2 / (2 * n) + z * sqrtf(p * (1 - p) / n + z2 / (4.0f * n * n))) / d; }
static float z2p(uint16_t k1, uint16_t n1, uint16_t k2, uint16_t n2)      // two-proportion z, pooled
{	if(!n1 || !n2) return 0; float p = (float)(k1 + k2) / (n1 + n2); if(p <= 0 || p >= 1) return 0;
	return ((float)k1 / n1 - (float)k2 / n2) / sqrtf(p * (1 - p) * (1.0f / n1 + 1.0f / n2)); }
static uint8_t xv[2], xf[2]; static uint16_t xmax[2];
static void score_X(uint8_t id)
{	const uint8_t ps = pslot(id);
	uint8_t resp = 0, invalid = 0, none = 1; uint16_t mx = 0;
	for(uint8_t c = 0; c < X_NC; c++)
	{	const uint16_t n = C.xc_n[ps][c], k = C.xc_hit[ps][c];
		const uint8_t tr = (c & 15) >> 2, rr = c & 3, ctl_cell = c >= 16;
		rec_cell(id, ctl_cell ? 3 : 0, tr, rr, n, k);
		logl('Q', "X,%u,%u,%u,%u,%u,%u", id, tr, rr + (ctl_cell ? 4 : 0), n, k, C.xc_bad[ps][c]);   // rx field + 4 = matched control
		if(n < 20) { invalid = 1; continue; }
		if(c == 0 || c >= 16) continue;                                  // anchor/anchor (retune control) and the controls
		const uint8_t ctl = (uint8_t)(16 + c);                           // same transmit slot, same receive frequency, TX suppressed
		const float z = z2p(k, n, C.xc_hit[ps][ctl], C.xc_n[ps][ctl]);
		if(k >= 3 && z > 2.71f) resp = 1;                                  // one-sided, Bonferroni over 15 cells
		if(wilson_up(k, n, 1.645f) >= 0.020f) none = 0;
		uint16_t pm = (uint16_t)(1000UL * k / n); if(pm > mx) mx = pm; }
	// retune verification: anchor/anchor cell (retune path) vs anchor second packets on the normal path
	uint8_t flags = 0;
	const uint16_t n0 = C.xc_n[ps][0], k0 = C.xc_hit[ps][0]; const uint32_t no = C.xo_w[ps], ko = C.xo_rep[ps];
	if(n0 >= 20 && no >= 20)
	{	float p0 = (float)k0 / n0, po = (float)ko / no, d = p0 - po;
		float se = sqrtf(p0 * (1 - p0) / n0 + po * (1 - po) / no + 1e-9f);
		if(d - 1.645f * se > -0.100f) flags |= 1;                          // non-inferior: retune path at most 10 pp worse (one-sided 95 %); a timing failure would remove most replies
		if(d + 1.96f * se < 0) flags |= 2; }                               // retune path significantly worse
	xv[ps] = resp ? V_X_RESP : invalid ? V_X_INVALID : none ? V_X_NONE : V_X_INCONCL; xf[ps] = flags; xmax[ps] = mx;
	logl('Q', "XV,%u,%u,%u,%u,%u,%lu,%lu,%u", id, xv[ps], flags, n0, k0, (unsigned long)no, (unsigned long)ko, mx); }
static uint16_t mA_n[2], mA_h[2], mB_n[2], mB_h[2], mO_h[2], mO_n[2];
static void score_M(uint8_t id)
{	const uint8_t ps = pslot(id);
	mA_n[ps] = mA_h[ps] = mB_n[ps] = mB_h[ps] = mO_h[ps] = mO_n[ps] = 0;
	for(uint8_t cell = 0; cell < M_NCELL; cell++)
	{	const uint8_t ctx = cell >> 5, k = (cell >> 2) & 7, cr = cell & 3;
		const uint16_t n = C.mc_n[ps][cell], h = C.mc_hit[ps][cell];
		rec_cell(id, (uint8_t)(1 + ctx), k, cr, n, h);
		logl('Q', "M,%u,%u,%u,%u,%u,%u,%u,%ld,%u", id, ctx, k + 1, cr, n, h, C.mc_bad[ps][cell], (long)C.mc_drop[ps][cell], C.mc_mig[ps][cell]);
		if(cr == 1) { mA_n[ps] += n; mA_h[ps] += h; } else if(cr == 3) { mB_n[ps] += n; mB_h[ps] += h; } else if(cr == 2) { mO_n[ps] += n; mO_h[ps] += h; } } }
static void score_identity_start(uint8_t id)
{	sc_id = id; sc_k = 0; C.score_step = 1; if(C.K <= 6) order_means(id); build_matrix(id);
	sc_npairs = 0;
	const uint8_t m = C.cfg.mode;
	if(is_AB(m) || m == MD_F) { main_pairs(m, sc_pair_a, sc_pair_b); sc_npairs = 3; }
	if(m == MD_S) { sc_pair_a[0] = 3; sc_pair_b[0] = 2;                     // primary: suppress descending minus ascending neighbour
		sc_pair_a[1] = 1; sc_pair_b[1] = 0; sc_pair_a[2] = 2; sc_pair_b[2] = 0; sc_pair_a[3] = 3; sc_pair_b[3] = 0; sc_npairs = 4; }
	else if(m == MD_X || m == MD_M) { if(m == MD_X) score_X(id); else score_M(id); C.score_step = 4; }
	else if(m == MD_D) { sc_pair_a[0] = 1; sc_pair_b[0] = 0; sc_npairs = 1; }     // stock-like minus uniform
	else if(!is_AB(m)) for(uint8_t a = 0; a < C.K; a++) for(uint8_t b = a + 1; b < C.K; b++) { sc_pair_a[sc_npairs] = a; sc_pair_b[sc_npairs] = b; sc_npairs++; } }
static bool score_identity_run()
{	const uint8_t m = C.cfg.mode; const uint8_t nmain = n_main(m);
	if(C.score_step == 4) return true;
	if(C.score_step == 1)
	{	if(sc_k >= sc_npairs) { C.score_step = 3; return false; }
		uint8_t n = paired(sc_pair_a[sc_k], sc_pair_b[sc_k], sc_d, sizeof sc_d / 2);
		if(sc_k == 0 && nmain) { memcpy(C.dv[sc_id], sc_d, n * 2); C.dn[sc_id] = n; }
		job_start(sc_d, n, false); C.score_step = 2; return false; }
	if(C.score_step == 2)
	{	if(!job_run()) return false;
		uint8_t n = paired(sc_pair_a[sc_k], sc_pair_b[sc_k], sc_d, sizeof sc_d / 2);
		Contrast &c = sc_k < nmain ? C.res[sc_id][sc_k] : C.pairs[sc_k - nmain];
		c.a = sc_pair_a[sc_k]; c.b = sc_pair_b[sc_k];
		contrast_finish(c, sc_d, n, job_p10k());
		sc_k++; C.score_step = 1; return false; }
	// publication: primary asc-desc unadjusted (pre-registered), secondary contrasts Holm-adjusted
	if(nmain == 3) holm(&C.res[sc_id][1], 2);
	C.res_n[sc_id] = nmain;
	C.pairs_n = sc_npairs - nmain; if(C.pairs_n > 1) holm(C.pairs, C.pairs_n);
	for(uint8_t k = 0; k < nmain; k++)
	{	const Contrast &c = C.res[sc_id][k]; rec_contrast(sc_id, k, c);
		logl('R', "%u,main,%u,%u,%u,%u,%u,%d,%d,%d,%u", sc_id, k, c.a, c.b, c.n, c.verdict, c.mean, c.ci95, c.ci90, c.p10k); }
	for(uint8_t k = 0; k < C.pairs_n; k++)
	{	const Contrast &c = C.pairs[k]; rec_contrast(sc_id, (uint8_t)(k + nmain), c);
		logl('R', "%u,pair,%u,%u,%u,%u,%u,%d,%d,%d,%u", sc_id, k, c.a, c.b, c.n, c.verdict, c.mean, c.ci95, c.ci90, c.p10k); }
	for(uint8_t c = 0; c < C.K && c < 6; c++) rec_order(sc_id, c);
	return true; }

// final verdicts. Part A: stock references (factory directions known). Part B: discriminators (parity vs row).
static uint8_t fin_step, fin_part; static uint16_t fin_p1, fin_p2; static int16_t fin_m1, fin_m2, fin_ci90;
static int16_t mean_of(const int16_t *v, uint8_t n) { int32_t s = 0; for(uint8_t i = 0; i < n; i++) s += v[i]; return n ? (int16_t)(s / n) : 0; }
static uint8_t gather(bool partA, bool sign_rule, int16_t *out)
{	uint8_t n = 0, cap = sizeof(C.job.v) / 2;
	for(uint8_t id = 1; id <= 7; id++)
	{	if(!C.dn[id]) continue;
		if(partA != (id <= 2)) continue;                                        // refs in A, discriminators in B
		int8_t s = 1;
		if(sign_rule) s = partA ? ((id == ID_B1) ? -1 : 1)                       // factory: TX1 asc, TX2 desc
		                        : (predA_desc(ID_TAB[id][0], ID_TAB[id][1]) ? -1 : 1);  // + = parity rule predicts asc
		for(uint8_t i = 0; i < C.dn[id] && n < cap; i++) out[n++] = s * C.dv[id][i]; }
	return n; }
static int16_t fin_v[MAX_ROUNDS * 2 * 5];
static bool final_part(bool A)
{	if(fin_step == 0)
	{	uint8_t n = gather(A, true, fin_v); fin_m1 = mean_of(fin_v, n);
		float sd = sd_of(fin_v, n, fin_m1);
		fin_ci90 = n > 1 ? (int16_t)lroundf(tq(T950, n - 1, 1.645f) * sd / sqrtf((float)n)) : 32767;
		job_start(fin_v, n, A); fin_step = 1; return false; }
	if(fin_step == 1) { if(!job_run()) return false; fin_p1 = job_p10k();
		uint8_t n = gather(A, false, fin_v); fin_m2 = mean_of(fin_v, n);
		job_start(fin_v, n, false); fin_step = 2; return false; }
	if(!job_run()) return false;
	fin_p2 = job_p10k(); fin_step = 0;
	const bool generic = fin_p2 < 500;
	const bool comb_equiv = (fin_m1 < 0 ? -fin_m1 : fin_m1) + fin_ci90 < DELTA_PM;
	if(A)
	{	const Contrast &a = C.res[ID_92][0], &b = C.res[ID_B1][0];
		uint8_t v;
		if(a.verdict == C_INVALID || b.verdict == C_INVALID) v = V_A_INVALID;
		else if(fin_p1 < 500 && a.mean > 0 && b.mean < 0 && a.verdict != C_SIG_NEG && b.verdict != C_SIG_POS) v = V_A_VALIDATED;
		else if(generic) v = V_A_GENERIC;
		else if(comb_equiv && a.verdict != C_SIG_POS && a.verdict != C_SIG_NEG && b.verdict != C_SIG_POS && b.verdict != C_SIG_NEG) v = V_A_NOTVAL_EQUIV;
		else v = V_A_NOTVAL_INCONCL;
		C.verdictA = v; C.modeA_status = v == V_A_VALIDATED ? 1 : 2;
		C.vflagsA = generic ? 1 : 0; C.vmeanA = fin_m1; C.vpA = fin_p1; C.vciA = fin_ci90; C.vgmA = fin_m2; C.vgpA = fin_p2; }
	else
	{	uint8_t valid = 0, agreeA = 0, agreeB = 0, sig = 0;
		for(uint8_t id = 3; id <= 7; id++)
		{	const Contrast &c = C.res[id][0]; if(c.verdict == C_INVALID) continue; valid++;
			bool asc_better = c.mean > 0; bool a_pred_asc = !predA_desc(ID_TAB[id][0], ID_TAB[id][1]);
			if(c.mean != 0) { if(asc_better == a_pred_asc) agreeA++; else agreeB++; }
			if(c.verdict == C_SIG_POS || c.verdict == C_SIG_NEG) sig++; }
		uint8_t v;
		if(valid < 3) v = V_B_INVALID;
		else if(fin_p1 < 500 && fin_m1 > 0 && agreeA >= 3 && agreeA * 4 >= valid * 3) v = V_B_FAV_PARITY;
		else if(fin_p1 < 500 && fin_m1 < 0 && agreeB >= 3 && agreeB * 4 >= valid * 3) v = V_B_FAV_ROW;
		else if(comb_equiv && (!sig || generic)) v = V_B_NEITHER;
		else v = V_B_INCONCL;
		uint8_t ctrl_bad = 0;
		for(uint8_t id = 8; id <= 11; id++) { const Contrast &c = C.res[id][0];
			if(c.verdict == C_SIG_POS || c.verdict == C_SIG_NEG) { bool asc = c.verdict == C_SIG_POS; if(asc == predA_desc(ID_TAB[id][0], ID_TAB[id][1])) ctrl_bad = 1; } }
		C.verdictB = v; C.vflagsB = (generic ? 1 : 0) | (C.modeA_status << 1) | (ctrl_bad << 3);
		C.vmeanB = fin_m1; C.vpB = fin_p1; C.vciB = fin_ci90; C.vgmB = fin_m2; C.vgpB = fin_p2; }
	logl('V', "%c,%u,%u,%d,%d,%u,%d,%u", A ? 'A' : 'B', A ? C.verdictA : C.verdictB, A ? C.vflagsA : C.vflagsB, fin_m1, fin_ci90, fin_p1, fin_m2, fin_p2);
	rec_verdict_part(A ? 1 : 2);
	return true; }
// mode S: does the suppression contrast (desc-neighbour minus asc-neighbour suppressed) follow the factory direction of the
// two stock identities? Two-sided, because no rule fixes in advance which sign a factory-following receiver would show.
static bool final_S()
{	if(fin_step == 0)
	{	uint8_t n = 0; const bool refs = C.dn[ID_92] && C.dn[ID_B1];
		for(uint8_t id = 0; id < NID; id++) { if(!C.dn[id]) continue; int8_t sg = (refs && id == ID_B1) ? -1 : 1;
			for(uint8_t i = 0; i < C.dn[id] && n < sizeof fin_v / 2; i++) fin_v[n++] = sg * C.dv[id][i]; }
		fin_m1 = mean_of(fin_v, n); float sd = sd_of(fin_v, n, fin_m1);
		fin_ci90 = n > 1 ? (int16_t)lroundf(tq(T950, n - 1, 1.645f) * sd / sqrtf((float)n)) : 32767;
		job_start(fin_v, n, false); fin_step = 1; return false; }
	if(fin_step == 1) { if(!job_run()) return false; fin_p1 = job_p10k();
		uint8_t n = 0; for(uint8_t id = 0; id < NID; id++) for(uint8_t i = 0; i < C.dn[id] && n < sizeof fin_v / 2; i++) fin_v[n++] = C.dv[id][i];
		fin_m2 = mean_of(fin_v, n); job_start(fin_v, n, false); fin_step = 2; return false; }
	if(!job_run()) return false;
	fin_p2 = job_p10k(); fin_step = 0;
	const bool refs = C.dn[ID_92] && C.dn[ID_B1];
	uint8_t valid = 0; for(uint8_t id = 0; id < NID; id++) if(C.res_n[id] && C.res[id][0].verdict != C_INVALID) valid++;
	const bool comb_equiv = (fin_m1 < 0 ? -fin_m1 : fin_m1) + fin_ci90 < DELTA_PM;
	const int16_t ma = C.res[ID_92][0].mean, mb = C.res[ID_B1][0].mean;
	const bool opp = (ma > 0 && mb < 0) || (ma < 0 && mb > 0), same = (ma > 0 && mb > 0) || (ma < 0 && mb < 0);
	uint8_t v;
	if(!valid || (C.cfg.ident == ID_REFS && valid < 2)) v = V_S_INVALID;
	else if(refs && fin_p1 < 500 && opp) v = V_S_IDDEP;                   // effect present and its sign flips with the factory direction
	else if(fin_p2 < 500 && (!refs || same)) v = V_S_GENERIC;             // effect present with the same sign (or one identity only)
	else if(comb_equiv) v = V_S_EQUIV;
	else v = V_S_INCONCL;
	C.verdictS = v; C.vflagsS = (uint8_t)((refs ? 1 : 0) | (fin_m1 > 0 ? 2 : 0) | (fin_p2 < 500 ? 4 : 0));
	C.vmeanS = fin_m1; C.vpS = fin_p1; C.vciS = fin_ci90;
	logl('V', "S,%u,%u,%d,%d,%u,%d,%u", v, C.vflagsS, fin_m1, fin_ci90, fin_p1, fin_m2, fin_p2);
	rec_verdict_part(9); return true; }
// mode X: combined over the identities in the plan
static void final_X()
{	const uint8_t n = C.plan_n / C.cfg.passes > 1 ? 2 : 1;
	uint8_t v = V_X_NONE, f = 1; uint16_t mx = 0;
	for(uint8_t ps = 0; ps < n; ps++)
	{	if(xv[ps] == V_X_RESP) { v = V_X_RESP; f |= (uint8_t)(4 << ps); }
		else if(v != V_X_RESP && xv[ps] == V_X_INVALID) v = V_X_INVALID;
		else if(v == V_X_NONE && xv[ps] == V_X_INCONCL) v = V_X_INCONCL;
		if(!(xf[ps] & 1)) f &= (uint8_t)~1;
		if(xf[ps] & 2) f |= 2;
		if(xmax[ps] > mx) mx = xmax[ps]; }
	C.verdictX = v; C.vflagsX = f; C.vmean = (int16_t)mx; C.vp10k = 0;
	logl('V', "X,%u,%u,%u,0,0,0,0", v, f, mx);
	rec_verdict_part(8); }
// mode M: is the response at the ascending (A) vs descending (B) neighbour of the anchor predictive of factory order?
static void final_M()
{	const bool two = C.plan_n / C.cfg.passes > 1;
	const uint8_t i92 = two ? pslot(ID_92) : 0, iB1 = two ? pslot(ID_B1) : 0;
	float z0 = z2p(mA_h[0], mA_n[0], mB_h[0], mB_n[0]);
	uint8_t v; float Z = z0, G = 0;
	const bool few = mA_n[0] < 20 || mB_n[0] < 20 || (two && (mA_n[1] < 20 || mB_n[1] < 20));
	bool nosig = wilson_up(mA_h[0] + mB_h[0], mA_n[0] + mB_n[0], 1.645f) < 0.030f;
	if(two)
	{	float z92 = z2p(mA_h[i92], mA_n[i92], mB_h[i92], mB_n[i92]), zB1 = z2p(mA_h[iB1], mA_n[iB1], mB_h[iB1], mB_n[iB1]);
		Z = (z92 - zB1) * 0.70710678f; G = (z92 + zB1) * 0.70710678f;
		nosig = nosig && wilson_up(mA_h[1] + mB_h[1], mA_n[1] + mB_n[1], 1.645f) < 0.030f;
		if(few) v = V_M_INVALID;
		else if(Z > 1.645f && z92 > 0 && zB1 < 0) v = V_M_FACTORY;          // A>B for 08 00 92 (asc) and B>A for 08 00 B1 (desc)
		else if(Z < -1.645f && z92 < 0 && zB1 > 0) v = V_M_CONTRA;
		else if(G > 1.96f || G < -1.96f) v = V_M_GENERIC;
		else if(nosig) v = V_M_NOSIG;
		else v = V_M_INCONCL; }
	else
	{	if(few) v = V_M_INVALID;
		else if(z0 > 1.96f) v = V_M_DIR_ASC;
		else if(z0 < -1.96f) v = V_M_DIR_DESC;
		else if(nosig) v = V_M_NOSIG;
		else v = V_M_INCONCL; }
	C.verdictM = v; C.vflagsM = (uint8_t)(two ? 1 : 0);
	C.vmeanM = mA_n[0] && mB_n[0] ? (int16_t)(1000L * mA_h[0] / mA_n[0] - 1000L * mB_h[0] / mB_n[0]) : 0;
	C.vpM = (uint16_t)(int16_t)lroundf(Z * 100);
	logl('V', "M,%u,%u,%d,%d,%d,%u,%u,%u,%u,%u,%u,%u,%u", v, C.vflagsM, C.vmeanM, (int)lroundf(Z * 100), (int)lroundf(G * 100),
		mA_h[0], mA_n[0], mB_h[0], mB_n[0], mA_h[1], mA_n[1], mB_h[1], mB_n[1]);
	rec_verdict_part(10); }
static bool final_run()
{	const uint8_t m = C.cfg.mode;
	if(m == MD_X) { final_X(); C.verdict = C.verdictX; return true; }
	if(m == MD_M) { final_M(); C.verdict = C.verdictM; return true; }
	if(m == MD_S && C.cfg.comp) { C.verdictS = V_SR_HOST; logl('V', "SR,%u", (unsigned)V_SR_HOST); rec_verdict_part(9); C.verdict = C.verdictS; return true; }
	if(m == MD_S) { if(!final_S()) return false; C.verdict = C.verdictS; return true; }
	if(m == MD_C || m == MD_D || m == MD_E || m == MD_P)
	{	uint8_t sig = 0, eq = 0, val = 0;
		for(uint8_t k = 0; k < C.pairs_n; k++) { const Contrast &c = C.pairs[k]; if(c.verdict == C_INVALID) continue; val++;
			if(c.verdict == C_SIG_POS || c.verdict == C_SIG_NEG) sig++; else if(c.verdict == C_EQUIV) eq++; }
		C.verdict = !val ? V_INVALID : sig ? V_DIFF : (eq == val ? V_EQUIV : V_INCONCL);
		C.vflags = sig > 15 ? 15 : sig; C.vmean = 0; C.vp10k = 0;
		if(m == MD_D && C.pairs_n) { C.vmean = C.pairs[0].mean; C.vp10k = C.pairs[0].p10k; }
		logl('V', "%u,%u,%u,%d,0,%u,0,0", m, C.verdict, C.vflags, C.vmean, C.vp10k);
		rec_verdict_part(m); return true; }
	const bool needA = m == MD_A || m == MD_F, needB = m == MD_B || m == MD_F;
	if(fin_part == 0) fin_part = needA ? 1 : 2;
	if(fin_part == 1) { if(!final_part(true)) return false; fin_part = needB ? 2 : 3; return false; }
	if(fin_part == 2) { if(!final_part(false)) return false; fin_part = 3; }
	C.verdict = needB ? C.verdictB : C.verdictA;
	return true; }

// ------------------------------------------------------------------------------------------------ sequencing
static void stage_cond(uint8_t cond)
{	uint8_t o, t, r; cond_apply(cond, o, t, r); stage(o, t, r);
	const uint8_t a = anchor_r();
	if(s_retain())                  // retain-one. Compl 1: 0 control; 1..4 keep only frequency rank cond-1 (absolute, ascending).
	{	                            // Compl 2 (3.4, targeted): 0 control; 1 keep tmap[anchor rank] (0..3, 8 = none, 9 = no cut)
		uint8_t ar = 0xFF; for(uint8_t r = 0; r < 4; r++) if(C.sorted[r] == C.ref_anchor) ar = r;
		C.s_arank = ar;
		uint8_t kept = 0xFF;
		if(cond) kept = C.cfg.comp == 2 ? (ar < 4 ? C.tmap[ar] : 9) : (uint8_t)(cond - 1);
		if(kept == 9) kept = 0xFF;
		C.s_kept = kept; C.sr_gap_done = false;
		C.s_supp = kept < 4 ? (uint8_t)(0xF & ~(1 << kept)) : kept == 8 ? 0xF : 0; }
	else if(C.cfg.mode == MD_S)     // 0 none, 1 every non-anchor rank, 2 ascending neighbour of the anchor, 3 descending neighbour
		C.s_supp = cond == 1 ? (uint8_t)(0xF & ~(1 << a)) : cond == 2 ? (uint8_t)(1 << ((a + 1) & 3)) : cond == 3 ? (uint8_t)(1 << ((a + 3) & 3)) : 0;
	if(C.cfg.mode == MD_X)          // second packet of the dwell on tx rank t (anchor-relative), listened on rx rank r;
	{	                            // cond 16..31: the matched control of cell cond-16 (same slot and rx channel, TX suppressed)
		const uint8_t c = cond & 15, tr = c >> 2, rr = c & 3;
		C.s_xt = (uint8_t)((a + tr) & 3); C.s_xr = (uint8_t)((a + rr) & 3); C.s_xsup = cond >= 16; }
	if(C.cfg.mode == MD_P) C.s_pay = cond; }
static void build_round()
{	C.rq_n = 0; C.rq_i = 0;
	if(C.cfg.mode == MD_F || C.cfg.mode == MD_X || C.cfg.mode == MD_S || C.cfg.mode == MD_P)      // random permutation per round (seeded, logged)
	{	for(uint8_t k = 0; k < C.K; k++) { C.rq_cond[C.rq_n] = k; C.rq_att[C.rq_n++] = 1; } shuffle(C.rq_cond, C.rq_n); }
	else for(uint8_t k = 0; k < C.K; k++) { C.rq_cond[C.rq_n] = design_sym(C.K, (uint8_t)(C.round + C.row_off + C.plan_i), k); C.rq_att[C.rq_n++] = 1; } }
static void build_reacq()
{	C.rq_n = 0; C.rq_i = 0; C.in_reacq = true;
	for(uint8_t r = 0; r < RQ_REPS; r++) { uint8_t p[6] = {0,1,2,3,4,5}; shuffle(p, C.K); for(uint8_t k = 0; k < C.K; k++) { C.rq_cond[C.rq_n] = p[k]; C.rq_att[C.rq_n++] = 1; } } }
// mode M probe queue
static void m_build_round() { C.m_qn = M_NCELL; C.m_qi = 0; for(uint8_t i = 0; i < M_NCELL; i++) { C.m_q[i] = i; C.m_qa[i] = 1; } shuffle(C.m_q, M_NCELL); }
static void m_requeue() { if(C.m_qa[C.m_qi] < MAX_ATTEMPTS && C.m_qn < sizeof C.m_q) { C.m_q[C.m_qn] = C.m_q[C.m_qi]; C.m_qa[C.m_qn] = (uint8_t)(C.m_qa[C.m_qi] + 1); C.m_qn++; } }
static void enter_acq() { act_set(C.cur_ident, A_UNKNOWN, "reacquisition"); stage(O_TABLE, 0, 0); enter(S_ACQ); acc_reset(); C.acq_tries = 0; C.acq_lat = 0; C.acq_open = true; }
static void gap_start(uint32_t us) { C.gap_pending = us; C.gap_wake = 0; C.lw_gap = us; act_set(C.cur_ident, A_UNKNOWN, "gap"); }
static void m_enter_rec() { stage(C.cfg.order, C.cfg.timing, 0); enter(S_MREC); acc_reset(); C.m_armed = C.m_probe_done = false; }
static void m_next(bool reacq)
{	if(++C.m_qi >= C.m_qn)
	{	if(++C.round >= C.cfg.rounds) { enter(S_SCORE); score_identity_start(C.plan_ids[C.plan_i]); return; }
		m_build_round(); }
	if(reacq) enter_acq(); else m_enter_rec(); }
static void start_trial()
{	stage_cond(C.rq_cond[C.rq_i]);
	if(C.in_reacq) { enter(S_RQSET); return; }
	enter(S_SETTLE); C.lat_slots = 0; C.lat_open = true; }
static void begin_identity()
{	uint8_t id = C.plan_ids[C.plan_i];
	C.round = 0; C.ref_anchor = 0; C.acq_tries = 0; C.dn[id] = 0; C.in_reacq = false; C.m_qn = 0; C.m_qi = 0;
	if(id == C.bound_ident && C.cur_ident == id) { stage(O_TABLE, 0, 0); enter(S_ACQ); acc_reset(); C.acq_lat = 0; C.acq_open = true; }
	else request_bind(id); }
static void after_trial(bool valid)
{	// repeat an invalid trial (same condition, same round) after the round's scheduled trials
	if(!valid && C.rq_att[C.rq_i] < MAX_ATTEMPTS && C.rq_n < sizeof C.rq_cond)
	{	C.rq_cond[C.rq_n] = C.rq_cond[C.rq_i]; C.rq_att[C.rq_n] = (uint8_t)(C.rq_att[C.rq_i] + 1); C.rq_n++; }
	if(++C.rq_i < C.rq_n) { start_trial(); return; }
	if(C.in_reacq) { C.in_reacq = false; enter(S_SCORE); score_identity_start(C.plan_ids[C.plan_i]); return; }
	if(++C.round < C.cfg.rounds) { build_round(); start_trial(); return; }
	if(C.cfg.mode == MD_F || (C.cfg.mode == MD_S && !C.cfg.comp)) { build_reacq(); start_trial(); return; }
	enter(S_SCORE); score_identity_start(C.plan_ids[C.plan_i]); }
static void session_start()
{	C.session++;
	C.seed = 0x9E3779B9u ^ (C.session * 2654435761u) ^ (C.own0 << 8) ^ C.own2; C.rng = C.seed ? C.seed : 1;
	make_plan(); C.plan_i = 0; C.trials_done = 0; C.tr_n = 0; fin_step = 0; fin_part = 0;
	memset(C.dn, 0, sizeof C.dn); memset(C.res, 0, sizeof C.res); memset(C.res_n, 0, sizeof C.res_n); C.pairs_n = 0;
	C.verdict = C.verdictA = C.verdictB = C.verdictX = C.verdictS = C.verdictM = V_NONE; C.err = E_NONE;
	memset(C.xc_n, 0, sizeof C.xc_n); memset(C.xc_hit, 0, sizeof C.xc_hit); memset(C.xc_bad, 0, sizeof C.xc_bad); memset(C.xo_w, 0, sizeof C.xo_w); memset(C.xo_rep, 0, sizeof C.xo_rep);
	memset(C.mc_n, 0, sizeof C.mc_n); memset(C.mc_hit, 0, sizeof C.mc_hit); memset(C.mc_bad, 0, sizeof C.mc_bad); memset(C.mc_mig, 0, sizeof C.mc_mig); memset(C.mc_drop, 0, sizeof C.mc_drop);
	memset(xv, 0, sizeof xv); memset(xf, 0, sizeof xf); memset(xmax, 0, sizeof xmax);
	if(logfn)
	{	char ids[3 * NID * 2 + 1]; int n = 0; ids[0] = 0;
		for(uint8_t i = 0; i < C.plan_n; i++) n += snprintf(ids + n, sizeof ids - n, i ? "/%02X" : "%02X", C.plan_ids[i] == ID_CUST ? C.cust2 : C.plan_ids[i] ? ID_TAB[C.plan_ids[i]][1] : C.own2);
		logl('C', "%u,%u,%u,%u,%u,%u,%u,%u,%u,%08lX,%s,%u,%u,%u,%u,%u", C.session, C.cfg.mode, C.cfg.ident, C.cfg.order, C.cfg.timing, C.cfg.rounds,
			C.cfg.comp, C.cfg.passes, C.cfg.gap, (unsigned long)C.seed, ids, settle_slots(), meas_slots(), OVR_US, MIN_PAIRS, DELTA_PM); C.row_log = true; }
	if(C.cfg.mode == MD_LIVE || C.cfg.mode == MD_T)
	{	uint8_t id = C.cfg.ident;
		C.plan_n = 1; C.plan_ids[0] = id; C.round = 0;
		if(id != C.bound_ident || C.cur_ident != id) request_bind(id);
		else { enter(S_ACQ); acc_reset(); C.acq_lat = 0; C.acq_open = true; }
		return; }
	if(C.cfg.mode != MD_M) build_round();
	begin_identity(); }
static void session_stop(uint8_t why)
{	(void)why; enter(S_IDLE); stage(O_TABLE, 0, 0); C.tag_offset = 0; C.bind_cancel_req = C.bind_req = false; C.in_reacq = false; }

// ------------------------------------------------------------------------------------------------ public API
static void init(uint8_t own0, uint8_t own2, uint8_t bound_ident_is_own)
{	memset(&C, 0, sizeof C);
	C.own0 = own0; C.own2 = own2; C.row_ovr = 0xFF;
	C.cfg.mode = MD_F; C.cfg.ident = ID_92; C.cfg.order = O_TABLE; C.cfg.timing = 0; C.cfg.rounds = 10; C.cfg.comp = 0; C.cfg.passes = 1; C.cfg.gap = 0;
	set_identity(ID_OWN); C.bound_ident = bound_ident_is_own ? ID_OWN : 0xFF;
	C.order = O_TABLE; C.timing = 0; C.rot = 0; C.exp_us = PERIOD_U;
	C.sr_cutlen = SR_CUT; C.sr_phase = 0; C.sr_probe = 0; C.sr_gapms = 0; for(uint8_t i = 0; i < 4; i++) C.tmap[i] = 9;
	C.s_kept = 0xFF; C.s_arank = 0xFF;
	C.state = S_IDLE; C.dump_i = -1; }
static void set_log(LogFn f, DropFn d, const char *build) { logfn = f; dropfn = d; build_id = build; }
static bool take_bind_request(uint8_t &id0, uint8_t &id1, uint8_t &id2) { if(!C.bind_req) return false; C.bind_req = false; id0 = C.id0; id1 = C.id1; id2 = C.id2; return true; }
static bool bind_cancel() { if(!C.bind_cancel_req) return false; C.bind_cancel_req = false; return true; }
static void on_acq_cycle() { if(C.bind_cycles < 0xFFFF) C.bind_cycles++; if(C.bind_cycles == 1900) C.err = E_BIND_WAIT; }     // ~30 s
static void on_flight_start(bool bound)
{	C.have_prev = false;
	if(bound) C.bound_ident = C.cur_ident;
	if(C.state == S_BIND)
	{	logl('B', "%lu,%u,%02X,%02X,%s,%u,%02X", (unsigned long)C.tour_abs, C.cur_ident, C.id0, C.id2, bound ? "ack" : "cancel", C.bind_cycles, C.id1);
		push_rec(T_ACQ, (int16_t)(C.cur_ident | ((bound ? 1 : 0) << 4)), (int16_t)C.bind_cycles, -1);
		if(!bound) act_set(C.cur_ident, A_UNKNOWN, "bind cancelled, link resumed");
		C.err = E_NONE; stage(O_TABLE, 0, 0); enter(S_ACQ); acc_reset(); C.acq_tries = 0; C.acq_lat = 0; C.acq_open = true; } }
static void cancel_bind_to_bound() { if(C.bound_ident != 0xFF) set_identity(C.bound_ident); C.bind_cancel_req = true; }

// send: transmit this slot. channel: TX channel. rx: listening channel (differs only for mode X/M probes).
// suppress: do not key the transmitter (sequence, payload and control PID still advance), listen on rx.
// detour: channel written to RF_CH between TX complete and the RX switch, before rx (retune-path control, mode X)
// pay: override the radio's aileron/elevator/rudder with ail/ele/rud (automated modes, LIVE neutral). thr_cap: 0 = throttle
// byte forced to zero (always, except inside an INIT window, where the radio throttle is passed but capped at thr_cap)
struct SlotPlan { bool send, wake; uint8_t channel, rx, detour; bool suppress; uint16_t period; uint16_t gap; int8_t elev;
                  bool pay; uint8_t ail, ele, rud, thr_cap, thr_force; };   // thr_force (3.3 INIT AUTO): module-generated throttle byte
static inline bool trial_state(uint8_t s) { return s == S_SETTLE || s == S_MEAS || s == S_GAP || s == S_RQSET || s == S_RQMEAS; }
static inline bool counted_state(uint8_t s) { return trial_state(s) || s == S_MREC || s == S_MARM || s == S_MPOST; }
// FLIGHT_SEND entry. pos = packet_count & 7 before the increment. now_us = micros(). ctl_pid: control PID this packet
// carries (or would carry). seq: packet_count. O(1), no formatting.
static SlotPlan slot_begin(uint8_t pos, uint32_t now_us, uint8_t ctl_pid = 0, uint8_t seq = 0)
{	SlotPlan pl; pl.send = true; pl.wake = false; pl.gap = 0; pl.elev = 0; pl.suppress = false; pl.detour = 0;
	pl.pay = false; pl.ail = pl.ele = pl.rud = NEUTRAL; pl.thr_cap = 0; pl.thr_force = 0;
	// controlled gap: frozen schedule, returned in chunks of at most 30 ms (callbacks must stay below 32,768 us)
	if(s_retain() && C.sr_gapms && !C.sr_gap_done && C.s_kept != 0xFF && C.state == S_MEAS && C.slot_in_state >= C.sr_phase && pos == 0)
	{	C.sr_gap_done = true; gap_start((uint32_t)C.sr_gapms * 1000UL); }
	// 3.4.1: the last GAP_WAKE_US of every frozen gap is a separate chunk flagged wake: the glue powers the radio up into
	// standby (TX FIFO flushed, nothing keyed) so the crystal is running when the first resumed packet is sent. The total
	// gap, the resume instant, the frozen sequence and PID are unchanged; only the chunking differs. A gap shorter than
	// GAP_WAKE_US is one wake chunk. No chunk after the first exceeds 30 ms, and none but the wake chunk is < GAP_LAST_MIN.
	if((C.gap_pending || C.gap_wake) && pos == 0)
	{	uint16_t ch;
		pl.send = false; pl.channel = pl.rx = 0; pl.period = 0;
		if(C.gap_pending)
		{	const uint32_t p = C.gap_pending;
			ch = (uint16_t)(p > 30000 ? (p - 30000 < GAP_LAST_MIN ? p - GAP_LAST_MIN : 30000) : p);
			C.gap_pending -= ch;
			if(!C.gap_pending)
			{	if(ch > GAP_WAKE_US) { C.gap_wake = GAP_WAKE_US; ch -= GAP_WAKE_US; }
				else pl.wake = true; } }
		else { ch = C.gap_wake; C.gap_wake = 0; pl.wake = true; }
		if(pl.wake) { C.lw_lead = ch; C.lw_wait = true; }
		pl.gap = ch; C.gap_done += ch;
		if(!C.gap_pending && !C.gap_wake) C.m_gap_need = false;
		return pl; }
	C.slot_abs++;
	int16_t dv16 = 0;
	if(C.have_prev)
	{	uint32_t dt = now_us - C.t_prev_send; int32_t dev = (int32_t)dt - (int32_t)(C.exp_us + C.gap_done);
		uint32_t ad = dev < 0 ? -dev : dev;
		dv16 = (int16_t)(dev > 32767 ? 32767 : dev < -32767 ? -32767 : dev);
		if(ad > C.tdev) C.tdev = (uint16_t)(ad > 0xFFFF ? 0xFFFF : ad);
		if(ad > OVR_US)
		{	C.ovr_total++;
			if(counted_state(C.state)) C.ovr++;
			if(C.ovq_n < 4) { C.ovq_slot[C.ovq_n] = C.slot_abs; C.ovq_dev[C.ovq_n] = dv16; C.ovq_n++; } }
		if(C.state == S_MEAS) { if(ad > C.resid) C.resid = (uint16_t)(ad > 0xFFFF ? 0xFFFF : ad); C.resid_sum += ad; } }
	if(C.lw_wait) { C.lw_wait = false; C.lw_slot = true; C.lw_dev = dv16; C.lw_tour = C.tour_abs + (pos == 0 ? 1 : 0); }
	C.t_prev_send = now_us; C.have_prev = true; C.gap_done = 0;
	if(pos == 0 && C.row_pending) { C.row_pending = false; sort4(HOP[eff_row()], C.sorted); C.row_log = true; }
	if(pos == 0)
	{	C.tour_abs++; C.wseq0 = seq; C.wt0 = now_us;
		if(C.state == S_MEAS)
			for(uint8_t r = 0; r < 4; r++)
			{	uint8_t a = C.tp[r][0], b = C.tp[r][1]; uint8_t pat = (a == 2 && b == 1) ? 1 : (a == 1 && b == 2) ? 2 : 0;   // SE=1, ES=2
				if(pat && C.tpat_last[r] && pat != C.tpat_last[r]) C.ph[r]++;
				if(pat) C.tpat_last[r] = pat; }
		memset(C.tp, 0, sizeof C.tp);
		if(C.staged) { C.order = C.s_order; C.timing = C.s_timing; C.rot = C.s_rot; C.supp = C.s_supp; C.xt = C.s_xt; C.xr = C.s_xr; C.xsup = C.s_xsup; C.pay = C.s_pay; C.staged = false;
			if(C.state == S_SETTLE) { C.lat_slots = 0; C.lat_open = true; } } }
	C.pos = pos; C.rank_now = rank_at(pos); C.probe_pos = 0xFF;
	pl.channel = pl.rx = chan_of_rank(C.rank_now);
	char iv = 'n';
	// 3.3 retain-one: suppression only during the first SR_CUT measured slots (settle = normal 4-channel lead-in, then resume)
	if(s_retain())
	{	// cut window: [phase, phase + cutlen) measured slots. probe (3.4): the kept channel once every sr_probe slots,
		// in any slot position, every other slot suppressed. Otherwise the kept channel keeps its own slots.
		const bool cut = C.state == S_MEAS && C.s_kept != 0xFF && C.slot_in_state >= C.sr_phase && C.slot_in_state < C.sr_phase + C.sr_cutlen;
		if(cut && C.sr_probe && C.s_kept < 4)
		{	if((uint16_t)(C.slot_in_state - C.sr_phase) % C.sr_probe == 0) { pl.channel = pl.rx = chan_of_rank(C.s_kept); iv = 'K'; }
			else { pl.suppress = true; iv = 'S'; } }
		else if(cut && ((C.supp >> C.rank_now) & 1)) { pl.suppress = true; iv = 'S'; } }
	else if(trial_state(C.state) && ((C.supp >> C.rank_now) & 1)) { pl.suppress = true; iv = 'S'; }
	// mode X: second packet of the dwell on tx rank xt, listened on rank xr (4: tx suppressed, listened on the anchor)
	if(C.state == S_MEAS && C.xt != 0xFF && (pos & 1) && C.rank_now == C.xt)
	{	C.probe_pos = pos;
		if(C.xsup) { pl.suppress = true; pl.rx = chan_of_rank(C.xr); iv = 'C'; }
		else if(C.xr == C.xt && pl.channel == C.ref_anchor) { pl.detour = chan_of_rank((uint8_t)((C.xt + 2) & 3)); iv = 'D'; }   // anchor/anchor: retune-path control
		else { pl.rx = chan_of_rank(C.xr); iv = 'P'; } }
	// mode M, isolated variant (Compl = 1): the slots between the arming reply and the probe are suppressed (timing kept,
	// sequence and control PID advance as if sent; the module listens on the scheduled channel)
	if(C.state == S_MARM && C.m_armed && !C.m_probe_done && C.cfg.comp && C.slot_abs < C.m_target) { pl.suppress = true; iv = 'S'; }
	// mode M: single probe packet k slots after a confirmed anchor reply, transmitted and received on the probe channel
	if(C.state == S_MARM && C.m_armed && !C.m_probe_done && C.slot_abs == C.m_target)
	{	const uint8_t cr = C.m_q[C.m_qi] & 3;
		C.m_sched = pl.channel; pl.channel = pl.rx = chan_of_rank((uint8_t)((C.m_arank + cr) & 3)); C.probe_pos = pos; C.m_ppos = pos; iv = 'P'; }
	pl.period = C.timing ? ((pos & 1) ? PERIOD_S_OUT : PERIOD_S_IN) : PERIOD_U;
	C.exp_us = pl.period;
	if(C.state == S_TAG && C.tag_offset && (C.tag_target == 0xFF || C.tag_target == pl.channel)) pl.elev = C.tag_offset;
	// control payload: radio sticks only when idle, in LIVE (unless LIVE neutral) and in servo-tag mode
	const bool session = C.state != S_IDLE && C.state != S_DONE && C.state != S_PAUSE;
	const bool manual = !session || C.cfg.mode == MD_T || (C.cfg.mode == MD_LIVE && !C.cfg.comp);
	if(!manual)
	{	pl.pay = true;
		if(trial_state(C.state) && C.pay != 0xFF && C.pay)
		{	const bool anc = pl.channel == C.ref_anchor;
			const bool vary = C.pay == 2 || (C.pay == 3 && anc) || (C.pay == 4 && !anc);
			if(C.pay == 1) pl.ele = NEUTRAL + PAY_DELTA;
			else if(vary) pl.ele = (C.pay_k++ & 1) ? NEUTRAL + PAY_DELTA : NEUTRAL - PAY_DELTA; } }
	if(C.init_open && !C.init_auto) pl.thr_cap = INIT_CAP;
	if(C.init_open && C.init_auto && (int32_t)(C.now_ms - C.auto_until) < 0) pl.thr_force = INIT_AUTO_THR;
	C.wcode[pos] = pl.suppress ? '-' : '?'; C.wpid[pos] = '-'; C.wlat[pos] = '-'; C.wcont[pos] = 0;
	C.wtx[pos] = pl.suppress ? 0 : pl.channel; C.wrx[pos] = pl.rx; C.wint[pos] = iv; C.wcpid[pos] = ctl_pid & 3; C.wdev[pos] = dv16;
	return pl; }
// 3.4.1: TX-complete time of the slot just sent (us from the SEND, poll resolution), from the glue before slot_tx(true)
static void slot_txdone(uint16_t us) { if(C.lw_slot) C.lw_txus = us; }
static void slot_tx(bool sent)
{	if(C.lw_slot) { C.lw_slot = false; C.lw_sent = sent; if(!sent) C.lw_txus = 0xFFFF; C.lw_ch = C.wtx[C.pos]; C.lw_log = true; }
	if(!sent)
	{	C.wcode[C.pos] = 't'; C.txto_total++;
		if(counted_state(C.state)) C.txto++;
		if(C.probe_pos == C.pos && C.state == S_MARM) { C.m_len = -2; C.m_probe_done = true; C.probe_pos = 0xFF; } } }
// after the glue built the packet (sent or suppressed): bytes 1..6 as built (throttle, rudder, elevator, aileron, mode,
// flags) and the radio's raw stick bytes before any override. O(1), no formatting.
static void slot_payload(const uint8_t *b6, uint8_t raw_ail, uint8_t raw_ele, uint8_t raw_rud)
{	memcpy(C.wpay[C.pos], b6, 6);
	const uint8_t r[3] = { raw_ail, raw_ele, raw_rud };
	if(C.raw_have)
		for(uint8_t i = 0; i < 3; i++) { int d = (int)r[i] - (int)C.raw_prev[i]; if(d > STICK_JITTER || d < -STICK_JITTER) { if(C.stick_chg < 0xFFFF) C.stick_chg++; memcpy(C.raw_prev, r, 3); break; } }
	else { memcpy(C.raw_prev, r, 3); C.raw_have = true; }
	memcpy(C.raw_last, r, 3);
	if(C.ele_have && b6[2] != C.ele_prev && C.ele_chg < 0xFFFF) C.ele_chg++;
	C.ele_prev = b6[2]; C.ele_have = true;
	if(b6[0] > C.thr_max) C.thr_max = b6[0];
	if(C.init_open) { if(b6[0] > C.init_max) C.init_max = b6[0]; if(b6[0]) C.init_raised = true; } }
static void on_hub_frame() { if(C.hubf < 0xFFFF) C.hubf++; }
// LISTEN end. len: -1 nothing received, 0 empty reply, 1 status reply, 2 anything else / CRC error. pid valid for 0/1.
// lat: 'a' reply present at the mid-window check, 'b' only at the end, '-' none. cont: status byte of a 1-byte reply.
static void slot_listen(int8_t len, uint8_t pid, char lat = '-', uint8_t cont = 0)
{	const uint8_t p = C.pos, r = C.rank_now;
	const bool rep = len == 0 || len == 1;
	C.wcode[p] = C.wint[p] == 'S' || C.wint[p] == 'C' ? (rep ? 'R' : (len == 2 ? 'X' : '-')) : (len == 0 ? 'e' : len == 1 ? 's' : len == 2 ? 'x' : '.');
	if(rep) { C.wpid[p] = (char)('0' + (pid & 3)); C.wlat[p] = lat; C.wcont[p] = len == 1 ? cont : 0; }
	if(C.probe_pos == p)
	{	C.probe_pos = 0xFF;
		if(C.state == S_MARM) { C.m_len = len; C.m_pid = pid; C.m_cont = cont; C.m_lat = lat; C.m_probe_done = true; return; }
		if(C.state == S_MEAS) { C.xw++; if(rep) C.xrep++; else if(len == 2) C.xbad++; }
		return; }
	if(C.wint[p] == 'S') { C.sw++; if(rep) C.srep++; return; }
	if(C.cfg.mode == MD_X && C.state == S_MEAS && (p & 1) && r == anchor_r()) { C.xoa_w++; if(rep) C.xoa_rep++; }
	// mode M arming: the first anchor reply after baseline re-establishment (and after the gap, context 1)
	if(C.state == S_MARM && !C.m_armed && !C.m_gap_need && rep && chan_of_rank(r) == C.ref_anchor)
	{	C.m_armed = true; C.m_arank = r; C.m_rpos = p; C.m_target = C.slot_abs + 1 + ((C.m_q[C.m_qi] >> 2) & 7); }
	const bool meas = C.state == S_MEAS || C.state == S_ACQ || C.state == S_LIVE || C.state == S_TAG || C.state == S_RQMEAS
	                  || C.state == S_MREC || C.state == S_MARM || C.state == S_MPOST;
	if((C.state == S_SETTLE || C.state == S_GAP) && C.lat_open) { if(rep) C.lat_open = false; else if(C.lat_slots < 0xFFFF) C.lat_slots++; }
	if(C.state == S_ACQ && C.acq_open) { if(rep) C.acq_open = false; else if(C.acq_lat < 0xFFFF) C.acq_lat++; }
	if(!meas) return;
	C.win[p]++; C.wc[r]++;
	if(!rep)
	{	if(len == 2) C.nbad[p]++;
		if(++C.run[r] > C.omax[r]) C.omax[r] = C.run[r];
		if(C.run[r] == 4) C.g4[r]++;
		return; }
	if(len == 0) C.nE[p]++; else C.nS[p]++;
	C.run[r] = 0;
	C.tp[r][p & 1] = len ? 2 : 1;
	if(C.have_last)
	{	if(r != C.last_rank) C.chg++;
		else
		{	uint16_t nR = C.wc[r] - C.last_wc - 1;
			if(nR <= 2) { C.pideval++; uint8_t step = (pid - C.last_pid) & 3; if(step == 0 || step > 1 + nR) C.pidx++; } } }
	C.have_last = true; C.last_rank = r; C.last_pid = pid; C.last_wc = C.wc[r]; }

static int8_t level(uint16_t ch)
{	int32_t x = (int32_t)ch - 204; if(x < -40) return -1;
	int32_t k = (x * 2 + 102) / 205; if(k > 16) return -1;
	int32_t err = x * 2 - k * 205; if(err < 0) err = -err; if(err > 70) return -1;
	return (int8_t)k; }
static uint8_t min_rounds(uint8_t m) { return (m == MD_S && C.cfg.comp == 2) ? 1 : (m == MD_S && C.cfg.comp) ? 3 : m == MD_C ? 10 : m == MD_P ? 9 : m == MD_E ? 8 : (m == MD_LIVE || m == MD_T || m == MD_M) ? 2 : m == MD_X ? 3 : 6; }
static void init_close(const char *why)
{	if(!C.init_open) return;
	C.init_open = false;
	logl('I', "%lu,init_close,%u,%s,max_thr_byte=%u,ms=%lu,raised=%u", (unsigned long)C.tour_abs, C.cur_ident, why, C.init_max,
		(unsigned long)(C.now_ms - C.init_t0), C.init_raised ? 1 : 0);
	act_set(C.cur_ident, A_INIT, "INIT window done, awaiting operator confirmation"); }
static void do_cmd(uint8_t cmd, uint8_t arg, bool throttle_low)
{	uint8_t ok = 1;
	if(C.init_open && cmd != C_EXT) init_close("other command");
	const bool busy = C.state != S_IDLE && C.state != S_DONE && C.state != S_PAUSE;
	switch(cmd)
	{	case C_MODE:    if(busy || arg >= MD_COUNT) ok = 0; else C.cfg.mode = arg; break;
		case C_IDENT:   if(busy || arg >= NID) ok = 0; else C.cfg.ident = arg; break;
		case C_ORDER:   if(busy || arg > 5) ok = 0; else C.cfg.order = arg; break;
		case C_TIMING:  if(busy || arg > 1) ok = 0; else C.cfg.timing = arg; break;
		case C_ROUNDS:  if(busy || arg < 2 || arg > MAX_ROUNDS) ok = 0; else C.cfg.rounds = arg; break;
		case C_COMP:    if(busy || arg > 2) ok = 0; else C.cfg.comp = arg; break;   // 2 = mode S targeted retain (3.4)
		case C_PASSES:  if(busy || arg < 1 || arg > 2) ok = 0; else C.cfg.passes = arg; break;
		case C_GAP:     if(busy || arg > 2) ok = 0; else C.cfg.gap = arg; break;
		case C_START:
			if(busy) ok = 0;
			else if(C.cfg.rounds < min_rounds(C.cfg.mode) || (C.cfg.ident == ID_REFS && !is_XSM(C.cfg.mode))) { ok = 0; C.err = E_BAD_CFG; }
			else if(!throttle_low) { ok = 0; C.err = E_THROTTLE; }
			else
			{	// trials of one identity (both passes) must fit the ring with room for repeats (25 %)
				const uint8_t m = C.cfg.mode;
				const uint16_t per = (uint16_t)C.cfg.rounds * mode_K(m) + (m == MD_F ? 6 * RQ_REPS : (m == MD_S && !C.cfg.comp) ? 4 * RQ_REPS : 0);
				if(m != MD_M && m != MD_LIVE && m != MD_T && (uint32_t)per * C.cfg.passes * 5 / 4 > RING) { ok = 0; C.err = E_CAP; }
				else session_start(); }
			break;
		case C_STOP:    if(C.state == S_BIND) cancel_bind_to_bound(); session_stop(0); break;
		case C_RESET:   if(C.state == S_BIND) cancel_bind_to_bound(); session_stop(0); C.tr_n = 0; C.trials_done = C.trials_total = 0;
			C.verdict = C.verdictA = C.verdictB = C.verdictX = C.verdictS = C.verdictM = V_NONE; C.err = E_NONE;
			memset(C.dn, 0, sizeof C.dn); memset(C.res_n, 0, sizeof C.res_n); C.pairs_n = 0; C.qh = C.qt = 0; break;
		case C_RETRY:   if(C.state == S_PAUSE) { C.err = E_NONE; if(C.cur_ident == C.bound_ident) { enter(S_ACQ); acc_reset(); C.acq_tries = 0; C.acq_lat = 0; C.acq_open = true; } else request_bind(C.cur_ident); } else ok = 0; break;
		case C_RESEND:  C.resend_i = 0; break;
		case C_OWN:     if(busy) ok = 0; else if(C.bound_ident != ID_OWN || C.cur_ident != ID_OWN) request_bind(ID_OWN); break;
		case C_MAGIC:   C.magic = true; break;
		case C_EXT:
			if(arg == X_MOTORS_OFF) { C.ack_ms = C.now_ms ? C.now_ms : 1; logl('I', "%lu,motors_disconnected_confirmed,%u", (unsigned long)C.tour_abs, C.cur_ident); }
			else if(arg == X_INIT || arg == X_INIT_AUTO)
			{	// bench only: idle, linked on the bound identity, throttle stick low, motors-off confirmed within 30 s
				const bool fresh = C.ack_ms && (uint32_t)(C.now_ms - C.ack_ms) <= INIT_ACK_MS;
				if(busy || C.state == S_BIND || C.cur_ident != C.bound_ident || !throttle_low || !fresh || C.init_open) { ok = 0; C.err = E_INIT;
					logl('I', "%lu,init_refused,busy=%u,linked=%u,throttle_low=%u,motors_ack=%u", (unsigned long)C.tour_abs, busy ? 1 : 0,
						C.cur_ident == C.bound_ident ? 1 : 0, throttle_low ? 1 : 0, fresh ? 1 : 0); }
				else { C.init_open = true; C.init_raised = false; C.init_max = 0; C.init_t0 = C.now_ms; C.init_until = C.now_ms + INIT_MS; C.ack_ms = 0;
					C.init_auto = arg == X_INIT_AUTO; C.auto_until = C.now_ms + INIT_AUTO_MS;
					logl('I', "%lu,init_open,%u,cap=%u,ms=%u,auto=%u,auto_thr=%u,auto_ms=%u", (unsigned long)C.tour_abs, C.cur_ident, INIT_CAP, INIT_MS,
						C.init_auto ? 1 : 0, C.init_auto ? INIT_AUTO_THR : 0, C.init_auto ? INIT_AUTO_MS : 0); } }
			else if(arg == X_ACT_YES) act_set(C.cur_ident, A_YES, "operator: surfaces respond");
			else if(arg == X_ACT_NO) act_set(C.cur_ident, A_NOT, "operator: surfaces do not respond");
			else ok = 0;
			break;
		default: ok = 0; }
	C.cmd_result = ok;
	logl('K', "%lu,%u,%u,%u", (unsigned long)C.tour_abs, cmd, arg, ok); }

// ------------------------------------------------------------------------------------------------ host (USB) commands
// Line: "<seq> <VERB> [ARGS]*XX" (XX = XOR of every character before '*', hex). Exactly one acknowledgement per line:
// "Z,<log seq>,<host seq>,OK|ERR,<detail>". A repeated host seq is acknowledged again without being executed again.
// Executed after LISTEN by the glue, at most one line per slot; the state machine is the radio's (do_cmd).
static const char *STATE_N[] = { "IDLE", "BIND", "ACQ", "SETTLE", "MEAS", "GAP", "SCORE", "PAUSE", "DONE", "LIVE", "TAG", "RQSET", "RQMEAS", "MREC", "MARM", "MPOST" };
static const char *ERR_N[] = { "NONE", "THROTTLE_NOT_LOW", "BIND_WAIT", "NO_REPLY", "TOO_MANY_TRIALS", "BAD_CFG", "INIT_REFUSED" };
static void host_ack(uint16_t hseq, bool ok, const char *detail)
{	snprintf(C.h_last_ack, sizeof C.h_last_ack, "%s,%s", ok ? "OK" : "ERR", detail);
	C.h_last_seq = hseq; C.h_have = true;
	logl('Z', "%u,%s", hseq, C.h_last_ack); }
static void host_status()
{	logl('J', "state=%s,mode=%u,ident=%u,cur_ident=%u,bound_ident=%u,order=%u,timing=%u,rounds=%u,comp=%u,passes=%u,gap=%u,done=%u,total=%u,"
		"err=%s,verdict=%u,vA=%u,vB=%u,vX=%u,vS=%u,vM=%u,act=%u,init_open=%u,ref_anchor=%u,session=%u,ovr_total=%lu,txto_total=%lu,trials=%u,tours=%u,fw=%s,build=%s,"
		"id=%02X%02X%02X,row_derived=%u,row_ovr=%u,row=%u",
		STATE_N[C.state & 15], C.cfg.mode, C.cfg.ident, C.cur_ident, C.bound_ident, C.cfg.order, C.cfg.timing, C.cfg.rounds, C.cfg.comp, C.cfg.passes, C.cfg.gap,
		C.trials_done, C.trials_total, ERR_N[C.err < 7 ? C.err : 0], C.verdict, C.verdictA, C.verdictB, C.verdictX, C.verdictS, C.verdictM,
		C.act[C.cur_ident % NID], C.init_open ? 1 : 0, C.ref_anchor, C.session, (unsigned long)C.ovr_total, (unsigned long)C.txto_total, C.tr_n,
		C.tours_off ? 0 : 1, HD_VERSION, build_id, C.id0, C.id1, C.id2, row_of(C.id0, C.id2), C.row_ovr, eff_row()); }
static bool host_num(const char *t, long lo, long hi, long &v)
{	if(!t || !*t) return false; char *e; v = strtol(t, &e, 10); return *e == 0 && v >= lo && v <= hi; }
static void host_line(char *line, bool throttle_low)
{	// integrity: checksum, then the sequence number
	char *star = strrchr(line, '*');
	if(!star || strlen(star) != 3) { logl('Z', "0,ERR,NO_CHECKSUM"); return; }
	uint8_t x = 0; for(char *p = line; p < star; p++) x ^= (uint8_t)*p;
	char hx[3] = { star[1], star[2], 0 }; char *e; long want = strtol(hx, &e, 16);
	if(*e || want != x) { logl('Z', "0,ERR,BAD_CHECKSUM"); return; }
	*star = 0;
	char *tok[6]; uint8_t nt = 0;
	for(char *p = strtok(line, " "); p && nt < 6; p = strtok(0, " ")) tok[nt++] = p;
	long seq;
	if(nt < 2 || !host_num(tok[0], 1, 65535, seq)) { logl('Z', "0,ERR,SYNTAX"); return; }
	if(C.h_have && seq == C.h_last_seq) { logl('Z', "%u,%s", (unsigned)seq, C.h_last_ack); return; }   // retransmission
	const char *v = tok[1]; long a = 0; char det[64];
	C.h_throttle_low = throttle_low;
	#define HV(s) (strcmp(v, s) == 0)
	if(HV("PING")) host_ack(seq, true, HD_VERSION);
	else if(HV("STATUS")) { host_ack(seq, true, "STATUS"); C.status_req = true; }        // J line at the next service call
	else if(HV("SET"))
	{	static const char *keys[8] = { "mode", "ident", "order", "timing", "rounds", "comp", "passes", "gap" };
		static const uint8_t cmds[8] = { C_MODE, C_IDENT, C_ORDER, C_TIMING, C_ROUNDS, C_COMP, C_PASSES, C_GAP };
		int8_t k = -1; for(uint8_t i = 0; i < 8 && nt >= 3; i++) if(!strcmp(tok[2], keys[i])) k = (int8_t)i;
		if(k < 0 || nt < 4 || !host_num(tok[3], 0, 255, a)) host_ack(seq, false, "SYNTAX: SET <mode|ident|order|timing|rounds|comp|passes|gap> <n>");
		else { do_cmd(cmds[k], (uint8_t)a, throttle_low); snprintf(det, sizeof det, "%s=%ld", keys[k], a);
			if(C.cmd_result) host_ack(seq, true, det); else { snprintf(det, sizeof det, "REFUSED %s=%ld (range or busy)", keys[k], a); host_ack(seq, false, det); } } }
	else if(HV("START") || HV("STOP") || HV("RESET") || HV("RETRY") || HV("OWN"))
	{	const uint8_t c = HV("START") ? C_START : HV("STOP") ? C_STOP : HV("RESET") ? C_RESET : HV("RETRY") ? C_RETRY : C_OWN;
		C.err = E_NONE; do_cmd(c, 0, throttle_low);
		if(C.cmd_result) host_ack(seq, true, v);
		else { snprintf(det, sizeof det, "REFUSED %s %s", v, C.err ? ERR_N[C.err < 7 ? C.err : 0] : "BUSY_OR_STATE"); host_ack(seq, false, det); } }
	else if(HV("BIND"))
	{	const bool busy = C.state != S_IDLE && C.state != S_DONE && C.state != S_PAUSE;
		if(nt < 3 || !host_num(tok[2], 0, NID - 1, a) || a == ID_REFS) host_ack(seq, false, "SYNTAX: BIND <ident 0..11 or 13 (CUST)>");
		else if(busy) host_ack(seq, false, "REFUSED BIND BUSY");
		else { if(C.init_open) init_close("other command"); request_bind((uint8_t)a); snprintf(det, sizeof det, "BIND %ld", a); host_ack(seq, true, det); } }
	else if(HV("MOTORS_DISCONNECTED"))
	{	// the operator states, on the computer, that the motors are physically disconnected (the console asks for it)
		if(nt < 3 || strcmp(tok[2], "CONFIRMED")) host_ack(seq, false, "SYNTAX: MOTORS_DISCONNECTED CONFIRMED");
		else { do_cmd(C_EXT, X_MOTORS_OFF, throttle_low); host_ack(seq, true, "MOTORS_DISCONNECTED recorded, INIT allowed for 30 s"); } }
	else if(HV("INIT"))
	{	const bool aut = nt >= 3 && !strcmp(tok[2], "AUTO");
		C.err = E_NONE; do_cmd(C_EXT, aut ? X_INIT_AUTO : X_INIT, throttle_low);
		if(C.init_open) host_ack(seq, true, aut ? "INIT AUTO: module sends throttle 30 (12 %) for 600 ms, then zero" : "INIT window open 15 s: radio throttle passed, capped 20 %");
		else host_ack(seq, false, "REFUSED INIT (idle, linked, radio throttle low, motors confirmation <30 s required)"); }
	else if(HV("IDENT3"))
	{	// 3.4: custom identity id0 id1 id2 (hex) for ident 12 (CUST); refused while running
		const bool busy = C.state != S_IDLE && C.state != S_DONE && C.state != S_PAUSE;
		long b[3]; bool okp = nt >= 5;
		for(uint8_t i = 0; okp && i < 3; i++)      // two hex digits each (no strtol: keeps the serial build small)
		{	const char *q = tok[2 + i]; b[i] = 0; okp = q[0] && q[1] && !q[2];
			for(uint8_t j = 0; okp && j < 2; j++)
			{	const char ch = q[j]; const int d = ch >= '0' && ch <= '9' ? ch - '0' : ch >= 'A' && ch <= 'F' ? ch - 'A' + 10 : ch >= 'a' && ch <= 'f' ? ch - 'a' + 10 : -1;
				if(d < 0) okp = false; else b[i] = b[i] * 16 + d; } }
		if(!okp) host_ack(seq, false, "SYNTAX: IDENT3 <id0 hex> <id1 hex> <id2 hex>");
		else if(busy) host_ack(seq, false, "REFUSED IDENT3 BUSY");
		else { C.cust0 = (uint8_t)b[0]; C.cust1 = (uint8_t)b[1]; C.cust2 = (uint8_t)b[2];
			snprintf(det, sizeof det, "IDENT3 %02X %02X %02X row %u%s", C.cust0, C.cust1, C.cust2, C.row_ovr < 5 ? C.row_ovr : row_of(C.cust0, C.cust2), C.row_ovr < 5 ? " (override)" : "");
			logl('I', "%lu,ident3,%02X,%02X,%02X", (unsigned long)C.tour_abs, C.cust0, C.cust1, C.cust2); host_ack(seq, true, det); } }
	else if(HV("SR"))
	{	// 3.4: retain-one parameters: cut length (slots), cut phase (slots after MEAS start), probe interval (0 = own slots), frozen gap (ms)
		const bool busy = C.state != S_IDLE && C.state != S_DONE && C.state != S_PAUSE;
		long v[4]; bool okp = nt >= 6;
		for(uint8_t i = 0; okp && i < 4; i++) okp = host_num(tok[2 + i], 0, 65535, v[i]);
		okp = okp && (v[0] == 0 || v[0] >= 8) && v[0] <= SR_CUT_MAX && v[1] <= 63 && v[2] <= 64 && v[3] <= SR_GAPMS_MAX && (v[0] || v[3]);
		if(!okp) host_ack(seq, false, "SYNTAX: SR <cutlen 0|8..2000> <phase 0..63> <probe 0..64> <gapms 0..5000> (cutlen 0 = frozen gap only)");
		else if(busy) host_ack(seq, false, "REFUSED SR BUSY");
		else { C.sr_cutlen = (uint16_t)v[0]; C.sr_phase = (uint8_t)v[1]; C.sr_probe = (uint8_t)v[2]; C.sr_gapms = (uint16_t)v[3];
			snprintf(det, sizeof det, "SR cut=%u phase=%u probe=%u gapms=%u", C.sr_cutlen, C.sr_phase, C.sr_probe, C.sr_gapms);
			logl('I', "%lu,sr,%u,%u,%u,%u", (unsigned long)C.tour_abs, C.sr_cutlen, C.sr_phase, C.sr_probe, C.sr_gapms); host_ack(seq, true, det); } }
	else if(HV("TMAP"))
	{	// 3.4: targeted retain (Compl 2): kept rank for anchor rank 0..3 (frequency-sorted); 8 = keep none, 9 = no cut
		const bool busy = C.state != S_IDLE && C.state != S_DONE && C.state != S_PAUSE;
		long v[4]; bool okp = nt >= 6;
		for(uint8_t i = 0; okp && i < 4; i++) okp = host_num(tok[2 + i], 0, 9, v[i]) && (v[i] <= 3 || v[i] >= 8);
		if(!okp) host_ack(seq, false, "SYNTAX: TMAP <k0> <k1> <k2> <k3> (0..3, 8 none, 9 no cut)");
		else if(busy) host_ack(seq, false, "REFUSED TMAP BUSY");
		else { for(uint8_t i = 0; i < 4; i++) C.tmap[i] = (uint8_t)v[i];
			snprintf(det, sizeof det, "TMAP %u %u %u %u", C.tmap[0], C.tmap[1], C.tmap[2], C.tmap[3]);
			logl('I', "%lu,tmap,%u,%u,%u,%u", (unsigned long)C.tour_abs, C.tmap[0], C.tmap[1], C.tmap[2], C.tmap[3]); host_ack(seq, true, det); } }
	else if(HV("ROW"))
	{	// 3.4.1: hop row for the custom identity: 0..4, or A = derived ((id0+id2)%5). Identity bytes, address and checksum
		// unchanged; applied at the next tour boundary without a rebind. Refused during a measurement session.
		const bool busy = C.state != S_IDLE && C.state != S_DONE && C.state != S_PAUSE && C.state != S_LIVE;
		const bool aut = nt >= 3 && !strcmp(tok[2], "A");
		if(nt < 3 || (!aut && !host_num(tok[2], 0, 4, a))) host_ack(seq, false, "SYNTAX: ROW <0..4|A>");
		else if(busy) host_ack(seq, false, "REFUSED ROW BUSY");
		else { C.row_ovr = aut ? 0xFF : (uint8_t)a; if(C.cur_ident == ID_CUST) C.row_pending = true; else C.row_log = true;
			const uint8_t er = (C.row_ovr < 5) ? C.row_ovr : row_of(C.cust0, C.cust2);
			snprintf(det, sizeof det, "ROW %c id %02X%02X%02X derived %u tx %u%s", aut ? 'A' : (char)('0' + a), C.cust0, C.cust1, C.cust2,
				row_of(C.cust0, C.cust2), er, C.cur_ident == ID_CUST ? "" : " (CUST inactive)");
			logl('I', "%lu,row,%u", (unsigned long)C.tour_abs, C.row_ovr); host_ack(seq, true, det); } }
	else if(HV("ACT"))
	{	if(nt < 3 || (strcmp(tok[2], "YES") && strcmp(tok[2], "NO"))) host_ack(seq, false, "SYNTAX: ACT YES|NO");
		else { do_cmd(C_EXT, strcmp(tok[2], "YES") ? X_ACT_NO : X_ACT_YES, throttle_low); host_ack(seq, true, tok[2]); } }
	else if(HV("TOURS"))
	{	if(nt < 3 || !host_num(tok[2], 0, 1, a)) host_ack(seq, false, "SYNTAX: TOURS 0|1"); else { C.tours_off = !a; host_ack(seq, true, a ? "TOURS 1" : "TOURS 0"); } }
	else if(HV("DUMP")) { C.dump_i = (int16_t)(C.tr_n > RING ? C.tr_n - RING : 0); host_ack(seq, true, "DUMP"); }
	else host_ack(seq, false, "UNKNOWN_VERB");
	#undef HV
}
// bounded follow-up work for the host (one item per service call): trial dump
static void host_service()
{	if(C.status_req) { C.status_req = false; host_status(); return; }
	if(C.dump_i >= 0)
	{	if((uint16_t)C.dump_i < C.tr_n) log_trial((uint16_t)C.dump_i++);
		else { C.dump_i = -1; logl('Z', "0,OK,DUMP_END"); host_status(); } } }
// per-tour log line and queued scheduler anomalies (formatting happens here, never in the SEND path)
// 3.4.1 F: identity and hop row in force. tour, identity index, id0, id1, id2, flight address checksum (address =
// 55 id0 id1 id2 crc, CRC-8/0x07 as the glue computes it), derived row ((id0+id2)%5), row override (255 = none), row
// transmitted, its four channels in table order
static void log_row()
{	C.row_log = false;
	const uint8_t r = eff_row();
	logl('F', "%lu,%u,%02X,%02X,%02X,%02X,%u,%u,%u,%u/%u/%u/%u", (unsigned long)C.tour_abs, C.cur_ident, C.id0, C.id1, C.id2,
		crc8_07(0x55, C.id0, C.id1, C.id2), row_of(C.id0, C.id2), C.row_ovr, r, HOP[r][0], HOP[r][1], HOP[r][2], HOP[r][3]); }
static void log_tour()
{	if(!logfn || C.tours_off) return;
	char codes[9], pids[9], lats[9], ints[9]; memcpy(codes, C.wcode, 8); memcpy(pids, C.wpid, 8); memcpy(lats, C.wlat, 8); memcpy(ints, C.wint, 8);
	codes[8] = pids[8] = lats[8] = ints[8] = 0;
	char tx[40], rx[40], dv[64], ct[24], cp[9]; int a = 0, b = 0, c = 0, d = 0;
	for(uint8_t p = 0; p < 8; p++)
	{	a += snprintf(tx + a, sizeof tx - a, p ? "/%u" : "%u", C.wtx[p]); b += snprintf(rx + b, sizeof rx - b, p ? "/%u" : "%u", C.wrx[p]);
		c += snprintf(dv + c, sizeof dv - c, p ? "/%d" : "%d", C.wdev[p]); d += snprintf(ct + d, sizeof ct - d, "%02X", C.wcont[p]);
		cp[p] = (char)('0' + C.wcpid[p]); }
	cp[8] = 0;
	logl('W', "%lu,%u,%u,%u,%u,%u,%u,%u,%lu,%s,%s,%s,%s,%s,%s,%s,%s,%s,%u", (unsigned long)C.tour_abs, C.tr_n, C.state, C.cur_ident, C.order, C.rot, C.timing,
		C.wseq0, (unsigned long)C.wt0, tx, rx, ints, codes, pids, lats, ct, cp, dv, C.tdev);
	C.tdev = 0;
	{	char u[8 * 13 + 1]; int n = 0;
		for(uint8_t p = 0; p < 8; p++)
			n += snprintf(u + n, sizeof u - n, "%s%02X%02X%02X%02X%02X%02X", p ? "/" : "", C.wpay[p][0], C.wpay[p][1], C.wpay[p][2], C.wpay[p][3], C.wpay[p][4], C.wpay[p][5]);
		logl('U', "%lu,%s,%02X%02X%02X,%u", (unsigned long)C.tour_abs, u, C.raw_last[0], C.raw_last[1], C.raw_last[2], C.init_open ? 1 : 0); }
	for(uint8_t i = 0; i < C.ovq_n; i++) logl('O', "%lu,%d", (unsigned long)C.ovq_slot[i], C.ovq_dev[i]);
	C.ovq_n = 0; }

// service: after every LISTEN (and acquisition window). Bounded work. ch = Channel_data[CH14..CH16].
static void service(uint32_t now_ms, uint16_t ch14, uint16_t ch15, uint16_t ch16, bool throttle_low)
{	const bool tour_end = C.pos == 7 && C.state != S_BIND;
	C.now_ms = now_ms;
	if(ts_step) t_step();                       // 3.4: one formatting step of a pending T/D line per service call
	if(C.init_open)
	{	const bool idle = C.state == S_IDLE || C.state == S_DONE || C.state == S_PAUSE;
		if((int32_t)(now_ms - C.init_until) >= 0) init_close("time limit");
		else if(!idle) init_close("session started");
		else if(C.init_raised && C.wpay[C.pos][0] == 0) init_close("throttle returned to minimum"); }
	if(tour_end) log_tour();
	// 3.4.1 L: first transmission after a frozen gap. tour (its W line), gap us, wake lead us, resumed SEND deviation us,
	// channel, TX complete (1 = TX_DS seen, 0 = TX-complete timeout), TX-complete time us (65535 = timeout)
	if(C.lw_log && tour_end) { C.lw_log = false; logl('L', "%lu,%lu,%u,%d,%u,%u,%u", (unsigned long)C.lw_tour, (unsigned long)C.lw_gap, C.lw_lead, C.lw_dev, C.lw_ch, C.lw_sent ? 1 : 0, C.lw_txus); }
	if(C.row_log && logfn) log_row();
	if(logfn && (uint32_t)(now_ms - C.last_hdr_ms) >= 30000)
	{	C.last_hdr_ms = now_ms;
		logl('H', "%lu,%s,%s,%02X,%02X,%lu,%lu,%lu", (unsigned long)now_ms, HD_VERSION, build_id, C.own0, C.own2,
			(unsigned long)(dropfn ? dropfn() : 0), (unsigned long)C.ovr_total, (unsigned long)C.txto_total); }
	// 1. commands, sampled once per tour, executed on a new sequence level after 3 identical samples
	if(tour_end || C.state == S_BIND)
	{	int8_t k[3] = { level(ch14), level(ch15), level(ch16) };
		if(k[0] >= 0 && k[1] >= 0 && k[2] >= 0)
		{	if(k[0] == C.cmd_last[0] && k[1] == C.cmd_last[1] && k[2] == C.cmd_last[2]) { if(C.cmd_stable < 255) C.cmd_stable++; }
			else { C.cmd_last[0] = k[0]; C.cmd_last[1] = k[1]; C.cmd_last[2] = k[2]; C.cmd_stable = 1; }
			if(C.cmd_stable == 3 && k[2] != C.cmd_seq && k[2] != 0)
			{	C.cmd_seq = k[2]; C.cmd_echo = k[2];
				if(k[0] != C_NOP) do_cmd((uint8_t)k[0], (uint8_t)k[1], throttle_low); } } }
	// 2. state progression (slot-counted)
	C.slot_in_state++;
	switch(C.state)
	{	case S_ACQ:
			if(C.slot_in_state >= ACQ_SLOTS)
			{	uint16_t rep, w, tot; uint8_t a = anchor_rank(&rep, &w, &tot);
				// interrogation modes look for replies off the anchor, so they need only a dominant anchor (60 %)
				// 3.3 retain-one: a receiver may answer on several channels under some orders; any anchor with >= 30 replies will do
				const bool ok = rep >= 30 && tot && 1000UL * rep / tot >= (s_retain() ? 200u : is_XSM(C.cfg.mode) ? 600u : SHARE_MIN_PM);
				if(ok) C.ref_pm = w ? (uint16_t)(1000UL * rep / w) : 0;
				logl('A', "%lu,%u,%u,%u,%u,%u,%u,%s", (unsigned long)C.tour_abs, C.cur_ident, C.acq_open ? 0xFFFF : C.acq_lat, chan_of_rank(a),
					tot ? (unsigned)(1000UL * rep / tot) : 0, rep, w, ok ? "ok" : (C.acq_tries + 1 >= 3 ? "pause" : "retry"));
				push_rec(T_ACQ, (int16_t)(C.cur_ident | ((ok ? 1 : 0) << 5) | (chan_of_rank(a) << 8)), (int16_t)C.bind_cycles, (int16_t)(C.acq_open ? -1 : C.acq_lat));
				if(ok)
				{	C.ref_anchor = chan_of_rank(a);
					if(C.cfg.mode == MD_LIVE) { stage(C.cfg.order, C.cfg.timing, 0); enter(S_LIVE); acc_reset(); }
					else if(C.cfg.mode == MD_T) { stage(C.cfg.order, C.cfg.timing, 0); enter(S_TAG); C.tag_block = 0; C.tag_cycle = 0; C.tag_slots = 0; acc_reset(); }
					else if(C.cfg.mode == MD_M) { if(!C.m_qn) m_build_round(); m_enter_rec(); }
					else start_trial();
					C.skips = 0; }
				else if(++C.acq_tries >= 3)
				{	// autonomous: skip this identity (its contrasts stay invalid); two consecutive skips = no aircraft: pause
					if(++C.skips >= 2 || C.cfg.mode == MD_LIVE || C.cfg.mode == MD_T) { C.err = E_NO_REPLY; enter(S_PAUSE); }
					else { logl('A', "%lu,%u,skip", (unsigned long)C.tour_abs, C.cur_ident); C.in_reacq = false; enter(S_SCORE); score_identity_start(C.plan_ids[C.plan_i]); } }
				else { C.slot_in_state = 0; acc_reset(); } }
			break;
		case S_SETTLE:
			if(C.slot_in_state >= settle_slots() && C.pos == 7) { uint16_t lat = C.lat_slots; acc_reset(); C.lat_slots = lat; enter(S_MEAS); }
			break;
		case S_MEAS:
			if(C.slot_in_state >= meas_slots() && C.pos == 7)
			{	finish_trial(C.rq_cond[C.rq_i], K_STEADY, C.rq_att[C.rq_i]);
				const bool valid = !(C.tr[(C.tr_n - 1) % RING].flags & 7);
				if(C.cfg.gap && C.cfg.mode != MD_F) { gap_start(C.cfg.gap == 1 ? 32000 : 64000); enter(S_GAP); C.lat_slots = 0; C.lat_open = true; C.rq_att[C.rq_i] |= valid ? 0 : 0x80; }
				else after_trial(valid); }
			break;
		case S_RQSET:          // reacquisition trial: settle on the order, then a frozen-schedule gap
			if(C.slot_in_state >= SETTLE_SLOTS && C.pos == 7)
			{	gap_start(C.cfg.gap == 1 ? 32000 : 64000); enter(S_GAP); C.lat_slots = 0; C.lat_open = true; }
			break;
		case S_GAP:
			// first reply after the gap (latency stops there); the measurement window then starts at the next tour boundary
			if(C.gap_pending == 0 && C.slot_in_state > 2 && (!C.lat_open || C.slot_in_state >= RQ_MAX_SLOTS) && C.pos == 7)
			{	if(C.in_reacq) { uint16_t lat = C.lat_slots; acc_reset(); C.lat_slots = lat; enter(S_RQMEAS); }
				else
				{	// optional probe after a steady trial (modes A-E): latency stored in that trial, which stays steady
					TrialRec &t = C.tr[(C.tr_n - 1) % RING]; t.lat = cap8(C.lat_slots); rec_trial(C.tr_n - 1);
					logl('G', "%u,%u", C.tr_n - 1, C.lat_slots);
					const bool valid = !(C.rq_att[C.rq_i] & 0x80); C.rq_att[C.rq_i] &= 0x7F;
					after_trial(valid); } }
			break;
		case S_RQMEAS:
			if(C.slot_in_state >= RQ_MEAS_SLOTS && C.pos == 7)
			{	finish_trial(C.rq_cond[C.rq_i], K_REACQ, C.rq_att[C.rq_i]);
				const bool valid = !(C.tr[(C.tr_n - 1) % RING].flags & 7);
				after_trial(valid); }
			break;
		case S_MREC:           // re-establish the baseline (anchor, reply rate) before every probe
			if(C.slot_in_state >= 64 && (C.slot_in_state & 63) == 0)
			{	uint16_t rep, w, tot; uint8_t a = anchor_rank(&rep, &w, &tot);
				const uint16_t pm = w ? (uint16_t)(1000UL * rep / w) : 0;
				const bool ok = C.slot_in_state >= M_REC_MIN && chan_of_rank(a) == C.ref_anchor && rep >= 4 && 2UL * pm >= C.ref_pm && !C.ovr && !C.txto;
				if(ok)
				{	const uint8_t cell = C.m_q[C.m_qi];
					C.m_pre_pm = pm; C.m_gap_need = (cell >> 5) & 1; if(C.m_gap_need) gap_start(32000);
					C.m_armed = C.m_probe_done = false; C.m_len = -1; enter(S_MARM); acc_reset(); }
				else if(C.slot_in_state >= M_REC_MAX) { logl('P', "%lu,%u,rebase,%u,%u,%u", (unsigned long)C.tour_abs, C.cur_ident, chan_of_rank(a), pm, C.ref_pm); enter_acq(); }
				else { uint16_t s0 = C.slot_in_state; acc_reset(); C.slot_in_state = s0; } }
			break;
		case S_MARM:
			if(C.m_probe_done) { C.m_ovr0 = (uint16_t)(C.ovr + C.txto); acc_reset(); C.ovr = C.m_ovr0; enter(S_MPOST); }
			else if(!C.m_armed && C.slot_in_state >= M_ARM_MAX)
			{	logl('P', "%lu,%u,noarm,%u", (unsigned long)C.tour_abs, C.cur_ident, C.m_q[C.m_qi]); m_requeue(); m_next(true); }
			break;
		case S_MPOST:
			if(C.slot_in_state >= M_POST)
			{	uint16_t rep, w, tot; uint8_t a = anchor_rank(&rep, &w, &tot);
				const uint16_t post = w ? (uint16_t)(1000UL * rep / w) : 0;
				const uint8_t cell = C.m_q[C.m_qi], ps = pslot(C.cur_ident);
				const bool mig = tot && chan_of_rank(a) != C.ref_anchor;
				const bool valid = !C.ovr && !C.txto && C.m_len != -2;
				const uint8_t pch = chan_of_rank((uint8_t)((C.m_arank + (cell & 3)) & 3));
				logl('P', "%lu,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%d,%u,%c,%02X,%u,%u,%u,%u,%u,%u", (unsigned long)C.tour_abs, C.cur_ident, cell >> 5, ((cell >> 2) & 7) + 1,
					cell & 3, pch, C.ref_anchor, C.m_rpos, C.m_ppos, C.m_sched, C.m_qa[C.m_qi], C.m_len, C.m_pid, C.m_lat ? C.m_lat : '-', C.m_cont,
					C.m_pre_pm, post, mig, valid, C.order, C.cfg.comp);
				if(valid)
				{	C.mc_n[ps][cell]++; if(C.m_len == 0 || C.m_len == 1) C.mc_hit[ps][cell]++; else if(C.m_len == 2 && C.mc_bad[ps][cell] < 255) C.mc_bad[ps][cell]++;
					C.mc_drop[ps][cell] += (int32_t)C.m_pre_pm - (int32_t)post; if(mig && C.mc_mig[ps][cell] < 255) C.mc_mig[ps][cell]++; C.trials_done++; }
				else m_requeue();
				m_next(mig); }
			break;
		case S_SCORE:
			if(score_identity_run())
			{	if(++C.plan_i < C.plan_n) { if(C.cfg.mode != MD_M) build_round(); begin_identity(); }
				else { fin_step = 0; fin_part = 0; enter(S_DONE); C.resend_i = 0; } }
			break;
		case S_DONE:
			if(C.verdict == V_NONE && C.trials_total) final_run();
			break;
		case S_LIVE:
			if(C.slot_in_state >= MEAS_SLOTS && C.pos == 7)
			{	finish_trial(C.cfg.order, K_STEADY, 1); C.round = (uint8_t)((C.round + 1) & 31); acc_reset(); C.slot_in_state = 0; }
			break;
		case S_TAG:
		{	static const uint8_t len[11] = { 4,6,4,6,4,6,4,6,4,6,4 };   // 0.5-s units: N P0 N R N X1 N X2 N X3 N
			if(++C.tag_slots >= (uint16_t)len[C.tag_block] * 126)
			{	uint16_t rep, w, tot; uint8_t a = anchor_rank(&rep, &w, &tot);
				uint8_t ok = (tot && 1000UL * rep / tot >= SHARE_MIN_PM && chan_of_rank(a) == C.ref_anchor) ? 1 : 0;
				push_rec(T_TAGBLK, (int16_t)(C.tag_block | (C.tag_cycle << 4) | (ok << 9)), (int16_t)(w ? 1000UL * rep / w : 0), (int16_t)(C.tag_target | (chan_of_rank(a) << 8)));
				logl('Y', "%lu,%u,%u,%u,%d,%u,%u,%u", (unsigned long)C.tour_abs, C.tag_cycle, C.tag_block, C.tag_target, C.tag_offset, chan_of_rank(a), w ? (unsigned)(1000UL * rep / w) : 0, ok);
				acc_reset(); C.tag_slots = 0;
				if(++C.tag_block >= 11) { C.tag_block = 0; if(++C.tag_cycle >= C.cfg.rounds) { session_stop(0); break; } }
				uint8_t b = C.tag_block; C.tag_offset = (b & 1) ? TAG_MAG : 0;
				if(b == 1) C.tag_target = 0xFF;
				else if(b == 3) C.tag_target = C.ref_anchor;
				else if(b & 1)
				{	uint8_t k = (b - 5) / 2, seen = 0; C.tag_target = 0;
					for(uint8_t r = 0; r < 4; r++) if(chan_of_rank(r) != C.ref_anchor) { if(seen == k) { C.tag_target = chan_of_rank(r); break; } seen++; } }
				if(!throttle_low) C.tag_offset = 0; }
			break; }
		default: break; }
	if(C.state == S_TAG && !throttle_low) C.tag_offset = 0;
	host_service();
	// 3. radio records
	if(C.magic) { C.magic = false; for(uint8_t k = 0; k < 3; k++) push_rec(T_MAGIC, 12345, -12345, 4321); }
	if((uint32_t)(now_ms - C.last_status_ms) >= 1000 && C.qh == C.qt)
	{	C.last_status_ms = now_ms; rec_status();
		if(C.state == S_MEAS || C.state == S_LIVE)
		{	uint16_t rep, w; uint8_t a = anchor_rank(&rep, &w, 0);
			push_rec(T_LIVE, (int16_t)C.tr_n, (int16_t)(w ? 1000UL * rep / w : 0), (int16_t)(chan_of_rank(a) | ((C.slot_in_state >> 4) << 7))); }
		else if((C.state == S_DONE || C.state == S_IDLE) && C.trials_done)
		{	// resend cycle: verdicts every 4th tick, then contrasts, pairs, condition means, stored trials
			uint16_t first = C.tr_n > RING ? C.tr_n - RING : 0, ntr = C.tr_n - first;
			uint16_t ncon = 0; for(uint8_t id = 0; id < NID; id++) ncon += C.res_n[id];
			const uint8_t nps = C.plan_n / C.cfg.passes > 1 ? 2 : 1;
			uint16_t npair = C.pairs_n, nord = C.K <= 6 ? (uint16_t)C.plan_n * C.K : 0;
			uint16_t ncell = C.cfg.mode == MD_X ? nps * X_NC : C.cfg.mode == MD_M ? nps * M_NCELL : 0;
			uint16_t total = ncell + ncon + npair + nord + ntr, k = C.resend_i++;
			if((k & 3) == 0 || !total) { if(C.verdict != V_NONE) rec_verdicts(); }
			else
			{	uint16_t i = (uint16_t)((k - 1 - k / 4) % total);
				const uint8_t nmain = n_main(C.cfg.mode);
				if(i < ncell)
				{	const uint8_t ps = (uint8_t)(i / (ncell / nps)), c = (uint8_t)(i % (ncell / nps)), id = C.plan_ids[ps];
					if(C.cfg.mode == MD_X) rec_cell(id, c >= 16 ? 3 : 0, (c & 15) >> 2, c & 3, C.xc_n[ps][c], C.xc_hit[ps][c]);
					else rec_cell(id, (uint8_t)(1 + (c >> 5)), (c >> 2) & 7, c & 3, C.mc_n[ps][c], C.mc_hit[ps][c]); }
				else if((i -= ncell) < ncon) { for(uint8_t id = 0; id < NID; id++) { if(i < C.res_n[id]) { rec_contrast(id, (uint8_t)i, C.res[id][i]); break; } i -= C.res_n[id]; } }
				else if((i -= ncon) < npair) rec_contrast(C.plan_ids[C.plan_n - 1], (uint8_t)(i + nmain), C.pairs[i]);
				else if((i -= npair) < nord) rec_order(C.plan_ids[i / C.K], (uint8_t)(i % C.K));
				else rec_trial(first + (i - nord)); } } } }
static uint8_t state() { return C.state; }
static void current_identity(uint8_t &id0, uint8_t &id1, uint8_t &id2) { id0 = C.id0; id1 = C.id1; id2 = C.id2; }
static bool pop(uint32_t now_ms, uint16_t *w) { return pop_rec(now_ms, w); }
}  // namespace hd
#endif
