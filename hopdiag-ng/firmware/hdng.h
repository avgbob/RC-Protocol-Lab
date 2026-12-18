/*
 HOPDIAG-NG engine: protocol-profile interpreter for bench RF protocol investigation.
 Phase 1 vertical slice. Bench diagnostic, never flight firmware.

 The firmware does not contain any protocol. A protocol is a host-compiled binary profile (see docs/PROFILE_FORMAT.md):
 registers, lookup tables, small forward-only programs and a state table. The engine executes one state per scheduler
 callback and returns the delay to the next callback, exactly like a MultiProtocol protocol callback.

 Real-time rules:
  - every program is forward-only (no backward branch), so its worst-case length is its instruction count (<= HD_MAX_PROG);
  - all buffers are fixed size, no dynamic allocation, no recursion;
  - host communication, profile loading and validation run only from hd_service(), outside the RF callback.

 Written in the common subset of C99 and C++11 so the same files build in the Arduino (C++) tree, on the host and
 in the bare-metal target measurement image.

 GPL-3.0 (same as DIY-Multiprotocol-TX-Module).
*/
#ifndef HDNG_H
#define HDNG_H
#include <stdint.h>
#include <stdbool.h>

#ifdef __cplusplus
extern "C" {
#endif

#define HD_ENGINE_VERSION     "hdng 0.1.0"
#define HD_PROFILE_MAGIC      0x504E4448u   /* "HDNP" little-endian */
#define HD_PROFILE_FORMAT     1             /* binary profile format version accepted by this engine */
#define HD_CONTRACT_VERSION   1             /* host <-> firmware line contract version */

/* ---------------------------------------------------------------- fixed limits (also enforced by the host compiler) */
#define HD_NREG        64     /* byte registers per profile */
#define HD_NTAB         8     /* lookup tables */
#define HD_TABLEN      32     /* bytes per table */
#define HD_NPROG       16     /* programs */
#define HD_MAX_PROG    96     /* instructions per program (4 bytes each) */
#define HD_MAX_CODE   512     /* instructions per profile */
#define HD_NSTATE      16     /* scheduler states */
#define HD_MAX_PAYLOAD 32
#define HD_MAX_HOPS    16
#define HD_PROFILE_MAX 2560   /* bytes of a binary profile blob */
#define HD_RING        32     /* instrumentation records kept */

/* delay limits: the MultiProtocol scheduler doubles the callback value into 16 bits, so delays must stay below 32768 us
   (3.4.1 timer-wrap rule E03). Longer gaps are returned in chunks. */
#define HD_DELAY_MIN       20u
#define HD_DELAY_MAX    30000u
#define HD_GAP_CHUNK    30000u
#define HD_WAKE_LEAD     5000u   /* last part of a frozen gap: radio powered up without transmitting (3.4.1 GAP_WAKE_US) */
#define HD_GAP_LAST_MIN  6000u   /* smallest last chunk of a gap longer than 30 ms (3.4.1 GAP_LAST_MIN) */

/* ---------------------------------------------------------------- special registers (indices into the register file) */
enum {
	R_HOPIDX  = 48,  /* program output: hop index for this send, 0xFF = no hop */
	R_BINDING = 49,  /* read-only: 1 while bind is in progress */
	R_V1      = 50,  /* telemetry values (v_lipo1, v_lipo2, telemetry_lost, RX_RSSI): passed to the adapter when written */
	R_V2      = 51,
	R_TSET    = 52,  /* telemetry_link bits to set   (applied after R_TCLR, then cleared by hd_take_telemetry) */
	R_TLOST   = 53,
	R_RSSI    = 54,
	R_RXLEN   = 55,  /* read-only: length of the last received payload, 0xFF = nothing received */
	R_TEVENT  = 56,  /* program output: bit0 = bind acknowledged */
	R_TOURPOS = 57,  /* program output: tour position of the NEXT send (0 = the next send starts a traversal tour);
	                    frozen gaps start just before a send whose position is 0 */
	R_ZERO    = 58,  /* always 0 */
	R_NHOPS   = 59,  /* read-only: number of hop channels */
	R_RFCH    = 60,  /* read-only: last RF channel written */
	R_TCLR    = 61,  /* telemetry_link bits to clear */
	R_SPARE1  = 62,
	R_SPARE2  = 63
};
#define HD_GP_REGS 48    /* r0..r47 are general purpose */

/* ---------------------------------------------------------------- instruction set (4 bytes: op, a, b, c) */
enum {
	OP_END = 0,
	OP_LDI,     /* R[a] = b */
	OP_MOV,     /* R[a] = R[b] */
	OP_ADD,     /* R[a] = R[b] + R[c] (8-bit wrap) */
	OP_ADDI,    /* R[a] = R[b] + c */
	OP_AND, OP_ANDI, OP_OR, OP_ORI, OP_XOR, OP_XORI,
	OP_SHLI,    /* R[a] = R[b] << c */
	OP_SHRI,    /* R[a] = R[b] >> c */
	OP_MODI,    /* R[a] = R[b] % c, c >= 1 */
	OP_LUT,     /* R[a] = T[c][R[b]] (0 if R[b] >= table length) */
	OP_CH8,     /* R[a] = 8-bit stick value of logical control b (safety gated for motor controls) */
	OP_CHPOS,   /* R[a] = 3-position switch value of logical control b: 0 low, 1 mid, 2 high */
	OP_SWB,     /* R[a] = AUX switch bit b (0/1) */
	OP_CHGT,    /* R[a] = control b above engine threshold c (0 MIN_COMMAND, 1 SWITCH, 2 MAX_COMMAND) */
	OP_CMOV,    /* if R[b] != 0: R[a] = R[c] */
	OP_STB,     /* TX[a] = R[b] */
	OP_STBI,    /* TX[a] = b */
	OP_CRC8,    /* R[a] = CRC-8 over R[b .. b+(c&15)-1], configuration c>>4 */
	OP_SKIPZ,   /* if R[a] == 0: skip b instructions (forward only) */
	OP_SKIPNZ,  /* if R[a] != 0: skip b instructions */
	OP_CMPEQ,   /* R[a] = R[b] == R[c] */
	OP_CMPEQI,  /* R[a] = R[b] == c */
	OP_CMPLTI,  /* R[a] = R[b] < c */
	OP_CMPGEI,  /* R[a] = R[b] >= c */
	OP_HOPS,    /* hop list from row R[a] and traversal selector R[b]: hop[i] = T[c][row*n + T[c+1][sel*n + i]] */
	OP_RXB,     /* R[a] = RX[b] (received payload byte) */
	OP_DEC,     /* R[a] = R[a] - 1 (8-bit) */
	OP_MULI,    /* R[a] = R[b] * c (8-bit wrap) */
	OP_SUB,     /* R[a] = R[b] - R[c] */
	/* radio and engine actions (allowed in every program; they are the same calls a protocol driver makes) */
	/* radio operations: generic; what a setup block, an address or a framing variant means is defined by the RF
	   backend family the profile declares (see hd_rf_t), never by the engine */
	OP_RFSETUP, /* backend setup block = R[a .. a+b-1] (family-defined: PHY / framing parameters) */
	OP_ADDRTX,  /* TX address or sync word = R[a .. a+b-1] */
	OP_ADDRRX,  /* RX address or sync word = R[a .. a+c-1], RX payload length b */
	OP_RFCH,    /* RF channel = R[a] (family channel numbering) */
	OP_MODE,    /* radio mode a: 0 off, 1 TX, 2 RX */
	OP_ISRX,    /* R[a] = radio has a received packet */
	OP_RXREAD,  /* read a received payload (at most a bytes, framing variant b) into RX, R_RXLEN = length or 0xFF */
	OP_BINDDONE,/* bind finished */
	OP_SETBC,   /* bind counter = b | c << 8 */
	OP_DECBC,   /* R[a] = (--bind counter == 0) */
	OP_GOTO,    /* next state = a (applied when the state's own processing ends) */
	OP_DELAY,   /* next delay = b | c << 8 microseconds (overrides the state's delay rule) */
	OP_ELAPSED, /* elapsed time in the current slot = b | c << 8 */
	OP_CALL,    /* run program a (depth 1: the called program may not contain OP_CALL) */
	OP_BINDSTART,/* bind in progress (autobind protocols) */
	OP_COUNT
};

typedef struct { uint8_t op, a, b, c; } hd_ins_t;

/* ---------------------------------------------------------------- scheduler states */
enum {
	K_SEND = 1,  /* run prog, hop if R_HOPIDX valid, transmit, run prog2, then the delay rule */
	K_WAIT_TX,   /* poll TX complete: on success RX on and wait the RX window, on timeout go to alt */
	K_LISTEN,    /* read reply (if any) into RX, run prog, radio off, ack -> alt, else next */
	K_RESEND,    /* resend the last payload */
	K_RXWIN,     /* radio off then RX on, fixed delay */
	K_IDLE       /* run prog only */
};
/* state flags */
enum {
	SF_VARIANT  = 0x01,  /* K_SEND / K_LISTEN: framing variant 1 of the backend family (XN297: enhanced mode) */
	SF_POLL     = 0x02,  /* K_SEND: start TX-complete polling (elapsed = first poll) */
	SF_CLAMP    = 0x04,  /* K_WAIT_TX: clamp the last poll to the timeout */
	SF_ABORT    = 0x08,  /* bind may be ended by the radio while in this state (MultiProtocol End_Bind) */
	SF_MASKABLE = 0x10,  /* K_SEND: subject to experiment channel masks and gaps */
	SF_RXON     = 0x20   /* K_RXWIN: switch RX on after off */
};

typedef struct {
	uint8_t kind, flags;
	uint8_t prog, prog2;     /* program ids, 0xFF = none */
	uint8_t next, alt;       /* next state; alternative (timeout / ack / suppressed) */
	uint8_t len, spare;      /* payload length (K_SEND), max read length (K_LISTEN) */
	uint16_t d1, d2, d3, period;
	/* K_SEND:    d1 = delay (or first poll with SF_POLL), period = slot period
	   K_WAIT_TX: d1 = poll, d2 = TX timeout, d3 = RX window, period = slot period (timeout path: period - elapsed)
	   K_LISTEN:  d1 = minimum delay when the slot is over, d2 = delay on ack, period = slot period
	   K_RESEND, K_RXWIN, K_IDLE: d1 = delay */
} hd_state_t;

/* ---------------------------------------------------------------- profile (decoded, in RAM) */
typedef struct { uint8_t poly, init, xorout, flags; } hd_crc_t;   /* flags bit0 reflect in/out (not used in v1) */

typedef struct {
	char id[16];
	uint8_t family;                        /* backend family the profile is written for */
	uint32_t req_caps;                     /* capabilities it needs */
	uint8_t nhops, nstates, nprog, ntab;
	uint8_t motor_mask_lo, motor_mask_hi;  /* logical controls treated as motor outputs (bit 2 = throttle always set) */
	uint8_t safe_value;                    /* value sent for a gated motor control */
	uint8_t init_prog;                     /* run once at protocol init */
	uint8_t abort_prog;                    /* run when the radio ends bind before acknowledgement (SF_ABORT states) */
	uint16_t abort_period;
	/* execute in place: reg_init, tables and program code point INTO the validated blob, which must outlive the
	   profile (profiles linked into flash, or a host-loaded buffer kept for the session); only the index is in RAM */
	const uint8_t *reg_init;
	const uint8_t *tab[HD_NTAB];
	uint8_t tablen[HD_NTAB];
	hd_crc_t crc[4];
	const hd_ins_t *prog[HD_NPROG];
	uint8_t prog_len[HD_NPROG];
	hd_state_t st[HD_NSTATE];
	uint32_t blob_crc;
} hd_profile_t;

/* ---------------------------------------------------------------- RF backend interface (capability based)
 The engine knows packets, channels, addresses, modes and time, nothing about a chip or a framing. A backend is a
 family (how setup blocks, addresses, channel numbers and framing variants are interpreted) plus capability bits.
 A profile names the family it was written for and the capabilities it needs; hd_profile_decode() refuses a profile
 whose family differs or whose capabilities the backend lacks. Phase 1 backends: HD_FAM_XN297 on the MULTI-Module
 XN297 functions (hd_rf_xn297_mpm.h, MPM or mpm-v2) and the host simulator. CC2500, A7105 and CYRF6936 families
 get their own adapters over the MULTI-Module chip functions; external instruments are host-side, not here. */
enum {
	HD_FAM_SIM_RAW = 0,      /* simulator-only raw family (tests) */
	HD_FAM_XN297   = 1,      /* XN297 framing: setup {flags: bit0 CRC, bit1 scrambled, bit2 250 kbit/s}, 3..5 byte
	                            addresses, channel = 2400 + n MHz, variant 1 = enhanced mode (packet control field) */
	HD_FAM_NRF24   = 2,      /* reserved: plain nRF24L01 framing */
	HD_FAM_CC2500  = 3,      /* reserved */
	HD_FAM_A7105   = 4,      /* reserved */
	HD_FAM_CYRF6936 = 5      /* reserved */
};
enum {
	CAP_TX          = 1u << 0,
	CAP_RX          = 1u << 1,
	CAP_TX_COMPLETE = 1u << 2,   /* tx_done() reports the end of a transmission */
	CAP_RESEND      = 1u << 3,   /* resend the last payload without rewriting it */
	CAP_VARIANT1    = 1u << 4,   /* framing variant 1 (XN297: enhanced mode) for send and receive */
	CAP_WAKE        = 1u << 5,   /* power up without transmitting (frozen-gap wake) */
	CAP_RSSI        = 1u << 6,
	CAP_ACK_PAYLOAD = 1u << 7    /* reception of a reply right after a send (enhanced ack) */
};
typedef struct {
	uint8_t family;
	uint32_t caps;
	void (*setup)(const uint8_t *cfg, uint8_t len);
	void (*address)(uint8_t rx, const uint8_t *a, uint8_t len, uint8_t rx_paylen);
	void (*channel)(uint8_t ch);
	void (*power)(void);
	void (*mode)(uint8_t m);                                  /* 0 off, 1 TX, 2 RX */
	void (*send)(const uint8_t *p, uint8_t len, uint8_t variant);
	void (*resend)(void);
	bool (*tx_done)(void);
	bool (*rx_ready)(void);
	uint8_t (*rx_read)(uint8_t *p, uint8_t maxlen, uint8_t variant);   /* length, 0xFF = invalid frame */
	void (*wake)(void);
} hd_rf_t;

/* inputs from the radio link (MultiProtocol Channel_data / Channel_AUX), provided by the adapter */
typedef struct {
	const uint16_t *ch;      /* raw channel values (MultiProtocol 0..2047 scale) */
	const uint8_t *map;      /* logical control -> index into ch (AETR/TAER/RETA ordering) */
	uint8_t nch;
	uint8_t aux;             /* AUX switch bits (CH5_SW..CH12_SW) */
} hd_inputs_t;

/* ---------------------------------------------------------------- safety (all rules inside the engine, never the host) */
#define HD_INIT_CAP        51     /* 20 % of 255: hard throttle ceiling inside an INIT window */
#define HD_INIT_MS      15000u    /* INIT window */
#define HD_ACK_MS       30000u    /* motors-disconnected confirmation lifetime */
typedef struct {
	uint32_t motors_off_ms;       /* time of the operator's motors-disconnected confirmation, 0 = none */
	uint32_t init_until_ms;       /* INIT window end, 0 = closed */
	uint8_t init_level;           /* requested motor value inside the window (capped) */
	uint32_t refused, gated_sends, motor_nonsafe_sends;
} hd_safety_t;

/* ---------------------------------------------------------------- experiment layer (generalised 3.4.1 features) */
enum { MASK_NONE = 0, MASK_SUPPRESS_RANKS, MASK_KEEP_RANKS, MASK_SUPPRESS_ANCHOR, MASK_KEEP_ANCHOR, MASK_SUPPRESS_ALL };
typedef struct {
	uint8_t mask_mode, ranks;     /* rank bitmask (rank 0 = lowest frequency) */
	uint16_t mask_slots;          /* sends the mask stays active (0 = until cleared) */
	uint32_t gap_us;              /* frozen gap requested at the next tour start, 0 = none */
	uint8_t anchor_rank;          /* rank with most replies so far (tracker, keeps counting), 0xFF = unknown */
	uint8_t mask_anchor;          /* anchor frozen when the mask was set: the experiment does not chase a moving anchor */
	uint16_t rank_hits[HD_MAX_HOPS];
	uint16_t window_sends;
} hd_exp_t;

/* ---------------------------------------------------------------- instrumentation */
enum { RF_TX = 1, RF_SUPPRESSED = 2, RF_GAP = 4, RF_BIND = 8, RF_TXTO = 16, RF_REPLY = 32, RF_DELAY_CLAMP = 64 };
typedef struct { uint16_t slot; uint8_t state, ch, flags, rxlen, rx0, polls; } hd_rec_t;

typedef struct {
	uint32_t sends, suppressed, tx_timeouts, replies, acks, gaps, delay_clamps, prog_faults, aborts;
} hd_stats_t;

/* ---------------------------------------------------------------- engine context */
typedef struct {
	const hd_profile_t *p;
	const hd_rf_t *rf;
	hd_inputs_t in;
	uint8_t R[HD_NREG];
	uint8_t tx[HD_MAX_PAYLOAD], rx[HD_MAX_PAYLOAD];
	uint8_t hop[HD_MAX_HOPS], hop_rank[HD_MAX_HOPS];
	uint8_t state, next_override, cur_hop, polls;
	uint8_t tdirty;               /* bit0 V1, bit1 V2, bit3 TLOST, bit4 RSSI written since the last hd_take_telemetry */
	uint16_t elapsed, delay_override;
	uint16_t bind_counter;
	bool binding, running;
	uint32_t gap_pending;         /* frozen gap still to return (3.4.1 chunking) */
	uint16_t gap_wake;            /* wake chunk still to return */
	uint16_t slot;
	hd_safety_t safe;
	hd_exp_t exp;
	hd_stats_t stats;
	hd_rec_t ring[HD_RING];
	uint16_t ring_n;
	uint32_t now_ms;              /* provided by the adapter */
	uint8_t fault;                /* last program fault code */
} hd_ctx_t;

/* ---------------------------------------------------------------- API */
/* profile decoding and validation (non real-time): returns 0 or an error code (HD_E_*) */
enum { HD_OK = 0, HD_E_MAGIC, HD_E_FORMAT, HD_E_LENGTH, HD_E_CRC, HD_E_LIMIT, HD_E_REG, HD_E_TABLE, HD_E_OPCODE,
       HD_E_SKIP, HD_E_STATE, HD_E_DELAY, HD_E_PAYLOAD, HD_E_CAPS, HD_E_PROGREF, HD_E_FAMILY };
int hd_profile_decode(hd_profile_t *p, const uint8_t *blob, uint16_t len, const hd_rf_t *rf);
uint32_t hd_crc32(const uint8_t *d, uint16_t n);

/* protocol init (MultiProtocol Init): id5 = transport identity bytes (MultiProtocol rx_tx_addr after set_rx_tx_addr),
   copied into r0..r4 before the profile's init program runs; NULL keeps the profile's register defaults */
void hd_init(hd_ctx_t *c, const hd_profile_t *p, const hd_rf_t *rf, bool bind, const uint8_t *id5);
uint16_t hd_callback(hd_ctx_t *c);                                                  /* one scheduler step, returns delay us */
void hd_bind_end(hd_ctx_t *c);                                                       /* radio ended bind (End_Bind) */

/* telemetry hand-over to the host firmware after each callback. MultiProtocol's telemetry code also clears telemetry_link
   bits and sets telemetry_lost, so the engine never mirrors those variables: it reports writes and bit changes only. */
typedef struct { uint8_t changed, v1, v2, lost, rssi, link_set, link_clr; } hd_telem_t;   /* changed: bit0 v1 1 v2 3 lost 4 rssi */
void hd_take_telemetry(hd_ctx_t *c, hd_telem_t *t);
/* before each callback: current values of the host firmware's telemetry variables (they may have been changed outside
   the protocol, e.g. telemetry_lost by the telemetry initialisation), so programs read what the driver would read */
void hd_sync_telemetry(hd_ctx_t *c, uint8_t v1, uint8_t v2, uint8_t lost, uint8_t rssi);

/* safety */
bool hd_motors_off(hd_ctx_t *c);                 /* operator confirms motors physically disconnected */
bool hd_init_window(hd_ctx_t *c, uint8_t level); /* open an INIT window: refused unless confirmed and throttle low */

/* experiments */
void hd_mask(hd_ctx_t *c, uint8_t mode, uint8_t ranks, uint16_t slots);
void hd_gap(hd_ctx_t *c, uint32_t us);

/* program execution (exposed for tests): runs program id, returns 0 or fault */
int hd_run(hd_ctx_t *c, uint8_t prog);

#ifdef __cplusplus
}
#endif
#endif
