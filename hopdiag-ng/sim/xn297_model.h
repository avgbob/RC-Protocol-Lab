// HOPDIAG-NG simulator: recording XN297 layer + scripted RF environment, shared by BOTH harnesses
//   oracle_host.cpp  - the production Multiprotocol/SGF22_nrf24l01.ino, compiled unmodified
//   engine_host.cpp  - the HOPDIAG-NG engine + profile + hd_rf_xn297_mpm.h adapter
// so both see the identical stimulus (TX completion, replies, acks, bind end, telemetry consumption, sticks) and
// write the identical event format:  T_US KIND [value] [bytes]
//   CFG flags | TXADDR b.. | RXADDR len b.. | MODE m | RFCH ch | PWR | TX b.. | TXE noack b.. | RESEND | RET delay
//   TEL v1 v2 link lost rssi        (after every callback)
// Scenario knobs (environment-free, set by the harness from argv): see struct Scenario.
// This is a model of an environment, not of any measured aircraft: replies follow fixed scripts.
#pragma once
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#ifndef MODEL_NO_ENUMS
enum TXRX_State { TXRX_OFF, TX_EN, RX_EN };
#endif

struct Scenario {
	int sub;                  // 0 F22, 2 J20, 5 F35 (SGF22 sub protocol numbering)
	int plane;                // 1: a model answers (F35 acks/status, legacy telemetry), 0: silence
	uint32_t ack_after;       // F35 bind: acknowledge once this many A0 packets were sent (0 = never)
	int bind_end_at;          // callback index at which the radio ends bind (End_Bind), -1 = never
	int txfail;               // 1: scripted TX-complete delays and failures, 0: always complete at first check
	int consume_every;        // telemetry consumer clears telemetry_link bit 0 every N callbacks (0 = never)
};
static Scenario SC;

static FILE *TR; static uint32_t T_US; static int TRACE = 1;
static uint32_t m_writes, m_polls, m_a0, m_listen, m_rxcheck, m_replies;
static uint8_t m_id2, m_id3;       // legacy telemetry: the identity bytes the model answers with
static bool m_binding;             // set by the harness before each callback
static uint8_t m_last[32], m_last_len;
static int m_last_ch = -1;

static void ev(const char *k, const uint8_t *b, int n, int v)
{	if(!TRACE) return; fprintf(TR, "%u %s", T_US, k);
	if(v >= 0) fprintf(TR, " %d", v);
	for(int i = 0; i < n; i++) fprintf(TR, " %02X", b[i]);
	fputc('\n', TR); }

static bool XN297_Configure(bool crc, bool scr, bool br, bool = false) { ev("CFG", 0, 0, (crc ? 1 : 0) | (scr ? 2 : 0) | (br ? 4 : 0)); return true; }
static uint8_t m_addr_len = 5;
static void XN297_SetTXAddr(const uint8_t *a, uint8_t l) { m_addr_len = l; ev("TXADDR", a, l, -1); }
static void XN297_SetRXAddr(const uint8_t *a, uint8_t l) { ev("RXADDR", a, m_addr_len, l); }
static void XN297_SetTxRxMode(TXRX_State m) { ev("MODE", 0, 0, m); }
static void XN297_RFChannel(uint8_t c) { m_last_ch = c; ev("RFCH", 0, 0, c); }
static void XN297_SetPower() { ev("PWR", 0, 0, -1); }
static void m_write(const uint8_t *p, uint8_t l)
{	memcpy(m_last, p, l); m_last_len = l; m_writes++; m_polls = 0;
	if(l == 8 && p[0] == 0xA0) m_a0++; }
static void XN297_WritePayload(uint8_t *p, uint8_t l) { m_write(p, l); ev("TX", p, l, -1); }
static void XN297_WriteEnhancedPayload(uint8_t *p, uint8_t l, uint8_t na) { m_write(p, l); ev("TXE", p, l, na); }
static void XN297_ReSendPayload() { m_polls = 0; ev("RESEND", 0, 0, -1); }
// TX completion script: write k needs `need` extra polls; 0xFFFF = never completes (timeout path)
static bool XN297_IsPacketSent()
{	uint32_t need = 0;
	if(SC.txfail)
	{	const uint32_t k = m_writes;
		if(k % 23 == 7) need = 0xFFFF; else if(k % 11 == 4) need = 3; else if(k % 13 == 9) need = 1; }
	return m_polls++ >= need; }
static bool XN297_IsRX()
{	if(!SC.plane) return false;
	if(SC.sub == 5)
	{	if(m_binding) return SC.ack_after && m_a0 >= SC.ack_after;
		const uint32_t n = ++m_listen;
		if(n >= 400 && n < 700) return false;          // silence long enough for telemetry loss (252 packets)
		return ((n * 2654435761u) >> 13) % 5 < 3; }    // irregular reply pattern (about 60 %)
	const uint32_t n = ++m_rxcheck;
	if(n >= 300 && n < 700) return false;              // legacy: silence longer than 252 checks
	return ((n * 2654435761u) >> 11) % 4 == 1; }
static uint8_t XN297_ReadEnhancedPayload(uint8_t *m, uint8_t len)
{	const uint32_t k = m_replies++;
	if(SC.sub == 5)
	{	if(m_binding) {
#ifdef MODEL_LOG_REPLIES
			ev("RXR", m, 0, -1);
#endif
			return 0; }                              // empty ack to A0
		m[0] = (uint8_t)((0x81 + 16 * (k % 8)) ^ ((k / 60) & 1));   // battery bit changes rarely
#ifdef MODEL_LOG_REPLIES
		ev("RXR", m, 1, -1);
#endif
		return 1; }
	// legacy: 3-byte telemetry {id2, id3, low battery}; every 7th with a wrong identity, every 11th 2 bytes long
	if(k % 11 == 10) { m[0] = m_id2; m[1] = m_id3; return len >= 2 ? 2 : len; }
	m[0] = k % 7 == 6 ? (uint8_t)(m_id2 ^ 0x5A) : m_id2; m[1] = m_id3; m[2] = (uint8_t)((k / 3) & 1);
	return 3; }
static bool XN297_ReadPayload(uint8_t *m, uint8_t len) { memset(m, 0, len); return false; }
