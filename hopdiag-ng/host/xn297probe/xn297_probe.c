/* HOPDIAG-NG: blind XN297 frame recovery from raw demodulated bits, on top of mpm-v2's frame.c (pinned, unmodified,
   compiled in from $MPMV2_DIR/src/core/frame.c). Input: the air bytes that follow the XN297 preamble 0C 71 0F 55
   (an mpm-v2 bench `rxraw` after `sync 0c710f55`). Nothing about any protocol is assumed: every address length
   (3..5), standard or enhanced mode, scrambled or not, and (standard mode) every payload length is tried; a
   hypothesis counts only if the frame's own CRC-16 checks. The address is then RECOVERED from the bits, not supplied.
   GPL-3.0. */
#include <stdint.h>
#include <string.h>
#include "frame.h"

typedef struct { uint8_t addr_len, enhanced, scramble, len, pid; uint8_t addr[5]; uint8_t payload[32]; } xp_match_t;

static void scr_bytes(uint8_t L, int scramble, uint8_t *s)       /* scramble values of the address bytes, from frame.c */
{	frame_t f; memset(&f, 0, sizeof f); f.type = FRAME_XN297; f.addr_len = L; f.crc_len = 2; f.scramble = scramble;
	frame_init(&f); for(uint8_t i = 0; i < L; i++) s[i] = f.known[4 + i]; }

int xp_probe(const uint8_t *air, uint16_t n, xp_match_t *out, int max_out)
{	int found = 0;
	uint8_t full[FRAME_AIR_MAX + 8];
	if(n + 4 > sizeof full) return -1;
	full[0] = 0x0C; full[1] = 0x71; full[2] = 0x0F; full[3] = 0x55; memcpy(full + 4, air, n);
	for(int scramble = 1; scramble >= 0; scramble--)
	for(uint8_t L = 5; L >= 3; L--)
	{	uint8_t s[5]; scr_bytes(L, scramble, s);
		frame_t f; memset(&f, 0, sizeof f); f.type = FRAME_XN297; f.addr_len = L; f.crc_len = 2; f.scramble = scramble;
		for(uint8_t i = 0; i < L && i < n; i++) f.addr[L - 1 - i] = air[i] ^ s[i];
		for(int enh = 1; enh >= 0; enh--)
		{	f.enhanced = enh;
			if(!frame_init(&f)) continue;
			for(uint8_t len = enh ? 32 : 1; len <= 32; len++)
			{	const uint16_t rl = frame_rx_len(&f, len);     /* standard mode: the fixed length must be captured */
				if(!enh && (!rl || f.rx_start + rl > n + 4)) continue;
				uint8_t pl[FRAME_PAYLOAD_MAX], plen = 0; uint16_t pcf = 0;
				frame_result_t r = frame_decode_pcf(&f, full + f.rx_start, (uint16_t)(n + 4 - f.rx_start), len, pl, &plen, &pcf);
				if(r == FRAME_OK && found < max_out)
				{	xp_match_t *m = &out[found++];
					m->addr_len = L; m->enhanced = (uint8_t)enh; m->scramble = (uint8_t)scramble; m->len = plen;
					m->pid = (uint8_t)((pcf >> 1) & 3);
					memcpy(m->addr, f.addr, 5); memcpy(m->payload, pl, plen); }
				if(enh) break;     /* enhanced: the length comes from the packet control field */
			} } }
	return found; }

/* test vectors: the same library's encoder (TX side) */
int xp_encode(const uint8_t *addr, uint8_t L, int enhanced, int scramble, const uint8_t *p, uint8_t len, uint8_t pid, uint8_t *out)
{	frame_t f; memset(&f, 0, sizeof f); f.type = FRAME_XN297; f.addr_len = L; f.crc_len = 2; f.scramble = scramble;
	f.enhanced = enhanced; memcpy(f.addr, addr, L); f.pid = pid;
	if(!frame_init_tx(&f)) return -1;
	return frame_tx_data(&f, p, len, out); }
