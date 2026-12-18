/*
 HOPDIAG-NG RF backend: family HD_FAM_XN297 over the MULTI-Module XN297 functions (iface_xn297.h).
 One adapter, two implementations underneath, neither written by HOPDIAG:
   - MULTI-Module (IRX4 Plus): XN297_EMU.ino over the nRF24L01 (or CC2500 at 250 kbit/s)
   - mpm-v2 (CC26xx/CC27xx): src/mpm/multi/xn297.c over radio.h + frame.c
 This file is the only place where XN297 meaning is given to the engine's generic radio operations. Include it in
 exactly one translation unit that already has the XN297_* functions (the protocol sketch, or the host simulator).
 GPL-3.0.
*/
#ifndef HD_RF_XN297_MPM_H
#define HD_RF_XN297_MPM_H
#include "hdng.h"

/* setup block, byte 0: bit0 CRC, bit1 scrambled, bit2 250 kbit/s (else 1 Mbit/s) -- as XN297_Configure() */
static void hdx_setup(const uint8_t *cfg, uint8_t len)
{
	const uint8_t f = len ? cfg[0] : 0x03;
	XN297_Configure((f & 1) != 0, (f & 2) != 0, (f & 4) != 0);
}
static void hdx_address(uint8_t rx, const uint8_t *a, uint8_t len, uint8_t rx_paylen)
{
	if(rx) XN297_SetRXAddr(a, rx_paylen);      /* the emulation takes the TX address length set before */
	else XN297_SetTXAddr(a, len);
}
static void hdx_channel(uint8_t ch) { XN297_RFChannel(ch); }
static void hdx_power(void) { XN297_SetPower(); }
static void hdx_mode(uint8_t m) { XN297_SetTxRxMode(m == 1 ? TX_EN : m == 2 ? RX_EN : TXRX_OFF); }
static void hdx_send(const uint8_t *p, uint8_t len, uint8_t variant)
{
	if(variant) XN297_WriteEnhancedPayload((uint8_t *)p, len, 0);
	else XN297_WritePayload((uint8_t *)p, len);
}
static void hdx_resend(void) { XN297_ReSendPayload(); }
static bool hdx_tx_done(void) { return XN297_IsPacketSent(); }
static bool hdx_rx_ready(void) { return XN297_IsRX(); }
static uint8_t hdx_rx_read(uint8_t *p, uint8_t maxlen, uint8_t variant)
{
	if(variant) return XN297_ReadEnhancedPayload(p, maxlen);          /* length, 255 = bad frame */
	return XN297_ReadPayload(p, maxlen) ? maxlen : 0xFF;
}
/* 3.4.1 frozen-gap wake (F35_hd_radio_wake): standby without keying, nRF24L01 path only */
static void hdx_wake(void)
{
#ifdef HDX_HAVE_XN297_RF
	if(xn297_rf != XN297_NRF) return;
#endif
	XN297_SetTxRxMode(TX_EN);
}

static const hd_rf_t hd_rf_xn297_mpm = {
	HD_FAM_XN297,
	CAP_TX | CAP_RX | CAP_TX_COMPLETE | CAP_RESEND | CAP_VARIANT1 | CAP_WAKE | CAP_ACK_PAYLOAD,
	hdx_setup, hdx_address, hdx_channel, hdx_power, hdx_mode, hdx_send, hdx_resend, hdx_tx_done, hdx_rx_ready,
	hdx_rx_read, hdx_wake
};
#endif
